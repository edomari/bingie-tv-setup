#!/usr/bin/env python3
"""Assemble the end-user package: dist/BingieTV-Installer-<kit version>.zip

  BingieTV-Installer-<ver>/
    Install-Windows.bat, Install-Mac.command, install-mac-linux.sh, README.txt
    app/bingie_tv_installer.py (engine + console), app/bingie_tv_gui.py (wizard), app/templates/ (default Stream4Me settings)
    app/kit/service.bingie.s4me-<ver>.zip   (built by ../kit/build_kit.py)

Usage: build_installer.py [--kit PATH_TO_KIT_ZIP]
Default kit: the zip of the version in ../kit/src/service.bingie.s4me/addon.xml,
built first with ../kit/build_kit.py if it is missing.
Kodi's APK, Stream4Me and ADB are downloaded by the installer at run time.
"""
import argparse, os, re, shutil, subprocess, sys, zipfile  # noqa: E401

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(os.path.dirname(HERE), 'kit')
KIT_DIST = os.path.join(KIT, 'dist')
OUT = os.path.join(HERE, 'dist')
CRLF = ('.bat', '.txt')
LAUNCHERS = ['Install-Windows.bat', 'Install-Mac.command', 'install-mac-linux.sh', 'README.txt']  # at the repo root


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kit')
    a = ap.parse_args()
    kit = a.kit
    if not kit:
        with open(os.path.join(KIT, 'src', 'service.bingie.s4me', 'addon.xml')) as f:
            want = re.search(r'id="service.bingie.s4me"[^>]*version="([^"]+)"', f.read()).group(1)
        kit = os.path.join(KIT_DIST, 'service.bingie.s4me-%s.zip' % want)
        if not os.path.exists(kit):
            subprocess.run([sys.executable, '-I', os.path.join(KIT, 'build_kit.py')], check=True)
    ver = re.search(r'-([\d.]+)\.zip$', kit).group(1)
    name = 'BingieTV-Installer-%s' % ver
    root = os.path.join(OUT, name)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, 'app', 'kit'))
    for fn in ('bingie_tv_installer.py', 'bingie_tv_gui.py'):
        shutil.copy(os.path.join(HERE, 'app', fn), os.path.join(root, 'app'))
    shutil.copy(kit, os.path.join(root, 'app', 'kit'))
    shutil.copytree(os.path.join(HERE, 'app', 'templates'), os.path.join(root, 'app', 'templates'))
    repo = os.path.dirname(HERE)
    for fn in LAUNCHERS:
        src, dst = os.path.join(repo, fn), os.path.join(root, fn)
        if fn.endswith(CRLF):                      # Windows files need CRLF
            with open(src, 'rb') as f:
                data = f.read().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
            with open(dst, 'wb') as f:
                f.write(data)
        else:
            shutil.copy2(src, dst)
    zpath = os.path.join(OUT, name + '.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for base, _, files in os.walk(root):
            for fn in sorted(files):
                full = os.path.join(base, fn)
                info = zipfile.ZipInfo.from_file(full, os.path.relpath(full, OUT))
                info.compress_type = zipfile.ZIP_STORED if fn.endswith('.zip') else zipfile.ZIP_DEFLATED
                if fn.endswith(('.sh', '.command')):
                    info.external_attr = 0o100755 << 16   # keep the executable bit for macOS/Linux
                with open(full, 'rb') as f:
                    z.writestr(info, f.read())
    print('built %s (%.1f MB), kit %s' % (zpath, os.path.getsize(zpath) / 1e6, os.path.basename(kit)))


if __name__ == '__main__':
    main()
