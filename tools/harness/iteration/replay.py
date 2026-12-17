"""Development benchmark only. Recompile ABA and compare independent cold guest launches."""
import argparse
import hashlib
import json
import re
import sys
from time import perf_counter

import ps3_native as native

sys.path[:0] = [str(native.HERE.parent), str(native.HERE.parent/'prepare')]
from local.launch import session
from witness.ppu import Binding
import gameplay

SLOTS = {'A':'00', 'B':'01'}
BASE = native.OUTPUT/'native'


def require(condition, detail):
    """Stop before retaining a success receipt on incomplete or mismatched evidence."""
    if not condition:
        raise ValueError(detail)


def build(index, variant, converter, compiler):
    """Use a reviewed read-only slot only if the rebuilt executable and assets match it."""
    path = native.PAIR/variant/native.MODULE
    sources = native.tree(path)
    start = perf_counter()
    emitted = converter.build(index, path)
    converted = perf_counter()
    gameplay.check_reference(emitted, variant)
    result = compiler.build(index, emitted)
    ready = perf_counter()
    ref = BASE/SLOTS[variant]
    products = {key:native.sha(result/key) for key in (native.ELF,native.FAKE)}
    require(all(native.sha(ref/key)==h for key,h in products.items()), 'rebuilt ELF or SELF mismatch')
    require(sources == native.tree(path) and compiler.content == native.tree(ref/'USRDIR/content'),
            'changed inputs')
    return dict(sources=sources, products=products, codegen_s=converted-start,
                edit_to_self_s=ready-start, **compiler.timing)


def observe(client, variant):
    """Read only frozen guest data and internal framebuffers across a fixed input route."""
    slot = SLOTS[variant]
    binding = Binding(BASE/slot)
    start = perf_counter()
    launch = client.call('launch',dict(content_path=f'/game/{slot}/{native.FAKE}'))
    samples = {}
    try:
        for frame, count in ((1,1),(125,124),(159,None),(193,None),(260,67)):
            if count is None:
                client.call('tap',dict(buttons=['cross'],press_frames=4,after_frames=30))
            else:
                client.call('step',dict(count=count),timeout=900)
            st = client.call('status')
            require(st['state']=='frozen' and st['frame']==frame,'unexpected frame')
            if frame==1:
                boot = perf_counter()-start
                code = binding.code(client.read)
            sample = {}
            if frame==125 or frame>=193:
                sample = binding.sample(client.read,'scene' if frame>=193 else 'menu')
            sample['png'] = hashlib.sha256(client.frame(frame)).hexdigest()
            samples[str(frame)] = sample
        require(binding.code(client.read)==code,'changed executable')
        elapsed = perf_counter()-start
    finally:
        client.stop()
    return dict(variant=variant,launch=launch['launch_id'],boot_s=boot,route_s=elapsed,
                code=code,samples=samples)


def compare(rows):
    """Require exact repeatability, common pre-edit controls and a visible reversible edit."""
    require([r['variant'] for r in rows]==list('ABAAB'),'incomplete controls')
    require(len({r['launch'] for r in rows})==5,'launch reused')
    a,b = rows[:2]
    for row in rows:
        ref = a if row['variant']=='A' else b
        require(row['code']==ref['code'] and row['samples']==ref['samples'],'unstable relaunch')
    for frame in ('1','125','159'):
        require(a['samples'][frame]==b['samples'][frame],'pre-scene mismatch')
    for frame in ('193','260'):
        x,y = a['samples'][frame],b['samples'][frame]
        require(x['tick']==y['tick'] and x['tick']>0 and x['elapsedRaw']==y['elapsedRaw'],
                'different progression')
        for r,s,g in ((a,x,3),(b,y,5)):
            require(s['gain']==r['code']['gain']==g and s['result']==s['tick']*g+1,'wrong behavior')
        require(x['png']!=y['png'],'missing visible change')


def run(label, decoder):
    """Keep timings separate from setup, control runs and verification."""
    require(re.fullmatch('[a-z0-9][a-z0-9-]{0,47}',label),'invalid run label')
    start = perf_counter()
    native.require_pair()
    output = native.OUTPUT/('replay-'+label)
    output.mkdir()
    rows = []
    with native.Compiler(incremental=True) as compiler, gameplay.Compiler() as converter, \
            session(BASE,development=True,decoder=decoder) as client:
        setup = perf_counter()-start
        for i,variant in enumerate('ABAAB'):
            begin = perf_counter()
            rebuilt = build(i,variant,converter,compiler) if i<3 else None
            row = observe(client,variant)
            row.update(rebuilt=rebuilt,total_s=perf_counter()-begin)
            (output/f'{i}.json').write_text(json.dumps(row,indent=2)+'\n')
            rows.append(row)
            print(i,variant,round(row['total_s'],3),row['samples']['260']['result'],flush=True)
    compare(rows)
    receipt = dict(decoder=decoder,setup_s=setup,files={p.name:native.sha(p) for p in output.glob('*.json')})
    (output/'verified.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--decoder',choices=['llvm','interpreter'],default='interpreter')
    args = parser.parse_args()
    run(args.label,args.decoder)
