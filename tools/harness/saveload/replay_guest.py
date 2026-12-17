"""Own one isolated R7 producer from the frozen entry to a confirmed stop."""
from contextlib import contextmanager
import os
from time import monotonic_ns

from replay_record import MAX, canonical, count, hash_bytes, require


@contextmanager
def machine(runtime, folder, build, binary, display):
    """Keep the original guest frozen until every check on its replacement succeeds."""
    r = runtime
    r.validate(binary)
    folder.mkdir(mode=0o700)
    env = r.environment(folder)
    directory = folder/'vm-video'
    directory.mkdir(mode=0o700)
    env['HELWORKS_PS3_VM_DIR'] = str(directory)
    os.sched_setaffinity(0,{0,1})
    try:
        client = r.Mcp(str(r.SERVER), env, str(folder/'diag'))
    finally:
        os.sched_setaffinity(0,{5})
    try:
        call = r.transport(client,folder)
        begin = monotonic_ns()
        call('bootstrap',{})
        launch = call('launch',dict(system='ps3',name='ps3_session',content_path=str(r.GAME),start_frozen=True))
        lid = launch['launch_id']
        try:
            info = r.attest(launch, client.proc.pid, build, binary, display, begin)
            yield Guest(call, folder, info)
        finally:
            reply = call('stop',dict(launch_id=lid))
            require(reply['stopped'] is True and reply['launch_id'] == lid
                    and reply['processes']['completed'] is True, 'incomplete teardown')
    finally:
        client.close()
        r.validate(binary)


class Guest:
    """A closed command set makes unrecorded advancement and guest writes unavailable."""

    def __init__(self, call, folder, info):
        """Bind to the actual attested producer and require a private fresh generation."""
        from pause_collect import entry
        self.call = call
        self.folder = folder
        self.owner = (info['launchId'], info['pid'], info['build'])
        self.identity = {key:info[key] for key in ('contentSha256','serverSha256','emulatorSha256',
                                                  'launcherSha256','build','configSha256')}
        self.route = []
        self.frame = 0
        self.samples = dict(boot=0, menu=0, scene=0)
        entry(call,self.owner,folder,info['emulatorSha256'])

    def frozen(self):
        """Reject a lost owner or a producer stopped in the middle of execution."""
        from pause_collect import state
        s = self.call('status',{})
        require(state(s,self.owner) == (self.frame,'frozen')
                and s['boundary'] == ('frame_boundary' if self.frame else 'pre_first_instruction')
                and s['input_override']['pressed_mask'] == 0, 'different halt')

    def move(self, cmd):
        """Append a segment only after the expected terminal frame has been observed."""
        n = count(cmd)
        require(self.frame+n <= MAX, 'route too long')
        self.frozen()
        if cmd[0] == 'step':
            result = self.call('step', dict(count=n))
            require(result['frame_before'] == self.frame and result['completed'] == n
                    and result['status'] == 'completed' and result['frame'] == self.frame+n
                    and result['unit'] == 'frames', 'bad frame advancement')
        else:
            result = self.call('tap', dict(buttons=cmd[1],press_frames=cmd[2],after_frames=cmd[3]))
            require(sorted(result['tapped']) == sorted(cmd[1]) and result['press_frames'] == cmd[2]
                    and result['after_frames'] == cmd[3], 'bad input')
        require(result['state'] == 'frozen', 'lost freeze')
        self.frame += n
        self.frozen()
        self.route.append(cmd)

    def sample(self, phase):
        """Rehash every covered byte from one VM sweep while independently checking the game."""
        from pause_collect import sweep, v, vm
        from census import verify
        self.frozen()
        index = self.samples[phase]
        require(index < 8, 'per-phase observation budget')
        self.samples[phase] += 1
        facts = sweep(self.call,self.owner,self.folder,phase,index,self.frame,verify)
        label = f'{phase}-{index}'
        data = v.read(self.folder/(label+'.json'))
        with (self.folder/(label+'.bin')).open('rb') as stream:
            snap = vm.review(data,self.owner,stream,scene=phase=='scene')
        first = data['first']
        layout = [first['vm_flags4k'],first['vm_backing4k'],snap['pages']]
        require(facts['metadataPages'] == 2**20 and facts['videoBytes'] == 4096*facts['videoPages']
                and facts['videoPages'] == facts['pages']['videoReadableNotRead']
                and facts['plannedBytes'] == snap['mapped_bytes'] > 0, 'coverage')
        self.frozen()
        return dict(frame=self.frame, phase=phase, ticks=first['guest_time']['ticks80MHz'],
                    layout=hash_bytes(canonical(layout)), ppu=hash_bytes(canonical(snap['ppu'])),
                    ram=data['sha256'], video=facts['videoSha256'], vmBytes=snap['mapped_bytes'],
                    videoBytes=facts['videoBytes'])
