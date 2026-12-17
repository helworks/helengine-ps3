"""/// Reconstruct one private PS3 Pause run. No RPC transport or launcher is used."""
from hashlib import file_digest
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HISTORY = ROOT/'docs/codex/platform-resume/ps3-pause'
sys.path[:0] = [str(HISTORY/'free-review-20261215'), str(HISTORY/'memory-20261215'), str(HERE.parent)]
import free_review as original
import scope
from journal_index import Journal
from free_review import audit, base, check, p, same, v, vm

PHASES = base.PHASES
FILES = {'owner.json','route.jsonl','clock.log','guest.tty','master.mkv','capture.json','runtime.json',
         'capture.log','capture-progress.txt','marks.json','coverage.json'}
FILES.update(f'{phase}-{index}.{ext}' for phase in PHASES for index in range(8) for ext in ['json','bin'])
FILES.update(f'vm-video/{phase}-{index}.bin' for phase in PHASES for index in range(8))


def digest(path):
    """/// Hash large local artifacts in a single pass without following symlinks."""
    check(path.is_file() and not path.is_symlink(), 'missing or linked '+path.name)
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def encode(value):
    """/// Use canonical JSON for comparisons and hashes, rejecting non-finite numbers."""
    return (json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':'),ensure_ascii=False)+'\n').encode()


def criteria():
    """/// Keep all 48 admission requirements and name this independent PS3 policy."""
    draft = base.policy()
    return dict(id='ps3-rpcs3-pause-v1', requiredChecks=draft['requiredChecks'], identity=draft['identity'],
                requiredAudits=draft['requiredAudits'])


def binding(runtime, owner, policy):
    """/// Check the pinned process identity and unique pre-instruction launch before inspecting status."""
    pins = policy['pins']
    check(policy == dict(criteria(), platform='ps3',feature='pause',pins=pins), 'different PS3 policy')
    check(re.fullmatch(r'ps3vm-[a-f0-9]{12}@rpcs3-2d103407f871',pins['build']), 'unexpected RPCS3 build')
    check(type(pins['consoleOffsetS']) is int and pins['contentSha256']==p.SELF,'calendar or Demo Disc')
    for key in ('serverSha256','launcherSha256','contentSha256','configSha256','emulatorSha256'):
        check(re.fullmatch('[a-f0-9]{64}',pins[key]) and runtime[key]==pins[key],'changed '+key)
    check(runtime['build']==pins['build'] and runtime['startFrozen'] is True and runtime['stopped'] is True
          and runtime['size']==[1280,720] and type(runtime['pid']) is int and runtime['pid']>0
          and re.fullmatch(r':[0-9]+(?:\.0)?',runtime['display']) and runtime['launchId'],
          'invalid PS3 process attestation')
    check(type(runtime['bootstrapNs']) is int and type(runtime['stopNs']) is int
          and 0<runtime['bootstrapNs']<runtime['stopNs'],'runtime timestamps')
    identity = [runtime['launchId'],runtime['pid'],runtime['build']]
    check(same(owner['owner'],identity) and owner['executable']==pins['emulatorSha256']
          and owner['content']==p.SELF,'owner mismatch')
    return tuple(identity)


class Route(original.Route):
    """/// Repeat the eight-stop protocol with a measured run before the redundant resume."""

    def navigate(self, target):
        """/// Reserve the fixed F420 landmark for the longer R6 motion interval."""
        landmarks = {1:1, 125:125, 260:420}
        super().navigate(landmarks[target])

    def phase(self, name):
        """/// Keep all existing memory, clock, PPU, progress and refusal requirements."""
        self.j.phase = name
        self.resume_count = 0
        result = super().phase(name)
        check(result['afterRefusal']=='running' and self.resume_count==4, 'step interrupted free running')
        self.j.phase = None
        return result

    def running(self):
        """/// Allow enough real time for the judged motion interval, with a fixed 45-second deadline."""
        self.transition('resume')
        self.resume_count += 1
        start = self.j.ns
        changes = 0
        while self.j.peek().get('name') == 'status':
            before = self.frame
            self.status(('running',))
            changes += self.frame > before
        elapsed = self.j.ns-start
        check(0<elapsed<=45_000_000_000 and changes>=3,'running progress')
        if self.resume_count==2:
            check(changes>=15 and elapsed>=2_500_000_000,'short motion interval')


def advertised(status):
    """/// RPCS3's size-only memory regions both start at offset zero."""
    windows = status['memory_regions']
    check(type(windows) is list and len(windows)==2 and
          all(type(row) is dict and set(row)=={'memory_type','size'} and type(row['size']) is int
              for row in windows), 'unexpected RPCS3 memory region schema')
    # Convert just the declaration for the historical checker. Journal, page maps
    # and addresses in the individual read responses remain byte-for-byte intact.
    mapped = [dict(memory_type=row['memory_type'],address=0,length=row['size']) for row in windows]
    scope.advertised(dict(status,memory_regions=mapped))


def snapshots(folder, phases, brackets):
    """/// Recheck all reported memory apertures and associate real counters with each timed sweep."""
    from memory import video
    marks, coverage = [v.read(folder/name) for name in ('marks.json','coverage.json')]
    check(len(marks)==len(coverage)==len(brackets)==24,'expected 24 complete sweeps')
    for phase in PHASES:
        held = None
        for index,sample in enumerate(phases[phase]['samples']):
            n = PHASES.index(phase)*8+index
            record = v.read(folder/f'{phase}-{index}.json')
            first,last = record['first'],record['last']
            advertised(first)
            advertised(last)
            name = f'{phase}-{index}'
            facts = video.verify(folder,name,first,last)
            check(facts['metadataPages']==1<<20 and facts['plannedBytes']==sample['vmBytes']
                  and facts['pages']['videoReadableNotRead']==facts['videoPages']==facts['pages']['videoReadableAlias']
                  and facts['videoBytes']==facts['videoPages']*4096>0
                  and facts['pages']['allocatedNoRead']==facts['stackGuardPages'],
                  'unaccounted VM coverage')
            label = dict(phase=phase,index=index,frame=sample['frame'])
            check(same(coverage[n],dict(label,coverage=facts)),'census differs from journal')
            mark,bracket = marks[n],brackets[n]
            start,end = mark['startNs'],mark['endNs']
            check(same(mark,dict(label,startNs=start,endNs=end)) and type(start) is type(end) is int
                  and bracket['prior']<=start<=bracket['start']<bracket['end']<=end<=bracket['note']
                  and record['duration_ns']<=end-start,'sample timestamps')
            if 1<=index<=6:
                if held is None:
                    held = facts
                check(same(facts,held),'coverage drift during pause')
            with (folder/f'{phase}-{index}.bin').open('rb') as stream:
                spans = vm.ranges(first['ppu_pages4k'])
                read = audit.reader(spans,stream.read())
                pointer = int.from_bytes(read(p.CORE,8),'big')
                elapsed, = struct.unpack('>d',read(pointer+p.OFF,8))
            sample.update(startNs=start,endNs=end,elapsedUs=int(elapsed*1e6),
                          ramSha256=record['sha256'],census=facts,combinedCoverageComplete=True,
                          verifiedBytes=sample['vmBytes']+facts['videoBytes'])


def review(folder, policy):
    """/// Consume one generation to EOF, verifying the transport before projection."""
    hashes = v.read(folder/'hashes.json')
    check(set(hashes)==FILES and not (folder/'vm-video').is_symlink()
          and not (folder/'failure.json').exists(),'unexpected preservation manifest')
    for name in sorted(FILES):
        check(digest(folder/name)==hashes[name], 'changed '+name)
    runtime = v.read(folder/'runtime.json')
    owner = binding(runtime,v.read(folder/'owner.json'),policy)
    audit.references()
    rows = v.clocks.parse((folder/'clock.log').read_text(encoding='ascii'),
                          console_offset_s=policy['pins']['consoleOffsetS'])
    check(rows and rows[-1]['mftb_reads'] and rows[-1]['cur_reads'],'missing native clock readings')
    tty = (folder/'guest.tty').read_bytes()
    check(tty and not (folder/'tty-error.json').exists() and b'PS3_FLIP_TIMEOUT' not in tty
          and b'begin-frame-failed' not in tty,'guest failure')
    with (folder/'route.jsonl').open('rb') as stream:
        journal = Journal(stream)
        report = Route(journal,folder,owner,rows).replay()
    check(runtime['bootstrapNs']<=journal.calls[0]['begin'] and journal.ns<=runtime['stopNs'],
          'journal outside process interval')
    snapshots(folder,report['phases'],journal.samples)
    return dict(phases=report['phases'],calls=journal.calls,runtime=runtime,
                journalRows=journal.count,frames=report['frames'],hashes=hashes)
