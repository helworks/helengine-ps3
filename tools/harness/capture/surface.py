"""Validate the private PS3 X server without reading any pixels."""
import ctypes as c
import os
from pathlib import Path
import re
import time


def check(ok, reason):
    """/// Refuse to open a recorder if the display isolation contract is missing."""
    if not ok:
        raise ValueError(reason)


def private():
    """/// Require the launcher's local Xvfb and exact screen before connecting."""
    display = os.environ['DISPLAY']
    check(re.fullmatch(r':[0-9]+(?:\.0)?', display), 'local Xvfb required')
    pid = int(os.environ['HELWORKS_PS3_XVFB_PID'])
    server = Path('/proc') / str(pid)
    args = (server/'cmdline').read_bytes().decode().strip('\0').split('\0')
    check((server/'exe').resolve(strict=True).name == 'Xvfb','wrong X server')
    sock = '/tmp/.X11-unix/X' + display.split('.')[0][1:]
    inodes = {s[6] for row in Path('/proc/net/unix').read_text().splitlines()
              if len(s:=row.split())==8 and s[7] in (sock,'@'+sock) and s[3]=='00010000'}
    check(inodes and {'socket:['+v+']' for v in inodes} <=
          {os.readlink(fd) for fd in (server/'fd').iterdir()}, 'socket owner')
    i = args.index('-screen')
    check(args[i+1:i+3] == ['0','1280x720x24'] and args[args.index('-nolisten')+1]=='tcp',
          'private 720p server required')
    return display, pid


def windows(display):
    """/// Enumerate mapped top-level windows and PID properties on the exclusive Xvfb."""
    x = c.CDLL('libX11.so.6')
    p,u,i,w = c.c_void_p,c.c_uint,c.c_int,c.c_ulong
    ptr,ref = c.POINTER,c.byref

    def fn(name, result, *args):
        """/// Preserve native pointer widths for Xlib handles."""
        f = getattr(x,name)
        f.restype, f.argtypes = result,args
        return f

    d = fn('XOpenDisplay',p,c.c_char_p)(display.encode())
    check(d,'private display unavailable')
    free = fn('XFree',i,p)
    children = ptr(w)()
    try:
        root = fn('XDefaultRootWindow',w,p)(d)
        atom = fn('XInternAtom',w,p,c.c_char_p,i)(d,b'_NET_WM_PID',0)
        count = u()
        tree = fn('XQueryTree',i,p,w,ptr(w),ptr(w),ptr(ptr(w)),ptr(u))
        check(tree(d,root,ref(w()),ref(w()),ref(children),ref(count)),'XQueryTree')
        attrs = fn('XGetWindowAttributes',i,p,w,p)
        get = fn('XGetWindowProperty',i,p,w,w,c.c_long,c.c_long,i,w,ptr(w),ptr(i),ptr(w),ptr(w),ptr(p))
        result = []
        for j in range(count.value):
            win = children[j]
            # XWindowAttributes on LP64 Linux. map_state follows the backing fields.
            buf = (c.c_long * 64)()
            check(c.sizeof(w)==8 and attrs(d,win,buf),'XGetWindowAttributes')
            a = c.cast(buf,ptr(i))
            if a[23] != 2:
                continue
            typ,fmt,n,left,data = w(),i(),w(),w(),p()
            check(get(d,win,atom,0,1,0,6,ref(typ),ref(fmt),ref(n),ref(left),ref(data))==0,'window PID')
            try:
                pid = c.cast(data,ptr(w))[0] if data and (typ.value,fmt.value,n.value,left.value)==(6,32,1,0) else None
                result.append(dict(window=win,pid=pid,geometry=a[:6]))
            finally:
                if data:
                    free(data)
        return result
    finally:
        if children:
            free(children)
        fn('XCloseDisplay',i,p)(d)


def bind(display, pid):
    """/// Accept only one visible, borderless, screen-sized window of the admitted emulator."""
    check(type(pid) is int and pid>0,'invalid emulator PID')
    deadline = time.monotonic()+10
    while True:
        found = windows(display)
        if len(found)==1 and found[0]['pid']==pid and found[0]['geometry']==[0,0,1280,720,0,24]:
            return found[0]
        check(time.monotonic()<deadline, f'unexpected RPCS3 surface {found}')
        time.sleep(.04)
