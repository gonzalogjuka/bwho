"""Runs the real program against files held by programs opened here.
Usage: python tests/real.py bwho.exe"""
import ctypes, os, shutil, subprocess, sys, tempfile, time, winreg
X = os.path.abspath(sys.argv[1]); ok = True; ps = []
d = tempfile.mkdtemp(prefix='bwho ñ '); P = lambda *a: os.path.join(d, *a)
SYS = r'C:\Windows\System32'
def run(*a, inp='', cwd=None):
    t = time.perf_counter(); r = subprocess.run([X, *a], input=inp, capture_output=True, text=True, encoding='utf8', timeout=60, cwd=cwd)
    run.ms = (time.perf_counter() - t) * 1000; return r.returncode, r.stdout + r.stderr
def chk(name, c, extra=''):
    global ok; ok &= bool(c); print('OK ' if c else 'BAD', name, '' if c else '\n' + str(extra))
def hold(code, **k):
    p = subprocess.Popen([sys.executable, '-c', code + '\nprint(1,flush=True)\nimport time;time.sleep(90)'], stdout=subprocess.PIPE, text=True, **k)
    p.stdout.readline(); ps.append(p); return p
def win_open(f, share): return hold('import ctypes as C\nh=C.windll.kernel32.CreateFileW(r"%s",0x80000000,%d,None,3,0,None)' % (f, share))
# A small program with a window. With "stay" it ignores the request to close, as if it asked to save.
# The window opens without taking the focus and outside the screen.
WINDOW = '''
import ctypes as C, sys
from ctypes import wintypes as W
u=C.windll.user32; f=open(sys.argv[1])
u.CreateWindowExW.argtypes=[W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD]+[C.c_int]*4+[C.c_void_p]*4
u.CreateWindowExW.restype=C.c_void_p
h=u.CreateWindowExW(0x08000080,'Static','bwho test',0x80000000,-3000,-3000,50,50,None,None,None,None)
u.ShowWindow.argtypes=[C.c_void_p,C.c_int]; u.ShowWindow(h,4); print(1,flush=True)
m=W.MSG()
while u.GetMessageW(C.byref(m),None,0,0)>0:
    if m.message==0x10:
        if sys.argv[2]=='stay': continue
        break
'''
def window(f, mode):
    p = subprocess.Popen([sys.executable, '-c', WINDOW, f, mode], stdout=subprocess.PIPE, text=True); p.stdout.readline(); ps.append(p); return p
def menu(name, sub=''):
    out = []
    for place in ('*', 'Directory'):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\Classes\\%s\\shell\\bwho%s' % (place, sub)) as k: out.append(winreg.QueryValueEx(k, name)[0])
        except FileNotFoundError: out.append(None)
    return out
def shell(target):
    f = ctypes.windll.shell32.ShellExecuteW; f.restype = ctypes.c_void_p
    f.argtypes = [ctypes.c_void_p] + [ctypes.c_wchar_p] * 4 + [ctypes.c_int]
    return (f(None, 'bwho', target, None, None, 7) or 0) > 32
before = (menu('', '\\command')[0], menu('MUIVerb')[0])  # to leave the menu as it was
try:
    os.makedirs(P('sub', 'cwd')); os.mkdir(P('empty'))
    for n in ('open ó.txt', 'exclusive', 'shared', 'mapped', 'free', 'two', 'win1', 'win2'): open(P(n), 'w').write('x')
    shutil.copy(SYS + r'\ping.exe', P('copy.exe'))
    a = hold('f=open(r"%s")' % P('open ó.txt')); x = win_open(P('exclusive'), 0); s = win_open(P('shared'), 7)
    m = hold('import mmap\nf=open(r"%s","r+b");m=mmap.mmap(f.fileno(),0);f.close()' % P('mapped'))
    w = hold('pass', cwd=P('sub', 'cwd')); t1 = hold('f=open(r"%s")' % P('two')); t2 = hold('f=open(r"%s")' % P('two'))
    e = subprocess.Popen([P('copy.exe'), '-n', '90', '127.0.0.1'], stdout=subprocess.DEVNULL); ps.append(e); time.sleep(.5)
    for n, p in (('open ó.txt', a), ('exclusive', x), ('shared', s), ('mapped', m), ('copy.exe', e), (r'sub\cwd', w)):
        c, o = run(P(n)); chk('file: ' + n, c == 0 and 'PID %d)' % p.pid in o and o.count('PID') == 1, o)
    c, o = run(P('free')); chk('free file', c == 1 and 'Nobody is using it' in o, o)
    c, o = run(P('empty')); chk('free folder', c == 1, o)
    c, o = run(d); chk('folder finds the 8', c == 0 and o.count('PID') == 8 and all('PID %d)' % p.pid in o for p in (a, x, s, m, w, t1, t2, e)), o)
    c, o = run('.', cwd=d); chk('does not find itself', 'bwho.exe' not in o and o.count('PID') == 8, o)
    c, o = run(d + '\\'); chk('final slash', c == 0 and o.count('PID') == 8, o)
    c, o = run(P('nope')); chk('missing file', c == 2 and 'does not exist' in o, o)
    c, o = run(r'\\localhost\c$\Windows'); chk('network refused', c == 2 and 'network' in o, o)
    f = P('open ó.txt')
    c, o = run('close', f, inp='n\n'); chk('answer no keeps it', c == 1 and a.poll() is None, o)
    c, o = run('close', f); chk('no answer keeps it', c == 1 and a.poll() is None and 'unsaved work' in o, o)
    c, o = run('close', f, inp='y\n'); chk('answer yes closes it', c == 0 and a.poll() is not None, o)
    os.remove(f); chk('and the file can be deleted', not os.path.exists(f))
    c, o = run('close', P('two'), inp='y\nn\n'); chk('two programs, only one closed', c == 1 and (t1.poll() is None) != (t2.poll() is None), o)
    c, o = run('close', P('two'), '-y'); chk('-y closes the other', c == 0 and t1.poll() is not None and t2.poll() is not None, o)
    c, o = run('close', P('copy.exe'), '-y'); chk('running program', c == 0 and e.poll() is not None, o)
    g = window(P('win1'), 'leave'); h = window(P('win2'), 'stay')
    c, o = run('close', P('win1'), inp='y\n'); chk('window asked to close', c == 0 and 'offer to save' in o and g.wait(5) == 0, o)
    c, o = run('close', P('win2'), '-y'); chk('window that stays is respected', c == 1 and h.poll() is None and '--force' in o, o)
    c, o = run('close', P('win2'), '-y', '--force'); chk('--force ends it', c == 0 and h.poll() is not None, o)
    chk('others untouched', all(p.poll() is None for p in (x, s, m, w)), o)
    # A terminal left in the folder, and bwho started from it.
    r = subprocess.run([SYS + r'\cmd.exe', '/c', X, 'close', '.', '-y'], cwd=P('empty'), capture_output=True, text=True, encoding='utf8'); o = r.stdout + r.stderr
    chk('its own terminal is left alone', r.returncode == 1 and 'where you are running bwho' in o, o)
    c = subprocess.Popen([SYS + r'\cmd.exe', '/k'], cwd=P('empty'), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, creationflags=0x08000000); ps.append(c); time.sleep(.3)
    r, o = run('close', P('empty'), '-y'); chk('another terminal can be closed', r == 0 and c.poll() is not None, o)
    # The right-click menu, run by Windows itself, in a minimized window that does not take the focus.
    q = hold('f=open(r"%s")' % P('free')); label = '¿Quién lo está usando?'
    c, o = run('menu', 'on', label); chk('menu on', c == 0 and menu('MUIVerb') == [label] * 2, o)
    for target, verb in ((P('free'), 'file'), (P('sub'), 'folder')):
        chk('Windows runs it on a ' + verb, shell(target), o)
        for _ in range(50):
            seen = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name='bwho.exe'\" | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }"], capture_output=True, text=True, errors='replace').stdout
            if ' ask ' in seen: break
        chk('with the path of that ' + verb, os.path.basename(target) + '"' in seen, seen)
        for l in seen.splitlines():
            if ' ask ' in l: subprocess.run(['taskkill', '/F', '/PID', l.split()[0]], capture_output=True)
    c, o = run('ask', P('free'), inp='y\n\n'); chk('ask closes it and waits', c == 0 and q.poll() is not None and 'Press Enter' in o, o)
    c, o = run('ask', P('nope'), inp='\n'); chk('ask explains errors and waits', c == 2 and 'does not exist' in o and 'Press Enter' in o, o)
    c, o = run('menu', 'off'); chk('menu off leaves nothing', c == 0 and menu('MUIVerb') == [None] * 2, o)
    c, o = run('menu', 'off'); chk('menu off twice', c == 0 and 'was not' in o, o)
finally:
    if before[0]: subprocess.run([before[0].split('"')[1], 'menu', 'on', before[1]], capture_output=True)
    for p in ps:
        if p.poll() is None: p.kill()
        p.wait()
    shutil.rmtree(d)
sys.exit(0 if ok else 1)
