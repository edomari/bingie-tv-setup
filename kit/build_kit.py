#!/usr/bin/env python3
"""Build service.bingie.s4me: one Kodi add-on that turns any Kodi (21+) with
Stream4Me into the Bingie + Stream4Me setup, automatically.

Bundles (verified by md5 against the source repositories):
  - Bingie (matke-84 omega repo) and all of its add-ons, incl. the two that
    Kodi refuses to take from a third-party repo
  - every official dependency (Kodi omega repo), so the device needs no
    repository access
  - channels/bingie_s4me.py for Stream4Me and sources.json, the sources the
    installer offers (the service builds the menus from them)

Usage: build_kit.py [--version X.Y.Z]
Output: dist/service.bingie.s4me-<version>.zip and build/service.bingie.s4me/
        (unpacked), and dist/BingieTV-Update-<version>.zip for the "Updates" page
"""
import argparse, gzip, hashlib, io, json, os, shutil, sys, urllib.request, zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'cache')          # downloaded zips (data only, never executed here)
BUILD = os.path.join(HERE, 'build')
DIST = os.path.join(HERE, 'dist')
SRC = os.path.join(HERE, 'src', 'service.bingie.s4me')
MODULE = os.path.join(HERE, 's4me', 'bingie_s4me.py')     # Stream4Me channel module (rows, search, continue)
PRESETS = os.path.join(HERE, 'sources.json')               # the sources the installer offers
SETUP = os.path.join(HERE, 'setup.json')                   # what only Setup on a PC can update

REPOS = [  # first repo that has an id wins
    ('bingie', 'https://raw.githubusercontent.com/matke-84/repository.bingie/main/omega/addons.xml',
     'https://raw.githubusercontent.com/matke-84/repository.bingie/main/omega'),
    ('kodi', 'https://mirrors.kodi.tv/addons/omega/addons.xml.gz', 'https://mirrors.kodi.tv/addons/omega'),
]
ROOTS = ['repository.bingie', 'skin.bingie']
# provided by Kodi itself / by the device; never bundled
SKIP_PREFIX = ('xbmc.', 'kodi.')
SKIP = {'plugin.video.s4me', 'script.module.pil', 'script.module.pycryptodome',
        'resource.language.en_gb', 'resource.uisounds.kodi', 'resource.images.weathericons.default'}
UA = {'User-Agent': 'kodi-kit-builder'}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        data = r.read()
    return gzip.decompress(data) if url.endswith('.gz') else data


def load_index():
    index = {}
    for name, url, datadir in REPOS:
        root = ET.fromstring(fetch(url))
        for a in root.findall('addon'):
            aid = a.get('id')
            if aid in index:
                continue
            deps = [(i.get('addon'), i.get('optional') == 'true') for i in a.iter('import')]
            index[aid] = {'id': aid, 'version': a.get('version'), 'repo': name, 'datadir': datadir,
                          'deps': [d for d, opt in deps if not opt]}
        print('index %-6s %d add-ons' % (name, len(root.findall('addon'))))
    return index


def closure(index):
    order, seen = [], set()

    def visit(aid):
        if aid in seen or aid.startswith(SKIP_PREFIX) or aid in SKIP:
            return
        seen.add(aid)
        if aid not in index:
            sys.exit('dependency not found in any repo: %s' % aid)
        for d in index[aid]['deps']:
            visit(d)
        order.append(aid)          # dependencies before dependants
    for r in ROOTS:
        visit(r)
    return order


def download(entry):
    aid, ver = entry['id'], entry['version']
    name = '%s-%s.zip' % (aid, ver)
    url = '%s/%s/%s' % (entry['datadir'], aid, name)
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        print('  download', name)
        data = fetch(url)
        md5 = fetch(url + '.md5').decode().split()[0].strip()
        if hashlib.md5(data).hexdigest() != md5:
            sys.exit('md5 mismatch for %s' % url)
        with open(path, 'wb') as f:
            f.write(data)
    with zipfile.ZipFile(path) as z:          # sanity: one top folder named like the add-on
        tops = {n.split('/')[0] for n in z.namelist()}
        bad = [n for n in z.namelist() if n.startswith('/') or '..' in n.split('/')]
        if tops != {aid} or bad:
            sys.exit('unexpected layout in %s: %s %s' % (name, tops, bad[:3]))
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', default=None)
    args = ap.parse_args()

    tree = ET.parse(os.path.join(SRC, 'addon.xml'))
    version = args.version or tree.getroot().get('version')
    tree.getroot().set('version', version)

    index = load_index()
    order = closure(index)
    print('bundling %d add-ons' % len(order))

    out = os.path.join(BUILD, 'service.bingie.s4me')
    shutil.rmtree(BUILD, ignore_errors=True)
    shutil.copytree(SRC, out, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    tree.write(os.path.join(out, 'addon.xml'), encoding='UTF-8', xml_declaration=True)
    payload = os.path.join(out, 'resources', 'payload')
    os.makedirs(os.path.join(payload, 'addons'))
    manifest = {'version': version, 'addons': []}
    for aid in order:
        e = index[aid]
        z = download(e)
        shutil.copy(z, os.path.join(payload, 'addons'))
        with open(z, 'rb') as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        manifest['addons'].append({'id': aid, 'version': e['version'], 'zip': os.path.basename(z), 'sha256': sha,
                                   'url': '%s/%s/%s' % (e['datadir'], aid, os.path.basename(z)),
                                   'repo': e['repo'], 'deps': e['deps']})
    shutil.copy(MODULE, os.path.join(payload, 'bingie_s4me.py'))
    with open(PRESETS) as f:
        json.load(f)                                    # fail the build on a broken presets file
    shutil.copy(PRESETS, os.path.join(payload, 'sources.json'))
    with open(SETUP) as f:
        json.load(f)
    shutil.copy(SETUP, os.path.join(payload, 'setup.json'))
    with open(os.path.join(payload, 'manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=1)

    os.makedirs(DIST, exist_ok=True)
    zpath = os.path.join(DIST, 'service.bingie.s4me-%s.zip' % version)
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_STORED) as z:   # payload zips are already compressed
        for base, _, files in os.walk(out):
            for fn in sorted(files):
                full = os.path.join(base, fn)
                z.write(full, os.path.relpath(full, BUILD))
    print('built', zpath, '%.1f MB' % (os.path.getsize(zpath) / 1e6))
    # the same without the bundled add-ons: what Bingie's "Updates" page downloads
    small = os.path.join(DIST, 'BingieTV-Update-%s.zip' % version)
    with zipfile.ZipFile(zpath) as full, zipfile.ZipFile(small, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in full.namelist():
            if '/payload/addons/' not in n:
                z.writestr(n, full.read(n))
    print('built', small, '%.1f MB' % (os.path.getsize(small) / 1e6))
    for a in manifest['addons']:
        print('  %-40s %-12s %s' % (a['id'], a['version'], a['repo']))


if __name__ == '__main__':
    main()
