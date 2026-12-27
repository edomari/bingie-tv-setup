#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Guided installer: Kodi + Bingie + Stream4Me on an Android TV / Google TV /
Fire TV, run from a PC over network ADB. The user picks the Stream4Me
channels (RaiPlay, Mediaset Infinity, La7, ...) that Bingie shows as rows.

What it does, step by step:
  1. gets ADB (downloads it from Google if the PC does not have it);
  2. explains how to turn on debugging on the TV, finds the TV and connects;
  3. installs Kodi 21 if missing (official APK, checked with SHA-256);
  4. backs up the existing Kodi settings to the PC;
  5. adds the Stream4Me file source (stream4me.github.io/repo) and configures
     Stream4Me; copies Stream4Me, Bingie with all its dependencies and the
     service.bingie.s4me kit, enables them, sets Bingie as the skin and writes the
     menus for the chosen channels;
  6. starts Kodi and checks in its log that the kit has finished.
It can also update what an earlier run installed (Bingie, the kit and, if older, Kodi), keeping
the channels, "Continue watching", the watchlist and every setting, and restore a backup.

On a Fire TV with Vega OS the PC cannot write into Kodi's folders: there it
installs a Kodi package with Bingie, Stream4Me and the kit inside
(BingieTV-Kodi-Vega-armv7.vpkg, made by installer/build_vega.py), leaves the
chosen channels in /tmp/bingie-tv for the kit, starts Kodi and follows the kit
in the Fire TV's log. No backup there: the PC cannot read Kodi's settings.

Uses only the Python standard library (3.8+). Usually started through the setup
wizard (bingie_tv_gui.py, also BingieTV-Setup.exe / the macOS app / the Linux
program); run directly, it is the terminal version.
"""
import datetime, hashlib, html, io, json, os, platform, re, shutil, socket, sqlite3  # noqa: E401
import ssl, stat, struct, subprocess, sys, tarfile, tempfile, threading, time, urllib.request, zipfile  # noqa: E401

FROZEN = getattr(sys, 'frozen', False)          # BingieTV-Setup.exe / .app (PyInstaller)
APP_DIR = getattr(sys, '_MEIPASS', '') if FROZEN else os.path.dirname(os.path.abspath(__file__))
# Two layouts: the release package (<root>/app/this file, kit zip in app/kit) and
# the git repository (<repo>/installer/app/this file, kit built from <repo>/kit).
REPO_KIT = os.path.join(os.path.dirname(os.path.dirname(APP_DIR)), 'kit')
IN_REPO = os.path.exists(os.path.join(REPO_KIT, 'build_kit.py'))
IN_REPO = IN_REPO and not FROZEN
if FROZEN:                                      # the program unpacks to a temp folder: keep data per user
    if os.name == 'nt':
        _base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    elif sys.platform == 'darwin':              # macOS: ~/Library/Application Support
        _base = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:                                       # Linux: the XDG data folder
        _base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    ROOT = os.path.join(_base, 'BingieTV')
else:
    ROOT = os.path.dirname(os.path.dirname(APP_DIR)) if IN_REPO else os.path.dirname(APP_DIR)
KIT_DIR = os.path.join(APP_DIR, 'kit')
WORK = os.path.join(ROOT, 'data')               # downloads, backups, log
DL = os.path.join(WORK, 'downloads')
LOG = os.path.join(WORK, 'installer.log')

KODI_PKG = 'org.xbmc.kodi'
KODI_HOME = '/sdcard/Android/data/org.xbmc.kodi/files/.kodi'   # Kodi's own choice; see locate_kodi()
# Some Android 11+ devices do not let adb into Android/data: there Kodi is told to keep its data here
KODI_ENV = '/sdcard/xbmc_env.properties'        # read by Kodi at start-up (xbmc.data=<folder>)
KODI_OPEN_DATA = '/sdcard/kodi_data'
KODI_VERSION = '21.3'
KODI_MIN = (21,)
APK = {
    'arm64-v8a': 'https://mirrors.kodi.tv/releases/android/arm64-v8a/kodi-21.3-Omega-arm64-v8a.apk',
    'armeabi-v7a': 'https://mirrors.kodi.tv/releases/android/arm/kodi-21.3-Omega-armeabi-v7a.apk',
}
S4ME = 'plugin.video.s4me'
S4ME_URL = 'https://github.com/stream4me/addon/archive/stable.zip'
S4ME_REPO = ('S4me repo', 'https://stream4me.github.io/repo/')   # Kodi File manager source for Stream4Me
# Vega OS Fire TV sticks: Kodi is a .vpkg with Bingie + Stream4Me inside (installer/build_vega.py)
VEGA_APP = 'tv.kodi.vega'
VEGA_HOME = 'com.amazon.smplighthouse.launcher.main'    # the Fire TV's home screen
VEGA_PKG = 'BingieTV-Kodi-Vega-armv7.vpkg'
VEGA_URL = 'https://github.com/edomari/bingie-tv-setup/releases/latest/download/' + VEGA_PKG
VEGA_PORT = 47900                               # the kit in Kodi asks 127.0.0.1:47900 for the channels (adb reverse)
TEMPLATES = os.path.join(APP_DIR, 'templates')
KIT = 'service.bingie.s4me'
SKIN = 'skin.bingie'
PT_URL = 'https://dl.google.com/android/repository/platform-tools-latest-%s.zip'
UA = {'User-Agent': 'Mozilla/5.0 (bingie-tv-installer)'}


def use_system_certificates():
    """The Linux program carries the OpenSSL of the system it was built on, which looks for the
    certificates where that system keeps them: if they are not there, use this system's."""
    import ssl
    if os.name == 'nt' or os.environ.get('SSL_CERT_FILE'):
        return
    paths = ssl.get_default_verify_paths()
    if (paths.cafile and os.path.exists(paths.cafile)) or (paths.capath and os.path.isdir(paths.capath)
                                                           and os.listdir(paths.capath)):
        return
    for f in ('/etc/ssl/certs/ca-certificates.crt',          # Debian, Ubuntu, Arch
              '/etc/pki/tls/certs/ca-bundle.crt',            # Fedora, RHEL
              '/etc/ssl/ca-bundle.pem',                      # openSUSE
              '/etc/ssl/cert.pem'):                          # Alpine, macOS
        if os.path.exists(f):
            os.environ['SSL_CERT_FILE'] = f
            return


use_system_certificates()
ID_RE = re.compile(r'^[A-Za-z0-9._-]+$')
NEED_MB = 700
UPDATE_MB = 300             # an update only replaces files that are already there
LOW_RAM_MB = 1600          # below this (1 GB and 1.5 GB TVs) Kodi is set up to use less memory
# no console window per adb call when running as the windowed BingieTV-Setup.exe
NOWIN = {'creationflags': 0x08000000} if os.name == 'nt' else {}   # CREATE_NO_WINDOW

# ------------------------------------------------------------------ console UI

if os.name == 'nt':
    os.system('')                                   # enables ANSI colours on Windows 10+
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
C = {'b': '\033[1m', 'g': '\033[32m', 'y': '\033[33m', 'r': '\033[31m', 'c': '\033[36m', '0': '\033[0m'}


class ConsoleUI:
    """Where the installer's output goes. The GUI replaces UI with its own object."""

    def say(self, msg, col=None):
        print((C[col] + msg + C['0']) if col else msg, flush=True)

    def step(self, n, total, title):
        print()
        self.say('═' * 64, 'c')
        self.say(' STEP %d of %d · %s' % (n, total, title), 'b')
        self.say('═' * 64, 'c')

    def progress(self, frac, text):
        """frac 0..1 of the current task (None = unknown)."""
        if frac is None:
            print('\r    %s' % text, end='', flush=True)
        else:
            n = int(30 * frac)
            print('\r    [%s%s] %3d%%  %s' % ('█' * n, '·' * (30 - n), int(100 * frac), text), end='', flush=True)

    def progress_done(self):
        print()


UI = ConsoleUI()


def log(msg):
    os.makedirs(WORK, exist_ok=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('%s %s\n' % (datetime.datetime.now().strftime('%H:%M:%S'), msg))


def say(msg='', col=None):
    UI.say(msg, col)
    log(msg)


def ok(msg):
    say('  ✔ ' + msg, 'g')


def warn(msg):
    say('  ! ' + msg, 'y')


def step(n, total, title):
    log('== step %d/%d %s' % (n, total, title))
    UI.step(n, total, title)


class Stop(Exception):
    """Stops the installation with a clear message for the user."""


def ask(prompt, default=''):
    hint = ' [%s]' % default if default else ''
    try:
        ans = input('%s» %s%s: %s' % (C['b'], prompt, hint, C['0'])).strip()
    except EOFError:
        ans = ''
    log('? %s -> %r' % (prompt, ans))
    return ans or default


def yes(prompt, default=True):
    while True:
        a = ask(prompt + (' (Y/n)' if default else ' (y/N)')).lower()
        if not a:
            return default
        if a in ('y', 'yes'):
            return True
        if a in ('n', 'no'):
            return False


def wait_enter(prompt='Press ENTER when done'):
    ask(prompt)


def bullets(lines):
    for ln in lines:
        say('   ' + ln)


# ------------------------------------------------------------------ download

def download(url, dest, label, sha256=None):
    """Download with a progress bar; .part + rename; optional SHA-256 check."""
    if os.path.exists(dest) and (sha256 is None or file_sha256(dest) == sha256):
        ok('%s already downloaded' % label)
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + '.part'
    say('  Downloading %s …' % label)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, open(part, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            got, last = 0, 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if time.time() - last > 0.3:
                    last = time.time()
                    if total:
                        UI.progress(got / total, '%s  %.1f/%.1f MB' % (label, got / 1e6, total / 1e6))
                    else:
                        UI.progress(None, '%s  %.1f MB' % (label, got / 1e6))
        UI.progress_done()
        if total and got != total:
            raise IOError('incomplete download (%d of %d bytes)' % (got, total))
    except Exception as e:
        log('urllib failed: %r' % e)
        curl = shutil.which('curl')
        if not curl:
            raise Stop('Download failed (%s).\n%s\nCheck the Internet connection and try again.' % (e, url))
        say('  Retrying with curl …')
        if subprocess.call([curl, '-fL', '--retry', '3', '-o', part, url], **NOWIN) != 0:
            raise Stop('Download failed: %s' % url)
    if sha256 and file_sha256(part) != sha256:
        os.remove(part)
        raise Stop('The downloaded file is damaged (wrong checksum): %s\nPlease try again.' % label)
    os.replace(part, dest)
    ok('%s downloaded' % label)
    return dest


def fetch_text(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode('utf-8', 'replace')


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_extract(zpath, dest, rename_top=None):
    """Extract a zip refusing absolute paths and '..'; optionally rename its single top folder."""
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        for n in names:
            if n.startswith('/') or '\\' in n or '..' in n.split('/') or ':' in n.split('/')[0]:
                raise Stop('Invalid archive (%s): %s' % (os.path.basename(zpath), n))
        tops = {n.split('/')[0] for n in names}
        if rename_top:
            if len(tops) != 1:
                raise Stop('Unexpected archive: %s' % os.path.basename(zpath))
            tmp = tempfile.mkdtemp(dir=dest)
            z.extractall(tmp)
            target = os.path.join(dest, rename_top)
            shutil.rmtree(target, ignore_errors=True)
            os.replace(os.path.join(tmp, tops.pop()), target)
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            z.extractall(dest)
    return tops


def write_s4me_commit(zpath, folder):
    """Stream4Me's updater looks for last_commit.txt: without it, at its first start it downloads
    the whole add-on again into addons/addon-stable, which drops our bingie_s4me channel (and on
    Vega OS stays in addon-stable). GitHub puts the commit id in the zip's comment."""
    with zipfile.ZipFile(zpath) as z:
        sha = z.comment.decode('ascii', 'replace').strip()
    if re.fullmatch(r'[0-9a-f]{40}', sha):
        with open(os.path.join(folder, 'last_commit.txt'), 'w') as f:
            f.write(sha)


def vtuple(v):
    out = []
    for p in str(v).replace('+', '.').replace('-', '.').split('.'):
        num = ''.join(ch for ch in p if ch.isdigit())
        out.append(int(num) if num else 0)
    return tuple(out)


# ------------------------------------------------------------------ ADB

class Adb:
    def __init__(self, exe):
        self.exe = exe
        self.serial = None
        self.home = KODI_HOME                       # Kodi's data folder on this device (locate_kodi)

    def run(self, *args, timeout=60, serial=True, check=False, binary=False):
        cmd = [self.exe] + (['-s', self.serial] if serial and self.serial else []) + list(args)
        log('$ ' + ' '.join(cmd))
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, **NOWIN)
        except subprocess.TimeoutExpired:
            log('  timeout')
            if check:
                raise Stop('The TV is not responding (command timed out). Check that it is on and connected to the network.')
            return 124, b'' if binary else ''
        out = p.stdout if binary else p.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')
        if not binary:
            log('  -> %d %s' % (p.returncode, out.strip()[:800]))
        if check and p.returncode != 0:
            raise Stop('ADB command failed: %s\n%s' % (' '.join(args[:3]), out.strip()[:500] if not binary else ''))
        return p.returncode, out

    def sh(self, cmd, timeout=60, check=False):
        rc, out = self.run('shell', cmd, timeout=timeout, check=check)
        return out.strip()

    def exists(self, path):
        return self.sh('test -e "%s" && echo YES || echo NO' % path) == 'YES'

    def push(self, local, remote, timeout=900):
        rc, out = self.run('push', local, remote, timeout=timeout)
        if rc != 0:
            raise Stop('Copying to the TV failed (%s):\n%s' % (os.path.basename(local), out.strip()[-500:]))

    def pull(self, remote, local, timeout=600):
        rc, out = self.run('pull', remote, local, timeout=timeout)
        return rc == 0 and os.path.exists(local)

    def rm(self, path):
        self.sh('rm -rf "%s"' % path)

    def mkdir(self, path):
        self.sh('mkdir -p "%s"' % path)

    def listdir(self, path):
        return self.sh('ls "%s" 2>/dev/null' % path).split()

    def sdk(self):
        out = self.sh('getprop ro.build.version.sdk')
        return int(out) if out.isdigit() else 0

    def state(self):
        rc, out = self.run('get-state', timeout=10)
        out = out.strip()
        if rc == 0 and out == 'device':
            return 'device'
        if 'unauthorized' in out:
            return 'unauthorized'
        if 'offline' in out:
            return 'offline'
        return 'missing'


# ------------------------------------------------------------ this computer

KODI_DESKTOP = {
    'mac-arm64': 'https://mirrors.kodi.tv/releases/osx/arm64/kodi-21.3-Omega-arm64.dmg',
    'mac-x86_64': 'https://mirrors.kodi.tv/releases/osx/x86_64/kodi-21.3-Omega-x86_64.dmg',
    'win64': 'https://mirrors.kodi.tv/releases/windows/win64/kodi-21.3-Omega-x64.exe',
}
WIN_STORE = 'XBMCFoundation.Kodi_4n2hpmxwrvr6p'
LINUX_KODI = ('kodi.bin', 'kodi-x11', 'kodi-wayland', 'kodi-gbm', 'kodi')   # process names


class LocalKodi:
    """Kodi on this computer (macOS, Windows, Linux), with the same small set of
    file operations as Adb, so the install steps work on it unchanged."""

    def __init__(self):
        self.home_dir = os.path.expanduser('~')
        self.find()

    # where Kodi is
    def find(self):
        h = self.home_dir
        self.kind, self.app = None, None
        if sys.platform == 'darwin':
            self.home = os.path.join(h, 'Library', 'Application Support', 'Kodi')
            self.logfile = os.path.join(h, 'Library', 'Logs', 'kodi.log')
            for a in ('/Applications/Kodi.app', os.path.join(h, 'Applications', 'Kodi.app')):
                if os.path.isdir(a):
                    self.kind, self.app = 'mac', a
                    break
        elif os.name == 'nt':
            self.home = os.path.join(os.environ.get('APPDATA', h), 'Kodi')
            for pf in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramW6432')):
                exe = os.path.join(pf, 'Kodi', 'kodi.exe') if pf else ''
                if exe and os.path.exists(exe):
                    self.kind, self.app = 'win', exe
                    break
            store = os.path.join(os.environ.get('LOCALAPPDATA', h), 'Packages', WIN_STORE, 'LocalCache', 'Roaming', 'Kodi')
            if not self.kind and os.path.isdir(store):
                self.kind, self.home = 'winstore', store
            self.logfile = os.path.join(self.home, 'kodi.log')
        else:
            self.home = os.path.join(h, '.kodi')
            flat = os.path.join(h, '.var', 'app', 'tv.kodi.Kodi', 'data')
            if shutil.which('kodi'):
                self.kind, self.app = 'linux', shutil.which('kodi')
            elif shutil.which('flatpak') and self._run(['flatpak', 'info', 'tv.kodi.Kodi'])[0] == 0:
                self.kind, self.home = 'flatpak', flat
            self.logfile = os.path.join(self.home, 'temp', 'kodi.log')
        log('local Kodi: %s %s, data %s' % (self.kind, self.app, self.home))
        return self.kind

    @staticmethod
    def _run(cmd, timeout=60):
        log('$ ' + ' '.join(cmd))
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, **NOWIN)
        except (OSError, subprocess.TimeoutExpired) as e:
            log('  -> %s' % e)
            return 1, ''
        out = p.stdout.decode('utf-8', 'replace')
        log('  -> %d %s' % (p.returncode, out.strip()[:300]))
        return p.returncode, out

    def version(self):
        """Kodi's version, e.g. '21.3', or None if it cannot be told."""
        v = None
        if self.kind == 'mac':
            import plistlib
            try:
                with open(os.path.join(self.app, 'Contents', 'Info.plist'), 'rb') as f:
                    v = plistlib.load(f).get('CFBundleShortVersionString')
            except (OSError, ValueError):
                pass
        elif self.kind == 'win':
            v = self._run(['powershell', '-NoProfile', '-Command',
                           '(Get-Item -LiteralPath "%s").VersionInfo.ProductVersion' % self.app])[1].strip()
        elif self.kind == 'flatpak':
            m = re.search(r'Version:\s*(\S+)', self._run(['flatpak', 'info', 'tv.kodi.Kodi'])[1])
            v = m and m.group(1)
        elif self.kind == 'linux':
            v = self._run([self.app, '--version'], timeout=20)[1]
        if not (v and re.search(r'\d+\.\d+', v)):          # what Kodi wrote at its last start
            m = re.search(r'Starting Kodi \((\d+\.\d+)', self.read_log())
            v = m and m.group(1)
        m = v and re.search(r'\d+\.\d+', v)
        return m.group(0) if m else None

    # running Kodi
    def running(self):
        if self.kind == 'mac':
            return self._run(['pgrep', '-x', 'Kodi'])[0] == 0
        if self.kind in ('win', 'winstore'):
            return 'kodi.exe' in self._run(['tasklist', '/FI', 'IMAGENAME eq kodi.exe', '/NH'])[1].lower()
        if self.kind == 'flatpak':
            return 'tv.kodi.Kodi' in self._run(['flatpak', 'ps', '--columns=application'])[1]
        return any(self._run(['pgrep', '-x', n])[0] == 0 for n in LINUX_KODI)

    def stop(self):
        """Close Kodi the normal way (it saves its settings), forcing it only if it does not quit."""
        if not self.running():
            return
        say('  Closing Kodi on this computer…')
        if self.kind == 'mac':
            self._run(['pkill', '-TERM', '-x', 'Kodi'])       # Kodi quits normally on SIGTERM
        elif self.kind in ('win', 'winstore'):
            self._run(['taskkill', '/IM', 'kodi.exe'])
        elif self.kind == 'flatpak':
            self._run(['flatpak', 'kill', 'tv.kodi.Kodi'])
        else:
            for n in LINUX_KODI:
                self._run(['pkill', '-TERM', '-x', n])
        for _ in range(30):
            time.sleep(1)
            if not self.running():
                time.sleep(1)
                return
        if self.kind == 'mac':
            self._run(['pkill', '-KILL', '-x', 'Kodi'])
        elif self.kind in ('win', 'winstore'):
            self._run(['taskkill', '/F', '/IM', 'kodi.exe'])
        elif self.kind == 'flatpak':
            self._run(['flatpak', 'kill', 'tv.kodi.Kodi'])
        else:
            for n in LINUX_KODI:
                self._run(['pkill', '-KILL', '-x', n])
        time.sleep(2)

    def start(self):
        kw = dict(NOWIN) if os.name == 'nt' else {'start_new_session': True}
        cmd = {'mac': ['open', '-a', self.app or ''],
               'win': [self.app or ''],
               'winstore': ['explorer.exe', 'shell:AppsFolder\\%s!Kodi' % WIN_STORE],
               'flatpak': ['flatpak', 'run', 'tv.kodi.Kodi'],
               'linux': [self.app or 'kodi']}[self.kind]
        log('$ ' + ' '.join(cmd))
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)

    def read_log(self):
        try:
            with open(self.logfile, encoding='utf-8', errors='replace') as f:
                return f.read()
        except OSError:
            return ''

    # the same file operations as Adb
    def exists(self, path):
        return os.path.exists(path)

    def push(self, local, remote, timeout=None):
        if remote.endswith('/'):
            os.makedirs(remote, exist_ok=True)
            remote = os.path.join(remote, os.path.basename(local.rstrip('/\\')))
        else:
            os.makedirs(os.path.dirname(remote), exist_ok=True)
        try:
            if os.path.isdir(local):
                shutil.rmtree(remote, ignore_errors=True)
                shutil.copytree(local, remote)
            else:
                shutil.copyfile(local, remote)
        except OSError as e:
            raise Stop('Copying into Kodi\'s folder failed (%s): %s' % (os.path.basename(local), e))

    def pull(self, remote, local, timeout=None):
        try:
            if os.path.isdir(remote):
                shutil.copytree(remote, local, dirs_exist_ok=True)
            else:
                shutil.copyfile(remote, local)
        except OSError:
            return False
        return os.path.exists(local)

    def rm(self, path):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            os.remove(path)

    def mkdir(self, path):
        os.makedirs(path, exist_ok=True)

    def listdir(self, path):
        try:
            return os.listdir(path)
        except OSError:
            return []

    def addon_versions(self):
        vers = {}
        adir = os.path.join(self.home, 'addons')
        for aid in self.listdir(adir):
            try:
                with open(os.path.join(adir, aid, 'addon.xml'), encoding='utf-8', errors='replace') as f:
                    head = f.read(1500)
            except OSError:
                continue
            m = re.search(r'<addon\b[^>]*?\bversion="([^"]+)"', head, re.S)
            if m:
                vers[aid] = m.group(1)
        return vers


def mac_arch():
    """arm64 on Apple Silicon, also when this program runs under Rosetta."""
    if platform.machine() == 'arm64':
        return 'arm64'
    try:
        out = subprocess.run(['sysctl', '-n', 'sysctl.proc_translated'], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL).stdout.decode().strip()
        return 'arm64' if out == '1' else 'x86_64'
    except OSError:
        return 'x86_64'


def here_can_install_kodi():
    """Setup downloads and installs Kodi itself on macOS and Windows; on Linux the user does."""
    return sys.platform == 'darwin' or os.name == 'nt'


def install_kodi_local(local):
    """Download the official Kodi for this computer and install it (its data folder is kept)."""
    if sys.platform == 'darwin':
        url = KODI_DESKTOP['mac-' + mac_arch()]
    elif os.name == 'nt':
        if platform.machine().upper() not in ('AMD64', 'X86_64', 'ARM64'):
            raise Stop('Kodi 21 for Windows needs a 64-bit Windows.')
        url = KODI_DESKTOP['win64']
    else:
        raise Stop('Install Kodi 21 first, then run Setup again. The simplest way on Linux:\n'
                   '    flatpak install flathub tv.kodi.Kodi\n'
                   '(or your distribution\'s "kodi" package, if it is version 21 or newer).')
    sha = fetch_text(url + '.sha256').split()[0].strip().lower()
    pkg = download(url, os.path.join(DL, os.path.basename(url)), 'Kodi %s' % KODI_VERSION, sha256=sha)
    local.stop()
    if sys.platform == 'darwin':
        say('  Installing Kodi in Applications…')
        mnt = tempfile.mkdtemp(dir=WORK)
        rc, out = local._run(['hdiutil', 'attach', '-nobrowse', '-readonly', '-mountpoint', mnt, pkg], timeout=300)
        if rc != 0:
            raise Stop('Cannot open the Kodi disk image:\n%s' % out.strip()[-300:])
        try:
            app = next((os.path.join(mnt, n) for n in os.listdir(mnt) if n.endswith('.app')), None)
            if not app:
                raise Stop('The Kodi disk image has no app inside.')
            dest_dir = '/Applications' if os.access('/Applications', os.W_OK) else \
                os.path.join(local.home_dir, 'Applications')
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, 'Kodi.app')
            shutil.rmtree(dest, ignore_errors=True)
            rc, out = local._run(['ditto', app, dest], timeout=600)
            if rc != 0:
                raise Stop('Copying Kodi to %s failed:\n%s' % (dest_dir, out.strip()[-300:]))
        finally:
            local._run(['hdiutil', 'detach', '-quiet', mnt], timeout=120)
            try:
                os.rmdir(mnt)                        # the empty mount point
            except OSError:
                pass
    else:
        say('  Installing Kodi: Windows asks for permission, click "Yes".', 'y')
        rc, out = local._run(['powershell', '-NoProfile', '-Command',
                              'Start-Process -FilePath "%s" -ArgumentList "/S" -Verb RunAs -Wait' % pkg], timeout=900)
        if rc != 0:
            raise Stop('Kodi was not installed (permission refused?):\n%s' % out.strip()[-300:])
    if not local.find() or local.kind == 'winstore':
        raise Stop('Kodi was installed but cannot be found. Open it once, then run Setup again.')
    ok('Kodi %s installed' % (local.version() or KODI_VERSION))


def local_first_run(local):
    """Kodi creates its folders and add-on database on its first start."""
    if addons_db(local):
        return
    say('  Starting Kodi once, so it creates its folders…')
    local.start()
    t0 = time.time()
    while time.time() - t0 < 180 and not addons_db(local):
        time.sleep(3)
    if not addons_db(local):
        raise Stop('Kodi did not finish its first start. Open it, wait for its home screen,\n'
                   'close it, then run Setup again.')
    time.sleep(15)                                   # let Kodi finish its start-up and database writes
    local.stop()
    ok('Kodi first start completed')


def local_backup(local):
    """Copy Kodi's userdata (without thumbnails) into data/backup/<computer>-<date>."""
    local.stop()
    name = '%s-%s' % (re.sub(r'[^A-Za-z0-9]+', '_', socket.gethostname()) or 'computer',
                      datetime.datetime.now().strftime('%Y%m%d-%H%M'))
    dest = os.path.join(WORK, 'backup', name)
    say('  Copying the settings (without thumbnails)…')
    try:
        shutil.copytree(os.path.join(local.home, 'userdata'), os.path.join(dest, 'userdata'),
                        ignore=shutil.ignore_patterns('Thumbnails'))
    except (OSError, shutil.Error) as e:
        raise Stop('Backup failed (%s). Nothing has been changed in Kodi.' % e)
    with open(os.path.join(dest, 'info.json'), 'w') as f:
        json.dump({'device': {'computer': socket.gethostname(), 'model': 'computer'},
                   'date': datetime.datetime.now().isoformat(), 'kodi': local.version()}, f, indent=1)
    ok('Backup saved in: %s' % dest)
    return dest


def install_here(chosen, names, update=False):
    """Console: set Bingie up, or update it, in Kodi on this computer."""
    step(2, 5, 'Kodi on this computer')
    local = LocalKodi()
    if update:
        say_update(check_update(local))
    have = local.version() if local.kind else None
    if local.kind == 'winstore':
        ok('Kodi from the Microsoft Store found')
    elif have and vtuple(have) >= KODI_MIN:
        ok('Kodi %s is installed' % have)
    else:
        say('  Kodi %s' % ('%s is too old: this setup needs Kodi 21 or newer.' % have if have else 'is not installed.'))
        if not yes('Download and install Kodi %s now?' % KODI_VERSION):
            raise Stop('Kodi 21 or newer is needed. Installation cancelled.')
        install_kodi_local(local)
    if local.running() and not yes('Kodi is open: close it to continue?'):
        raise Stop('Installation cancelled. Nothing has been changed in Kodi.')
    local.stop()
    local_first_run(local)
    step(3, 5, 'Backing up Kodi settings')
    backup = local_backup(local) if yes('Save a copy of the current Kodi settings? (recommended)') else None
    kit_version = step_install(local, chosen, update)
    done = step_start(local, kit_version)
    finale(done, backup, names, here=True, update=update)
    return 0


def say_update(info):
    srcs = kit_presets()['sources']
    ok('Bingie setup %s › %s' % (info['kit'] or 'installed', info['new']))
    if info['chosen']:
        ok('Channels kept: %s' % ', '.join(srcs[s]['name'] for s in info['chosen']))


def find_adb():
    exe = 'adb.exe' if os.name == 'nt' else 'adb'
    own = os.path.join(WORK, 'platform-tools', exe)
    if os.path.exists(own):
        return own
    sysadb = shutil.which('adb')
    if sysadb:
        return sysadb
    osname = {'Windows': 'windows', 'Darwin': 'darwin'}.get(platform.system(), 'linux')
    say('  ADB (Google\'s tool for talking to Android devices) is not on this PC: downloading it.')
    say('  Official source: dl.google.com (Android SDK Platform-Tools, Google license).')
    z = download(PT_URL % osname, os.path.join(DL, 'platform-tools-%s.zip' % osname), 'Platform-Tools')
    shutil.rmtree(os.path.join(WORK, 'platform-tools'), ignore_errors=True)
    safe_extract(z, WORK)
    if not os.path.exists(own):
        raise Stop('Platform-Tools downloaded, but adb was not found in them.')
    if os.name != 'nt':
        os.chmod(own, os.stat(own).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return own


# ------------------------------------------------------------------ steps

TOTAL = 8


def step_adb(n=1, total=TOTAL):
    step(n, total, 'Preparing the PC')
    adb = Adb(find_adb())
    rc, out = adb.run('version', serial=False)
    if rc != 0:
        raise Stop('adb does not start:\n%s' % out)
    adb.run('start-server', serial=False, timeout=30)
    ok('ADB ready (%s)' % out.splitlines()[0])
    ok('Kit: %s' % os.path.basename(kit_zip()))
    return adb


def kit_presets():
    """The sources the kit offers (sources.json inside the kit zip)."""
    with zipfile.ZipFile(kit_zip()) as z:
        return json.loads(z.read('%s/resources/payload/sources.json' % KIT).decode('utf-8'))


def source_summary(src):
    """What a source adds to Bingie, for the list of channels to pick."""
    if src.get('live'):
        return 'Free live channels (iptv-org), list updated every day'
    return ', '.join(r['label'] for r in src['rows'])


def source_names(payload, chosen):
    with open(os.path.join(payload, 'sources.json')) as f:
        srcs = json.load(f)['sources']
    return [srcs[s]['name'] for s in chosen if s in srcs]


def kit_module(stage, name):
    """One of the kit's own pure Python modules (the service on the TV uses the same code)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, os.path.join(stage, KIT, 'resources', 'lib', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_menus(stage, payload, chosen, light=False):
    """Bingie's menu files, made by the kit's own generator."""
    mod = kit_module(stage, 'bingie_menus')
    with open(os.path.join(payload, 'sources.json')) as f:
        presets = json.load(f)
    try:
        return mod.menus(presets, chosen, light)
    except TypeError:                     # a kit older than 1.2.4: no light mode
        return mod.menus(presets, chosen)


def step_sources():
    step(2, TOTAL, 'Choosing the channels')
    presets = kit_presets()
    srcs = presets['sources']
    ids = list(srcs)
    default = [s for s in presets['default'] if s in srcs]
    say('Bingie will show rows, search results and a menu entry for each channel you pick.')
    say('The first channel you pick gets the first rows on the Home screen.')
    print()
    for i, s in enumerate(ids, 1):
        say('  %d) %-24s %s' % (i, srcs[s]['name'], source_summary(srcs[s])))
    print()
    hint = ','.join(str(ids.index(s) + 1) for s in default)
    while True:
        ans = ask('Numbers in the order you want, separated by commas', hint)
        picks = [p.strip() for p in ans.replace(' ', ',').split(',') if p.strip()]
        if picks and all(p.isdigit() and 1 <= int(p) <= len(ids) for p in picks):
            chosen = []
            for p in picks:
                if ids[int(p) - 1] not in chosen:
                    chosen.append(ids[int(p) - 1])
            break
        warn('Please type numbers from the list, e.g. %s' % hint)
    names = [srcs[s]['name'] for s in chosen]
    ok('Channels: %s' % ', '.join(names))
    return chosen, names


TV_GUIDES = {
    '1': ('Android TV / Google TV (Sony, Philips, TCL, Hisense, Xiaomi, Chromecast…)', [
        '1. Settings › Device Preferences › About',
        '   (on Google TV: Settings › System › About)',
        '2. Scroll to "Build" and press OK on the remote 7 times in a row,',
        '   until "You are now a developer" appears.',
        '3. Go back: there is a new "Developer options" entry',
        '   (in Device Preferences, or in System on Google TV).',
        '4. Open it and turn on "USB debugging" (sometimes called "ADB debugging").',
        '   If there is also "Network debugging" / "ADB over network", turn that on too.',
        '5. Write down the TV\'s IP address: Settings › Network & Internet ›',
        '   your network (e.g. 192.168.1.50). You will need it if I cannot find the TV.',
    ]),
    '2': ('Amazon Fire TV / Fire TV Stick (Fire OS or Vega OS)', [
        '1. Settings › My Fire TV › About',
        '2. Press OK 7 times on the device name (the first line),',
        '   until "You are now a developer" appears.',
        '3. Go back to My Fire TV › Developer options',
        '4. Turn on "ADB debugging" (and "Apps from Unknown Sources", if it is there).',
        '5. IP address: My Fire TV › About › Network (e.g. 192.168.1.50).',
        'Setup finds out by itself whether the stick runs Fire OS or Vega OS.',
    ]),
}


def step_tv_prepare():
    step(3, TOTAL, 'Preparing the TV')
    say('The TV and this PC must be on the SAME network (same Wi-Fi / router).')
    say('Then "debugging" has to be turned on on the TV, so the PC can install Kodi.')
    print()
    say('Which TV do you have?')
    for k, (name, _) in TV_GUIDES.items():
        say('  %s) %s' % (k, name))
    say('  3) Debugging is already on, continue')
    while True:
        c = ask('Choose 1, 2 or 3', '1')
        if c in ('1', '2', '3'):
            break
    if c != '3':
        print()
        say(TV_GUIDES[c][0], 'b')
        bullets(TV_GUIDES[c][1])
        print()
        wait_enter('Press ENTER when debugging is on')


def local_ipv4():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def scan_lan(port=5555):
    me = local_ipv4()
    if not me or me.startswith('127.'):
        return []
    base = '.'.join(me.split('.')[:3])
    found, lock = [], threading.Lock()

    def probe(ip):
        try:
            with socket.create_connection((ip, port), timeout=0.8):
                with lock:
                    found.append(ip)
        except Exception:
            pass
    threads = [threading.Thread(target=probe, args=('%s.%d' % (base, i),), daemon=True)
               for i in range(1, 255) if '%s.%d' % (base, i) != me]
    for t in threads:
        t.start()
    for t in threads:
        t.join(2)
    return sorted(found, key=lambda x: int(x.rsplit('.', 1)[1]))


# The name of a TV found by scan_lan(). adb tells it only after the user has allowed this PC, so
# it comes from what TVs announce on the network anyway; nothing appears on the TV's screen.

def _http_get(url, timeout=2):
    ctx = ssl.create_default_context()          # TVs have self-signed certificates
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=ctx))
    with opener.open(url, timeout=timeout) as r:
        return r.read(65536).decode('utf-8', 'replace')


def _udp_ask(ip, group, port, packet, seconds=1.5):
    """Send packet to the TV itself and to the multicast group; yield the TV's answers."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for dest in (ip, group):
            try:
                s.sendto(packet, (dest, port))
            except OSError:
                pass
        end = time.time() + seconds
        while time.time() < end:
            s.settimeout(max(0.05, end - time.time()))
            try:
                data, addr = s.recvfrom(9000)
            except socket.timeout:
                return
            except OSError:                     # Windows: "port unreachable" shows up here
                continue
            if addr[0] == ip:
                yield data


def _name_cast(ip):
    """Google Cast (Android TV, Google TV, Chromecast)."""
    for base in ('http://%s:8008', 'https://%s:8443'):
        try:
            name = json.loads(_http_get(base % ip + '/setup/eureka_info?params=name')).get('name')
        except Exception:
            continue
        if name:
            return name


def _dns_name(data, pos):
    labels, end = [], None
    for _ in range(64):                         # a limit: compressed names could loop
        n = data[pos]
        if n >= 0xC0:
            end = end or pos + 2
            pos = (n & 0x3F) << 8 | data[pos + 1]
        elif n:
            labels.append(data[pos + 1:pos + 1 + n].decode('utf-8', 'replace'))
            pos += n + 1
        else:
            return labels, end or pos + 1
    raise ValueError('bad DNS name')


def mdns_name(data):
    """The device's name in an mDNS answer: Cast's or Fire TV's TXT, else the TV remote service's own name."""
    _, _, questions, *counts = struct.unpack('>6H', data[:12])
    pos, remote = 12, None
    for _ in range(questions):
        pos = _dns_name(data, pos)[1] + 4
    for _ in range(sum(counts)):
        owner, pos = _dns_name(data, pos)
        kind, _, _, size = struct.unpack('>HHIH', data[pos:pos + 10])
        pos += 10
        if kind == 16:                          # TXT
            txt, i = {}, pos
            while i < pos + size:
                k, _, v = data[i + 1:i + 1 + data[i]].decode('utf-8', 'replace').partition('=')
                txt[k] = v
                i += 1 + data[i]
            name = txt.get('fn') if '_googlecast' in owner else txt.get('n') if '_amzn-wplay' in owner else None
            if name:
                return name
        elif kind == 12 and owner[:1] == ['_androidtvremote2']:     # PTR
            remote = _dns_name(data, pos)[0][0]
        pos += size
    return remote


def _name_mdns(ip):
    services = ('_googlecast', '_androidtvremote2', '_amzn-wplay')
    packet = struct.pack('>6H', 0, 0, len(services), 0, 0, 0)
    for sv in services:
        for label in (sv, '_tcp', 'local'):
            packet += bytes([len(label)]) + label.encode()
        packet += b'\0' + struct.pack('>HH', 12, 0x8001)    # PTR, answer to this PC only
    for data in _udp_ask(ip, '224.0.0.251', 5353, packet):
        try:
            name = mdns_name(data)
        except (ValueError, IndexError, struct.error):
            continue
        if name:
            return name


def _name_upnp(ip):
    """UPnP / DIAL (Fire TV and most smart TVs)."""
    packet = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\n'
              'MX: 1\r\nST: urn:dial-multiscreen-org:service:dial:1\r\n\r\n').encode()
    for data in _udp_ask(ip, '239.255.255.250', 1900, packet):
        m = re.search(r'^location:\s*(http://%s[:/]\S*)' % re.escape(ip), data.decode('utf-8', 'replace'), re.I | re.M)
        if not m:
            continue
        try:
            name = re.search(r'<friendlyName>([^<]+)<', _http_get(m.group(1)))
        except Exception:
            continue
        if name:
            return html.unescape(name.group(1))


def _name_router(ip):
    name = socket.gethostbyaddr(ip)[0]
    return None if name == ip else name.split('.')[0]


def device_names(ips, seconds=4):
    """{ip: name} for the devices that tell their name; takes at most `seconds`."""
    sources = (_name_cast, _name_mdns, _name_upnp, _name_router)      # best first
    got = {}

    def look(ip, n):
        try:
            name = ''.join(c for c in sources[n](ip) or '' if c.isprintable()).strip()[:60]
        except Exception:
            return
        if name:
            got[ip, n] = name
    threads = [threading.Thread(target=look, args=(ip, n), daemon=True) for ip in ips for n in range(len(sources))]
    for t in threads:
        t.start()
    end = time.time() + seconds
    for t in threads:
        t.join(max(0, end - time.time()))
    names = {}
    for ip in ips:
        name = next((got[ip, n] for n in range(len(sources)) if (ip, n) in got), None)
        if name:
            names[ip] = name
    return names


def device_label(ip, names):
    return '%s  (%s)' % (names[ip], ip) if ip in names else ip


def wait_authorized(adb, seconds=120):
    shown = False
    t0 = time.time()
    while time.time() - t0 < seconds:
        st = adb.state()
        if st == 'device':
            return True
        if st == 'unauthorized' and not shown:
            shown = True
            print()
            say('  ➜ LOOK AT THE TV: it is asking "Allow USB debugging?".', 'y')
            say('    Tick "Always allow from this computer" and press OK.', 'y')
        if st == 'offline' and time.time() - t0 > 10:
            adb.run('reconnect', 'offline', serial=False, timeout=15)
        time.sleep(2)
    return False


def adb_connect(adb, target):
    rc, out = adb.run('connect', target, serial=False, timeout=20)
    if 'connected to' not in out:            # also "already connected to"
        return False
    adb.serial = target
    return wait_authorized(adb)


def pair_flow(adb):
    say('Wireless debugging (Android 11+ / recent Google TVs):', 'b')
    bullets(['1. On the TV: Developer options › Wireless debugging › turn it on.',
             '2. Choose "Pair device with pairing code".',
             '   A 6-digit code and an address like 192.168.1.50:37123 appear.'])
    addr = ask('Pairing address:port shown on the TV')
    code = ask('6-digit code')
    rc, out = adb.run('pair', addr, code, serial=False, timeout=30)
    if 'Successfully paired' not in out:
        warn('Pairing failed: %s' % out.strip()[:200])
        return False
    ok('Paired')
    say('Now read "IP address & Port" on the "Wireless debugging" screen (e.g. 192.168.1.50:41235).')
    target = ask('IP address and port')
    return adb_connect(adb, target)


def step_connect(adb, n=4, total=TOTAL):
    step(n, total, 'Connecting the PC to the TV')
    # devices already attached (USB, or a previous connect)
    rc, out = adb.run('devices', '-l', serial=False)
    ready = [ln.split()[0] for ln in out.splitlines()[1:] if ln.strip() and ln.split()[1:2] == ['device']]
    for dev in ready:
        adb.serial = dev
        model = adb.sh('getprop ro.product.model 2>/dev/null') or ('Fire TV (Vega OS)' if is_vega(adb) else dev)
        if yes('Found "%s" (%s). Is this the right TV?' % (model, dev)):
            return
    adb.serial = None

    while True:
        say('  Looking for the TV on the local network (a few seconds)…')
        found = scan_lan()
        names = device_names(found)
        options = []
        for ip in found:
            options.append(ip + ':5555')
        if options:
            say('  Devices with debugging on:')
            for i, ip in enumerate(found, 1):
                say('    %d) %s' % (i, device_label(ip, names)))
        else:
            warn('Could not find the TV automatically.')
        say('    M) I will type the TV\'s IP address')
        say('    W) The TV only has "Wireless debugging" with a pairing code')
        say('    R) Search again')
        c = ask('Choice', '1' if len(options) == 1 else '').strip().lower()
        if c == 'r' or not c:
            continue
        if c == 'w':
            if pair_flow(adb):
                break
            continue
        if c == 'm':
            ip = ask('TV IP address (e.g. 192.168.1.50)')
            target = ip if ':' in ip else ip + ':5555'
        elif c.isdigit() and 1 <= int(c) <= len(options):
            target = options[int(c) - 1]
        else:
            continue
        say('  Connecting to %s …' % target)
        if adb_connect(adb, target):
            break
        warn('Connection failed. Check that debugging is on and the IP address is right;')
        warn('if you denied the prompt on the TV, turn "USB debugging" off and on again, then retry.')
    ok('Connected to %s' % adb.serial)


def locate_kodi(adb):
    """Set adb.home to the folder where Kodi keeps its data on this device. Returns False if that
    folder is closed to adb, so that Kodi has to be moved (open_kodi_data)."""
    adb.home = KODI_HOME
    m = re.search(r'^\s*xbmc\.data\s*[=:]\s*(\S.*?)\s*$', adb.sh('cat %s 2>/dev/null' % KODI_ENV), re.M)
    if m:
        adb.home = m.group(1).rstrip('/') + '/.kodi'
    return not home_denied(adb)


def home_denied(adb):
    """True if adb may not read or write Kodi's data folder. A folder that does not exist yet is fine."""
    if adb.home == KODI_HOME:
        dirs = [KODI_HOME.rsplit('/files/', 1)[0], KODI_HOME]
    else:
        dirs = [adb.home]
    probe = adb.home + '/.bingie_probe'
    out = adb.sh('for d in %s; do ls "$d" 2>&1 >/dev/null; done; '
                 'if [ -d "%s" ]; then touch "%s" 2>&1 && rm -f "%s" 2>&1; fi'
                 % (' '.join('"%s"' % d for d in dirs), adb.home, probe, probe))
    return 'permission denied' in out.lower() or 'not permitted' in out.lower()


def grant_storage(adb):
    """Let Kodi use the shared storage without asking on the TV."""
    for perm in ('READ_EXTERNAL_STORAGE', 'WRITE_EXTERNAL_STORAGE'):
        adb.sh('pm grant %s android.permission.%s 2>/dev/null' % (KODI_PKG, perm))
    if adb.home != KODI_HOME and adb.sdk() >= 30:    # "All files access", for a folder outside Android/data
        adb.sh('appops set %s MANAGE_EXTERNAL_STORAGE allow' % KODI_PKG)


def open_kodi_data(adb):
    """Make sure adb can work in Kodi's data folder (Kodi must be installed). Where Android keeps adb
    out of Android/data, Kodi is told to use KODI_OPEN_DATA; its old folder is left as it is."""
    if locate_kodi(adb):
        if adb.home != KODI_HOME:
            grant_storage(adb)                      # lost if Kodi was uninstalled in the meantime
        return
    if adb.home != KODI_HOME:
        raise Stop('Kodi keeps its data in %s (set in %s), but this PC may not write there.'
                   % (adb.home[:-len('/.kodi')], KODI_ENV))
    say('  This device does not let the PC into Android/data: Kodi will keep its data in %s.' % KODI_OPEN_DATA)
    stop_kodi(adb)
    adb.sh('mkdir -p %s && touch %s/.nomedia' % (KODI_OPEN_DATA, KODI_OPEN_DATA), check=True)
    edit_remote(adb, KODI_ENV, lambda t: t + ('\n' if t and not t.endswith('\n') else '')
                + 'xbmc.data=%s\n' % KODI_OPEN_DATA)
    if not locate_kodi(adb) or adb.home == KODI_HOME:
        raise Stop('This device does not let the PC write to Kodi\'s data, not even in %s.' % KODI_OPEN_DATA)
    grant_storage(adb)
    ok('Kodi\'s data folder: %s' % KODI_OPEN_DATA)


def step_device(adb, update=False):
    if is_vega(adb):
        return vega_device(adb)
    info = {
        'brand': adb.sh('getprop ro.product.manufacturer'),
        'model': adb.sh('getprop ro.product.model'),
        'android': adb.sh('getprop ro.build.version.release'),
        'abis': (adb.sh('getprop ro.product.cpu.abilist') or adb.sh('getprop ro.product.cpu.abi')).split(','),
    }
    say('  TV: %s %s, Android %s, CPU %s' % (info['brand'], info['model'], info['android'], ','.join(info['abis'])))
    # Kodi's arm64 build only on a 64-bit userspace (abilist starts with arm64)
    if info['abis'] and info['abis'][0] == 'arm64-v8a':
        info['abi'] = 'arm64-v8a'
    elif 'armeabi-v7a' in info['abis']:
        info['abi'] = 'armeabi-v7a'
    else:
        info['abi'] = None
    df = adb.sh('df -k /sdcard | tail -1').split()
    try:
        info['free_mb'] = int(df[3]) // 1024
        say('  Free space: %d MB' % info['free_mb'])
    except (IndexError, ValueError):
        info['free_mb'] = None
    need = UPDATE_MB if update else NEED_MB
    if info['free_mb'] is not None and info['free_mb'] < need:
        raise Stop('The TV has only %d MB free: at least %d MB are needed.\n'
                   'Free up space (uninstall unused apps) and run the installer again.' % (info['free_mb'], need))
    info['data_closed'] = not locate_kodi(adb)
    return info


def kodi_version(adb):
    out = adb.sh('dumpsys package %s | grep versionName' % KODI_PKG)
    m = re.search(r'versionName=(\S+)', out)
    return m.group(1) if m else None


def step_kodi(adb, dev):
    step(5, TOTAL, 'Kodi')
    have = kodi_version(adb)
    if have and dev['data_closed']:
        warn('This device does not let the PC read Kodi\'s current data.')
        say('  Kodi can keep its data in another folder (%s), but there it starts from scratch:' % KODI_OPEN_DATA)
        say('  its current settings and add-ons stay in the old folder, unused, and cannot be backed up.')
        if not yes('Continue?', False):
            raise Stop('Installation cancelled. Nothing has been changed on the TV.')
    if have and vtuple(have) >= KODI_MIN:
        ok('Kodi %s is already installed' % have)
        return False
    if have:
        say('  The TV has Kodi %s: this setup needs Kodi 21 or newer.' % have)
        if not yes('Update Kodi to %s? (settings and add-ons are kept)' % KODI_VERSION):
            raise Stop('Kodi 21 or newer is needed. Installation cancelled.')
    return install_kodi(adb, dev)


def install_kodi(adb, dev):
    """Download the official APK for the TV's processor and install it (keeps Kodi's data)."""
    if not dev['abi']:
        raise Stop('This TV has a processor that Kodi for Android does not support (%s).' % ','.join(dev['abis']))
    url = APK[dev['abi']]
    sha = fetch_text(url + '.sha256').split()[0].strip().lower()
    apk = download(url, os.path.join(DL, os.path.basename(url)), 'Kodi %s (%s)' % (KODI_VERSION, dev['abi']), sha256=sha)
    say('  Installing Kodi on the TV (1-3 minutes)…')
    say('  If the TV shows a security warning (Play Protect), choose "Install anyway".', 'y')
    rc, out = adb.run('install', '-r', apk, timeout=900)
    if 'Success' not in out:
        hint = ''
        if 'UPDATE_INCOMPATIBLE' in out:
            hint = ('\nThe Kodi already installed has a different signature (e.g. from another store). '
                    'Uninstall it from the TV (its settings will be lost) and run the installer again.')
        raise Stop('Kodi installation failed:\n%s%s' % (out.strip()[-400:], hint))
    ok('Kodi %s installed' % (kodi_version(adb) or KODI_VERSION))
    return True


def addons_db(adb):
    dbs = [n for n in adb.listdir('%s/userdata/Database' % adb.home) if re.match(r'^Addons\d+\.db$', n)]
    return max(dbs, key=lambda n: int(re.findall(r'\d+', n)[0])) if dbs else None


def stop_kodi(adb):
    if isinstance(adb, LocalKodi):
        return adb.stop()
    adb.sh('am force-stop %s' % KODI_PKG)
    time.sleep(2)


def start_kodi(adb):
    if isinstance(adb, LocalKodi):
        return adb.start()
    out = adb.sh('am start -n %s/.Splash' % KODI_PKG)
    if 'Error' in out:
        adb.sh('monkey -p %s -c android.intent.category.LEANBACK_LAUNCHER 1' % KODI_PKG)


def kodi_log(adb):
    if isinstance(adb, LocalKodi):
        return adb.read_log()
    return adb.sh('cat %s/temp/kodi.log 2>/dev/null' % adb.home, timeout=30)


def step_first_run(adb):
    """Kodi creates its folders and add-on database on its first start."""
    open_kodi_data(adb)
    if addons_db(adb):
        return
    say('  Starting Kodi once, so it creates its folders…')
    grant_storage(adb)
    start_kodi(adb)
    say('  If Kodi asks for a permission on the TV, press "Allow".', 'y')
    t0 = time.time()
    while time.time() - t0 < 300 and not addons_db(adb):
        time.sleep(4)
        if adb.home == KODI_HOME and home_denied(adb):   # only visible once Kodi has made its folder
            open_kodi_data(adb)
            start_kodi(adb)
            t0 = time.time()
    if not addons_db(adb):
        raise Stop('Kodi did not finish its first start. Open it on the TV, wait for its home screen,\n'
                   'then run this installer again.')
    time.sleep(20)                                   # let Kodi finish its start-up and database writes
    stop_kodi(adb)
    ok('Kodi first start completed')


def step_backup(adb, dev, fresh):
    step(6, TOTAL, 'Backing up Kodi settings')
    if fresh:
        ok('Kodi was just installed: nothing to back up')
        return None
    if dev['data_closed']:
        ok('Kodi starts from scratch in its new folder: nothing to back up')
        return None
    if not yes('Save a copy of the current Kodi settings to this PC? (recommended)'):
        return None
    return make_backup(adb, dev)


def make_backup(adb, dev):
    """Copy Kodi's userdata (without thumbnails) from the TV into data/backup/<model>-<date>."""
    stop_kodi(adb)
    name = '%s-%s' % (re.sub(r'[^A-Za-z0-9]+', '_', dev['model']) or 'TV', datetime.datetime.now().strftime('%Y%m%d-%H%M'))
    dest = os.path.join(WORK, 'backup', name)
    os.makedirs(dest, exist_ok=True)
    tarpath = os.path.join(dest, 'userdata.tar')
    say('  Copying the settings (without thumbnails)…')
    rc, data = adb.run('exec-out', 'cd %s && tar -cf - --exclude=Thumbnails userdata' % adb.home,
                       timeout=900, binary=True)
    good = False
    if rc == 0 and len(data) > 10240:
        with open(tarpath, 'wb') as f:
            f.write(data)
        try:
            with tarfile.open(tarpath) as t:
                good = any(m.name.endswith('guisettings.xml') or '/Database/' in m.name for m in t.getmembers())
        except tarfile.TarError:
            good = False
    if not good:
        say('  Fast method not available, copying file by file (slower)…')
        if os.path.exists(tarpath):
            os.remove(tarpath)
        if not adb.pull(adb.home + '/userdata', dest, timeout=1800):
            raise Stop('Backup failed. Nothing has been changed on the TV.')
    with open(os.path.join(dest, 'info.json'), 'w') as f:
        json.dump({'device': dev, 'date': datetime.datetime.now().isoformat(), 'kodi': kodi_version(adb)}, f, indent=1)
    ok('Backup saved in: %s' % dest)
    return dest


def device_addon_versions(adb):
    if isinstance(adb, LocalKodi):
        return adb.addon_versions()
    out = adb.sh('cd %s/addons 2>/dev/null && for f in */addon.xml; do echo "@@$f"; head -c 1500 "$f"; echo; done'
                 % adb.home, timeout=60)
    vers = {}
    for chunk in out.split('@@')[1:]:
        aid = chunk.split('/', 1)[0]
        m = re.search(r'<addon\b[^>]*?\bversion="([^"]+)"', chunk, re.S)
        if m:
            vers[aid] = m.group(1)
    return vers


def find_kit_zip(folder):
    zips = sorted([f for f in os.listdir(folder) if f.startswith(KIT + '-') and f.endswith('.zip')],
                  key=lambda f: vtuple(f[len(KIT) + 1:-4])) if os.path.isdir(folder) else []
    return os.path.join(folder, zips[-1]) if zips else None


def kit_zip():
    z = find_kit_zip(KIT_DIR)
    if z:
        return z
    if not IN_REPO:
        raise Stop('The kit is missing (%s/%s-*.zip). The installer package is incomplete.' % (KIT_DIR, KIT))
    # run from the git repository: build the kit for the current source version
    with open(os.path.join(REPO_KIT, 'src', KIT, 'addon.xml'), encoding='utf-8') as f:
        want = re.search(r'id="%s"[^>]*version="([^"]+)"' % re.escape(KIT), f.read()).group(1)
    z = os.path.join(REPO_KIT, 'dist', '%s-%s.zip' % (KIT, want))
    if not os.path.exists(z):
        say('  Preparing the Bingie kit (first time only: downloads about 100 MB, a few minutes)…')
        p = subprocess.run([sys.executable, '-I', os.path.join(REPO_KIT, 'build_kit.py')],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **NOWIN)
        log(p.stdout.decode('utf-8', 'replace'))
        if p.returncode != 0 or not os.path.exists(z):
            raise Stop('Preparing the kit failed (details in the log). Check the connection and try again.')
        ok('Bingie kit %s ready' % want)
    return z


def check_update(adb, dev=None):
    """What an update would start from: {'kit': version on the device, 'new': version in this program,
    'chosen': its channels, 'kodi': version}. Stops if there is no Bingie of ours to update."""
    here = isinstance(adb, LocalKodi)
    where = 'in Kodi on this computer' if here else 'on this TV'
    new = kit_zip_version(kit_zip())
    if dev and dev.get('vega'):
        if not dev['kodi']:
            raise Stop('Kodi with Bingie is not installed on this Fire TV: choose "Install" instead.')
        return {'kit': None, 'new': new, 'chosen': None, 'kodi': dev['kodi']}   # the PC cannot read them there
    if dev and dev.get('data_closed'):
        raise Stop('This TV does not let the PC read Kodi\'s data, so it cannot be updated: choose "Install" instead.')
    kodi = adb.version() if here else kodi_version(adb)
    kit = device_addon_versions(adb).get(KIT) if (kodi or here) else None
    if not kit:
        raise Stop('Bingie was not installed with this program %s: choose "Install" instead.' % where)
    if vtuple(kit) > vtuple(new):
        raise Stop('Bingie %s has version %s, newer than this program (%s).\n'
                   'Download the latest Bingie TV Setup and run it again.' % (where, kit, new))
    return {'kit': kit, 'new': new, 'chosen': read_choice(adb)[0], 'kodi': kodi}


def kit_zip_version(zpath):
    """'1.3.0' from .../service.bingie.s4me-1.3.0.zip"""
    return os.path.basename(zpath)[len(KIT) + 1:-4]


def read_text(adb, remote):
    """A text file of Kodi's, '' if it is not there."""
    tmp = tempfile.mkdtemp(dir=WORK)
    try:
        local = os.path.join(tmp, 'file')
        if adb.exists(remote) and adb.pull(remote, local):
            with open(local, encoding='utf-8', errors='replace') as f:
                return f.read()
        return ''
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def read_choice(adb):
    """(channels, little memory) chosen at the last installation."""
    presets = kit_presets()
    path = '%s/userdata/addon_data/%s/sources.json' % (adb.home, KIT)
    if not adb.exists(path):                          # the kit then uses the default channels too
        return [s for s in presets['default'] if s in presets['sources']], False
    try:
        cfg = json.loads(read_text(adb, path))
        return [s for s in cfg['sources'] if s in presets['sources']], bool(cfg.get('light'))
    except (ValueError, KeyError, TypeError):
        raise Stop('The channels chosen earlier could not be read. Nothing has been changed: try again,\n'
                   'or choose "Install" to pick the channels again.')


def update_kodi(adb, dev):
    """Bring an older Kodi on the TV to KODI_VERSION, keeping its data. A Kodi 21 that cannot be
    updated (e.g. from a store that signs it differently) is still good enough."""
    have = kodi_version(adb)
    if vtuple(have) >= vtuple(KODI_VERSION):
        ok('Kodi %s is up to date' % have)
        return
    if dev.get('free_mb') is not None and dev['free_mb'] < NEED_MB and vtuple(have) >= KODI_MIN:
        say('  Kodi stays at %s: not enough free space on the TV for its update.' % have)
        return
    try:
        install_kodi(adb, dev)
    except Stop as e:
        if vtuple(have) < KODI_MIN:
            raise
        log('Kodi not updated: %s' % e)
        say('  Kodi could not be updated: it stays at %s, which works too.' % have)


def prepare_stage(have):
    """Unpack the kit, its bundled add-ons and (if needed) Stream4Me into a staging folder."""
    stage = os.path.join(WORK, 'stage')
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    safe_extract(kit_zip(), stage)
    payload = os.path.join(stage, KIT, 'resources', 'payload')
    with open(os.path.join(payload, 'manifest.json')) as f:
        manifest = json.load(f)
    todo = []                                        # (id, version) to push, dependency order
    for a in manifest['addons']:
        if not ID_RE.match(a['id']):
            raise Stop('Invalid kit: %s' % a['id'])
        if a['id'] in have and vtuple(have[a['id']]) >= vtuple(a['version']):
            continue
        safe_extract(os.path.join(payload, 'addons', a['zip']), stage)
        todo.append((a['id'], a['version']))
    if S4ME not in have:
        cached = os.path.join(DL, 's4me-stable.zip')
        if os.path.exists(cached) and time.time() - os.path.getmtime(cached) > 12 * 3600:
            os.remove(cached)                       # always install a recent Stream4Me
        z = download(S4ME_URL, cached, 'Stream4Me')
        safe_extract(z, stage, rename_top=S4ME)
        write_s4me_commit(z, os.path.join(stage, S4ME))
        shutil.copy(os.path.join(payload, 'bingie_s4me.py'), os.path.join(stage, S4ME, 'channels', 'bingie_s4me.py'))
        shutil.copy(os.path.join(payload, 'sources.json'), os.path.join(stage, S4ME, 'channels', 'bingie_sources.json'))
        todo.append((S4ME, 'stable'))
    else:
        ok('Stream4Me %s is already installed' % have[S4ME])
    todo.append((KIT, manifest['version']))
    return stage, payload, manifest, todo


def set_setting(text, sid, value):
    """Set one <setting id=...> in a Kodi guisettings.xml text (created if empty)."""
    line = '<setting id="%s">%s</setting>' % (sid, value)
    if not (text and '<settings' in text):
        text = '<settings version="2">\n</settings>\n'
    pat = r'<setting id="%s"[^>]*?(/>|>[^<]*</setting>)' % re.escape(sid)
    if re.search(pat, text):
        return re.sub(pat, lambda m: line, text, count=1)
    return re.sub(r'(<settings[^>]*>)', lambda m: m.group(1) + '\n    ' + line, text, count=1)


def add_file_source(text, name, url):
    """Add a File manager source to a Kodi sources.xml text (created if empty)."""
    if text and url in text:
        return text
    if not (text and '<sources' in text):
        text = ('<sources>\n    <programs>\n        <default pathversion="1"></default>\n    </programs>\n'
                '    <video>\n        <default pathversion="1"></default>\n    </video>\n'
                '    <music>\n        <default pathversion="1"></default>\n    </music>\n'
                '    <pictures>\n        <default pathversion="1"></default>\n    </pictures>\n'
                '    <files>\n        <default pathversion="1"></default>\n    </files>\n'
                '    <games>\n        <default pathversion="1"></default>\n    </games>\n</sources>\n')
    src = ('\n        <source>\n            <name>%s</name>\n            <path pathversion="1">%s</path>\n'
           '            <allowsharing>true</allowsharing>\n        </source>' % (name, url))
    if re.search(r'<files\s*/>', text):
        return re.sub(r'<files\s*/>', lambda m: '<files>%s\n    </files>' % src, text, count=1)
    if '<files>' in text:
        return text.replace('<files>', '<files>' + src, 1)
    return text.replace('</sources>', '    <files>%s\n    </files>\n</sources>' % src, 1)


def edit_remote(adb, remote, fn):
    """Pull a text file from the TV (if any), transform it with fn(text), push it back."""
    tmp = tempfile.mkdtemp(dir=WORK)
    local = os.path.join(tmp, os.path.basename(remote))
    text = ''
    if adb.exists(remote) and adb.pull(remote, local):
        with open(local, encoding='utf-8', errors='replace') as f:
            text = f.read()
    new = fn(text)
    if new != text:
        with open(local, 'w', encoding='utf-8') as f:
            f.write(new)
        adb.push(local, remote)
    shutil.rmtree(tmp, ignore_errors=True)


def ram_mb(adb):
    """Total memory of the TV in MB, or None if it cannot be read."""
    if isinstance(adb, LocalKodi):
        return None                       # a computer: plenty of memory
    m = re.search(r'MemTotal:\s*(\d+)\s*kB', adb.sh('cat /proc/meminfo'))
    return int(m.group(1)) // 1024 if m else None


def push_if_missing(adb, local, remote):
    if adb.exists(remote):
        return False
    adb.mkdir(remote.rsplit('/', 1)[0])
    adb.push(local, remote)
    return True


def enable_in_db(adb, ids):
    """Kodi registers add-ons copied by hand as disabled: pre-register them enabled
    while Kodi is stopped (Kodi keeps rows whose add-on folder exists)."""
    db = addons_db(adb)
    if not db:
        raise Stop('Kodi\'s add-on database was not found.')
    rdir = '%s/userdata/Database' % adb.home
    tmp = tempfile.mkdtemp(dir=WORK)
    local = os.path.join(tmp, db)
    if not adb.pull('%s/%s' % (rdir, db), local):
        raise Stop('Cannot read Kodi\'s add-on database.')
    for ext in ('-journal', '-wal'):               # a leftover journal is replayed by sqlite on open
        if adb.exists('%s/%s%s' % (rdir, db, ext)):
            adb.pull('%s/%s%s' % (rdir, db, ext), local + ext)
    con = sqlite3.connect(local)
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cols = {r[1] for r in con.execute('PRAGMA table_info(installed)')}
    for aid in ids:
        if con.execute('SELECT 1 FROM installed WHERE addonID=?', (aid,)).fetchone():
            sql = 'UPDATE installed SET enabled=1%s WHERE addonID=?' % (', disabledReason=0' if 'disabledReason' in cols else '')
            con.execute(sql, (aid,))
        else:
            con.execute('INSERT INTO installed(addonID, enabled, installDate) VALUES(?,1,?)', (aid, now))
    con.commit()
    if con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise Stop('Kodi\'s add-on database looks damaged: not changing it.')
    con.close()
    for ext in ('-journal', '-wal', '-shm'):
        adb.rm('%s/%s%s' % (rdir, db, ext))
    adb.push(local, '%s/%s' % (rdir, db))
    shutil.rmtree(tmp, ignore_errors=True)


def step_install(adb, chosen, update=False):
    """Copy the add-ons and set Kodi up. update: keep the channels chosen before (chosen is not used),
    the menus the user has edited and everything else that is already set."""
    step(7, TOTAL, 'Updating Bingie' if update else 'Installing Bingie + Stream4Me')
    stop_kodi(adb)
    have = device_addon_versions(adb)
    had_bingie = SKIN in have
    say('  Preparing the files…')
    stage, payload, manifest, todo = prepare_stage(have)
    ids = [a['id'] for a in manifest['addons']] + [S4ME, KIT]

    say('  Copying %d add-ons to Kodi:' % len(todo))
    for i, (aid, ver) in enumerate(todo, 1):
        UI.progress((i - 1) / len(todo), '[%d/%d] %s' % (i, len(todo), aid))
        adb.rm('%s/addons/%s' % (adb.home, aid))
        adb.push(os.path.join(stage, aid), '%s/addons/' % adb.home)
        if not adb.exists('%s/addons/%s/addon.xml' % (adb.home, aid)):
            UI.progress_done()
            raise Stop('Copying %s failed.' % aid)
        log('pushed %s %s' % (aid, ver))
    UI.progress(1, '%d add-ons copied' % len(todo))
    UI.progress_done()
    ok('Add-ons copied')

    # our Stream4Me module, also into an S4Me that was already there
    chdir = '%s/addons/%s/channels' % (adb.home, S4ME)
    adb.push(os.path.join(payload, 'bingie_s4me.py'), chdir + '/bingie_s4me.py')
    adb.push(os.path.join(payload, 'sources.json'), chdir + '/bingie_sources.json')
    adb.rm(chdir + '/bingie_sc.py')              # the earlier StreamingCommunity-only module

    ram = ram_mb(adb)
    light = ram is not None and ram < LOW_RAM_MB
    if update:
        chosen, light = read_choice(adb)
    log('memory: %s MB, light mode: %s' % (ram, light))

    # chosen sources, for the kit's service (it rebuilds the menus when they change)
    tmp = tempfile.mkdtemp(dir=WORK)
    cfg = os.path.join(tmp, 'sources.json')
    with open(cfg, 'w') as f:
        json.dump({'sources': chosen, 'light': light}, f)
    kitdata = '%s/userdata/addon_data/%s' % (adb.home, KIT)
    adb.mkdir(kitdata)
    if not update:
        adb.push(cfg, kitdata + '/sources.json')

    # Skin Shortcuts menus, written now so Bingie's first start already uses them
    ssc = '%s/userdata/addon_data/script.skinshortcuts' % adb.home
    adb.mkdir(ssc)
    for fn, text in sorted(build_menus(stage, payload, chosen, light).items()):
        if update:
            old = read_text(adb, '%s/%s' % (ssc, fn))
            if old and not kit_module(stage, 'bingie_menus').ours(old):
                say('  Menu changed by you, kept: %s' % fn)
                continue
        path = os.path.join(tmp, fn)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        adb.push(path, ssc + '/')
    adb.rm('%s/%s.hash' % (ssc, SKIN))
    shutil.rmtree(tmp, ignore_errors=True)
    ok('Menus written for: %s' % ', '.join(source_names(payload, chosen)))

    # Bingie's first-run wizard: marked as done, unless the user already went through it
    skin = kit_module(stage, 'bingie_skin')
    skipped = []

    def skip_wizard(text):
        new = skin.skip_wizard(text)
        if new != text:
            skipped.append(True)
        return new
    skindata = '%s/userdata/addon_data/%s' % (adb.home, SKIN)
    adb.mkdir(skindata)
    edit_remote(adb, skindata + '/settings.xml', skip_wizard)
    if skipped:
        ok('Bingie\'s first-run questions answered')

    # Kodi settings: unknown sources on; skin only on a first
    # install, so a user who later picks another skin keeps it
    def gui(text):
        text = set_setting(text, 'addons.unknownsources', 'true')
        if skipped:                                # what the wizard would have set
            for sid, value in skin.kodi_options(tv=not isinstance(adb, LocalKodi)).items():
                text = set_setting(text, sid, 'true' if value else 'false')
        if light and not had_bingie:
            # no button sounds and no RSS ticker: both stay loaded in memory
            text = set_setting(text, 'lookandfeel.soundskin', '')
            text = set_setting(text, 'lookandfeel.enablerssfeeds', 'false')
            # draw the menus at 720p and scale them up: less than half the pixels of 1080p
            # (videos still play at full resolution)
            text = set_setting(text, 'videoscreen.limitgui', '720')
        return set_setting(text, 'lookandfeel.skin', SKIN) if not had_bingie else text
    edit_remote(adb, '%s/userdata/guisettings.xml' % adb.home, gui)
    ok('Unknown sources allowed' + ('' if had_bingie else ', Bingie set as the skin'))

    # little memory: smaller posters and backgrounds (never over the user's own advancedsettings.xml)
    # nor on an update: the user may have deleted it to go back to full size
    if light and not update and push_if_missing(adb, os.path.join(TEMPLATES, 'advancedsettings_light.xml'),
                                 '%s/userdata/advancedsettings.xml' % adb.home):
        ok('The TV has %d MB of memory: Kodi set up to use less of it' % ram)

    # Stream4Me repository as a File manager source (to reinstall / update S4Me from Kodi)
    edit_remote(adb, '%s/userdata/sources.xml' % adb.home, lambda t: add_file_source(t, *S4ME_REPO))
    ok('Source "%s" added (%s)' % S4ME_REPO)

    # default Stream4Me settings; never over a configuration the user already has
    s4d = '%s/userdata/addon_data/%s' % (adb.home, S4ME)
    adb.mkdir(s4d + '/settings_channels')   # else Stream4Me's first start logs "ERROR saving file"
    if push_if_missing(adb, os.path.join(TEMPLATES, 's4me_settings.xml'), s4d + '/settings.xml'):
        ok('Stream4Me configured')
    else:
        ok('Stream4Me: existing settings kept')
    if 'streamingcommunity' in chosen:
        push_if_missing(adb, os.path.join(TEMPLATES, 'streamingcommunity_data.json'),
                        s4d + '/settings_channels/streamingcommunity_data.json')

    enable_in_db(adb, ids)
    ok('Add-ons enabled in Kodi')
    shutil.rmtree(stage, ignore_errors=True)
    return manifest['version']


def step_start(adb, kit_version):
    step(8, TOTAL, 'Starting Kodi and checking')
    adb.rm(adb.logfile if isinstance(adb, LocalKodi) else '%s/temp/kodi.log' % adb.home)
    start_kodi(adb)
    say('  Kodi is starting%s. Bingie\'s first start can take 1-2 minutes…'
        % ('' if isinstance(adb, LocalKodi) else ' on the TV'))
    t0, seen, done = time.time(), set(), False
    while time.time() - t0 < 360:
        time.sleep(5)
        lines = [ln for ln in kodi_log(adb).splitlines() if '[%s]' % KIT in ln]
        for ln in lines:
            msg = ln.split('[%s]' % KIT, 1)[1].strip()
            if msg not in seen:
                seen.add(msg)
                say('    · ' + msg)
        joined = '\n'.join(lines)
        if 'Traceback' in joined:
            warn('The kit reported an error (details in %s).' % LOG)
            log(kodi_log(adb))
            break
        if re.search(r'setup %s done' % re.escape(kit_version), joined) or \
           ('done, exiting' in joined and 'setup' not in joined):
            done = True
            break
    if not done:
        log(kodi_log(adb))
    return done


def finale(done, backup, names, here=False, update=False):
    print()
    say('═' * 64, 'c')
    if done:
        say(' DONE! Bingie is %s.' % ('updated' if update else 'installed, with Stream4Me'), 'g')
    else:
        say(' Everything was copied, but Kodi\'s log did not show the final confirmation.', 'y')
        say(' Usually closing and reopening Kodi%s is enough.' % ('' if here else ' on the TV'), 'y')
    say('═' * 64, 'c')
    bullets([
        'Bingie is ready to use%s.' % (' in Kodi' if here else ' on the TV'),
    ] + ([
        'Your channels, "Continue watching", watchlist and settings are as they were.',
    ] if update else [
        'Home has rows from: %s.' % ', '.join(names) if names else
        'Home has rows from the channels Kodi already had (the default ones on a first install).',
        '  "Continue watching" appears after the first movie or episode.',
        'The side menu has an entry for each of them, and search shows their results.',
        'To change the channels later, run the installer again.',
    ]))
    if backup:
        say('Backup of the old settings: %s' % backup)
        say('  (to go back, run the installer again and choose "Restore a backup")')
    say('Detailed log: %s' % LOG)
    if not here:
        say('For safety you can now turn "USB debugging" off on the TV.')


# ------------------------------------------------------------------ restore

def list_backups():
    bdir = os.path.join(WORK, 'backup')
    return [os.path.join(bdir, n) for n in sorted(os.listdir(bdir))] if os.path.isdir(bdir) else []


def restore(adb):
    step(2, 3, 'Choosing the backup to restore')
    bdir = os.path.join(WORK, 'backup')
    items = [os.path.basename(b) for b in list_backups()]
    if not items:
        raise Stop('There are no backups in %s.' % bdir)
    for i, n in enumerate(items, 1):
        say('  %d) %s' % (i, n))
    c = ask('Which backup should I restore?', str(len(items)))
    if not (c.isdigit() and 1 <= int(c) <= len(items)):
        raise Stop('Invalid choice.')
    src = os.path.join(bdir, items[int(c) - 1])
    step_connect(adb, 3, 3)
    if not yes('The current Kodi settings on the TV will be replaced by the backup. Continue?', False):
        raise Stop('Restore cancelled.')
    restore_backup(adb, src)


def restore_backup(adb, src):
    """Put a backup folder made by make_backup() back on the TV and restart Kodi."""
    if is_vega(adb):
        raise Stop('On a Fire TV with Vega OS, Kodi\'s settings cannot be reached from the PC, '
                   'so backups cannot be restored there.')
    if not kodi_version(adb):
        raise Stop('Kodi is not installed on this TV. Install it first, then restore the backup.')
    open_kodi_data(adb)
    stop_kodi(adb)
    tmp = tempfile.mkdtemp(dir=WORK)
    tarpath = os.path.join(src, 'userdata.tar')
    if os.path.exists(tarpath):
        with tarfile.open(tarpath) as t:
            for m in t.getmembers():
                if m.name.startswith('/') or '..' in m.name.split('/') or not (m.isfile() or m.isdir()):
                    raise Stop('Invalid backup: %s' % m.name)
            t.extractall(tmp)
        local = os.path.join(tmp, 'userdata')
    else:
        local = os.path.join(src, 'userdata')
    if not os.path.isdir(local):
        raise Stop('The backup does not contain the userdata folder.')
    db = '%s/userdata/Database' % adb.home
    adb.sh('rm -f %s/Addons*.db-journal' % db)
    say('  Copying the backup to the TV…')
    adb.push(local, adb.home + '/', timeout=1800)
    shutil.rmtree(tmp, ignore_errors=True)
    start_kodi(adb)
    ok('Backup restored and Kodi restarted.')

# ------------------------------------------------------------------ Vega OS

def is_vega(adb):
    """Vega OS (Fire TV Stick 4K Select and later): Linux, apps installed with vpm, no getprop."""
    return adb.sh('test -x /usr/bin/vpm && echo VEGA || echo NO') == 'VEGA'


def vega_kodi_version(adb):
    """Version of the installed Kodi package (e.g. '1.2.0'), or None."""
    out = adb.sh('vpm info %s --package 2>/dev/null' % VEGA_APP)
    m = re.search(r'version\W+(\d+(?:\.\d+)+)', out, re.I)
    return m.group(1) if m else None


def vega_device(adb):
    arch = adb.sh('uname -m')
    info = {'vega': True, 'brand': 'Amazon', 'model': 'Fire TV (Vega OS)', 'android': None,
            'abis': [arch], 'abi': arch, 'free_mb': None}
    say('  TV: Amazon Fire TV with Vega OS, CPU %s' % arch)
    if not arch.startswith('armv7') and not arch.startswith('armv8l'):
        raise Stop('This Fire TV has a %s processor: the Kodi package is only built for armv7 Vega sticks.' % arch)
    info['kodi'] = vega_kodi_version(adb)
    return info


def vega_package():
    """The Kodi package for Vega OS: next to the installer, in Downloads, or from the latest release."""
    dirs = []
    if FROZEN:
        here = os.path.dirname(os.path.abspath(sys.executable))
        if sys.platform == 'darwin' and here.endswith('.app/Contents/MacOS'):
            here = os.path.dirname(os.path.dirname(os.path.dirname(here)))   # the folder holding the .app
        dirs.append(here)
    if IN_REPO:
        dirs.append(os.path.join(os.path.dirname(APP_DIR), 'dist'))
    dirs += [ROOT, os.path.join(os.path.expanduser('~'), 'Downloads')]
    found = []
    for d in dirs:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        found += [os.path.join(d, n) for n in names if n.startswith('BingieTV-Kodi-Vega') and n.endswith('.vpkg')]
    if found:
        return max(found, key=os.path.getmtime)
    cached = os.path.join(DL, VEGA_PKG)
    if os.path.exists(cached) and time.time() - os.path.getmtime(cached) > 12 * 3600:
        os.remove(cached)                            # look for a newer release
    try:
        return download(VEGA_URL, cached, 'Kodi for Vega OS')
    except Stop:
        raise Stop('Kodi for Vega OS (%s) could not be downloaded.\n\n'
                   'Download it from the Releases page of the installer and put it in your Downloads folder '
                   '(or next to this program), then run Setup again.' % VEGA_PKG)


def vega_stop_kodi(adb):
    # Home first: Kodi then closes its audio output. Ended with it open, it can leave the audio
    # of the whole stick stuck until a restart.
    adb.sh('vmsgr send pkg://%s' % VEGA_HOME)
    time.sleep(3)
    adb.sh('vlcm terminate-app --force --pkg-id %s' % VEGA_APP)
    time.sleep(2)


def vega_channels(srcs, chosen):
    """The chosen channels a Vega stick can have: no Live TV, because Kodi's repository
    has no IPTV Simple Client for Vega OS (nor for any Linux)."""
    return [s for s in chosen if not srcs.get(s, {}).get('live')]


def vega_install(adb, chosen):
    """Install the Kodi package (Bingie + Stream4Me inside). chosen None: an update, the kit there
    keeps its channels."""
    if chosen is not None and not chosen:
        raise Stop('Live TV is not available on a Fire TV with Vega OS.\n'
                   'Run Setup again and choose at least one other channel.')
    pkg = vega_package()
    log('vega package %s' % pkg)
    size_mb = os.path.getsize(pkg) // 2 ** 20

    df = adb.sh('df -k /tmp | tail -1').split()
    try:
        free = int(df[3]) // 1024
    except (IndexError, ValueError):
        free = None
    if free is not None and free < size_mb + 20:
        raise Stop('The Fire TV has only %d MB of temporary space free, %d MB are needed.\n'
                   'Restart the Fire TV and run Setup again.' % (free, size_mb + 20))
    remote = '/tmp/' + VEGA_PKG
    say('  Copying Kodi to the Fire TV (%d MB)…' % size_mb)
    UI.progress(None, 'Copying %d MB' % size_mb)
    try:
        adb.push(pkg, remote, timeout=1800)
    finally:
        UI.progress_done()
    try:
        # the package version always is manifest.toml's: compare the packages' checksums
        new = re.findall(r'[0-9a-f]{64,}', adb.sh('vpm print %s --checksum 2>/dev/null' % remote).lower())
        have = re.findall(r'sha384:\s*([0-9a-f]{64,})', adb.sh('vpm info %s --package 2>/dev/null' % VEGA_APP).lower())
        log('vega kodi installed=%s package=%s' % (have, new))
        if new and have and new[0] == have[0]:
            ok('This Kodi package is already installed')
            vega_stop_kodi(adb)
            return False
        vega_stop_kodi(adb)
        say('  Installing Kodi on the Fire TV (1-2 minutes)…')
        rc, out = adb.run('shell', 'vpm install %s' % remote, timeout=900)
        if rc != 0 or re.search(r'fail|error', out, re.I):
            raise Stop('Installing Kodi on the Fire TV failed:\n%s' % out.strip()[-400:])
    finally:
        adb.sh('rm -f %s' % remote)
    ok('Kodi installed (%s)' % (vega_kodi_version(adb) or 'Vega OS'))
    return True


class ChoiceServer:
    """Serves the chosen channels to the kit in Kodi while it starts.

    On Vega OS the PC cannot write into Kodi's folders and every app has its own /tmp,
    so the kit asks http://127.0.0.1:VEGA_PORT/sources.json, which adb reverse maps to this PC.
    chosen None (an update): no channels are offered, so the kit keeps the ones it has.
    The kit also tells when it wants Kodi restarted (/restart) and when it has finished (/done)."""

    def __init__(self, adb, chosen, light=False):
        import http.server
        body = json.dumps({'sources': chosen, 'light': light}).encode('utf-8')
        self.sent, self.restart, self.done = (threading.Event() for _ in range(3))
        events = {'/restart': self.restart, '/done': self.done}
        if chosen is not None:
            events['/sources.json'] = self.sent

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                path = self.path.split('?')[0]
                if path not in events:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                log('kit on the Fire TV: %s' % path)
                events[path].set()

            def log_message(self, *a):
                pass

        self.adb, self.srv = adb, None
        try:
            self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', VEGA_PORT), Handler)
        except OSError as e:
            log('choice server failed: %r' % e)
            return
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        rc, out = adb.run('reverse', 'tcp:%d' % VEGA_PORT, 'tcp:%d' % VEGA_PORT)
        if rc != 0:
            log('adb reverse failed: %s' % out.strip())

    def close(self):
        if self.srv:
            self.adb.run('reverse', '--remove', 'tcp:%d' % VEGA_PORT)
            self.srv.shutdown()
            self.srv.server_close()
            self.srv = None


def vega_start(adb, kit_version, chosen):
    """Start Kodi, hand it the chosen channels and follow the kit's lines in the Fire TV's log
    until it has finished. Returns (done, channels_received)."""
    ram = ram_mb(adb)
    light = ram is not None and ram < LOW_RAM_MB
    log('memory: %s MB, light mode: %s' % (ram, light))
    server = ChoiceServer(adb, chosen, light)
    try:
        done, received = _vega_start(adb, kit_version, server)
        if not received and chosen is not None:
            warn('Kodi did not receive the channel choice: it keeps the channels it had '
                 '(the default ones on a first install).')
        return done, received
    finally:
        server.close()


def _vega_start(adb, kit_version, server):
    # only lines from now on: without --since the stream starts with old ones (an earlier "setup … done")
    cmd = [adb.exe, '-s', adb.serial, 'shell', 'loggingctl log -f -S "$(date \'+%Y-%m-%d %H:%M:%S\')"']
    log('$ ' + ' '.join(cmd))
    lines, ended = [], threading.Event()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **NOWIN)
    except OSError as e:
        log('log stream failed: %r' % e)
        proc = None

    def reader():
        for raw in proc.stdout:
            ln = raw.decode('utf-8', 'replace')
            if '[%s]' % KIT in ln:
                lines.append(ln.split('[%s]' % KIT, 1)[1].strip())
        ended.set()
    if proc:
        threading.Thread(target=reader, daemon=True).start()
        time.sleep(1)
    adb.sh('vmsgr send pkg://%s.main' % VEGA_APP)
    say('  Kodi is starting on the Fire TV. The first start can take 1-2 minutes…')
    done, shown, restarted = False, 0, False
    t0 = time.time()
    while time.time() - t0 < 360:
        time.sleep(2)
        for msg in lines[shown:]:
            say('    · ' + msg)
            log('kit: ' + msg)
        shown = len(lines)
        joined = '\n'.join(lines)
        if 'Traceback' in joined:
            warn('The kit reported an error (details in %s).' % LOG)
            break
        if server.done.is_set():
            done = True
            break
        if server.restart.is_set():
            # everything is unpacked: Kodi must start again to read the add-ons' texts
            if not restarted:
                restarted = True
                say('  Restarting Kodi with Bingie…')
                vega_stop_kodi(adb)
                adb.sh('vmsgr send pkg://%s.main' % VEGA_APP)
            continue                                 # then only /done counts, not the log
        if ended.is_set() or not proc:
            if server.srv:
                continue                             # no log, but the kit can still tell
            break
        if re.search(r'setup %s done' % re.escape(kit_version or ''), joined) or \
           (kit_version is None and 'setup ' in joined and ' done' in joined) or \
           ('done, exiting' in joined and 'setup' not in joined):
            if server.restart.wait(8):               # the kit asks for the restart just after this line
                continue
            done = True
            break
    if proc:
        proc.kill()
    joined = '\n'.join(lines)
    received = server.sent.is_set() or 'sources from the PC installer' in joined
    return done, received


# ------------------------------------------------------------------ main

def update_tv(adb):
    """Console: update Kodi, Bingie and the kit on a TV, keeping everything the user has there."""
    step_tv_prepare()
    step_connect(adb)
    dev = step_device(adb, update=True)
    say_update(check_update(adb, dev))
    if dev.get('vega'):
        step(5, TOTAL, 'Kodi with Bingie + Stream4Me (Vega OS)')
        vega_install(adb, None)
        step(8, TOTAL, 'Starting Kodi and checking')
        finale(vega_start(adb, None, None)[0], None, None, update=True)
        return 0
    step(5, TOTAL, 'Kodi')
    update_kodi(adb, dev)
    step_first_run(adb)
    backup = step_backup(adb, dev, False)
    kit_version = step_install(adb, None, update=True)
    finale(step_start(adb, kit_version), backup, None, update=True)
    return 0


def main():
    os.makedirs(WORK, exist_ok=True)
    log('==== start %s, Python %s, %s' % (datetime.datetime.now().isoformat(), sys.version.split()[0], platform.platform()))
    print()
    say('╔' + '═' * 62 + '╗', 'c')
    say('║   Bingie + Stream4Me installer for Android TVs               ║', 'c')
    say('╚' + '═' * 62 + '╝', 'c')
    bullets([
        'This program installs on your TV, from this PC and automatically:',
        '  • Kodi 21 (if missing)  • the Stream4Me source and Stream4Me',
        '  • the Bingie skin, with the channels you choose (RaiPlay, Mediaset Infinity,',
        '    La7, …) as Home rows, side menu, search and "Continue watching".',
        'It guides you step by step. It takes about 10 minutes.',
    ])
    print()
    say('  1) Install on a TV, or change its channels')
    say('  2) Update a TV (keeps channels, "Continue watching", watchlist and settings)')
    say('  3) Restore a backup on a TV')
    say('  4) Install in Kodi on this computer, or change its channels')
    say('  5) Update Kodi on this computer (keeps the same things)')
    say('  6) Quit')
    choice = ask('Choice', '1')
    if choice == '6':
        return 0
    if choice == '5':
        return install_here(None, None, update=True)
    if choice == '4':
        chosen, names = step_sources()
        return install_here(chosen, names)
    adb = step_adb(1, 3 if choice == '3' else TOTAL)
    if choice == '3':
        restore(adb)
        return 0
    if choice == '2':
        return update_tv(adb)
    chosen, names = step_sources()
    step_tv_prepare()
    step_connect(adb)
    dev = step_device(adb)
    if dev.get('vega'):
        srcs = kit_presets()['sources']
        picked, chosen = chosen, vega_channels(srcs, chosen)
        names = [srcs[s]['name'] for s in chosen]
        if chosen != picked:
            warn('Live TV is not available on Vega OS: it is left out.')
        step(5, TOTAL, 'Kodi with Bingie + Stream4Me (Vega OS)')
        vega_install(adb, chosen)
        step(8, TOTAL, 'Starting Kodi and checking')
        done, received = vega_start(adb, None, chosen)
        finale(done, None, names if received else None)
        return 0
    fresh = step_kodi(adb, dev)
    step_first_run(adb)
    backup = step_backup(adb, dev, fresh)
    kit_version = step_install(adb, chosen)
    done = step_start(adb, kit_version)
    finale(done, backup, names)
    return 0


if __name__ == '__main__':
    code = 1
    try:
        code = main()
    except Stop as e:
        print()
        say('✖ ' + str(e), 'r')
        say('Details in the log: %s' % LOG)
    except KeyboardInterrupt:
        print()
        say('Interrupted.', 'y')
    except Exception:
        import traceback
        log(traceback.format_exc())
        say('✖ Unexpected error: %s' % sys.exc_info()[1], 'r')
        say('Send the file %s to whoever gave you the installer.' % LOG)
    if os.environ.get('BINGIE_NO_PAUSE') != '1':
        try:
            input('\nPress ENTER to close.')
        except EOFError:
            pass
    sys.exit(code)
