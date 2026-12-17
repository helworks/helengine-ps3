"""/// Synthetic PS3 transport. No live display, launcher or RPC connection."""
import os
import sys
from unittest.mock import patch

from evidence import HERE,encode,video
from fixture import Guest,Recorder,PINS,old,vm

sys.path.insert(0,str(HERE.parent/'collect'))
import collect_frames as collect


class SimulatedGuest(Guest):
    """/// Add count errors and acknowledged steps to the offline R6 memory fixture."""

    def call(self,name,args,**opts):
        """/// Advance only a simulated clock while preserving the native journal shape."""
        if name=='step' and args['count'] in collect.INVALID:
            return dict(error=dict(code='bad_params',message=collect.INVALID[args['count']])),True,0
        result = super().call(name,args,**opts)
        if name=='step' and not result[1]:
            count = args['count']
            result[0].update(requested=count,count=count)
            self.timer.wait(2 if count==600 else .05)
        return result


def create(folder,mode,index,timer):
    """/// Exercise the collector on genuine synthetic sweeps without starting a real guest."""
    owner = ('launch-sim-'+mode,42+index,PINS['build'])
    guest = SimulatedGuest()
    guest.timer = timer
    folder.mkdir()
    (folder/'vm-video').mkdir()
    start = timer.now()
    with patch.object(old.free,'monotonic_ns',timer.now),patch.object(vm,'monotonic_ns',timer.now), \
            patch.object(old.sim.r,'OWNER',owner),patch.object(old,'OWNER',owner), \
            patch.dict(os.environ,PS3_PROBE_SHA256=PINS['emulatorSha256']), \
            patch.object(video,'arm',guest.arm),patch.dict(sys.modules,video=video):
        call = old.free.transport(guest,folder)
        call('bootstrap',{})
        call('launch',dict(system='ps3',name='ps3_session',content_path=old.r.GAME,start_frozen=True))
        collect.collect(call,owner,folder,PINS['emulatorSha256'],timer.wait,timer.now,timer,mode)
        call('stop',dict(launch_id=owner[0]))
    (folder/'clock.log').write_text(old.sim.sim.simulated(guest.frame),encoding='ascii')
    (folder/'guest.tty').write_bytes(b'PS3_SUBMITTED_WORK_COMPLETE label=999 frames=124 drained\n')
    runtime = dict(PINS,launchId=owner[0],pid=owner[1],startFrozen=True,stopped=True,display=':97',
                   size=[1280,720],bootstrapNs=start,stopNs=timer.now())
    (folder/'runtime.json').write_bytes(encode(runtime))
    collect.seal(folder,mode)
    timer.wait(.15)
