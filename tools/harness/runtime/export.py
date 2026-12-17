"""Preserve evidence outside the guest only after the real-time interval has ended."""
from hashlib import file_digest
import json
from pathlib import Path
import sys
import tarfile


def sha(path):
    """Compute a digest without retaining the entire guest capture in memory."""
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def observations(source):
    """Allow only direct evidence files and the fixed video backing directory."""
    if source.is_symlink() or not source.is_dir():
        raise ValueError('invalid evidence directory')
    files = [p for p in source.iterdir() if p.is_file() and not p.is_symlink()]
    video = source/'vm-video'
    if video.exists():
        if video.is_symlink() or not video.is_dir():
            raise ValueError('invalid video backing directory')
        files.extend(p for p in video.iterdir() if p.is_file() and not p.is_symlink())
    return files


def archive(source, target, passed):
    """Keep the raw private journal and observations, never firmware or runtime caches."""
    files = observations(source)
    branches = [source/name for name in ('A1','B1','B2','A2')]
    frames = any(folder.exists() for folder in branches)
    for folder in branches:
        if folder.exists():
            files.extend(observations(folder))
            for sample in folder.glob('s[0-9][0-9]'):
                files.extend(observations(sample))
    paths = {p.relative_to(source).as_posix(): p for p in files}
    if passed:
        for folder in branches if frames else [source]:
            def key(name):
                """Map each branch-relative path to a member of the exact allowlist."""
                return (folder/name).relative_to(source).as_posix()
            entries = json.loads(paths[key('hashes.json')].read_bytes())
            for name, expected in entries.items():
                if sha(paths[key(name)]) != expected:
                    raise ValueError('digest mismatch for ' + name)
    with tarfile.open(target, 'x:gz', compresslevel=1) as out:
        for name, path in sorted(paths.items()):
            out.add(path, arcname=name, recursive=False)
    with target.with_suffix('.sha256').open('x') as out:
        print(sha(target), ' ', target.name, sep='', file=out)


if __name__ == '__main__':
    if sys.argv[2] not in ('pause','frames','census','surface'):
        raise ValueError('unexpected mode')
    source = Path('/private')
    if sys.argv[2] in ('pause','frames'):
        source /= sys.argv[2]
    archive(source, Path('/result')/(sys.argv[2]+'.tar.gz'), int(sys.argv[1]) == 0)
