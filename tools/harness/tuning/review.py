"""Verify a private deterministic RSX tuning trace without opening an emulator."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

FREQ = 80_000_000
BOUNDS = ((40,320), (0,800), (30,120), (0,64), (0,64))
NAMES = ('cpuReadTicks','rsxMethodTicks','flipHz','ramCutMiB','vramCutMiB')


def require(condition, error):
    """Do not accept partial or malformed results even under Python optimization."""
    if not condition:
        raise ValueError(error)


def parse(raw, expected):
    """Require canonical byte records and field counts from the private host."""
    require(re.fullmatch(rb'[HRVCDF](?: (?:0|[1-9][0-9]{0,19}))*\n',raw), 'bad trace syntax')
    op, *args = raw.split()
    require(len(args) == expected[op], 'bad field count')
    return op, list(map(int,args))


def correlate(path, frames, cpu, cost):
    """Cross-check every boundary against the adapter's separate per-clock trace."""
    names = ('flip','det','host_us','tb','mftb','mftb_reads','sys_us','sys_reads',
             'cur_s','cur_ns','cur_reads','usleep_us','usleep_calls','vblank')
    source = sha256()
    previous = None
    reads = 0
    with Path(path).open('rb') as stream:
        for row, raw in zip(frames,iter(lambda:stream.readline(1024),b''),strict=True):
            source.update(raw)
            require(raw.startswith(b'EMUCAP_TIME ') and raw.endswith(b'\n'), 'missing clock trace')
            values = {}
            for name, pair in zip(names,raw.decode('ascii').split()[1:],strict=True):
                key, value = pair.split('=')
                require(key==name and value.isdecimal(), 'bad clock record')
                values[name] = int(value)
            reads += row['reads']
            require(values['flip']==row['frame'] and values['det']==1 and values['tb']==row['after'],
                    'independent boundary disagrees')
            require(values['mftb_reads']+values['sys_reads']+values['cur_reads']==reads,
                    'independent read counters disagree')
            sleep_us = values['usleep_us'] - (previous['usleep_us'] if previous else 0)
            elapsed = row['before'] - (previous['tb'] if previous else 0)
            require(sleep_us>=0 and elapsed==sleep_us*80+row['reads']*cpu+row['commands']*cost,
                    'unexplained virtual ticks')
            if previous is not None:
                require(values['vblank']==previous['vblank']+1 and values['host_us']>=previous['host_us'],
                        'non-consecutive clock records')
                row['hostDeltaUs'] = values['host_us']-previous['host_us']
            row['vblank'] = values['vblank']
            previous = values
    return source.hexdigest()


def review(path, profile, count, time_trace=None):
    """Recompute timing and method evidence for the requested number of frozen flips."""
    require(len(profile)==5 and all(lo<=v<=hi for v,(lo,hi) in zip(profile,BOUNDS)), 'profile bounds')
    require(0<count<=4_000_000, 'invalid flip count')
    cpu, cost, rate, ram, vram = profile
    file_hash, commands = sha256(), sha256()
    histogram = Counter()
    frames, budgets = [], {}
    calls = draws = reads = tick = 0
    with Path(path).open('rb') as stream:
        for index, raw in enumerate(iter(lambda:stream.readline(256), b'')):
            require(index<=4_000_000, 'trace overflow')
            file_hash.update(raw)
            op, args = parse(raw,{b'H':6,b'R':2,b'V':2,b'C':2,b'D':0,b'F':7})
            if index == 0:
                require(op==b'H' and args==[1,*profile], 'wrong tuning profile')
            elif op in (b'R',b'V'):
                base, actual = args
                local = op==b'V'
                require(base % (1<<20)==0 and
                        (base==249<<20 if local else 200<<20<=base<=432<<20), 'unexpected baseline')
                require(base-actual==(vram if local else ram)<<20, 'wrong memory budget')
                name = 'rsxLocal' if local else 'lv2User'
                require(name not in budgets or budgets[name]['actual']==actual, 'budget changed')
                budgets[name] = dict(baseline=base, actual=actual)
            elif op==b'C':
                offset, value = args
                require(offset<=65532 and offset%4==0 and value<2**32, 'invalid RSX word')
                commands.update(raw)
                histogram[offset] += 1
                calls += 1
            elif op==b'D':
                commands.update(raw)
                draws += 1
            else:
                require(op==b'F', 'unexpected profile restart')
                number, buffer, n, d, total, before, after = args
                require(number==len(frames)+1 and n==calls and d==draws and total>=reads, 'flip counters')
                require(before>=tick + calls*cost + (total-reads)*cpu, 'missing time charges')
                require(after==((before*rate//FREQ+1)*FREQ+rate-1)//rate and after<2**64, 'flip grid')
                frames.append(dict(frame=number,buffer=buffer,commands=n,draws=d,reads=total-reads,
                                   methodSha256=commands.hexdigest(),before=before,after=after))
                tick, reads = after, total
                commands, calls, draws = sha256(), 0, 0
    require(len(frames)==count and op==b'F', 'incomplete frame or trailing activity')
    require('lv2User' in budgets and (not vram or 'rsxLocal' in budgets), 'unobserved budget')
    require(histogram and any(row['draws'] for row in frames), 'no RSX command or draw activity')
    clock_digest = correlate(time_trace,frames,cpu,cost) if time_trace else None
    return dict(tuningOnly=True,qualification=False,sha256=file_hash.hexdigest(),timeTraceSha256=clock_digest,
                profile=dict(zip(NAMES,profile)),budgets=budgets,frames=frames,
                reads=reads,cpuReadTicks=reads*cpu,rsxMethodTicks=sum(histogram.values())*cost,
                registerCounts={hex(k):histogram[k] for k in sorted(histogram)})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace',type=Path)
    parser.add_argument('--profile',nargs=5,type=int,required=True,metavar=NAMES)
    parser.add_argument('--frames',type=int,required=True)
    parser.add_argument('--time-trace',type=Path,help='independent EMUCAP_RPCS3_TIME_TRACE from this run')
    opts = parser.parse_args()
    print(json.dumps(review(opts.trace, opts.profile, opts.frames, opts.time_trace), sort_keys=True))
