#!/usr/bin/env python3
"""Build the setup wizard as one program with Python built in (PyInstaller).

    pip install pyinstaller pillow
    python installer/build_app.py

On Windows: installer/dist/BingieTV-Setup-<ver>.exe (icon + version details).
On Linux:   installer/dist/BingieTV-Setup-<ver>-linux-x86_64.tar.gz, holding the
            executable BingieTV-Setup-<ver> (tar keeps its executable bit).
On macOS:   installer/dist/BingieTV-Setup-<ver>-macos-<arch>.zip, holding
            "BingieTV Setup.app" (icon, ad-hoc signature). With a universal2 Python
            (the python.org installer) the app runs on both Apple Silicon and Intel
            Macs and <arch> is "universal".
GitHub Actions builds all three for every release (.github/workflows/release.yml); the
Linux one is built on an old Debian, so it runs on newer distributions.

The program contains Python, tkinter, the wizard (installer/app/bingie_tv_gui.py),
the installer engine, the Stream4Me settings templates and the kit zip (built by
kit/build_kit.py if missing).
"""
import os, platform, re, shutil, subprocess, sys, tarfile  # noqa: E401

MAC = sys.platform == 'darwin'

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
KIT = os.path.join(REPO, 'kit')
APP = os.path.join(HERE, 'app')
OUT = os.path.join(HERE, 'dist')
WORK = os.path.join(HERE, 'build-win')


def kit_zip():
    with open(os.path.join(KIT, 'src', 'service.bingie.s4me', 'addon.xml'), encoding='utf-8') as f:
        ver = re.search(r'id="service.bingie.s4me"[^>]*version="([^"]+)"', f.read()).group(1)
    z = os.path.join(KIT, 'dist', 'service.bingie.s4me-%s.zip' % ver)
    if not os.path.exists(z):
        subprocess.run([sys.executable, '-I', os.path.join(KIT, 'build_kit.py')], check=True)
    return ver, z


def make_icon(path):
    """A simple app icon: white "B" on Bingie red (.ico for Windows, .icns for macOS)."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, 248, 248), radius=44, fill=(150, 16, 34, 255))
    font = None
    for name in ('segoeuib.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf',
                 '/System/Library/Fonts/Supplemental/Arial Bold.ttf', '/Library/Fonts/Arial Bold.ttf'):
        try:
            font = ImageFont.truetype(name, 170)
            break
        except OSError:
            pass
    font = font or ImageFont.load_default()
    d.text((128, 132), 'B', fill='white', font=font, anchor='mm')
    if path.endswith('.icns'):
        img.save(path, sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256)])
    else:
        img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def version_file(path, ver):
    nums = (tuple(int(x) for x in re.findall(r'\d+', ver)) + (0, 0, 0, 0))[:4]
    with open(path, 'w', encoding='utf-8') as f:
        f.write('''VSVersionInfo(
  ffi=FixedFileInfo(filevers=%(n)r, prodvers=%(n)r, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Bingie TV Setup'),
      StringStruct('FileDescription', 'Bingie TV Setup'),
      StringStruct('FileVersion', '%(v)s'),
      StringStruct('InternalName', 'BingieTV-Setup'),
      StringStruct('OriginalFilename', 'BingieTV-Setup.exe'),
      StringStruct('ProductName', 'Bingie TV Setup'),
      StringStruct('ProductVersion', '%(v)s')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
''' % {'n': nums, 'v': ver})


def mac_arch():
    """'universal2' when this Python (and so its Tk) holds both Apple Silicon and Intel code."""
    try:
        archs = subprocess.run(['lipo', '-archs', os.path.realpath(sys.executable)],
                               stdout=subprocess.PIPE, universal_newlines=True).stdout.split()
    except OSError:
        archs = []
    return 'universal2' if {'arm64', 'x86_64'} <= set(archs) else platform.machine()


def main():
    ver, kit = kit_zip()
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    os.makedirs(OUT, exist_ok=True)
    win = os.name == 'nt'
    extra = []
    if win:                                   # icon and Properties › Details only exist on Windows
        icon = os.path.join(WORK, 'bingie.ico')
        make_icon(icon)
        vfile = os.path.join(WORK, 'version.txt')
        version_file(vfile, ver)
        extra = ['--icon', icon, '--version-file', vfile]
    sep = ';' if win else ':'
    name = 'BingieTV-Setup-%s' % ver
    mode = '--onefile'
    if MAC:                                   # an .app bundle (a one-file app would unpack at every start)
        icon = os.path.join(WORK, 'bingie.icns')
        make_icon(icon)
        arch = mac_arch()
        mode = '--onedir'
        extra = ['--icon', icon, '--target-arch', arch, '--osx-bundle-identifier', 'io.github.edomari.bingietv']
        name = 'BingieTV Setup'
    subprocess.run([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', mode, '--windowed',
        '--name', name] + extra + [
        '--distpath', OUT, '--workpath', os.path.join(WORK, 'pyi'), '--specpath', WORK,
        '--paths', APP,
        '--add-data', '%s%skit' % (kit, sep),
        '--add-data', '%s%stemplates' % (os.path.join(APP, 'templates'), sep),
        os.path.join(APP, 'bingie_tv_gui.py'),
    ], check=True)
    exe = os.path.join(OUT, name + ('.exe' if win else ''))
    if MAC:
        app = exe + '.app'
        set_bundle_version(app, ver)
        # PyInstaller signs ad hoc; sign again after editing Info.plist (Apple Silicon refuses broken signatures)
        subprocess.run(['codesign', '--force', '--deep', '--sign', '-', app], check=True)
        shutil.rmtree(exe, ignore_errors=True)            # the plain onedir folder; the .app is what ships
        zipf = os.path.join(OUT, 'BingieTV-Setup-%s-macos-%s.zip' % (ver, arch.replace('universal2', 'universal')))
        if os.path.exists(zipf):
            os.remove(zipf)
        # ditto keeps symlinks, permissions and the signature, which zipfile would lose
        subprocess.run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', app, zipf], check=True)
        exe = zipf
    elif not win:                               # a download loses the executable bit; a tar.gz keeps it
        tgz = os.path.join(OUT, '%s-%s-%s.tar.gz' % (name, sys.platform,
                                                     platform.machine().replace('AMD64', 'x86_64')))
        with tarfile.open(tgz, 'w:gz') as t:
            info = t.gettarinfo(exe, arcname=os.path.basename(exe))
            info.mode = 0o755
            info.uid = info.gid = 0
            info.uname = info.gname = ''
            with open(exe, 'rb') as f:
                t.addfile(info, f)
        exe = tgz
    print('built %s (%.1f MB)' % (exe, os.path.getsize(exe) / 1e6))


def set_bundle_version(app, ver):
    import plistlib
    plist = os.path.join(app, 'Contents', 'Info.plist')
    with open(plist, 'rb') as f:
        info = plistlib.load(f)
    info.update({'CFBundleShortVersionString': ver, 'CFBundleVersion': ver,
                 'CFBundleDisplayName': 'BingieTV Setup', 'LSMinimumSystemVersion': '10.13',
                 'NSHighResolutionCapable': True,
                 # shown by macOS 15+ when Setup looks for the TV on the local network
                 'NSLocalNetworkUsageDescription': 'Bingie TV Setup looks for your TV on the local '
                                                   'network to install Kodi and Bingie on it.'})
    with open(plist, 'wb') as f:
        plistlib.dump(info, f)


if __name__ == '__main__':
    main()
