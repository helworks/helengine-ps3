"""Assemble an R7 checkpoint experiment with two private process slots and no video recorder."""
import io
from pathlib import Path
import secrets
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'restart'))
from launch_repeat import PIN, kit
from build_elapsed import assemble, replace, send


def package(timeline=False, commands=None):
    """Reuse the sealed repeat experiment's isolation and acquire a second guest lock."""
    pin, raw = kit()
    if pin != '61324ef22f2f227fb51906ddaffdcf8a22237e67be49955501012abd19f2efd7':
        raise ValueError('unreviewed repeat launcher')
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        source = archive.extractfile('session.py').read().decode()
        script = archive.extractfile('run.sh').read().decode()
    script = replace(script, 'flock -n 9 || exit 75',
                     'flock -n 9 || exit 75\nexec 8<"$root/build/.emucap-linux-slots/6.lock"\nflock -n 8 || exit 75')
    script = replace(script, 'ram=16','ram=24')
    script = replace(script, 'data=11','data=15')
    source = replace(source,'import repeat','import replay_controller as repeat')
    source = replace(source,'return repeat.run(BASE, generation, build, digest, display)',
                     'return repeat.run(sys.modules[__name__], BASE, build, digest, display)')
    files = {'session.py':source.encode(),'run.sh':script.encode()}
    if timeline or commands:
        files['session.py'] = replace(source, 'import replay_controller as repeat',
                                      'import replay_timeline as repeat').encode()
        files['replay_timeline.py'] = (HERE/'replay_timeline.py').read_bytes().replace(b'\r\n',b'\n')
    if commands:
        from replay_commands import parse
        from replay_record import canonical, require
        require(type(commands) is list and len(commands)<=48 and not timeline,'invalid command list')
        for command in commands:
            parse(command)
        files['session.py'] = replace(source,'import replay_controller as repeat',
                                      'import replay_commands as repeat').encode()
        files['replay_commands.py'] = (HERE/'replay_commands.py').read_bytes().replace(b'\r\n',b'\n')
        files['commands.json'] = canonical(commands)
    for name in ('replay_controller.py','replay_guest.py','replay_record.py'):
        files[name] = (HERE/name).read_bytes().replace(b'\r\n',b'\n')
    for name,body in files.items():
        if name.endswith('.py'):
            compile(body,name,'exec')
    return assemble(files)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--timeline', action='store_true')
    mode.add_argument('-c', dest='commands', action='append', help='one R7 debug command, repeatable')
    args = parser.parse_args()
    pin, data = package(args.timeline, args.commands)
    prefix = 'ps3-timeline-' if args.timeline else 'ps3-checkpoint-'
    name = ('ps3-debug-' if args.commands else prefix)+secrets.token_hex(6)
    print(name, len(data), flush=True)
    send(pin,data,'tools-'+name,f'bash run.sh census {name} {PIN}')
