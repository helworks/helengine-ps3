"""/// Replay the full RPCS3 Frames transport. Never issue requests to an emulator."""
from evidence import (COUNTS, PHASES, Journal, attestation, check, digest, inspect_sample,
                      original, same, v)

INVALID = {0:'step count must be at least 1',-1:'invalid value: integer `-1`, expected u64',
           10**9:'count 1000000000 exceeds the synchronous limit 5000'}


class Route(original.Route):
    """/// Bind every observation and counted action to the initial launch through process exit."""

    def __init__(self,stream,folder,pins,mode):
        """/// Require a separate complete clock trace and preservation manifest on each boot."""
        self.runtime,owner = attestation(folder,pins)
        rows = v.clocks.parse((folder/'clock.log').read_text('ascii'),console_offset_s=pins['consoleOffsetS'])
        check(rows and rows[-1]['mftb_reads'] and rows[-1]['cur_reads'],'native clock trace')
        super().__init__(Journal(stream),folder,owner,rows)
        self.mode = mode
        self.marks,self.coverage = (v.read(folder/n) for n in ('marks.json','coverage.json'))
        check(len(self.marks)==len(self.coverage)==(43 if mode=='A2' else 2),'sample count')
        self.files = {'runtime.json','clock.log','route.jsonl','marks.json','coverage.json','guest.tty','owner.json'}
        self.samples = []
        self.phases = {}

    def step(self,count,role):
        """/// Reject partial steps, missing status brackets, silent progress and unrelated errors."""
        before = self.frame
        self.status(('frozen',))
        if count in INVALID:
            start = self.j.peek()['ns']
            result = original.Journal.call(self.j,'step',{'count':count},failed=True)
            error = result.get('error',result) if isinstance(result,dict) else result
            message = error.get('message') if isinstance(error,dict) else error
            check(isinstance(message,str) and INVALID[count] in message and
                  (count!=0 or isinstance(error,dict) and error.get('code')=='bad_params'),'invalid refusal')
            self.j.calls.append(dict(name='step',phase=self.j.phase,begin=start,end=self.j.ns,
                                     frame=before,count=count,failed=True))
        else:
            check(count>0,'overshot landmark')
            reply = self.j.call('step',{'count':count})
            self.frame += count
            expected = dict(frame_before=before,requested=count,count=count,completed=count,frame=self.frame,
                            was_running=False,state='frozen',status='completed',unit='frames')
            check(all(same(reply[k],value) for k,value in expected.items()),'partial or wrong step')
        call = self.j.calls[-1]
        call.update(before=before,role=role)
        self.status(('frozen',))
        return call

    def take(self,count):
        """/// Repeat the entire sweep, retaining all timestamps and the same stop identity."""
        return [inspect_sample(self,self.j.phase) for _ in range(count)]

    def landmark(self,phase,target):
        """/// Check 1, 2, 10 and 60, then progress and a refusal in free running mode."""
        self.j.phase = phase
        if phase=='scene':
            for _ in range(2):
                self.status(('frozen',))
                self.j.call('tap',dict(buttons=['cross'],press_frames=4,after_frames=30))
                self.frame += 34
                self.status(('frozen',))
        if phase!='boot':
            self.step(target-self.frame,'navigation')
            self.take(1)
        check(self.frame==target,'phase entry')
        data = self.phases[phase] = dict(entry=self.samples[-1],blocks={})
        for count in COUNTS+((600,) if phase=='scene' else ()):
            call = self.step(count,'block')
            data['blocks'][str(count)] = dict(call=call,observations=self.take(3 if count==1 else 2))
        if phase=='scene':
            for count in INVALID:
                self.step(count,'invalid')
                self.take(1)
        self.running()
        error = self.j.call('step',dict(count=1),failed=True)['error']
        check(error['code'] in ('not_paused','not_frozen') or error['code']=='bad_state' and
              any(k in error['message'].lower() for k in ('running','paused','frozen')),'running refusal')
        self.status(('running',))
        self.transition('pause')
        data['recovery'] = self.take(2)

    def replay(self):
        """/// Reconstruct a single branch and require exact transport exhaustion."""
        self.j.call('bootstrap')
        launch = self.j.call('launch',dict(system='ps3',name='ps3_session',content_path=original.GAME,start_frozen=True))
        ri = launch['runtime_instance']
        check(launch['launched'] is True and ri['content']==original.GAME and ri['start_frozen'] is True and
              same([launch['launch_id'],ri['launch_id'],ri['emulator_pid']],[self.owner[0],*self.owner[:2]]),
              'foreign launch')
        start = self.status(('frozen',))
        check(start['boundary']=='pre_first_instruction' and same(start['guest_time']['ticks80MHz'],0),'entry')
        self.j.phase = 'boot'
        self.step(1,'first')
        self.take(1)
        for count in ([1]*10 if self.mode.startswith('A') else [10]):
            self.step(count,'branch')
        self.take(1)
        if self.mode=='A2':
            for phase,target in zip(PHASES,(11,125,300),strict=True):
                self.landmark(phase,target)
            for n in [1]*12+[30]:
                self.step(n,'clip')
            self.take(1)
        stop = self.j.call('stop',dict(launch_id=self.owner[0]))
        check(stop['stopped'] is True and stop['processes']['completed'] is True and
              stop['launch_id']==self.owner[0] and self.frame==len(self.rows),'incomplete stop')
        self.j.finish()
        check(self.runtime['bootstrapNs']<=self.j.calls[0]['begin'] and self.j.ns<=self.runtime['stopNs'],
              'transport outside lifetime')
        tty = (self.folder/'guest.tty').read_bytes()
        check(tty and not (self.folder/'tty-error.json').exists() and b'PS3_FLIP_TIMEOUT' not in tty
              and b'begin-frame-failed' not in tty,'title failure')
        hashes = v.read(self.folder/'hashes.json')
        check(set(hashes)==self.files and len(self.samples)==len(self.marks),'incomplete branch evidence')
        for name in sorted(hashes):
            check(hashes[name]==digest(self.folder/name),'changed '+name)
        return dict(runtime=self.runtime,calls=self.j.calls,samples=self.samples,phases=self.phases,
                    hashes=hashes,journalRows=self.j.count)
