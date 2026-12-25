# -*- coding: utf-8 -*-
"""Updates of this kit from the project's GitHub releases, without a PC.

A release has BingieTV-Update-<version>.zip: this add-on without the add-ons it bundles (about 100 MB).
Those stay as they are; one that is new in a release is downloaded from its own repository, at the
address and with the checksum in the release's manifest.json.

On Vega OS the add-on ships inside the Kodi package, which is read-only: the update goes to Kodi's own
add-ons folder, and Kodi uses the copy with the higher version.

Pure Python (no Kodi modules), so it can be tested on a computer. Used by updates.py and service.py.
"""
import hashlib, json, os, re, shutil, urllib.request, zipfile  # noqa: E401

KIT = 'service.bingie.s4me'
API = 'https://api.github.com/repos/edomari/bingie-tv-setup/releases/latest'
FILES = 'https://github.com/edomari/bingie-tv-setup/releases/download/'
ASSET = 'BingieTV-Update-%s.zip'
UA = {'User-Agent': 'bingie-tv-update', 'Accept': 'application/vnd.github+json'}
MAX_ZIP = 50 * 2 ** 20                    # an update is well below this


class UpdateError(Exception):
    """Something the user is told as it is."""


class Cancelled(Exception):
    pass


def vtuple(v):
    return tuple(int(n) for n in re.findall(r'\d+', str(v)))


def plain(text):
    """Release notes (Markdown) as Kodi label text."""
    text = str(text or '').replace('\r', '').replace('[', '(').replace(']', ')')
    text = re.sub(r'^#+\s*(.+)$', r'[B]\1[/B]', text, flags=re.M)
    text = re.sub(r'\*\*(.+?)\*\*', r'[B]\1[/B]', text)
    text = re.sub(r'^[ \t]*[-*][ \t]+', '• ', text, flags=re.M)
    return re.sub(r'\n{3,}', '\n\n', text.replace('`', '')).strip()


def parse_release(data):
    """{'version', 'notes', 'url', 'size', 'sha256'}; url is None if the release has no file for this page."""
    version = str(data['tag_name']).lstrip('v')
    if not re.match(r'^\d+(\.\d+)+$', version):
        raise ValueError('unexpected version %r' % version)
    out = {'version': version, 'notes': plain(data.get('body')), 'url': None, 'size': 0, 'sha256': ''}
    for a in data.get('assets') or []:
        sha = str(a.get('digest') or '')
        if (a.get('name') == ASSET % version and a.get('browser_download_url', '').startswith(FILES)
                and re.match(r'^sha256:[0-9a-f]{64}$', sha)):
            out.update(url=a['browser_download_url'], size=int(a['size']), sha256=sha[7:])
    return out


def latest(timeout=15):
    try:
        with urllib.request.urlopen(urllib.request.Request(API, headers=UA), timeout=timeout) as r:
            return parse_release(json.loads(r.read().decode('utf-8')))
    except Exception as e:
        raise UpdateError('GitHub could not be reached. Check the connection and try again.') from e


def download(url, sha256, dest, limit, progress=lambda done: None, stop=lambda: False):
    """Download to dest and check it. progress(bytes so far)."""
    digest, done = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA['User-Agent']}),
                                    timeout=30) as r, open(dest, 'wb') as f:
            while True:
                if stop():
                    raise Cancelled()
                block = r.read(65536)
                if not block:
                    break
                done += len(block)
                if done > limit:
                    raise ValueError('longer than expected')
                digest.update(block)
                f.write(block)
                progress(done)
    except Cancelled:
        raise
    except Exception as e:
        raise UpdateError('The download did not finish. Nothing was changed: try again.') from e
    if digest.hexdigest() != sha256:
        raise UpdateError('The downloaded file is damaged. Nothing was changed: try again.')


def read_update(zpath, version):
    """The manifest of an update file; raises if it is not this kit at that version."""
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            if '\\' in n or ':' in n or n.split('/')[0] != KIT or '..' in n.split('/'):
                raise UpdateError('The update file is not valid.')
        xml = z.read(KIT + '/addon.xml').decode('utf-8')
        manifest = json.loads(z.read(KIT + '/resources/payload/manifest.json').decode('utf-8'))
    if 'version="%s"' % version not in xml or manifest['version'] != version:
        raise UpdateError('The update file is not valid.')
    return manifest


def install(zpath, version, addons_dir, work, zip_dirs, progress=lambda done: None, stop=lambda: False):
    """Put the update in addons_dir. zip_dirs: where the bundled add-ons already are.

    Everything is fetched and unpacked first. Then file by file, addon.xml last: if Kodi or the power
    stops in between, the add-on still has its old version and the update can simply be run again."""
    manifest = read_update(zpath, version)
    stage = os.path.join(work, 'unpacked')
    shutil.rmtree(stage, ignore_errors=True)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(stage)
    new = os.path.join(stage, KIT)
    zips = os.path.join(new, 'resources', 'payload', 'addons')
    os.makedirs(zips, exist_ok=True)
    for a in manifest['addons']:
        if any(os.path.exists(os.path.join(d, a['zip'])) for d in zip_dirs):
            continue
        if not str(a.get('url', '')).startswith('https://') or os.path.basename(a['zip']) != a['zip']:
            raise UpdateError('The update file is not valid.')
        download(a['url'], a['sha256'], os.path.join(zips, a['zip']), 200 * 2 ** 20, progress, stop)

    dest = os.path.join(addons_dir, KIT)
    files = []
    for base, _, names in os.walk(new):
        files += [os.path.relpath(os.path.join(base, n), new) for n in names]
    files.sort(key=lambda f: (f == 'addon.xml', f))
    for f in files:
        target = os.path.join(dest, f)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(new, f), target + '.new')
        os.replace(target + '.new', target)
    # what the new version no longer has
    keep = set(files) | {os.path.join('resources', 'payload', 'addons', a['zip']) for a in manifest['addons']}
    for base, _, names in os.walk(dest):
        for n in names:
            if os.path.relpath(os.path.join(base, n), dest) not in keep:
                try:
                    os.remove(os.path.join(base, n))
                except OSError:
                    pass
    shutil.rmtree(work, ignore_errors=True)


def setup_needed(needs, kodi, packaged=None):
    """What only Setup on a PC can update, as a text ('' if nothing). needs: payload/setup.json;
    packaged: the version of the kit inside the Vega OS package, None elsewhere."""
    want = needs['kodi'] if packaged is None else needs['vega']
    if vtuple(kodi if packaged is None else packaged) >= vtuple(want['version']):
        return ''
    return 'Kodi itself has an update too: %s. Run Bingie TV Setup on a PC and choose "Update".' % want['what']
