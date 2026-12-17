"""/// Adapt the historical offline PS3 transport simulator to the R6 journal schema."""
from hashlib import sha256
import os
import sys
from unittest.mock import patch

from verify_run import HERE, v, vm, encode, p
import test_free_review as old
from fixture_timer import Recorder
sys.path.insert(0,str(HERE.parent/'memory'))
from collect import pause_collect

BUILD = 'ps3vm-000000000000@rpcs3-2d103407f871'
OWNER = ('synthetic',42,BUILD)
PINS = dict(build=BUILD,emulatorSha256='a'*64,serverSha256='b'*64,launcherSha256='c'*64,
            contentSha256=p.SELF,configSha256='d'*64,consoleOffsetS=0)


def runs(text,value):
    """/// Build simulated page flags for exactly the map emitted by the offline guest."""
    result = []
    page = 0
    parts = text.split(',')
    assert parts.pop()==f'{0xd0001}+256'
    for pair in parts:
        start,count = map(int,pair.split('+'))
        result.extend([f'{start-page}:0',f'{count}:{value}'])
        page = start+count
    stack = ['1:128','256:131'] if value==129 else ['257:59']
    return ','.join(result+[f'{0xc0000-page}:0',f'1:{163 if value==129 else 63}','65535:0',
                            *stack,f'{0x30000-257}:0'])


class Guest(old.Client):
    """/// Return R6 aperture metadata and the stop acknowledgment expected in a complete trial."""

    receipt = None

    def arm(self,folder,label,first):
        """/// Stand in for the host's local video export on the closing status only."""
        page = bytes(4096)
        (folder/'vm-video'/(label+'.bin')).write_bytes(page)
        self.receipt = f"{label}:{first['ppu_pause_epoch']}:{len(page)}:{sha256(page).hexdigest()}"

    def status(self):
        """/// Supply readable and alias metadata only for the test's file-backed pages."""
        reply = super().status()
        if self.receipt:
            reply['vm_video'],self.receipt = self.receipt,None
        pages = reply.get('ppu_pages4k')
        if pages:
            reply.update(vm_flags4k=runs(pages,129),vm_backing4k=runs(pages,59),
                         memory_types=['main','vm'],state_groups=['cpu'],
                         cpu_targets=[dict(id='ppu0',default=True,aliases=['cpu','main','ppu'])],
                         memory_regions=[dict(memory_type='main',address=0,length=2**28),
                                         dict(memory_type='vm',address=0,length=2**32)])
        return reply

    def call(self,name,args,**opts):
        """/// Keep the fixture isolated from real RPC endpoints, including teardown."""
        result = super().call(name,args,**opts)
        if name=='stop':
            result[0]['processes']['emulator'] = dict(after='exited')
        return result


def create(folder):
    """/// Write the private fixture in a caller-owned Sweet Storage subfolder."""
    clock = Recorder()
    client = Guest()
    (folder/'vm-video').mkdir()
    with patch('video.arm',client.arm),patch.object(old.free,'monotonic_ns',clock.now),patch.object(vm,'monotonic_ns',clock.now), \
            patch.object(old.sim.r,'OWNER',OWNER),patch.object(old,'OWNER',OWNER), \
            patch.dict(os.environ,PS3_PROBE_SHA256=PINS['emulatorSha256']):
        call = old.free.transport(client,folder)
        call('bootstrap',{})
        call('launch',dict(system='ps3',name='ps3_session',content_path=old.r.GAME,start_frozen=True))
        pause_collect.collect(call,OWNER,folder,PINS['emulatorSha256'],clock.wait,clock.now,clock)
        call('stop',dict(launch_id=OWNER[0]))
    lines = old.sim.sim.simulated(client.frame).splitlines()
    for i in range(1,len(lines)+1):
        lines[i-1] = lines[i-1].replace(f'host_us={i*16667}',f'host_us={i*6000000}')
    (folder/'clock.log').write_bytes(('\n'.join(lines)+'\n').encode())
    (folder/'guest.tty').write_bytes(b'PS3_SUBMITTED_WORK_COMPLETE label=999 frames=124 drained\n')
    runtime = dict(PINS,launchId=OWNER[0],pid=OWNER[1],startFrozen=True,stopped=True,display=':97',
                   size=[1280,720],bootstrapNs=1,stopNs=clock.now())
    (folder/'runtime.json').write_bytes(encode(runtime))
    for name in pause_collect.VIDEO:
        (folder/name).write_bytes(b'not video')
    pause_collect.seal(folder)
