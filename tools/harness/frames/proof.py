"""/// Offline PS3 Frames qualification and export. Never starts RPCS3 or changes the site."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

from evidence import BRANCHES, HERE, POLICY, audit, check, compare, criteria, digest, encode, same, v
from route import Route
from visual import timing,pictures
from timeline import FramesTimeline
from excerpt import clips
from publish import SITE,document,preserve


def review(folder,policy):
    """/// Read only sealed, successful full generations in the declared launch order."""
    check(same(policy,dict(criteria(),feature='frameStep',platform='ps3',pins=policy['pins'])),'Frames policy')
    check(not (folder/'failure.json').exists(),'failed recording')
    audit.references()
    reports = {}
    for mode in BRANCHES:
        path = folder/mode
        check(not path.is_symlink() and not (path/'failure.json').exists(),'invalid branch')
        with (path/'route.jsonl').open('rb') as stream:
            reports[mode] = Route(stream,path,policy['pins'],mode).replay()
    compare(reports)
    return reports


def inspect_master(folder):
    """/// Require one verified acquisition backend for every frame of the master."""
    from sampling.native import inspect_master as inspect
    video = inspect(folder,sessions=4)
    check(video['cadence']['backend'] in ('x11grab','xshm'),'unreviewed recorder')
    return video


def projection(bundle,run,manifest,policy):
    """/// Use the same projection and validation functions used at publication."""
    return json.loads(subprocess.check_output(['node',HERE/'project.mjs',SITE/'tools',bundle],
        input=encode(dict(run=run,manifest=manifest,policy=policy))))


def public_docs(manifest, events, player, policy_pin, visual):
    """/// Export only the approved excerpt, localized player and receipts without machine details."""
    public = {k:manifest[k] for k in ('platform','feature','timelineSource','video','videoFallback',
              'clips','recordedUtc','subject','bytes','fallbackBytes','sha256','fallbackSha256')}
    receipt = dict(platform='ps3',feature='frameStep',runId=manifest['runId'],singleRun=True,passed=40,total=40,
                   fullReceiptSha256=manifest['receipt']['sha256'])
    retained = 'The full master, transport journal, VM snapshots and hardware observations are retained privately.'
    public['qualification'] = dict(receipt,clipWindow=manifest['clipWindow'],policyId=criteria()['id'],
        policySha256=policy_pin,runTimelineSha256=manifest['runTimeline']['sha256'],
        masterSha256=manifest['master']['sha256'],logsSha256=[x['sha256'] for x in manifest['logs']],
        preservation=retained)
    pt = ('Doze avanços de um quadro no teste do cubo e um avanço de 30. O jogo fica parado entre '
          'os comandos. Quatro partidas compararam dez passos com um bloco de dez na mesma gravação.')
    en = ('Twelve single frames in the cube test followed by a 30-frame step. The game stays still '
          'between commands. Four launches compared ten steps with one block of ten in one recording.')
    es = ('Doce avances de un cuadro en la prueba del cubo y uno de 30. El juego permanece detenido '
          'entre comandos. Cuatro inicios compararon diez pasos con un bloque de diez en la misma grabación.')
    receipt.update(date=manifest['recordedUtc'][:10],summary=pt,summaryEn=en,summaryEs=es,evidencePreservation=retained)
    steps = [dict(t=e['t'],ack=e['tEnd'],frames=e['frames'],guestFrameBefore=e['frame'],
                  guestFrameAfter=e['frameAfter']) for e in events if e['type']=='step']
    check([s['frames'] for s in steps]==[1]*12+[30],'incomplete excerpt')
    public.update(caption=pt,captionEn=en,captionEs=es,steps=steps,videoStepCheck=visual['videoStepCheck'],
                  sourceEvents=[e['sourceEventId'] for e in events],
                  inWindowChecks=[e['checkId'] for e in events if e['type']=='check'])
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
        report = receive(folder,'frames',pin,server_archive,reviewing)
    video = inspect_master(folder)
    display = v.read(folder/'capture.json')['display']
    check(all(r['runtime']['display']==display for r in report.values()),'wrong private display')
    cadence = timing(video,report)
    views = pictures(video,report['A2'])
    events = FramesTimeline(video).build(report)
    if not reviewing:
        bundle.mkdir()
    run_id = report['A2']['runtime']['launchId']
    when = datetime.fromtimestamp(video['wall']/1e9,timezone.utc).isoformat().replace('+00:00','Z')
    records = b''.join(encode(dict(runId=run_id,event=e)) for e in events)
    logs = [preserve(bundle/'events.jsonl',records,reviewing)]
    master = dict(path='../master.mkv',sha256=digest(folder/'master.mkv'),fps=60,
                  durationS=(video['packets'][-1]-video['packets'][0])/1e9+1/60)
    subject = dict(policy['pins'],captureBackend=video['cadence']['backend'],renderer='RPCS3 private game surface 1280x720 RGB',contentName='PS3 Demo Disc')
    common = dict(platform='ps3',feature='frameStep',runId=run_id,subject=subject,master=master,
                  logs=logs,criteria=criteria())
    run = dict(common,format='helworks-proof-run/1',timeBase='run',durationS=master['durationS'],fps=60,
               recordedUtc=when,start=dict(frame=None,state=None),events=events)
    common.update(singleRun=True,runTimeline=document(bundle,'run-timeline.json',run,reviewing))
    checks = [dict(id=e['checkId'],eventId=e['id'],runId=run_id,ok=e['ok'],
                   **({'evidence':e['evidence']} if 'evidence' in e else {})) for e in events if e['type']=='check']
    receipt = dict(common,format='helworks-proof-receipt/1',checks=checks,captureVerified=True,
                   policySha256=pin,branches=report,windows=views,captureTerms=cadence,
                   captureSha256=digest(folder/'capture.json'))
    videos,window = clips(bundle,video,events,reviewing)
    manifest = dict(common,receipt=document(bundle,'receipt-full.json',receipt,reviewing),recordedUtc=when,
                    timelineSource='recording',clips=videos,clipWindow=window,video=videos[0]['path'],
                    videoFallback=videos[1]['path'],bytes=(bundle/videos[0]['path']).stat().st_size,
                    fallbackBytes=(bundle/videos[1]['path']).stat().st_size,sha256=videos[0]['sha256'],
                    fallbackSha256=videos[1]['sha256'])
    document(bundle,'manifest.json',manifest,reviewing)
    projected = projection(bundle,run,manifest,policy)
    document(bundle,'timeline.json',projected['timeline'],reviewing)
    docs = public_docs(manifest,projected['timeline']['events'],projected['player'],pin,views)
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
