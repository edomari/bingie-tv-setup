# -*- coding: utf-8 -*-
"""Bingie + Stream4Me setup service.

On each Kodi start:
  * first run / new kit version: install the bundled add-ons (Bingie and its
    dependencies), enable them, configure Stream4Me, write the menus and
    switch the skin to Bingie (once);
  * every start (then exits): keep channels/bingie_s4me.py and
    bingie_sources.json in Stream4Me up to date (an S4Me reinstall would drop
    them; bingie_s4me itself re-applies its small patches), and rewrite the
    menus when the chosen sources change;
  * every start: the "Next episode" button in Bingie's player menu, the "Episodes"
    tab and the watchlist button in its info dialog and a keymap (Up during a video opens the player menu at
    its top row; fast forward and rewind move in steps);
  * once: Right and Left during a video move 10 seconds per press;
  * InputStream Adaptive missing: install it from Kodi's official repository
    (StreamingCommunity's streams need it), once the home screen is up;
  * once a day: look for a new release on GitHub and tell the user (updates.py, the "Updates"
    page, installs it and then runs this file again);
  * live TV sources chosen: write one IPTV Simple Client instance per
    playlist, then install pvr.iptvsimple from Kodi's official repository
    (once, when the home screen is up).

The chosen sources are in the add-on's profile folder, sources.json:
    {"sources": ["raiplay", "mediasetplay", ...]}   (written by the PC installer)
Without it, the "default" list of resources/payload/sources.json is used.

On a Vega OS Fire TV the PC installer cannot write into Kodi's folders: there
this add-on ships inside the Kodi package itself, with Stream4Me in
resources/payload/s4me/, and while the PC installer runs it offers the chosen
sources at INSTALLER_URL (adb reverse); they are copied to the profile folder here.
"""
import hashlib, json, os, re, shutil, threading, time, zipfile  # noqa: E401

import xbmc, xbmcaddon, xbmcgui, xbmcvfs

ADDON_ID = 'service.bingie.s4me'               # named: after an update updates.py runs this file by its path
ADDON = xbmcaddon.Addon(ADDON_ID)
HERE = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
PAYLOAD = os.path.join(HERE, 'resources', 'payload')
PACKAGED = os.path.join(xbmcvfs.translatePath('special://xbmc/addons/%s/' % ADDON_ID), 'resources', 'payload')
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
STATE = os.path.join(PROFILE, 'state.json')
CONFIG = os.path.join(PROFILE, 'sources.json')
PRESETS = os.path.join(PAYLOAD, 'sources.json')
ADDONS_DIR = xbmcvfs.translatePath('special://home/addons/')
SSC_DIR = xbmcvfs.translatePath('special://profile/addon_data/script.skinshortcuts/')
S4ME = 'plugin.video.s4me'
S4ME_ZIP = os.path.join(PACKAGED, 's4me', S4ME + '.zip')     # only in the Vega OS package
S4ME_DATA = xbmcvfs.translatePath('special://profile/addon_data/%s/' % S4ME)
TEMPLATES = os.path.join(PACKAGED, 'templates')              # only in the Vega OS package
INSTALLER_URL = 'http://127.0.0.1:47900/'                   # Vega OS: the PC installer, via adb reverse
SKIN = 'skin.bingie'
# add-ons whose next major version breaks Bingie: auto-update off, and that version is replaced by
# the bundled one (Kodi 22+'s official repo has Skin Shortcuts 3; Bingie is built for Skin Shortcuts 2)
HOLD = {'script.skinshortcuts': 3}
monitor = xbmc.Monitor()
IPTV = 'pvr.iptvsimple'
ADAPTIVE = 'inputstream.adaptive'
IPTV_DATA = xbmcvfs.translatePath('special://profile/addon_data/%s/' % IPTV)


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
        with open(STATE, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    os.makedirs(PROFILE, exist_ok=True)
    with open(STATE, 'w', encoding='utf-8') as f:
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

def extract_addon(zpath, aid):
    """Unpack an add-on zip (top folder = aid) into special://home/addons, replacing any old copy."""
    dest = os.path.join(ADDONS_DIR, aid)
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            if n.startswith('/') or '..' in n.split('/') or n.split('/')[0] != aid:
                raise RuntimeError('bad path in %s: %s' % (os.path.basename(zpath), n))
        if os.path.isdir(dest):
            shutil.rmtree(dest, ignore_errors=True)
        z.extractall(ADDONS_DIR)


def bundled_zip(name):
    """A bundled add-on's file. An update from GitHub does not bring those it did not change: on Vega OS
    they stay in the Kodi package."""
    path = os.path.join(PAYLOAD, 'addons', name)
    return path if os.path.exists(path) else os.path.join(PACKAGED, 'addons', name)


def install_bundled(manifest):
    """Extract bundled add-ons that are missing or older. Returns ids extracted."""
    extracted = []
    for a in manifest['addons']:
        have = installed_version(a['id'])
        if have and vtuple(have) >= vtuple(a['version']) and not too_new(a['id'], have):
            continue
        log('installing %s %s (had %s)' % (a['id'], a['version'], have))
        extract_addon(bundled_zip(a['zip']), a['id'])
        extracted.append(a['id'])
    return extracted


def too_new(aid, version):
    return aid in HOLD and vtuple(version)[0] >= HOLD[aid]


def hold_updates():
    """Turn automatic updates off for the HOLD add-ons: the same rule as the add-on's
    "Auto-update" switch in Kodi. Kodi reads the rules again on UpdateLocalAddons."""
    import glob, re, sqlite3  # noqa: E401
    dbs = glob.glob(os.path.join(xbmcvfs.translatePath('special://database/'), 'Addons*.db'))
    dbs = [d for d in dbs if re.match(r'Addons\d+\.db$', os.path.basename(d))]
    if not dbs:
        log('no add-on database found', xbmc.LOGWARNING)
        return
    db = max(dbs, key=lambda d: int(re.sub(r'\D', '', os.path.basename(d))))
    try:
        con = sqlite3.connect(db, timeout=30)
        try:
            with con:
                for aid in HOLD:
                    # 1 = USER_DISABLED_AUTO_UPDATE; unique index on (addonID, updateRule)
                    con.execute('INSERT OR IGNORE INTO update_rules (addonID, updateRule) VALUES (?, 1)', (aid,))
        finally:
            con.close()
    except Exception as e:
        log('could not turn auto-update off for %s: %s' % (', '.join(HOLD), e), xbmc.LOGWARNING)


def keep_held(manifest, state):
    """If Kodi updated a HOLD add-on to a version Bingie cannot use, put the bundled one back."""
    hold_updates()
    bad = [a for a in manifest['addons'] if a['id'] in HOLD and too_new(a['id'], installed_version(a['id']) or '0')]
    if not bad:
        return
    for a in bad:
        log('downgrading %s %s to %s' % (a['id'], installed_version(a['id']), a['version']))
        extract_addon(bundled_zip(a['zip']), a['id'])
    xbmc.executebuiltin('UpdateLocalAddons', True)
    for a in bad:
        enable_addon(a['id'])
    write_menus(state, force=True)
    drop_menu_hash()
    save_state(state)
    if xbmc.getSkinDir() == SKIN:
        xbmc.executebuiltin('ReloadSkin()')


def enable_addon(aid):
    """Wait until Kodi has registered aid, then enable it. False if Kodi is stopping or never saw it."""
    for _ in range(60):
        try:
            det = rpc('Addons.GetAddonDetails', addonid=aid, properties=['enabled'])['addon']
            break
        except Exception:
            if monitor.waitForAbort(1):
                return False
    else:
        log('not registered: %s' % aid, xbmc.LOGERROR)
        return False
    if not det.get('enabled'):
        try:
            rpc('Addons.SetAddonEnabled', addonid=aid, enabled=True)
            log('enabled %s' % aid)
        except Exception as e:
            log('enable failed %s: %s' % (aid, e), xbmc.LOGERROR)
            return False
    return True


def enable_all(manifest):
    xbmc.executebuiltin('UpdateLocalAddons', True)
    for a in manifest['addons']:                      # manifest is in dependency order
        if not enable_addon(a['id']) and monitor.abortRequested():
            return False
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


def install_s4me():
    """Vega OS: install the Stream4Me bundled in the package. False if there is none."""
    if not os.path.exists(S4ME_ZIP):
        return False
    log('installing bundled Stream4Me')
    notify('Installing Stream4Me…', 8000)
    extract_addon(S4ME_ZIP, S4ME)
    xbmc.executebuiltin('UpdateLocalAddons', True)
    return enable_addon(S4ME)


def copy_if_missing(src, dst):
    if os.path.exists(src) and not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        return True
    return False


def s4me_templates(chosen):
    """Vega OS: default Stream4Me settings, never over settings the user already has
    (on Android the PC installer does this)."""
    try:                                 # else Stream4Me's first start logs "ERROR saving file"
        os.makedirs(os.path.join(S4ME_DATA, 'settings_channels'), exist_ok=True)
    except OSError as e:
        log('could not create the Stream4Me settings folder: %s' % e)
    if copy_if_missing(os.path.join(TEMPLATES, 's4me_settings.xml'), os.path.join(S4ME_DATA, 'settings.xml')):
        log('Stream4Me configured')
    if 'streamingcommunity' in chosen:
        copy_if_missing(os.path.join(TEMPLATES, 'streamingcommunity_data.json'),
                        os.path.join(S4ME_DATA, 'settings_channels', 'streamingcommunity_data.json'))


def configure_s4me():
    try:
        xbmcaddon.Addon(S4ME).setSetting('episode_info', 'true')   # TMDb stills/titles per episode
    except Exception as e:
        log('could not set S4Me episode_info: %s' % e, xbmc.LOGWARNING)


# ------------------------------------------------------------------- menus

def import_choice():
    """Vega OS: take over the sources the PC installer offers while it runs.

    The PC cannot write into Kodi's folders there, and every app has its own /tmp,
    so the installer serves its choice on the PC and maps this port to it (adb reverse)."""
    if not os.path.exists(S4ME_ZIP):                  # only in the Vega OS package
        return
    import urllib.request
    try:
        with urllib.request.urlopen(INSTALLER_URL + 'sources.json', timeout=3) as r:
            offer = json.loads(r.read().decode('utf-8'))
        chosen, light = offer['sources'], bool(offer.get('light'))
        if not (isinstance(chosen, list) and all(isinstance(c, str) for c in chosen)):
            raise ValueError('not a list of names')
    except Exception as e:
        log('no installer choice at %s (%s)' % (INSTALLER_URL, e))
        return
    try:
        with open(CONFIG, encoding='utf-8') as f:
            have = json.load(f)
            if have.get('sources') == chosen and bool(have.get('light')) == light:
                log('sources from the PC installer: unchanged')
                return
    except Exception:
        pass
    os.makedirs(PROFILE, exist_ok=True)
    with open(CONFIG, 'w', encoding='utf-8') as f:
        json.dump({'sources': chosen, 'light': light}, f)
    log('sources from the PC installer: %s%s' % (', '.join(chosen), ' (little memory)' if light else ''))


def tell_installer(what):
    """Vega OS: tell the PC installer something ('restart', 'done'). True if it took it.

    Not through the log: Vega OS drops log lines when there are many."""
    if not os.path.exists(S4ME_ZIP):
        return False
    import urllib.request
    try:
        with urllib.request.urlopen(INSTALLER_URL + what, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def write_guisettings(values):
    """Vega OS: set values in Kodi's guisettings.xml, for the next start. Only of use if Kodi
    is then stopped by force: a normal exit writes the file again."""
    import xml.etree.ElementTree as ET
    path = xbmcvfs.translatePath('special://profile/guisettings.xml')
    root = ET.parse(path).getroot() if os.path.exists(path) else ET.Element('settings', version='2')
    for sid, value in values.items():
        node = next((n for n in root.iter('setting') if n.get('id') == sid), None)
        if node is None:
            node = ET.SubElement(root, 'setting', id=sid)
        node.attrib.pop('default', None)
        node.text = value
    ET.ElementTree(root).write(path + '.new', encoding='utf-8')
    os.replace(path + '.new', path)


def skip_wizard():
    """Mark Bingie's first-run wizard as done, before Bingie is loaded for the first time.

    Returns the Kodi options it would have set; none if the user already went through it.
    (When the PC installer sets the skin itself, it does this too.)"""
    import sys
    sys.path.insert(0, os.path.join(HERE, 'resources', 'lib'))
    import bingie_skin
    path = xbmcvfs.translatePath('special://profile/addon_data/%s/settings.xml' % SKIN)
    try:
        text = ''
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                text = f.read()
        new = bingie_skin.skip_wizard(text)
        if new == text:
            return {}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + '.new', 'w', encoding='utf-8') as f:
            f.write(new)
        os.replace(path + '.new', path)
    except (OSError, ValueError) as e:
        log('could not skip the Bingie wizard: %s' % e, xbmc.LOGWARNING)
        return {}
    log('Bingie wizard skipped')
    tv = os.path.exists(S4ME_ZIP) or xbmc.getCondVisibility('System.Platform.Android')
    return bingie_skin.kodi_options(tv)


def restart_into_bingie(state):
    """Vega OS, add-ons just unpacked: have the PC installer restart Kodi, with Bingie as the skin
    if it was never switched to. True if Kodi is about to be stopped.

    Kodi reads the add-ons' translated texts only when it starts: until then Stream4Me's are
    empty and its channel menus, so all the rows, fail. Starting straight into Bingie also
    avoids loading it on top of everything else, which crashed a stick with 1 GB."""
    if not state.get('skin_switched'):
        values = {'lookandfeel.skin': SKIN}
        values.update({sid: 'true' if v else 'false' for sid, v in skip_wizard().items()})
        if light_mode():                              # both stay loaded in memory
            values.update({'lookandfeel.soundskin': '', 'lookandfeel.enablerssfeeds': 'false'})
        write_guisettings(values)
    return tell_installer('restart')


def chosen_sources():
    with open(PRESETS, encoding='utf-8') as f:
        presets = json.load(f)
    try:
        with open(CONFIG, encoding='utf-8') as f:
            chosen = json.load(f)['sources']
    except Exception:
        chosen = presets['default']
    chosen = [s for s in chosen if s in presets['sources']]
    if os.path.exists(S4ME_ZIP):
        # Vega OS: no Live TV, Kodi's repository has no IPTV Simple Client for it
        chosen = [s for s in chosen if not presets['sources'][s].get('live')]
    return presets, chosen


def light_mode():
    """True when the installer set this TV up for little memory (fewer home rows)."""
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return bool(json.load(f).get('light'))
    except Exception:
        return False


def menus_outdated(state):
    """The installer changed the sources or the light mode since the menus were written."""
    return state.get('sources') != chosen_sources()[1] or bool(state.get('light')) != light_mode()


def write_menus(state, force=False):
    """Write the Skin Shortcuts files for the chosen sources. Unless force (the
    sources changed), never overwrite a file the user has changed with Bingie's
    own menu editor (it saves there too)."""
    import sys
    sys.path.insert(0, os.path.join(HERE, 'resources', 'lib'))
    import bingie_menus
    presets, chosen = chosen_sources()
    os.makedirs(SSC_DIR, exist_ok=True)
    written = state.get('menus', {})
    changed = False
    light = light_mode()
    for fn, text in sorted(bingie_menus.menus(presets, chosen, light, state.get('live_rows', [])).items()):
        dst = os.path.join(SSC_DIR, fn)
        cur = md5(dst)
        if cur != hashlib.md5(text.encode('utf-8')).hexdigest():
            if not force and cur is not None and cur != written.get(fn) and not menu_is_ours(bingie_menus, dst):
                log('menu %s edited by user, kept' % fn)
                continue
            with open(dst, 'w', encoding='utf-8') as f:
                f.write(text)
            changed = True
        written[fn] = md5(dst)
    state['sources'] = chosen
    state['light'] = light
    state['menus'] = written
    if changed:
        drop_menu_hash()
    return changed


def menu_is_ours(bingie_menus, path):
    """The PC installer writes the same files, so their checksum alone does not tell who did."""
    try:
        with open(path, encoding='utf-8') as f:
            return bingie_menus.ours(f.read())
    except (OSError, ValueError):
        return False


def drop_menu_hash():
    try:
        os.remove(os.path.join(SSC_DIR, '%s.hash' % SKIN))  # force Bingie to rebuild its menus
    except OSError:
        pass


# ----------------------------------------------------------------- live TV

def live_sources():
    presets, chosen = chosen_sources()
    return [(s, presets['sources'][s]) for s in chosen if presets['sources'][s].get('live')]


# Pay TV channels that turn up in iptv-org's lists although they are not free to watch:
# they are left out. Their free siblings (Sky TG24, the DAZN and Pluto TV FAST channels) stay.
PAY_TV = re.compile(
    r'^(sky (?!tg ?24)|eurosport|bein|bt sport|tnt sports?\b|premier sports|canal\+|espn|viaplay|'
    r'movistar|m\+ |fox sports|nba tv|nfl network|nhl network|mlb network|setanta|hbo|cinemax|'
    r'showtime|starz|mgm\+|dazn [0-9]|dazn$|dazn bundesliga|dazn laliga)',
    re.I)
PLAYLIST_AGE = 20 * 3600                    # download the lists again after 20 hours


def free_channels(text):
    """The playlist without the pay TV channels. Returns (text, kept, dropped)."""
    out, block, kept, dropped = [], [], 0, 0
    for line in text.splitlines():
        if line.startswith('#EXTM3U'):
            out.append(line)
        elif line.startswith('#EXTINF'):
            block = [line]
        elif block and line.startswith('#'):
            block.append(line)
        elif block and line.strip():
            name = block[0].rsplit(',', 1)[-1].strip()
            if PAY_TV.match(name):
                dropped += 1
            else:
                out += block + [line]
                kept += 1
            block = []
    return '\n'.join(out) + '\n', kept, dropped


def playlist_file(sid):
    return os.path.join(IPTV_DATA, '%s.m3u' % sid)


def refresh_playlist(sid, url):
    """Keep a filtered copy of a live source's playlist next to IPTV Simple's settings.
    False if there is none (the first download failed)."""
    dst = playlist_file(sid)
    try:
        if time.time() - os.path.getmtime(dst) < PLAYLIST_AGE:
            return True
    except OSError:
        pass
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Kodi'})
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode('utf-8', 'replace')
        text, kept, dropped = free_channels(text)
        if not kept:
            raise ValueError('no channels')
        os.makedirs(IPTV_DATA, exist_ok=True)
        with open(dst + '.tmp', 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(dst + '.tmp', dst)
        log('live TV %s: %d channels, %d pay TV channels left out' % (sid, kept, dropped))
    except Exception as e:
        log('live TV %s: playlist not updated (%s)' % (sid, e), xbmc.LOGWARNING)
    return os.path.exists(dst)


def instance_xml(n, name, path):
    """IPTV Simple Client settings for one playlist (Kodi 20+ add-on instances)."""
    from xml.sax.saxutils import escape
    values = [
        ('kodi_addon_instance_name', name),
        ('kodi_addon_instance_enabled', 'true'),
        ('m3uPathType', '0'),                  # local playlist: our filtered copy
        ('m3uPath', path),
        ('m3uCache', 'true'),
        ('m3uRefreshMode', '2'),               # reload once a day...
        ('m3uRefreshHour', '4'),               # ...at 4 in the morning
        ('startNum', str(1 + 1000 * (n - 1))),  # each playlist its own channel numbers
    ]
    return '<settings version="2">\n%s</settings>\n' % ''.join(
        '    <setting id="%s">%s</setting>\n' % (k, escape(v)) for k, v in values)


def write_live(state, live):
    """One instance-settings-N.xml per live source; those we wrote before and no longer need go."""
    os.makedirs(IPTV_DATA, exist_ok=True)
    for n, (sid, src) in enumerate(live, 1):
        with open(os.path.join(IPTV_DATA, 'instance-settings-%d.xml' % n), 'w', encoding='utf-8') as f:
            f.write(instance_xml(n, src['name'].split(': ', 1)[-1], playlist_file(sid)))
    for n in range(len(live) + 1, len(state.get('live', [])) + 1):
        try:
            os.remove(os.path.join(IPTV_DATA, 'instance-settings-%d.xml' % n))
        except OSError:
            pass
    state['live'] = [sid for sid, _ in live]
    state['live_local'] = True
    log('live TV playlists: %s' % (', '.join(state['live']) or 'none'))


def install_from_repo(aid, bundled_deps=(), done_msg=None):
    """Install aid from Kodi's repository, answering its "install?" question. Kodi for Windows and
    macOS (and some Android builds) ship some binary add-ons switched off: those are turned on."""
    if xbmc.getCondVisibility('System.HasAddon(%s)' % aid):
        return True
    deadline = time.time() + 600               # Bingie's first-run screens may hide home for a while
    while not monitor.abortRequested() and not xbmc.getCondVisibility('Window.IsActive(home)'):
        if time.time() > deadline:
            return False
        monitor.waitForAbort(1)
    monitor.waitForAbort(3)

    def installed():
        if xbmc.getCondVisibility('System.HasAddon(%s)' % aid):
            log('%s installed' % aid)
            if done_msg:
                notify(done_msg, 8000)
            return True
        return False

    try:
        rpc('Addons.GetAddonDetails', addonid=aid, properties=['enabled'])
        bundled = True
    except Exception:
        bundled = False
    if bundled:
        for dep in tuple(bundled_deps) + (aid,):
            try:
                rpc('Addons.SetAddonEnabled', addonid=dep, enabled=True)
            except Exception as e:
                log('enable %s: %s' % (dep, e))
        for _ in range(20):
            if installed():
                return True
            monitor.waitForAbort(1)
    # A Kodi started for the first time may not have read its repository yet: if the add-on
    # is not found, have Kodi refresh the repository and ask again
    asked = False
    for attempt in range(4):
        if attempt:
            log('%s not found yet: refreshing the repositories' % aid)
            xbmc.executebuiltin('UpdateAddonRepos')
            monitor.waitForAbort(45)
        if monitor.abortRequested():
            return False
        log('installing %s' % aid)
        xbmc.executebuiltin('InstallAddon(%s)' % aid)
        deadline = time.time() + 30
        while time.time() < deadline and not monitor.abortRequested():
            if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
                xbmc.sleep(300)
                xbmc.executebuiltin('SendClick(yesnodialog,11)')
                asked = True
                break
            if xbmc.getCondVisibility('System.HasAddon(%s)' % aid):
                asked = True
                break
            xbmc.sleep(100)
        if asked:
            break
    if not asked:
        log('%s is not in the repositories of this Kodi' % aid, xbmc.LOGWARNING)
        return False
    deadline = time.time() + 300               # download, with its dependencies
    while time.time() < deadline and not monitor.abortRequested():
        if installed():
            return True
        monitor.waitForAbort(2)
    log('%s not installed' % aid, xbmc.LOGWARNING)
    return False


def install_iptv():
    """IPTV Simple Client, for live TV (with the player it needs)."""
    return install_from_repo(IPTV, ('inputstream.ffmpegdirect',),
                             'Live TV ready: the channels appear in a few minutes')


def install_adaptive():
    """InputStream Adaptive: StreamingCommunity's streams (HLS) play only through it; without it
    Kodi stops at the first video with "Add-on required"."""
    return install_from_repo(ADAPTIVE)


def group_path(label, wait=180):
    """The path of one of the TV channel groups once Kodi has loaded the channels:
    pvr://channels/tv/<group>@<client id>/. The client id is Kodi's own, kept in its TV database
    (JSON-RPC does not list pvr:// folders)."""
    import glob, sqlite3
    from urllib.parse import quote
    deadline = time.time() + wait
    while time.time() < deadline and not monitor.abortRequested():
        dbs = sorted(glob.glob(xbmcvfs.translatePath('special://database/TV*.db')),
                     key=lambda p: int(re.sub(r'\D', '', os.path.basename(p)) or 0))
        if dbs:
            try:
                con = sqlite3.connect('file:%s?mode=ro' % dbs[-1], uri=True, timeout=5)
                try:
                    row = con.execute('SELECT sName, iClientId FROM channelgroups WHERE bIsRadio = 0 '
                                      'AND iClientId > 0 AND lower(sName) = lower(?) LIMIT 1', (label,)).fetchone()
                finally:
                    con.close()
                if row:
                    return 'pvr://channels/tv/%s@%d/' % (quote(row[0]), row[1])
            except Exception as e:
                log('channel groups: %s' % e)
        monitor.waitForAbort(5)
    return None


SPORT_GROUP, SPORT_LABEL = 'Sports', 'Live TV: Sports'
BUILD_MENUS = ('RunScript(script.skinshortcuts,type=buildxml&mainmenuID=900&levels=1&group=mainmenu|powermenu|'
               'searchmenu|tmdbsearchmenu|moviehub|tvshowhub|newhub|musichub|customhub|somethinghub|mylisthub)')


def in_home_menu(text):
    try:
        with open(os.path.join(SSC_DIR, 'skin.bingie-10000-1.DATA.xml'), encoding='utf-8') as f:
            return text in f.read()
    except OSError:
        return False


def wait_menu_build(limit=120):
    """Wait while Skin Shortcuts is building Bingie's menus (it ignores a second request meanwhile)."""
    deadline = time.time() + limit
    while time.time() < deadline and not monitor.abortRequested() and \
            xbmc.getInfoLabel('Window(Home).Property(skinshortcuts-isrunning)') == 'True':
        monitor.waitForAbort(1)


def sport_row(state):
    """A home row with the free sports channels (the playlists' "Sports" group)."""
    path = group_path(SPORT_GROUP)
    rows = [[SPORT_LABEL, path]] if path else []
    if not path and state.get('live_rows'):
        return                                  # the channels not loaded yet this time: keep the row
    if rows == state.get('live_rows', []) and all(in_home_menu(p) for _, p in rows):
        return                                  # unchanged (the PC installer writes menus without it)
    wait_menu_build()                           # a build running now would miss the new row
    state['live_rows'] = rows
    write_menus(state, force=True)
    drop_menu_hash()
    save_state(state)
    log('home row %s: %s' % (SPORT_LABEL, path))
    if xbmc.getSkinDir() == SKIN:                # Bingie builds its menus only when it starts: ask now
        xbmc.executebuiltin(BUILD_MENUS)


def setup_live(state):
    live = live_sources()
    live = [(sid, src) for sid, src in live if refresh_playlist(sid, src['live']['m3u'])]
    if [sid for sid, _ in live] != state.get('live', []) or (live and not state.get('live_local')):
        write_live(state, live)
        save_state(state)
    if not live:
        if state.get('live_rows'):
            state['live_rows'] = []
            write_menus(state, force=True)
            save_state(state)
        return
    if not install_iptv():
        notify('Live TV: install "PVR IPTV Simple Client" from Kodi\'s add-ons', 10000)
        return
    sport_row(state)


# -------------------------------------------------------------------- skin

def special_here():
    """This add-on's folder as a special:// path: the same on every device, no spaces or backslashes."""
    for root in ('special://home/addons/', 'special://xbmc/addons/'):      # the second one on Vega OS
        if os.path.realpath(xbmcvfs.translatePath(root + ADDON_ID)) == os.path.realpath(HERE):
            return root + ADDON_ID
    return HERE.rstrip('/\\')


def patch_skin():
    """Add this kit's buttons to Bingie: "Next episode" in the player menu, the "Episodes" tab and the
    watchlist button in the info dialog; "My list" becomes the watchlist; "Categories" lists
    StreamingCommunity's titles. True if a file changed."""
    import sys
    sys.path.insert(0, os.path.join(HERE, 'resources', 'lib'))
    import bingie_categories, bingie_info, bingie_menus, bingie_osd  # noqa: E401
    categories = bingie_menus.SEARCH_FIRST in chosen_sources()[1]      # StreamingCommunity chosen
    watch = special_here() + '/resources/lib/watchlist.py'
    dialog = 'IncludesDialogVideoInfo.xml'
    changed = False
    for name, patch, done, what in (
            ('IncludesOSD.xml', bingie_osd.patch, bingie_osd.MARK, 'the "Next episode" button'),
            ('VideoFullScreen.xml', bingie_osd.patch_stop, bingie_osd.STOP_NEW, 'Back always stops the video'),
            ('IncludesBingie.xml', bingie_info.patch_details, bingie_info.OPEN, 'details hidden behind the tab'),
            (dialog, bingie_info.patch_dialog, bingie_info.MARK, 'the "Episodes" tab'),
            (dialog, lambda t: bingie_info.patch_watch(t, watch), bingie_info.WATCH_MARK, 'the watchlist button'),
            (dialog, bingie_info.patch_resume, bingie_info.RESUME, 'the time next to "Play"'),
            ('DialogVideoInfo.xml', lambda t: bingie_info.patch_watch_load(t, watch), bingie_info.WATCH_MARK,
             'the watchlist button\'s state'),
            ('IncludesBingie.xml', bingie_info.patch_watch_title, bingie_info.TITLE_NEW, 'the "Watchlist" title'),
            ('Custom_1114_MyList_Hub.xml', bingie_info.patch_watch_empty, bingie_info.EMPTY_NEW,
             'the empty watchlist\'s text'),
            ('IncludesHomeWidgets.xml', bingie_info.patch_watch_list, bingie_info.LIST_NEW, 'the watchlist\'s list'),
            ('IncludesHomeBingie.xml', bingie_info.patch_watch_focus, bingie_info.WATCH_MARK,
             'the empty watchlist\'s focus'),
            ('IncludesPaths.xml', lambda t: bingie_categories.patch(t, categories),
             bingie_categories.MARK if categories else '', 'StreamingCommunity in "Categories"')):
        path = os.path.join(ADDONS_DIR, SKIN, '1080i', name)
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read()
            new = patch(text)
            if done not in new:
                log('%s: anchor not found, without %s' % (name, what), xbmc.LOGWARNING)
            if new == text:
                continue
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                f.write(new)
            os.replace(tmp, path)
            changed = True
            log('%s: changed for %s' % (name, what))
        except OSError as e:
            log('%s not patched: %s' % (name, e), xbmc.LOGWARNING)
    return changed


def reload_skin_when_idle():
    """Reload Bingie once its home page is open and nothing plays. During Bingie's intro video a reload
    opens the video again; on a Fire TV with Vega OS the sound then got stuck once, on a black screen.
    If that moment does not come, the new files are read at Kodi's next start."""
    idle = 0
    for _ in range(240):
        idle = idle + 1 if xbmc.getCondVisibility('Window.IsActive(home) + !Player.HasMedia + '
                                                    'String.IsEmpty(Window(Home).Property(bingie_s4me_updates))') else 0
        if idle == 4:
            xbmc.executebuiltin('ReloadSkin()')
            log('skin reloaded')
            return
        if monitor.waitForAbort(0.5):
            return


def look_for_update(state):
    """Once a day: tell the user about a new release, once per release. The "Updates" page installs it."""
    if abs(time.time() - state.get('update_check', 0)) < 20 * 3600:
        return
    import sys
    sys.path.insert(0, os.path.join(HERE, 'resources', 'lib'))
    import bingie_update
    try:
        new = bingie_update.latest()['version']
    except bingie_update.UpdateError as e:
        log('no update check: %s' % e.__cause__)
        return
    state['update_check'] = int(time.time())
    if (bingie_update.vtuple(new) > bingie_update.vtuple(state.get('kit')) and state.get('update_told') != new
            and not xbmc.getCondVisibility('Player.HasMedia')):
        notify('Version %s is available: open "Updates" in the side menu' % new, 10000)
        state['update_told'] = new
    save_state(state)


KEYMAP = xbmcvfs.translatePath('special://profile/keymaps/bingie_s4me.xml')


def write_keymap():
    """During a video:
    - Up opens the player menu at its top row (resources/lib/osd_up.py) instead of jumping 10 minutes ahead;
    - the fast forward and rewind keys move in steps like Right and Left (see seek_steps), instead of
      playing at 2x to 32x, which stutters on a stream.
    Android remotes send keyboard keys; the rest send remote keys."""
    up = 'RunScript(%s)' % os.path.join(HERE, 'resources', 'lib', 'osd_up.py')
    keys = ('    <keyboard>%s<fastforward>StepForward</fastforward><rewind>StepBack</rewind></keyboard>\n'
            '    <remote>%s<forward>StepForward</forward><reverse>StepBack</reverse></remote>\n')
    up = '<up>%s</up>' % up
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!-- written by service.bingie.s4me: Up opens the player menu, fast forward and rewind move in steps -->\n'
            '<keymap>\n  <FullscreenVideo>\n' + keys % (up, up) +
            '  </FullscreenVideo>\n  <VideoOSD>\n' + keys % ('', '') + '  </VideoOSD>\n</keymap>\n')
    try:
        with open(KEYMAP, encoding='utf-8') as f:
            if f.read() == text:
                return
    except OSError:
        pass
    os.makedirs(os.path.dirname(KEYMAP), exist_ok=True)
    with open(KEYMAP, 'w', encoding='utf-8') as f:
        f.write(text)
    xbmc.executebuiltin('Action(reloadkeymaps)')
    log('keymap written')


SEEK = 'videoplayer.seeksteps'
SEEK_DEFAULT = [-600, -300, -180, -60, -30, -10, 10, 30, 60, 180, 300, 600]
SEEK_STEPS = [-10, 10]


def seek_steps(state):
    """Right and Left move 10 seconds per press. Kodi's default grows with each quick press (10 s, 30 s,
    1, 3, 5, 10 minutes), so a few presses land far away. Done once, and only over Kodi's default:
    what the user chooses in the settings stays."""
    if state.get('seek_steps'):
        return
    try:
        if rpc('Settings.GetSettingValue', setting=SEEK)['value'] == SEEK_DEFAULT:
            rpc('Settings.SetSettingValue', setting=SEEK, value=SEEK_STEPS)
            log('seek steps: 10 seconds')
        state['seek_steps'] = True
        save_state(state)
    except Exception as e:
        log('seek steps not set: %s' % e, xbmc.LOGWARNING)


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
    with open(os.path.join(PAYLOAD, 'manifest.json'), encoding='utf-8') as f:
        manifest = json.load(f)
    state = load_state()
    kit = manifest['version']

    import_choice()
    had_s4me = xbmc.getCondVisibility('System.HasAddon(%s)' % S4ME)
    if not had_s4me and not install_s4me():
        log('Stream4Me not installed, nothing to do', xbmc.LOGWARNING)
        notify('Install Stream4Me (plugin.video.s4me) first', 8000)
        return
    if os.path.isdir(TEMPLATES):
        s4me_templates(chosen_sources()[1])
        if light_mode() and copy_if_missing(os.path.join(TEMPLATES, 'advancedsettings_light.xml'),
                                            xbmcvfs.translatePath('special://profile/advancedsettings.xml')):
            log('little memory: smaller posters and backgrounds')

    sync_module()

    unpacked = not had_s4me
    if state.get('kit') != kit:
        notify('Installing Bingie…', 8000)
        hold_updates()
        extracted = install_bundled(manifest)
        if not enable_all(manifest):
            return
        configure_s4me()
        # a HOLD add-on put back: its newer version may have changed the menu files
        held = any(a in HOLD for a in extracted)
        write_menus(state, force=held or menus_outdated(state))
        if held:
            drop_menu_hash()
        state['kit'] = kit
        state['installed'] = extracted
        save_state(state)
        unpacked = unpacked or bool(extracted)
        log('setup %s done (%d add-ons installed)' % (kit, len(extracted)))
    elif menus_outdated(state):
        write_menus(state, force=True)                 # the installer changed the sources or light mode
        save_state(state)
        log('menus rewritten for sources %s' % ', '.join(state['sources']))
    if state.get('kit') == kit:
        keep_held(manifest, state)

    # Bingie updated or just installed: put the button back. A skin that is already showing
    # reads the file again only on a reload (on the first run Bingie's menu build reloads it,
    # or the Vega OS restart below loads it).
    write_keymap()
    seek_steps(state)
    reload = patch_skin() and state.get('skin_switched') and xbmc.getSkinDir() == SKIN

    if unpacked and os.path.exists(S4ME_ZIP) and restart_into_bingie(state):
        log('the PC installer restarts Kodi')
        monitor.waitForAbort(30)
        return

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
        if xbmc.getSkinDir() != SKIN:
            for sid, value in skip_wizard().items():
                try:
                    rpc('Settings.SetSettingValue', setting=sid, value=value)
                except Exception as e:
                    log('could not set %s: %s' % (sid, e), xbmc.LOGWARNING)
        if switch_skin():
            state['skin_switched'] = True
            save_state(state)
            if unpacked and os.path.exists(S4ME_ZIP):     # no installer to restart Kodi
                notify('Close and open Kodi once to see the channels', 15000)
            else:
                notify('Bingie ready: rows, search and "Continue watching"', 8000)
        else:
            notify('Select Bingie in Settings > Interface > Skin', 10000)

    tell_installer('done')
    install_adaptive()
    setup_live(state)
    if reload:
        reload_skin_when_idle()
    look_for_update(state)


if __name__ == '__main__':
    try:
        setup()
    except Exception:
        import traceback
        log(traceback.format_exc(), xbmc.LOGERROR)
    # Run once per Kodi start and exit. Do not linger: a long-running service
    # made a JSON-RPC Addons.SetAddonEnabled(false) hang during the Bravia test.
    log('done, exiting')
