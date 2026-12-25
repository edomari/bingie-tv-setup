#!/usr/bin/env python3
"""Build Kodi for Vega OS Fire TV sticks with Bingie + Stream4Me inside.

    python3 -I installer/build_vega.py [--vega-native DIR] [--upload TAG]

On a Vega OS stick the installer cannot write into Kodi's folders, so everything
ships inside the Kodi package (a .vpkg): the kit add-on service.bingie.s4me, with
Stream4Me and the Stream4Me settings templates added to its payload. Kodi
enables the add-on on its first start (it is listed as an optional system add-on
in addon-manifest.xml) and the add-on then sets everything up.

Needs the Vega SDK (`vega` on PATH), npm and a Vega build of Kodi already staged into
the app folder by its stage.sh (default: ~/Vega/xbmc/tools/vega-native). The
add-on is put there only for the build and removed again afterwards.

Output: installer/dist/BingieTV-Kodi-Vega-armv7.vpkg (always the same name, so the
installer finds the newest one at releases/latest/download/). With --upload TAG
it is attached to that GitHub release with `gh release upload --clobber`.
"""
import argparse, datetime, os, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile  # noqa: E401

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
KIT = os.path.join(REPO, 'kit')
TEMPLATES = os.path.join(HERE, 'app', 'templates')
OUT = os.path.join(HERE, 'dist')
NAME = 'BingieTV-Kodi-Vega-armv7.vpkg'
ADDON = 'service.bingie.s4me'
S4ME = 'plugin.video.s4me'
S4ME_URL = 'https://github.com/stream4me/addon/archive/stable.zip'
MANIFEST_LINE = '  <addon optional="true">%s</addon>\n' % ADDON


def kit_build():
    """The kit's built add-on folder for the current source version (always rebuilt)."""
    with open(os.path.join(KIT, 'src', ADDON, 'addon.xml'), encoding='utf-8') as f:
        ver = re.search(r'id="%s"[^>]*version="([^"]+)"' % ADDON, f.read()).group(1)
    built = os.path.join(KIT, 'build', ADDON)
    # always rebuild: a code change at the same version must be picked up too (downloads are cached)
    subprocess.run([sys.executable, '-I', os.path.join(KIT, 'build_kit.py')], check=True)
    return ver, built


def s4me_zip(dest):
    """Stream4Me's stable branch, repacked with plugin.video.s4me as its top folder."""
    tmp = tempfile.mkdtemp()
    try:
        raw = os.path.join(tmp, 'stable.zip')
        req = urllib.request.Request(S4ME_URL, headers={'User-Agent': 'bingie-tv-build'})
        with urllib.request.urlopen(req, timeout=120) as r, open(raw, 'wb') as f:
            shutil.copyfileobj(r, f)
        with zipfile.ZipFile(raw) as zin, zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                parts = info.filename.split('/', 1)
                if len(parts) < 2 or not parts[1] or '..' in parts[1].split('/') or info.is_dir():
                    continue
                zout.writestr(S4ME + '/' + parts[1], zin.read(info))
            # Stream4Me's updater looks for last_commit.txt: without it, at the first start it
            # downloads the whole add-on again into addons/addon-stable, which drops our
            # bingie_s4me channel. GitHub puts the commit id in the zip's comment.
            sha = zin.comment.decode('ascii', 'replace').strip()
            if not re.fullmatch(r'[0-9a-f]{40}', sha):
                raise SystemExit('the Stream4Me download has no commit id')
            zout.writestr(S4ME + '/last_commit.txt', sha)
        with zipfile.ZipFile(dest) as z:
            if S4ME + '/addon.xml' not in z.namelist():
                raise SystemExit('the Stream4Me download has no addon.xml')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--vega-native', default=os.path.expanduser('~/Vega/xbmc/tools/vega-native'),
                    help='the Vega app folder (with assets/raw/kodi staged by stage.sh)')
    ap.add_argument('--upload', metavar='TAG', help='attach the package to this GitHub release')
    args = ap.parse_args()

    app = os.path.abspath(args.vega_native)
    kodi = os.path.join(app, 'assets', 'raw', 'kodi')
    manifest = os.path.join(kodi, 'system', 'addon-manifest.xml')
    if not os.path.exists(manifest):
        raise SystemExit('No staged Kodi in %s: run its stage.sh first.' % kodi)
    if not shutil.which('vega'):
        raise SystemExit('The Vega SDK command `vega` is not on PATH.')

    # `vega build` only packages what is already compiled: without these two, changes to the app's
    # sources or a newly staged libkodi.so would silently stay out of the package
    print('compiling the app…')
    for script, folder in (('build:native', os.path.join(app, 'turbo-module')), ('build:release', app)):
        subprocess.run(['npm', 'run', script], cwd=folder, check=True)

    ver, built = kit_build()
    dest = os.path.join(kodi, 'addons', ADDON)
    with open(manifest, encoding='utf-8') as f:
        manifest_text = f.read()
    try:
        # 1. the add-on, with Stream4Me and the templates in its payload
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(built, dest)
        payload = os.path.join(dest, 'resources', 'payload')
        os.makedirs(os.path.join(payload, 's4me'))
        print('downloading Stream4Me…')
        s4me_zip(os.path.join(payload, 's4me', S4ME + '.zip'))
        shutil.copytree(TEMPLATES, os.path.join(payload, 'templates'))

        # 2. listed as an optional system add-on: Kodi enables it when it first finds it
        if '>%s<' % ADDON not in manifest_text:
            with open(manifest, 'w', encoding='utf-8') as f:
                f.write(manifest_text.replace('</addons>', MANIFEST_LINE + '</addons>'))

        # 3. the package; the build number only grows, so every build installs as an update
        number = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M')
        subprocess.run(['vega', 'build', '-t', 'armv7', '-b', 'Release', '-v', ver, '-n', number],
                       cwd=app, check=True)
    finally:
        shutil.rmtree(dest, ignore_errors=True)
        with open(manifest, 'w', encoding='utf-8') as f:
            f.write(manifest_text.replace(MANIFEST_LINE, ''))

    vpkg = os.path.join(app, 'build', 'armv7-release', 'kodi-vega_armv7.vpkg')
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, NAME)
    shutil.copyfile(vpkg, out)
    print('%s (kit %s, build %s, %d MB)' % (out, ver, number, os.path.getsize(out) // 2 ** 20))

    if args.upload:
        subprocess.run(['gh', 'release', 'upload', args.upload, out, '--clobber'], cwd=REPO, check=True)
        print('attached to release %s' % args.upload)


if __name__ == '__main__':
    main()
