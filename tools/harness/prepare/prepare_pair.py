"""Run both PS3 cook stages sequentially, retaining pristine outputs and the worker profile."""
import argparse
import json
from pathlib import Path

from stage import MANAGED, PAIR, run
from retain import staged
from save_profile import save
from verify import verify


def prepare_pair(root):
    """Publish both versions only after checking the isolated inputs and CLI output hashes."""
    if PAIR.exists() or MANAGED.exists():
        raise FileExistsError('Use fresh PS3 pair and managed destinations')
    for version in 'AB':
        run(root, version)
        print(staged(root, version), flush=True)
        if version == 'A':
            profile, = (root/'A/cache/v2').glob('*/b/ps3/Debug/debug')
            save(profile, MANAGED)
    receipt = verify(root)
    with (PAIR/'pair.json').open('x', encoding='utf8') as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write('\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='project pair created by new_pair.ps1')
    prepare_pair(parser.parse_args().root)
