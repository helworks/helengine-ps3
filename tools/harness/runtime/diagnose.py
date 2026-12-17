"""Read-only qualification preflight in the existing private capture container."""
import json
from pathlib import Path
import sys

ROOT = Path('/review/helengine-ps3/tools/harness')


def run(mode, folder):
    """Run the same private replay and video checks before a separate site review."""
    if mode not in ('frames','pause'):
        raise ValueError('unknown mode')
    sys.path[:0] = [str(ROOT/mode), '/history', '/free']
    import free_pause
    if mode == 'frames':
        import proof as verifier
    else:
        import publish as verifier
    if folder is None:
        verifier.v.read(verifier.POLICY)
        return
    policy = verifier.v.read(verifier.POLICY)
    report = verifier.review(folder,policy)
    print(mode,'guest journal verified',flush=True)
    video = verifier.inspect_master(folder)
    meta = verifier.v.read(folder/'capture.json')
    reports = report.values() if mode=='frames' else [report]
    verifier.check(all(r['runtime']['display']==meta['display'] for r in reports),'display')
    cadence = verifier.timing(video,report)
    print(mode,video['cadence'],flush=True)
    if mode=='frames':
        verifier.pictures(video, report['A2'])
        events = verifier.FramesTimeline(video).build(report)
    else:
        events = verifier.Timeline(video).build(report)
    checks = [e for e in events if e['type']=='check']
    verifier.check(len(checks)==len(policy['requiredChecks']) and all(e['ok'] for e in checks),
                   'incomplete checks')
    print(json.dumps(dict(mode=mode,checks=len(checks),policy=verifier.digest(verifier.POLICY),
                          cadence=cadence,master=verifier.digest(video['master']))))


if __name__=='__main__':
    mode = sys.argv[1]
    run(mode, None if sys.argv[2]=='import' else Path('/private')/mode)
