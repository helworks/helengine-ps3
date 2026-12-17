"""Native XShm backend for the existing continuous recorder and offline verifier."""
import importlib.util
import os
import re
from pathlib import Path

if __package__:
    from capture import continuous
else:
    import continuous


def command(folder, display):
    """/// Enter only through the same Xvfb isolation checks as FFmpeg."""
    continuous.check(display==os.environ['DISPLAY'],'display changed')
    return ['/tmp/ps3-sample',str(folder/'master.mkv'),str(folder/'capture-progress.txt')]


def rows(text):
    """/// Preserve both ends of each XShm transaction for jitter diagnostics."""
    pattern = r'\[PS3_XSHM\] n: (\d+) pts: (\d+) begin: (\d+) end: (\d+) depth: (\d+)'
    values = [tuple(map(int,item)) for item in re.findall('^'+pattern+'$',text,re.M)]
    continuous.check(values and len(values)==text.count('[PS3_XSHM]'),'bad native log')
    previous = 0
    for index,(n,pts,start,end,pending) in enumerate(values):
        continuous.check(n==index and previous<start<=end and pending<32,'invalid native sample')
        previous=end
    return values


def stamps(text):
    """/// Actual completion timestamps in ns, with no substitution of nominal deadlines."""
    return [item[1]*1000 for item in rows(text)]


def backend():
    """/// Load an isolated instance, leaving the reference FFmpeg recorder unchanged."""
    name = continuous.__name__+'_native'
    spec = importlib.util.spec_from_file_location(name,continuous.__file__)
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    instance.command = command
    instance.stamps = stamps
    return instance


api = backend()
Recorder = api.Recorder


def inspect_master(out, **kwargs):
    """/// Cross-check each completion against its recorded wall and monotonic brackets."""
    text = (Path(out)/'capture.log').read_text(errors='replace')
    if '[PS3_XSHM]' not in text:
        data = continuous.inspect_master(out, **kwargs)
        data['cadence']['backend'] = 'x11grab'
        return data
    data = api.inspect_master(out, **kwargs)
    samples = rows(text)
    offset = data['wall']-data['origin']
    for _,pts,start,end,_ in samples:
        projected = pts*1000-offset
        continuous.check(start-2000000<=projected<=end+2000000,'XShm clocks disagree')
    data['cadence'].update(backend='xshm',maxReadNs=max(t-s for _,_,s,t,_ in samples),
                           maxPending=max(q for _,_,_,_,q in samples))
    return data
