"""Exclusive local development cache for the reviewed PS3 A/B pair."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

if __package__:
    from .ps3_stage import IMAGE, ARCHIVE, ROOT, check, sha
else:
    from ps3_stage import IMAGE, ARCHIVE, ROOT, check, sha

PAIR = ROOT.parent / 'iteration/native'
FILES = {'00': '90ed82b5689f5d1d568a141049431f97e765c5df8b1fbe3a2d15c5742c55f756',
         '01': '486aeb295cf58fc6adae2aa1308e6a012afc224df50cd8c5ddda227d2ce13d9e'}
CONTENT = '0874a11fe0370652b8b66f5cc97e83a1c200848462308f8d034ae7faeaad6914'
SELF = 'helengine_ps3.fake.self'


def tree(root):
    """<summary>Refuse redirected cache entries and fingerprint each regular file.</summary>"""
    check(root.resolve(strict=True) == root, 'redirected private directory')
    files = {}
    for path in root.rglob('*'):
        check(path.resolve(strict=True) == path, 'unexpected symlink')
        if not path.is_dir():
            check(path.is_file() and path.stat().st_nlink == 1, 'invalid file')
            files[path.relative_to(root).as_posix()] = sha(path)
    return files


def verify_slot(path):
    """<summary>Require the pinned package and matching cooked assets on every boot.</summary>"""
    slot = path.parent.name
    check(slot in FILES and str(path) == f'/game/{slot}/{SELF}', 'unreviewed development slot')
    folder = PAIR / slot
    executable = folder / SELF
    check(executable.resolve(strict=True) == executable and sha(executable) == FILES[slot],
          'changed development SELF')
    content = tree(folder / 'USRDIR/content')
    check(hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest() == CONTENT,
          'changed development content')


@contextmanager
def transaction(root, key, lease):
    """Mount only a private copy of approved files. Keep the previous generation on abort."""
    receipt = root/'manifest.json'
    data = root/'cache'
    expected = {}
    if receipt.exists():
        doc = json.loads(receipt.read_bytes())
        check(doc['key']==key, 'stale LLVM cache')
        expected = doc['hashes']
        if 'generation' in doc:
            name = hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest()
            check(doc['generation']==name,'wrong cache generation')
            data = root/name
    with tempfile.TemporaryDirectory(dir=lease,prefix='ps3-llvm-') as private:
        folder = Path(private)
        work = folder/'cache'
        work.mkdir()
        if expected:
            # Interrupted legacy runs may have added unverified files. Never mount them.
            present = tree(data)
            for rel,digest in expected.items():
                check(present.get(rel)==digest,'changed LLVM cache')
                dest = work/rel
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(data/rel,dest)
            check(tree(work)==expected,'copy mismatch')
        yield work
        result = tree(work)
        if result==expected:
            return
        name = hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()
        saved = root/name
        if not saved.exists():
            work.rename(saved)
        check(tree(saved)==result,'cache commit mismatch')
        manifest = folder/'manifest.json'
        manifest.write_text(json.dumps(dict(key=key, hashes=result, generation=name),sort_keys=True),
                            encoding='utf-8')
        manifest.replace(receipt)


@contextmanager
def exclusive(parent):
    """<summary>Serialize writers and refuse stale, interrupted or altered native code caches.</summary>"""
    import msvcrt
    check(Path(parent).resolve(strict=True) == PAIR, 'development cache only accepts native A/B')
    key = dict(image=IMAGE, archive=ARCHIVE, files=FILES, content=CONTENT)
    root = ROOT / 'dev-llvm'
    lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
    check(lease.parent==Path('C:/sweet-temp') and lease.resolve(strict=True)==lease,'private lease required')
    root.mkdir(parents=True, exist_ok=True)
    check(root.resolve(strict=True)==root and root.drive.lower()==lease.drive.lower(),'cache location')
    receipt = root / 'manifest.json'
    lock = root / 'writer.lock'
    check(all(not path.is_symlink() and (not path.exists() or path.stat().st_nlink == 1)
              for path in (lock, receipt)), 'redirected manifest')
    with lock.open('a+b') as gate:
        msvcrt.locking(gate.fileno(), msvcrt.LK_NBLCK, 1)
        with transaction(root,key,lease) as work:
            yield work
