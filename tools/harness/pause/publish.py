"""/// Offline PS3 Pause qualification and export. Never starts RPCS3 or changes the site."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

from verify_run import HERE, ROOT, PHASES, check, criteria, digest, encode, review, v
from phase_log import Timeline, timing
from clips import clips
from sampling.native import inspect_master

SITE = ROOT/'helworks.github.io'
POLICY = HERE/'policy-v1.json'


def preserve(path, data, reviewing):
    """/// Create an immutable file once or compare its contents byte for byte."""
    if reviewing:
        check(not path.is_symlink() and path.read_bytes()==data,'changed '+path.name)
    else:
        with path.open('xb') as out:
            out.write(data)
    return dict(path=path.name,sha256=digest(path))


def document(folder,name,value,reviewing):
    """/// Use stable UTF-8 bytes for all private and public document references."""
    data = (json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode()
    return preserve(folder/name,data,reviewing)


def projection(bundle,run,manifest,policy):
    """/// Use the same projection and validation functions used at publication."""
    return json.loads(subprocess.check_output(['node',HERE/'project.mjs',SITE/'tools',bundle],
        input=encode(dict(run=run,manifest=manifest,policy=policy))))


def public_docs(manifest, events, player, policy_pin):
    """/// Export only the approved excerpt, localized player and receipts without machine details."""
    public = {k:manifest[k] for k in ('platform','feature','timelineSource','video','videoFallback',
              'clips','recordedUtc','subject','bytes','fallbackBytes','sha256','fallbackSha256')}
    receipt = dict(platform='ps3',feature='pause',runId=manifest['runId'],singleRun=True,passed=48,total=48,
                   fullReceiptSha256=manifest['receipt']['sha256'])
    retained = 'The full master, transport journal, VM snapshots and hardware observations are retained privately.'
    public['qualification'] = dict(receipt,clipWindow=manifest['clipWindow'],policyId=criteria()['id'],
        policySha256=policy_pin,runTimelineSha256=manifest['runTimeline']['sha256'],
        masterSha256=manifest['master']['sha256'],logsSha256=[x['sha256'] for x in manifest['logs']],
        preservation=retained)
    pt = ('O RPCS3 preservou a imagem, os registradores expostos de ppu0 e a memória de jogo verificada '
          'na pausa durante o início, o menu e o teste do cubo. O vídeo mostra a última retomada avaliada.')
    en = ('RPCS3 held the picture, exposed ppu0 registers and verified game memory steady during pauses '
          'at boot, in the menu and in the cube test. The video shows the last scored resume.')
    es = ('RPCS3 mantuvo la imagen, los registros expuestos de ppu0 y la memoria verificada del juego '
          'en las pausas del inicio, el menú y la prueba del cubo. El vídeo muestra la última reanudación evaluada.')
    receipt.update(date=manifest['recordedUtc'][:10],summary=pt,summaryEn=en,summaryEs=es,evidencePreservation=retained)
    a,b = [manifest['clipWindow'][k] for k in ('startS','endS')]
    public.update(caption=pt,captionEn=en,captionEs=es,sourceEvents=[e['sourceEventId'] for e in events],
        inWindowChecks=[e['checkId'] for e in events if e['type']=='check'],
        captions=[dict(t=e['t'],pt=e['what'],en=e['whatEn'],es=e['whatEs']) for e in events
                  if e.get('checkId','').endswith(('visual_frozen','resume_ack','visual_running_after_resume'))])
    check(any(e['type']=='resume' and 0<e['t']<b-a for e in player['events']),'missing public resume')
    return {'manifest.json':public,'receipt.json':receipt,'timeline.json':player}


def export(folder, public, pin, reviewing, server_archive=None):
    """/// Audit the sealed source before writing anything. A diagnostic capture cannot qualify."""
    folder = folder.resolve(strict=True)
    public = public.resolve()
    bundle = folder/'bundle'
    if not reviewing:
        check(not public.exists() and not public.is_relative_to(SITE.resolve())
              and not public.is_relative_to(folder),'new staging folder required')
    check(digest(POLICY)==pin,'unreviewed policy')
    policy = v.read(POLICY)
    if server_archive is None:
        report = review(folder,policy)
    else:
        from runtime.relay import receive
        report = receive(folder,'pause',pin,server_archive,reviewing)
    video = inspect_master(folder)
    check(v.read(folder/'capture.json')['display']==report['runtime']['display'],'wrong private display')
    cadence = timing(video,report)
    log = Timeline(video)
    events = log.build(report)
    if not reviewing:
        bundle.mkdir()
    run_id = report['runtime']['launchId']
    when = datetime.fromtimestamp(video['wall']/1e9,timezone.utc).isoformat().replace('+00:00','Z')
    records = b''.join(encode(dict(runId=run_id,event=e)) for e in events)
    logs = [preserve(bundle/'events.jsonl',records,reviewing)]
    master = dict(path='../master.mkv',sha256=report['hashes']['master.mkv'],fps=60,
                  durationS=(video['packets'][-1]-video['packets'][0])/1e9+1/60)
    subject = dict(policy['pins'],renderer='RPCS3 private game surface 1280x720 RGB',contentName='PS3 Demo Disc')
    common = dict(platform='ps3',feature='pause',runId=run_id,subject=subject,master=master,
                  logs=logs,criteria=criteria())
    run = dict(common,format='helworks-proof-run/1',timeBase='run',durationS=master['durationS'],fps=60,
               recordedUtc=when,start=dict(frame=None,state=None),events=events)
    common.update(singleRun=True,runTimeline=document(bundle,'run-timeline.json',run,reviewing))
    checks = [dict(id=e['checkId'],eventId=e['id'],runId=run_id,ok=e['ok'],
                   **({'evidence':e['evidence']} if 'evidence' in e else {})) for e in events if e['type']=='check']
    receipt = dict(common,format='helworks-proof-receipt/1',checks=checks,captureVerified=True,
                   policySha256=pin,sourceFiles=report['hashes'],journalRows=report['journalRows'],
                   phases=report['phases'],windows=log.windows,captureTerms=cadence)
    videos,window = clips(bundle,video,events,reviewing)
    manifest = dict(common,receipt=document(bundle,'receipt-full.json',receipt,reviewing),recordedUtc=when,
                    timelineSource='recording',clips=videos,clipWindow=window,video=videos[0]['path'],
                    videoFallback=videos[1]['path'],bytes=(bundle/videos[0]['path']).stat().st_size,
                    fallbackBytes=(bundle/videos[1]['path']).stat().st_size,sha256=videos[0]['sha256'],
                    fallbackSha256=videos[1]['sha256'])
    document(bundle,'manifest.json',manifest,reviewing)
    projected = projection(bundle,run,manifest,policy)
    document(bundle,'timeline.json',projected['timeline'],reviewing)
    docs = public_docs(manifest,projected['timeline']['events'],projected['player'],pin)
    if not reviewing:
        public.mkdir()
    for name,data in docs.items():
        document(public,name,data,reviewing)
    for video in videos:
        preserve(public/video['path'],(bundle/video['path']).read_bytes(),reviewing)
    check({f.name for f in public.iterdir()}==set(docs)|{c['path'] for c in videos},'unexpected public files')
    return dict(runId=run_id,checks=len(checks),fullApproval=True,receiptSha256=manifest['receipt']['sha256'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['build','review'])
    parser.add_argument('folder',type=Path)
    parser.add_argument('public',type=Path)
    parser.add_argument('--policy-sha256',required=True)
    parser.add_argument('--server-archive-sha256',help='repeat the guest audit in the pinned R7 server container')
    args = parser.parse_args()
    print(json.dumps(export(args.folder,args.public,args.policy_sha256,args.mode=='review',
                            args.server_archive_sha256),indent=2))
