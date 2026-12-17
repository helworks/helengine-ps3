"""Produce a deterministic collector kit inside a private Sweet Storage lease."""
from hashlib import sha256
import io
import os
from pathlib import Path
import tarfile

SOURCE = Path(__file__).resolve().parents[1]
FILES = ('frames/collect_frames.py', 'sampling/sampler.c', 'sampling/native.py',
         'sampling/build.sh', 'runtime/export.py', 'runtime/verify_build.py',
         'memory/video.py', 'runtime/identity.py', 'runtime/session.py',
         'runtime/launch.sh', 'runtime/media.sha256', 'collect/pause_collect.py',
         'memory/census.py', 'capture/continuous.py', 'capture/surface.py')


def build():
    """Package only the enumerated sources, without machine metadata."""
    parts = {}
    for name in FILES:
        content = (SOURCE/name).read_bytes().replace(b'\r\n',b'\n')
        if name.endswith('.py'):
            compile(content,name,'exec')
        parts[name] = content
    receipt = ''.join(sha256(content).hexdigest()+'  '+name+'\n'
                      for name,content in parts.items()).encode()
    parts['files.sha256'] = receipt
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w') as archive:
        for name,content in parts.items():
            info = tarfile.TarInfo(name)
            info.mode = 0o600
            info.size = len(content)
            archive.addfile(info,io.BytesIO(content))
    return buffer.getvalue(),sha256(receipt).hexdigest()


if __name__=='__main__':
    root = Path(os.environ['HELWORKS_SWEET_TEMP'])
    if root.parent!=Path('C:/sweet-temp') or root.resolve(strict=True)!=root:
        raise ValueError('verified Sweet Storage lease required')
    data,pin = build()
    path = root/f'tools-{pin[:16]}.tar'
    with path.open('xb') as output:
        output.write(data)
    print(path,sha256(data).hexdigest(),pin)
