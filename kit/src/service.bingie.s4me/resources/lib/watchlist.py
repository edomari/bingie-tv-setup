# -*- coding: utf-8 -*-
"""The watchlist: films and series the user puts aside from Bingie's info dialog.

Run by the skin (bingie_info.patch_watch adds the calls and the button):
    RunScript(watchlist.py,state,<path of the item>)    when the dialog opens: sets the button's label
                                                        and the time next to "Play" (where the user stopped)
    RunScript(watchlist.py,toggle,<path of the item>)   the button: adds the title or takes it out
    RunScript(watchlist.py,closed)                      when the dialog closes on the watchlist page

It does not start Stream4Me, so the button is there quickly also on a slow TV: a Stream4Me item's path
is the item itself (base64 of its JSON). channels/bingie_s4me.py lists the titles (page "Watchlist").

The titles are in Stream4Me's profile folder, bingie_watchlist.json: {key: entry}. Everything above
main() is pure Python, so it can be tested on a computer.
"""
import base64, json, os, re, sys, time  # noqa: E401

try:
    from urllib.parse import unquote
except ImportError:
    from urllib import unquote

ME = 'bingie_s4me'
SC = 'streamingcommunity'
S4ME_URL = 'plugin://plugin.video.s4me/?'
LABEL_PROP = 'bingie_s4me_watch_label'       # the button shows while this home window property is set
RESUME_PROP = 'bingie_s4me_resume'           # shown next to "Play" (bingie_info.patch_resume)
RELOAD_PROP = 'bingie_s4me_watch_reload'     # part of the list's path: a new value reloads the page
EMPTY_CONTROL = 9714                         # on the empty page (bingie_info.FOCUS_XML)
ADD, REMOVE = 'Add to watchlist', 'Remove from watchlist'
NOT_CONTENT = ('search', 'mainlist', 'channel_config', 'setting_channel', 'configuracion', '')
# of an episode's details, those that are the series' own; the rest is looked up again by the list
SERIES_INFO = ('tmdb_id', 'imdb_id', 'tvdb_id', 'genre', 'studio', 'country', 'mpaa', 'status', 'castandrole')
DROP_INFO = ('playcount', 'overlay', 'tag', 'fanarts', 'posters')


def decode(path):
    """The Stream4Me item (a dict) of a plugin path, or None."""
    if not path.startswith(S4ME_URL):
        return None
    try:
        item = json.loads(base64.b64decode(unquote(path[len(S4ME_URL):].split('&')[0])).decode('utf-8'))
        return item if isinstance(item, dict) else None
    except Exception:
        return None


def norm(text):
    """Title without Kodi formatting, bullets or extra spaces, lower case (as in bingie_s4me.py)."""
    t = re.sub(r'\[/?(?:B|I|COLOR|UPPERCASE|LOWERCASE|CAPITALIZE|LIGHT|CR)[^\]]*\]', ' ', str(text or ''), flags=re.I)
    t = re.sub(r'\s+', ' ', t).strip()
    return re.sub(r'^[^\w]+|[^\w]+$', '', t, flags=re.U).lower()


def make_entry(item, sources):
    """(key, entry) of an item, or (None, None) if it is not a film or series of a known channel."""
    if not item or item.get('action', '') in NOT_CONTENT:
        return None, None
    il = item.get('infoLabels') or {}
    source = item.get('channel')
    if source == ME:                          # "Continue watching" of the channels without stable links
        source = item.get('source')
    if source not in sources:
        return None, None
    series = il.get('tvshowtitle') or ''
    media = il.get('mediatype') or ('tvshow' if series else 'movie')
    kind = 'movie' if media == 'movie' else 'tvshow'
    part = media in ('episode', 'season')     # the series goes in the list, not the episode
    name = (series if kind == 'tvshow' else '') or item.get('cw_name') or item.get('fulltitle') or il.get('title') or ''
    if not norm(name):
        return None, None

    info = {k: v for k, v in il.items() if (k in SERIES_INFO if part else k not in DROP_INFO)}
    entry = {'source': source, 'kind': kind, 'name': name, 'infoLabels': info, 'bare': part,
             'poster': (il.get('thumbnail') if part else '') or item.get('thumbnail') or il.get('thumbnail') or '',
             'fanart': item.get('contentFanart') or item.get('fanart') or ''}
    key = '%s:%s' % (source, norm(name))
    if source == SC:
        m = next((m for m in (re.search(r'/(?:iframe|watch|titles)/(\d+)(?:-([^/?]+))?', item.get(k) or '')
                              for k in ('url', 'referer', 'page_url', 'contentUrl')) if m), None)
        if not m:
            return None, None
        key = 'sc:' + m.group(1)
        entry.update({'title_id': int(m.group(1)), 'slug': m.group(2)})
    elif part:                                # reopen the series through the channel's search
        entry['item'] = {'channel': ME, 'action': 'open_title', 'source': source, 'cw_name': name, 'kind': 'tvshow'}
    else:
        entry['item'] = {k: v for k, v in item.items() if k not in ('infoLabels', 'context', 'itemlistPosition')}
    return item.get('wl_key') or key, entry


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, data):
    tmp = '%s.%s.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f)
    os.replace(tmp, path)


def toggle(path, key, entry):
    """Add the title, or take it out if it is there. True if it is now in the list."""
    data = load(path)
    if key in data:
        del data[key]
    else:
        data[key] = dict(entry, ts=int(time.time()))
    save(path, data)
    return key in data


def resume_time(item, key, progress):
    """Where the user stopped in this film or episode ("42:40", "1:05:09"), or ''. progress: "Continue
    watching", which remembers the last episode of each series."""
    entry = progress.get(key) or {}
    il = item.get('infoLabels') or {}
    if entry.get('kind') != 'movie' and any(str(il.get(k)) != str(entry.get(k)) for k in ('season', 'episode')):
        return ''
    m, s = divmod(int(entry.get('played') or 0), 60)
    h, m = divmod(m, 60)
    return ('%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)) if h or m or s else ''


def focus_empty_page():
    """If the last title was just taken out, move the focus from the list, now empty, to EMPTY_CONTROL.
    The page reads the list again in its own time: wait for it, some seconds at most."""
    import xbmc
    monitor = xbmc.Monitor()
    for _ in range(40):
        if monitor.waitForAbort(0.15) or not xbmc.getCondVisibility('Window.IsActive(1114)'):
            return
        if xbmc.getCondVisibility('!Container(1520).IsUpdating + !Integer.IsGreater(Container(1520).NumItems,0) + '
                                  '!Window.IsActive(movieinformation) + '
                                  '!Control.HasFocus(900) + !ControlGroup(9001).HasFocus()'):
            xbmc.executebuiltin('SetFocus(%d)' % EMPTY_CONTROL)
            return


def main():
    if sys.argv[1] == 'closed':
        focus_empty_page()
        return
    import xbmcgui, xbmcvfs  # noqa: E401
    here = os.path.dirname(os.path.abspath(__file__))
    store = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.s4me/bingie_watchlist.json')
    with open(os.path.join(os.path.dirname(here), 'payload', 'sources.json'), encoding='utf-8') as f:
        sources = json.load(f)['sources']
    action, path = sys.argv[1], ','.join(sys.argv[2:])
    item = decode(path)
    key, entry = make_entry(item, sources)
    win = xbmcgui.Window(10000)
    if not key:
        win.clearProperty(LABEL_PROP)
        return
    if action == 'toggle':
        listed = toggle(store, key, entry)
        win.setProperty(RELOAD_PROP, str(time.time()))
    else:
        listed = key in load(store)
        win.setProperty(RESUME_PROP, resume_time(item, key, load(
            os.path.join(os.path.dirname(store), 'bingie_continue.json'))))
    win.setProperty(LABEL_PROP, REMOVE if listed else ADD)


if __name__ == '__main__':
    main()
