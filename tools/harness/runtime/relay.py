"""Replay a pinned guest journal on its storage server. Bring back only summaries and game video."""
from hashlib import file_digest
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

TOOLS = '55e1c6214be5fc4218859c12c2d4566e09185684f70198726592d9168845d6a8'
IMAGE = 'sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480'
MEDIA = ('capture.json','capture.log','capture-progress.txt','master.mkv')
RUN = {'frames':'ps3-r7-suite-a','pause':'ps3-r7-pause-b'}


def require(ok,reason):
    """Reject unexpected archive records, missing bindings and altered evidence."""
    if not ok:
        raise ValueError(reason)


def sha(path):
    """Stream the digest without loading large video archives into memory."""
    with path.open('rb') as src:
        return file_digest(src,'sha256').hexdigest()


def replay(mode,digest,policy):
    """This subprocess runs inside the offline review container with the raw journal."""
    import tarfile
    archive = Path('/source.tar.gz')
    require(sha(archive)==digest,'unapproved raw archive')
    folder = Path('/private')
    with tarfile.open(archive,'r:gz') as source:
        for item in source:
            require(item.isreg() and re.fullmatch(r'[a-zA-Z0-9_./-]+',item.name)
                    and not item.name.startswith('/') and '..' not in item.name
                    and not (folder/item.name).exists(),'unexpected archive member')
            source.extract(item,folder,filter='data')
    root = Path('/review/helengine-ps3/tools/harness')
    verify(root)
    sys.path[:0] = [str(root/mode),'/history','/free']
    import free_pause
    if mode=='frames':
        import proof as verifier
    else:
        import publish as verifier
    require(verifier.digest(verifier.POLICY)==policy,'server policy mismatch')
    report = verifier.review(folder, verifier.v.read(verifier.POLICY))
    require(sha(archive)==digest,'archive changed during review')
    receipt = dict(archive=digest,policy=policy,tools=TOOLS,mode=mode,report=report,
                   media={k:sha(folder/k) for k in MEDIA})
    print(json.dumps(receipt,separators=(',',':')),flush=True)
    for name in MEDIA:
        file = folder/name
        print(file.stat().st_size,flush=True)
        with file.open('rb') as source:
            for block in iter(lambda:source.read(1024*1024),b''):
                sys.stdout.buffer.write(block)


def verify(kit):
    """Verify the installed replay code against the reviewed source digests."""
    before = Path('/')
    for path,manifest,pin in [(kit,'files.sha256',TOOLS),
            (before/'pilot','files.sha256','020f4baaa6cd0865b8b84721ed0535a52209aad9eceaf9084927f95f63936c63'),
            (before/'cube','files.sha256','d781bb08208869803d1e9b98faf6f8919df183f47f8f4292aa03982412cc47e5'),
            (before/'free','files.sha256','2950655e22c968f1f87e13d1193e39614d2f92ac340411e07434a0e22a367589')]:
        require(sha(path/manifest)==pin and not any(p.is_symlink() for p in path.rglob('*')),'manifest')
        subprocess.run(['sha256sum','--quiet','-c',manifest],cwd=path,check=True,stdout=sys.stderr)
    require(sum(p.is_file() for p in kit.rglob('*'))==32,'unlisted review sources')


def command(mode,digest,policy):
    """Mount only immutable inputs in an offline process on the storage server."""
    base = PurePosixPath('/mnt/media_8tb_1/helworks-runs/ps3-harness')
    before = PurePosixPath('/home/helena/dev/helworks/builds/demodisc/ps3/pause-recover-20261215-r4')
    kit = base/('tools-'+TOOLS[:12])
    archive = base/RUN[mode]/(mode+'.tar.gz')
    cmd = ['docker','run','--rm','-i','--pull=never','--network=none','--read-only','--init',
           '--security-opt=no-new-privileges','--cap-drop=ALL','--user','1000:1000',
           '--memory=21g','--memory-swap=21g','--pids-limit=100','--cpus=2','--cpuset-cpus=6,7',
           '--tmpfs','/private:rw,noexec,size=18g,mode=0700,uid=1000,gid=1000']
    for host,dest in [(archive,'/source.tar.gz'),(kit,'/review/helengine-ps3/tools/harness'),
                      (kit/'history','/history'),*((before/n,'/'+n) for n in ('free','cube','pilot'))]:
        cmd.extend(['--mount',f'type=bind,src={host},dst={dest},readonly'])
    return cmd+[IMAGE,'python3','-B','-',mode,digest,policy]


def receive(folder,mode,pin,digest,reviewing):
    """Run the private audit for each pass, validating all received media again locally."""
    require(mode in ('pause','frames') and re.fullmatch('[0-9a-f]{64}',digest)
            and re.fullmatch('[0-9a-f]{64}',pin),'invalid review pins')
    host = os.environ['HELWORKS_SSH_TARGET']
    require(host=='helena@192.168.15.12','unexpected storage server')
    source = Path(__file__).read_bytes()
    call = ['ssh','-o','BatchMode=yes',host,*command(mode,digest,pin)]
    with subprocess.Popen(call,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as worker:
        try:
            worker.stdin.write(source)
            worker.stdin.close()
            line = worker.stdout.readline(8*1024*1024)
            require(line.endswith(b'\n'),'missing server receipt')
            data = json.loads(line)
            require([data[k] for k in ('archive','policy','tools','mode')]==[digest,pin,TOOLS,mode],
                    'unbound replay')
            for name in MEDIA:
                size = int(worker.stdout.readline(24))
                require(0<size<2**31,'invalid media size')
                path = folder/name
                with path.open('rb' if reviewing else 'xb') as file:
                    while size:
                        block = worker.stdout.read(min(size,1024*1024))
                        require(block,'truncated transfer')
                        if reviewing:
                            require(block==file.read(len(block)),'changed media')
                        else:
                            file.write(block)
                        size -= len(block)
                require(not path.is_symlink() and sha(path)==data['media'][name],'bad media digest')
            require(not worker.stdout.read(1) and worker.wait()==0,'failed storage review')
            seal = folder/'remote.json'
            if reviewing:
                require(seal.read_bytes()==line,'nonrepeatable replay')
            else:
                with seal.open('xb') as out:
                    out.write(line)
            return data['report']
        finally:
            if worker.poll() is None:
                worker.kill()


if __name__=='__main__':
    replay(*sys.argv[1:])
