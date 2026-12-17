/// One private 720p Xvfb. Only the producer may touch Xlib.
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <X11/extensions/XShm.h>
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/shm.h>
#include <time.h>
#include <unistd.h>
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libavutil/opt.h>

#define MUST(x) do { if (!(x)) { fprintf(stderr,"sampling error %d %s\n",__LINE__,#x); exit(1); } } while(0)

/// Bound memory and permit half a second of asynchronous work.
enum { Width=1280, Height=720, Slots=32 };
/// Linux SysV regions shared only with the private X server.
static XShmSegmentInfo shm[Slots];
/// Reference-count-free images, kept until copied by the consumer.
static XImage *images[Slots];
/// Completion times, monotonic bracket and pending count for each grab.
static int64_t wall[Slots], begin[Slots], end[Slots], depth[Slots];
/// SPSC cursors. Advance only after successful grab or completed frame copy.
static atomic_int produced, consumed, done;
/// Output stream, encoder and muxer live entirely on the consumer thread.
static AVFormatContext *mux;
static AVStream *stream;
static AVCodecContext *enc;
static AVPacket *packet;
static int emitted;

/// Assign exactly one of the launcher's dedicated CPUs to each thread.
static void pin(int cpu) {
    cpu_set_t s;
    CPU_ZERO(&s);
    CPU_SET(cpu,&s);
    MUST(!sched_setaffinity(0,sizeof(s),&s));
}

/// Read actual time; scheduling deadlines are never passed to the encoder.
static int64_t ns(clockid_t id) {
    struct timespec t;
    MUST(!clock_gettime(id,&t));
    return t.tv_sec*1000000000LL+t.tv_nsec;
}

/// Sleep until the last 400 us and poll only for the final fraction of a slot.
static void wait_for(int64_t at) {
    int64_t wake=at-400000;
    struct timespec ts={wake/1000000000,wake%1000000000};
    int rc;
    do rc=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,NULL); while(rc==EINTR);
    MUST(!rc);
    while(ns(CLOCK_MONOTONIC)<at) __asm__ volatile("pause");
}

/// Allocate, attach and fault in every page before the first timed grab.
static void prepare(Display *d,Window root) {
    int screen=DefaultScreen(d);
    MUST(XShmQueryExtension(d) && DisplayWidth(d,screen)==Width && DisplayHeight(d,screen)==Height);
    MUST(DefaultDepth(d,screen)==24);
    for(int i=0;i<Slots;i++) {
        XImage *im=images[i]=XShmCreateImage(d,DefaultVisual(d,screen),24,ZPixmap,NULL,&shm[i],Width,Height);
        MUST(im && im->bits_per_pixel==32 && im->byte_order==LSBFirst && im->bytes_per_line==4*Width);
        MUST(im->red_mask==0xff0000 && im->green_mask==0xff00 && im->blue_mask==0xff);
        int id=shm[i].shmid=shmget(IPC_PRIVATE,Height*4*Width,IPC_CREAT|0600);
        MUST(id>=0);
        shm[i].shmaddr=im->data=shmat(id,NULL,0);
        MUST(!shmctl(id,IPC_RMID,NULL));
        MUST(im->data!=(void *)-1);
        memset(im->data,0,Height*4*Width);
        MUST(XShmAttach(d,&shm[i]));
    }
    XSync(d,False);
    (void)root;
}

/// Use BGR0 directly and preserve the absolute microsecond PTS through Matroska rescaling.
static void open_encoder(const char *path) {
    const AVCodec *codec=avcodec_find_encoder_by_name("libx264rgb");
    MUST(codec && avformat_alloc_output_context2(&mux,NULL,"matroska",path)>=0);
    stream=avformat_new_stream(mux,NULL);
    enc=avcodec_alloc_context3(codec);
    packet=av_packet_alloc();
    MUST(stream && enc && packet);
    enc->width=Width;
    enc->height=Height;
    enc->pix_fmt=AV_PIX_FMT_BGR0;
    stream->time_base=enc->time_base=(AVRational){1,1000000};
    stream->avg_frame_rate=enc->framerate=(AVRational){60,1};
    enc->thread_count=1;
    enc->max_b_frames=0;
    enc->flags|=AV_CODEC_FLAG_GLOBAL_HEADER;
    MUST(av_opt_set(enc->priv_data,"preset","ultrafast",0)>=0);
    MUST(av_opt_set(enc->priv_data,"tune","zerolatency",0)>=0);
    MUST(av_opt_set(enc->priv_data,"qp","0",0)>=0);
    MUST(avcodec_open2(enc,codec,NULL)>=0);
    MUST(avcodec_parameters_from_context(stream->codecpar,enc)>=0);
    MUST(avio_open(&mux->pb,path,AVIO_FLAG_WRITE)>=0);
    MUST(avformat_write_header(mux,NULL)>=0);
}

/// Drain every packet, abort on encoder or output errors.
static void submit(AVFrame *frame) {
    MUST(avcodec_send_frame(enc,frame)>=0);
    for(;;) {
        int rc=avcodec_receive_packet(enc,packet);
        if (rc==AVERROR(EAGAIN) || rc==AVERROR_EOF) return;
        MUST(rc==0);
        packet->stream_index=stream->index;
        av_packet_rescale_ts(packet,enc->time_base,stream->time_base);
        MUST(av_interleaved_write_frame(mux,packet)>=0);
        emitted++;
    }
}

/// The consumer posts only actual counts after completion of the muxer trailer.
static void *encode(void *arg) {
    pin(5);
    AVFrame *f=av_frame_alloc();
    MUST(f);
    f->format=enc->pix_fmt;
    f->width=Width;
    f->height=Height;
    MUST(av_frame_get_buffer(f,32)>=0 && f->linesize[0]==4*Width);
    int n=0;
    for(;;) {
        if(n==produced) {
            if(done && n==produced) break;
            usleep(200);
            continue;
        }
        int i=n%Slots;
        MUST(av_frame_make_writable(f)>=0);
        memcpy(f->data[0],images[i]->data,Height*4*Width);
        f->pts=wall[i];
        fprintf(stderr,"[PS3_XSHM] n: %d pts: %ld begin: %ld end: %ld depth: %ld\n",
                n,wall[i],begin[i],end[i],depth[i]);
        consumed=++n;
        submit(f);
    }
    submit(NULL);
    MUST(emitted==n && n>0 && av_write_trailer(mux)>=0);
    MUST(!mux->pb->error && avio_closep(&mux->pb)>=0);
    FILE *log=fopen(arg,"wx");
    MUST(log);
    MUST(fprintf(log,"frame=%d\ndup_frames=0\ndrop_frames=0\nprogress=end\n",emitted)>0);
    MUST(!fclose(log));
    return NULL;
}

/// Consume a single quit command from the private launcher's pipe. EOF is abnormal.
int main(int argc,char **argv) {
    MUST(argc==3 && getenv("HELWORKS_PS3_XVFB_PID") && getuid()==1000);
    MUST(getenv("DISPLAY") && getenv("DISPLAY")[0]==':' && access(argv[1],F_OK)!=0);
    pin(4);
    Display *d=XOpenDisplay(NULL);
    MUST(d);
    Window root=DefaultRootWindow(d);
    prepare(d,root);
    open_encoder(argv[1]);
    pthread_t worker;
    MUST(!pthread_create(&worker,NULL,encode,argv[2]));
    struct pollfd ctl={0,POLLIN,0};
    int64_t at=ns(CLOCK_MONOTONIC)+10000000;
    for(int n=0;;n++) {
        int rc=poll(&ctl,1,0);
        MUST(rc>=0);
        if(rc) {
            char q;
            MUST(read(0,&q,1)==1 && q=='q');
            break;
        }
        wait_for(at);
        at+=16667000;
        int i=n%Slots;
        int pending=n-consumed;
        MUST(pending<Slots);
        depth[i]=pending;
        begin[i]=ns(CLOCK_MONOTONIC);
        MUST(XShmGetImage(d,root,images[i],0,0,AllPlanes));
        wall[i]=ns(CLOCK_REALTIME)/1000;
        end[i]=ns(CLOCK_MONOTONIC);
        produced=n+1;
    }
    done=1;
    MUST(!pthread_join(worker,NULL));
    XCloseDisplay(d);
    return 0;
}
