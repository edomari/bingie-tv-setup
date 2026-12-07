# -*- coding: utf-8 -*-
"""Bingie + Stream4Me setup service.

On each Kodi start:
  * first run / new kit version: install the bundled add-ons (Bingie and its
    dependencies), enable them, configure Stream4Me, write the menus and
    switch the skin to Bingie (once);
  * every start (then exits): keep channels/bingie_s4me.py and
    bingie_sources.json in Stream4Me up to date (an S4Me reinstall would drop
    them; bingie_s4me itself re-applies its small patches), and rewrite the
    menus when the chosen sources change.

The chosen sources are in the add-on's profile folder, sources.json:
    {"sources": ["raiplay", "mediasetplay", ...]}   (written by the PC installer)
Without it, the "default" list of resources/payload/sources.json is used.
"""
import hashlib, json, os, shutil, threading, time, zipfile  # noqa: E401

import xbmc, xbmcaddon, xbmcgui, xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
HERE = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
PAYLOAD = os.path.join(HERE, 'resources', 'payload')
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
STATE = os.path.join(PROFILE, 'state.json')
CONFIG = os.path.join(PROFILE, 'sources.json')
PRESETS = os.path.join(PAYLOAD, 'sources.json')
ADDONS_DIR = xbmcvfs.translatePath('special://home/addons/')
SSC_DIR = xbmcvfs.translatePath('special://profile/addon_data/script.skinshortcuts/')
S4ME = 'plugin.video.s4me'
SKIN = 'skin.bingie'
monitor = xbmc.Monitor()


def log(msg, level=xbmc.LOGINFO):
    xbmc.log('[%s] %s' % (ADDON_ID, msg), level)


def notify(msg, ms=5000):
    xbmcgui.Dialog().notification('Bingie + Stream4Me', msg, xbmcgui.NOTIFICATION_INFO, ms, False)


def rpc(method, **params):
    res = json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})))
    if 'error' in res:
        raise RuntimeError('%s: %s' % (method, res['error']))
    return res.get('result')


def vtuple(v):
    out = []
    for p in str(v).replace('+', '.').replace('-', '.').split('.'):
        num = ''.join(ch for ch in p if ch.isdigit())
        out.append(int(num) if num else 0)
    return tuple(out)


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    os.makedirs(PROFILE, exist_ok=True)
    with open(STATE, 'w') as f:
        json.dump(state, f, indent=1)


def md5(path):
    try:
        with open(path, 'rb') as f:
            return hashlib.md5(f.read()).hexdigest()
    except OSError:
        return None


def installed_version(aid):
    try:
        return rpc('Addons.GetAddonDetails', addonid=aid, properties=['version'])['addon']['version']
    except Exception:
        path = os.path.join(ADDONS_DIR, aid, 'addon.xml')
        if os.path.exists(path):
            import re
            with open(path, encoding='utf-8', errors='ignore') as f:
                m = re.search(r'<addon[^>]*\sversion="([^"]+)"', f.read())
            return m.group(1) if m else '0'
        return None


# ------------------------------------------------------------------ add-ons

def install_bundled(manifest):
    """Extract bundled add-ons that are missing or older. Returns ids extracted."""
    extracted = []
    for a in manifest['addons']:
        have = installed_version(a['id'])
        if have and vtuple(have) >= vtuple(a['version']):
            continue
        dest = os.path.join(ADDONS_DIR, a['id'])
        log('installing %s %s (had %s)' % (a['id'], a['version'], have))
        if os.path.isdir(dest):
            shutil.rmtree(dest, ignore_errors=True)
        with zipfile.ZipFile(os.path.join(PAYLOAD, 'addons', a['zip'])) as z:
            for n in z.namelist():
                if n.startswith('/') or '..' in n.split('/') or n.split('/')[0] != a['id']:
                    raise RuntimeError('bad path in %s: %s' % (a['zip'], n))
            z.extractall(ADDONS_DIR)
        extracted.append(a['id'])
    return extracted


def enable_all(manifest):
    xbmc.executebuiltin('UpdateLocalAddons', True)
    for a in manifest['addons']:                      # manifest is in dependency order
        for _ in range(60):                           # wait until Kodi has registered it
            try:
                det = rpc('Addons.GetAddonDetails', addonid=a['id'], properties=['enabled'])['addon']
                break
            except Exception:
                if monitor.waitForAbort(1):
                    return False
        else:
            log('not registered: %s' % a['id'], xbmc.LOGERROR)
            continue
        if not det.get('enabled'):
            try:
                rpc('Addons.SetAddonEnabled', addonid=a['id'], enabled=True)
                log('enabled %s' % a['id'])
            except Exception as e:
                log('enable failed %s: %s' % (a['id'], e), xbmc.LOGERROR)
    return True


# ------------------------------------------------------------- Stream4Me

def s4me_path():
    try:
        return xbmcvfs.translatePath(xbmcaddon.Addon(S4ME).getAddonInfo('path'))
    except Exception:
        return None


def sync_module():
    """Keep our module and its source presets in Stream4Me's channels/ identical to ours."""
    base = s4me_path()
    if not base:
        return False
    for src_name, dst_name in (('bingie_s4me.py', 'bingie_s4me.py'), ('sources.json', 'bingie_sources.json')):
        src = os.path.join(PAYLOAD, src_name)
        dst = os.path.join(base, 'channels', dst_name)
        if md5(src) != md5(dst):
            shutil.copyfile(src, dst)
            log('%s updated in Stream4Me' % dst_name)
    # the earlier StreamingCommunity-only module; bingie_s4me takes over its hook
    old = os.path.join(base, 'channels', 'bingie_sc.py')
    if os.path.exists(old):
        os.remove(old)
        log('removed old bingie_sc.py')
    return True


def configure_s4me():
    try:
        xbmcaddon.Addon(S4ME).setSetting('episode_info', 'true')   # TMDb stills/titles per episode
    except Exception as e:
        log('could not set S4Me episode_info: %s' % e, xbmc.LOGWARNING)


# ------------------------------------------------------------------- menus

def chosen_sources():
    with open(PRESETS) as f:
        presets = json.load(f)
    try:
        with open(CONFIG) as f:
            chosen = json.load(f)['sources']
    except Exception:
        chosen = presets['default']
    return presets, [s for s in chosen if s in presets['sources']]


def write_menus(state, force=False):
    """Write the Skin Shortcuts files for the chosen sources. Unless force (the
    sources changed), never overwrite a file the user has changed since we last
    wrote it (Bingie's own menu editor saves there too)."""
    import sys
    sys.path.insert(0, os.path.join(HERE, 'resources', 'lib'))
    import bingie_menus
    presets, chosen = chosen_sources()
    os.makedirs(SSC_DIR, exist_ok=True)
    written = state.get('menus', {})
    changed = False
    for fn, text in sorted(bingie_menus.menus(presets, chosen).items()):
        dst = os.path.join(SSC_DIR, fn)
        cur = md5(dst)
        if not force and cur is not None and cur != written.get(fn) and fn in written:
            log('menu %s edited by user, kept' % fn)
            continue
        if cur != hashlib.md5(text.encode('utf-8')).hexdigest():
            with open(dst, 'w', encoding='utf-8') as f:
                f.write(text)
            changed = True
        written[fn] = md5(dst)
    state['sources'] = chosen
    state['menus'] = written
    if changed:
        try:
            os.remove(os.path.join(SSC_DIR, '%s.hash' % SKIN))  # force Bingie to rebuild its menus
        except OSError:
            pass
    return changed


# -------------------------------------------------------------------- skin

def switch_skin():
    if xbmc.getSkinDir() == SKIN:
        return True
    log('switching skin to %s' % SKIN)
    threading.Thread(target=lambda: rpc('Settings.SetSettingValue', setting='lookandfeel.skin', value=SKIN)).start()
    # Confirm "keep this skin?" at once: Bingie's first menu build reloads the
    # skin a few seconds later, which would cancel a pending confirmation.
    deadline = time.time() + 30
    while time.time() < deadline and not monitor.abortRequested():
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
            xbmc.sleep(300)
            xbmc.executebuiltin('SendClick(yesnodialog,11)')
            log('confirmed skin change')
            break
        xbmc.sleep(100)
    monitor.waitForAbort(15)
    ok = xbmc.getSkinDir() == SKIN
    log('skin now %s' % xbmc.getSkinDir())
    return ok


# -------------------------------------------------------------------- main

def setup():
    with open(os.path.join(PAYLOAD, 'manifest.json')) as f:
        manifest = json.load(f)
    state = load_state()
    kit = manifest['version']

    if not xbmc.getCondVisibility('System.HasAddon(%s)' % S4ME):
        log('Stream4Me not installed, nothing to do', xbmc.LOGWARNING)
        notify('Install Stream4Me (plugin.video.s4me) first', 8000)
        return

    sync_module()

    if state.get('kit') != kit:
        notify('Installing Bingie…', 8000)
        extracted = install_bundled(manifest)
        if not enable_all(manifest):
            return
        configure_s4me()
        write_menus(state, force=state.get('sources') != chosen_sources()[1])
        state['kit'] = kit
        state['installed'] = extracted
        save_state(state)
        log('setup %s done (%d add-ons installed)' % (kit, len(extracted)))
    elif state.get('sources') != chosen_sources()[1]:
        write_menus(state, force=True)                 # the installer changed the sources
        save_state(state)
        log('menus rewritten for sources %s' % ', '.join(state['sources']))

    if not state.get('skin_switched') and xbmc.getSkinDir() == SKIN:
        # already Bingie (the PC installer sets it in guisettings.xml): nothing to
        # switch, and Bingie's first-run wizard may keep home hidden for a while
        log('skin already %s' % SKIN)
        state['skin_switched'] = True
        save_state(state)
    if not state.get('skin_switched'):
        # wait for the GUI to settle on the home screen before touching the skin
        while not monitor.abortRequested() and not xbmc.getCondVisibility('Window.IsActive(home)'):
            monitor.waitForAbort(1)
        monitor.waitForAbort(3)
        if switch_skin():
            state['skin_switched'] = True
            save_state(state)
            notify('Bingie ready: rows, search and "Continue watching"', 8000)
        else:
            notify('Select Bingie in Settings > Interface > Skin', 10000)


if __name__ == '__main__':
    try:
        setup()
    except Exception:
        import traceback
        log(traceback.format_exc(), xbmc.LOGERROR)
    # Run once per Kodi start and exit. Do not linger: a long-running service
    # made a JSON-RPC Addons.SetAddonEnabled(false) hang during the Bravia test.
    log('done, exiting')
