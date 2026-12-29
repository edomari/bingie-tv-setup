# -*- coding: utf-8 -*-
# ------------------------------------------------------------
# Bingie bridge for Stream4Me channels.
#
# 1. Rows ("widgets") for the Bingie home and hubs, for any Stream4Me channel.
#    A row is a path through the channel's own menus, defined in
#    bingie_sources.json (next to this file):
#      json = {"channel": "bingie_s4me", "action": "widget", "source": "raiplay", "row": "movies"}
#
# 2. Search rows for Bingie's search window (Bingie appends the typed term):
#      json = {"channel": "bingie_s4me", "action": "search_row", "source": "raiplay"} + &text=
#
# 3. "Continue watching": S4Me's playback monitor
#    (platformcode/xbmc_videolibrary.py) calls record_progress() when
#    playback stops. We remember the last episode / film per title. While it
#    plays, _follow() saves too: at a pause, on leaving the video, every minute.
#      json = {"channel": "bingie_s4me", "action": "widget", "row": "continue"}
#    S4Me itself stores the resume point (db['viewed']) and asks to resume.
#    StreamingCommunity titles open the exact episode (and know the next one);
#    other channels reopen the title through the channel's search.
#
# 4. "Next episode" button in Bingie's player menu (the kit's service adds it
#    to the skin): when a StreamingCommunity episode starts, the playback monitor
#    calls playback_started(), which puts a path that plays the next episode in a
#    home window property; the button runs it:
#      json = {"channel": "bingie_s4me", "action": "play_next", "title_id": ..., ...}
#
# 5. "Episodes" tab in Bingie's info dialog for a series in "Continue watching"
#    (the kit's service adds it to the skin): the seasons, then one season's episodes:
#      json = {"channel": "bingie_s4me", "action": "seasons"} + &cw_from= + the row item's path
#      json = {"channel": "bingie_s4me", "action": "season_episodes", "title_id": ..., "season": ...}
#
# 6. "Watchlist": the titles chosen with the button in Bingie's info dialog
#    (resources/lib/watchlist.py of the kit's service adds and removes them):
#      json = {"channel": "bingie_s4me", "action": "watchlist"}
#
# 7. Bingie's "Categories" page: StreamingCommunity's titles of a genre
#    (resources/lib/bingie_categories.py of the kit's service points the page here):
#      json = {"channel": "bingie_s4me", "action": "category", "kind": "movie", "genres": [4, 11]}
# ------------------------------------------------------------

import importlib, json, os, re, sys, threading, time  # noqa: E401

from core.item import Item
from platformcode import config, logger

ME = 'bingie_s4me'
SC = 'streamingcommunity'
CONTINUE_MAX = 30
FINISHED_RATIO = 0.92  # as Kodi itself; S4Me's "watched" mark comes at 80%, 12 minutes before the end of an hour
SAVE_EVERY = 60        # seconds between two saves while a title plays
REMOVE_LABEL = 'Remove from Continue watching'
WATCH_REMOVE_LABEL = 'Remove from watchlist'
WATCH_RELOAD_PROP = 'bingie_s4me_watch_reload'
RELOAD_PROP = 'bingie_s4me_reload'  # widget paths append &reload=$INFO[Window(Home).Property(...)]
NEXT_PROP = 'bingie_s4me_next'      # the "Next episode" button runs this path (resources/lib/bingie_osd.py)
NEXT_LABEL_PROP = 'bingie_s4me_next_label'
EPISODES_TAG = 'bingie_s4me_episodes'  # items with this tag get the "Episodes" tab (resources/lib/bingie_info.py)
NOT_CONTENT = ('search', 'mainlist', 'channel_config', 'setting_channel', 'configuracion', '')


# ------------------------------------------------------------ helpers

def _presets():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bingie_sources.json'), encoding='utf-8') as f:
            return json.load(f)['sources']
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
        return {}


def _norm(text):
    """Title without Kodi formatting, bullets or extra spaces, lower case."""
    t = re.sub(r'\[/?(?:B|I|COLOR|UPPERCASE|LOWERCASE|CAPITALIZE|LIGHT|CR)[^\]]*\]', ' ', str(text or ''), flags=re.I)
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'^[^\w]+|[^\w]+$', '', t, flags=re.U)
    return t.lower()


def _module(source):
    return importlib.import_module('channels.' + source)


def _end_empty():
    # empty row: end the directory ourselves so S4Me doesn't add a
    # "no elements" placeholder (Bingie hides empty rows)
    import xbmcplugin
    xbmcplugin.endOfDirectory(int(sys.argv[1]), succeeded=True, cacheToDisc=False)


def _is_next_page(it):
    if it.nextPage:
        return True
    try:
        return _norm(it.title) == _norm(config.get_localized_string(30992))
    except Exception:
        return False


def _browsable(items):
    return [i for i in items or [] if i.action not in NOT_CONTENT and not _is_next_page(i)]


def _pick(items, step):
    items = _browsable(items)
    found = None
    if 'index' in step:
        found = items[step['index']] if len(items) > step['index'] else None
    elif 'title' in step:
        want = _norm(step['title'])
        for i in items:
            name = _norm(i.title)
            if (name == want if step.get('exact') else want in name) and \
               (not step.get('type') or i.contentType == step['type']):
                found = i
                break
    if found is None and step.get('fallback') == 'first' and items:
        found = items[0]
    return found


def _run(mod, it):
    return getattr(mod, it.action)(it) or []


def _resolve(source, row_id):
    p = _presets().get(source)
    row = next((r for r in (p or {}).get('rows', []) if r['id'] == row_id), None)
    if not row:
        logger.error('%s: unknown row %s/%s' % (ME, source, row_id))
        return []
    mod = _module(source)
    items = mod.mainlist(Item(channel=source, action='mainlist'))
    for step in row['path']:
        it = _pick(items, step)
        if it is None:
            logger.error('%s: %s/%s: no menu entry for %s' % (ME, source, row_id, step))
            return []
        if source == SC:
            it.newest = True                   # StreamingCommunity then skips its "next page" entry
        items = _run(mod, it)
    return _browsable(items)


# ------------------------------------------------------------ rows and search

def mainlist(item):
    # browsable list of every row (handy for "Add widget" browsing in the skin)
    lst = [Item(channel=ME, action='widget', row='continue', title='Continue watching', folder=True),
           Item(channel=ME, action='watchlist', title='Watchlist', folder=True)]
    for s, p in _presets().items():
        lst += [Item(channel=ME, action='widget', source=s, row=r['id'], title='%s: %s' % (p['name'], r['label']),
                     folder=True) for r in p['rows']]
    return lst


def widget(item):
    _ensure_hook()
    if item.row == 'continue':
        return continue_watching(item)
    try:
        itemlist = _resolve(item.source, item.row)
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
        itemlist = []
    if not itemlist:
        _end_empty()
        return None
    return itemlist


def _search(source, text):
    mod = _module(source)
    entries = [i for i in mod.mainlist(Item(channel=source, action='mainlist')) if i.action == 'search']
    it = entries[-1] if entries else Item(channel=source, action='search')
    return _browsable(mod.search(it, text))


def search_row(item):
    """Search one source for item.text (Bingie's search window: path ...&text= + typed term)."""
    _ensure_hook()
    text = (item.text or '').strip()
    itemlist = []
    if len(text) >= 2:
        try:
            itemlist = _search(item.source, text)
        except Exception:
            import traceback
            logger.error(traceback.format_exc())
    if not itemlist:
        _end_empty()
        return None
    return itemlist


# ------------------------------------------------------------ categories

CATEGORY_PAGE = 20     # titles per page: with "More titles" three full rows, under Bingie's limit of 25 per list
SITE_PAGE = 60         # titles per page of the site's archive: a multiple of CATEGORY_PAGE


def category(item):
    """StreamingCommunity's films (kind movie) or series (kind tv) of any of item.genres, the most
    watched first. item.offset: the title to start from. item.limit: only so many titles (the
    background of the list of categories)."""
    _ensure_hook()
    itemlist = []
    try:
        mod = _module(SC)
        offset, count = int(item.offset or 0), int(item.limit or CATEGORY_PAGE)
        url = '%s/it/archive?type=%s&sort=views&page=%d' % (_sc_host(), item.kind, offset // SITE_PAGE + 1)
        url += ''.join('&genre[]=%s' % g for g in item.genres)
        if item.country:
            url += '&country[]=%s' % item.country
        props = _sc_data(url)['props']
        first = offset % SITE_PAGE
        base = Item(channel=SC)
        itemlist = [mod.makeItem(n, t, base) for n, t in enumerate(props['titles'][first:first + count])]
        from core import support
        support.tmdb.set_infoLabels_itemlist(itemlist, seekTmdb=True)
        if itemlist and not item.limit and offset + count < int(props.get('totalCount') or 0):
            itemlist.append(Item(channel=ME, action='category', kind=item.kind, genres=item.genres,
                                 country=item.country, offset=offset + count, title='More titles',
                                 thumbnail=support.thumb(), folder=True))
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
    if not itemlist:
        _end_empty()
        return None
    return itemlist


# ------------------------------------------------------------ continue watching: storage

CONTINUE_FILE, WATCH_FILE = 'bingie_continue.json', 'bingie_watchlist.json'


def _load(name=CONTINUE_FILE):
    try:
        with open(os.path.join(config.get_data_path(), name), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _save(data, name=CONTINUE_FILE):
    path = os.path.join(config.get_data_path(), name)
    # unique temp name: S4Me may run two playback monitors at once
    tmp = '%s.%s.%s.tmp' % (path, os.getpid(), threading.get_ident())
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        try:
            os.remove(tmp)
        except OSError:
            pass


def _signal_reload(prop=RELOAD_PROP):
    try:
        import xbmc
        xbmc.executebuiltin('SetProperty(%s,%s,home)' % (prop, int(time.time())))
    except Exception:
        pass


# ------------------------------------------------------------ StreamingCommunity: exact episodes

def _sc_host():
    return config.get_channel_url(name=SC)


def _title_id(item):
    for u in (item.url, item.referer, item.page_url, item.contentUrl):
        m = re.search(r'/(?:iframe|watch|titles)/(\d+)', u or '')
        if m:
            return int(m.group(1))
    return None


def _episode_id(item):
    m = re.search(r'episode_id=(\d+)', item.url or '')
    return int(m.group(1)) if m else None


def _sc_data(url):
    return _module(SC).get_data(url)


def _find_slug(title_id, name):
    try:
        from urllib.parse import quote
    except ImportError:
        from urllib import quote
    data = _sc_data(_sc_host() + '/it/search?q=' + quote(name))
    titles = data['props']['titles']
    if titles and isinstance(titles[0], list):
        titles = [t for sub in titles for t in sub]
    for t in titles:
        if int(t.get('id', 0)) == title_id:
            return t.get('slug')
    return None


def _season(title_id, slug, number):
    data = _sc_data('%s/it/titles/%s-%s/season-%s' % (_sc_host(), title_id, slug, number))
    seasons = sorted(int(s['number']) for s in data['props']['title']['seasons'])
    eps = sorted(data['props']['loadedSeason']['episodes'], key=lambda e: int(e['number']))
    return seasons, eps


def _ep_info(ep, season):
    img = ep['images'][0].get('original_url') if ep.get('images') else ''
    return {'season': int(season), 'episode': int(ep['number']), 'episode_id': int(ep['id']),
            'ep_title': ep.get('name') or '', 'ep_plot': ep.get('plot') or '', 'ep_thumb': img or ''}


def _next_episode(entry):
    """Return info for the episode after entry's season/episode, or None."""
    slug = entry.get('slug') or _find_slug(entry['title_id'], entry['name'])
    if not slug:
        return None
    entry['slug'] = slug
    season, episode = entry['season'], entry['episode']
    seasons, eps = _season(entry['title_id'], slug, season)
    later = [e for e in eps if int(e['number']) > episode]
    if later:
        return _ep_info(later[0], season)
    for s in [s for s in seasons if s > season]:
        _, eps = _season(entry['title_id'], slug, s)
        if eps:
            return _ep_info(eps[0], s)
    return None


# ------------------------------------------------------------ continue watching: recording

def _source_of(item):
    sources = _presets()
    for c in (item.channel, item.contentChannel, item.from_channel):
        if c in sources:
            return c
    return None


_tracks = {}                    # id(item) -> what _follow() knows of the title that plays
_record_lock = threading.Lock()


def _follow(item, track):
    """Thread: save the position while the title plays, so that it is in "Continue watching" also when
    playback never ends properly (left paused in the background, Kodi closed by the system)."""
    import xbmc
    player, monitor = xbmc.Player(), xbmc.Monitor()
    playing_file, saved, was_paused, was_full = None, time.time(), False, False
    while True:
        try:
            if not player.isPlaying():
                return
            name = player.getPlayingFile()
            if playing_file not in (None, name):
                return                         # another video
            playing_file = name
            pos, total = player.getTime(), player.getTotalTime()
        except Exception:
            return                             # stopped between two calls
        if total > 0:
            track['pos'] = (pos, total)
            paused = xbmc.getCondVisibility('Player.Paused')
            full = xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)')
            left = was_full and not full
            if (paused and not was_paused) or left or (not paused and time.time() - saved >= SAVE_EVERY):
                saved = time.time()
                try:
                    with _record_lock:
                        if track.get('ended'):
                            return
                        if pos < total * FINISHED_RATIO:     # the end is handled once, by record_progress
                            _record(item, pos, total, False, reload=left)
                except Exception:
                    import traceback
                    logger.error(traceback.format_exc())
            was_paused, was_full = paused, full
        if monitor.waitForAbort(1):
            return


def record_progress(item, actual_time, total_time, marked):
    """Called by S4Me's playback monitor when playback ends."""
    if item.bingie_next:
        _clear_next(item.bingie_next)
    track = _tracks.pop(id(item), {})
    if track.get('pos'):
        actual_time, total_time = track['pos']     # S4Me stops counting at its "watched" mark
    finished = actual_time >= total_time * FINISHED_RATIO if total_time else bool(marked)
    with _record_lock:
        track['ended'] = True
        _record(item, actual_time, total_time, finished, marked=marked, known_next=track.get('next'))


def _record(item, actual_time, total_time, finished, marked=True, reload=True, known_next=None):
    """Put the title in "Continue watching"; a finished film leaves it, a finished episode gives way to the next."""
    source = _source_of(item)
    if not source:
        return
    if marked and not finished:
        # S4Me saves the resume point itself, but clears it at its "watched" mark
        from platformcode import platformtools
        platformtools.set_played_time(item.clone(played_time=actual_time))
    is_movie = item.contentType == 'movie'
    il = dict(item.infoLabels or {})
    name = item.contentSerieName or item.contentTitle or item.fulltitle or il.get('tvshowtitle') or il.get('title') or ''

    if source == SC:
        title_id = _title_id(item)
        if not title_id:
            logger.info('%s: no StreamingCommunity title id in %s' % (ME, item.url))
            return
        key = 'sc:%s' % title_id
    else:
        if not _norm(name):
            return
        key = '%s:%s' % (source, _norm(name))

    data = _load()
    if is_movie and finished:
        data.pop(key, None)
        _save(data)
        _signal_reload()
        return

    old = data.get(key, {})
    entry = {
        'source': source,
        'kind': 'movie' if is_movie else 'tvshow',
        'name': name,
        'poster': item.contentThumbnail or il.get('poster_path') or old.get('poster') or item.thumbnail or '',
        'fanart': item.contentFanart or item.fanart or old.get('fanart') or '',
        'infoLabels': {k: v for k, v in il.items() if k not in ('playcount', 'overlay', 'tag')},
        'ts': int(time.time()),
        'played': int(actual_time or 0),
        'total': int(total_time or 0),
        'finished': bool(finished),
    }
    if source == SC:
        entry.update({'title_id': title_id, 'slug': old.get('slug')})
    if not is_movie:
        entry.update({
            'season': int(item.contentSeason or item.season or il.get('season') or 1),
            'episode': int(item.contentEpisodeNumber or item.episode or il.get('episode') or 1),
            'episode_id': _episode_id(item) if source == SC else None,
            'ep_title': il.get('title') or '',
            'ep_plot': item.plot or il.get('plot') or '',
            'ep_thumb': item.thumbnail or '',
        })
        if finished:
            if source == SC:
                try:
                    nxt = known_next or _next_episode(entry)
                except Exception:
                    # no network, or the site does not answer: the series stays, at this episode
                    import traceback
                    logger.error(traceback.format_exc())
                    entry['finished'] = False
                    data[key] = entry
                    _save(data)
                    _signal_reload()
                    return
                if not nxt:
                    # series completed: drop it
                    data.pop(key, None)
                    _save(data)
                    _signal_reload()
                    return
                entry.update(nxt)
            else:
                # other channels: we only know the number of the next episode
                entry.update({'episode': entry['episode'] + 1, 'episode_id': None, 'ep_title': '', 'ep_plot': ''})
            entry.update({'played': 0, 'total': 0, 'finished': False, 'is_next': True})

    data[key] = entry
    # keep only the most recent titles
    for k in sorted(data, key=lambda k: data[k].get('ts', 0), reverse=True)[CONTINUE_MAX:]:
        data.pop(k, None)
    _save(data)
    if reload:
        _signal_reload()
    logger.info('%s: recorded' % ME, key, entry.get('season'), entry.get('episode'), entry['played'])


# ------------------------------------------------------------ "Next episode" button

def _clear_next(only=None):
    """Hide the button; with only, just if it still plays that path (a newer episode may own it)."""
    try:
        import xbmcgui
        win = xbmcgui.Window(10000)
        if only is None or win.getProperty(NEXT_PROP) == only:
            win.clearProperty(NEXT_PROP)
            win.clearProperty(NEXT_LABEL_PROP)
    except Exception:
        pass


def _episode_entry(item):
    """title_id, name, season and episode of a StreamingCommunity episode item, or None."""
    if item.contentType == 'movie' or _source_of(item) != SC:
        return None
    title_id = _title_id(item)
    il = dict(item.infoLabels or {})
    name = item.contentSerieName or item.fulltitle or il.get('tvshowtitle') or ''
    season = item.contentSeason or item.season or il.get('season')
    episode = item.contentEpisodeNumber or item.episode or il.get('episode')
    if not title_id or not name or not season or not episode:
        return None
    old = _load().get('sc:%s' % title_id, {})
    return {'title_id': title_id, 'name': name, 'season': int(season), 'episode': int(episode),
            'slug': old.get('slug'), 'poster': item.contentThumbnail or il.get('poster_path') or old.get('poster') or '',
            'fanart': item.contentFanart or item.fanart or old.get('fanart') or ''}


def playback_started(item):
    """Called by S4Me's playback monitor once playback runs: follow it, and offer the next episode, if any."""
    _clear_next()
    track = {}
    if _source_of(item):
        _tracks[id(item)] = track
        threading.Thread(target=_follow, args=(item, track)).start()
    try:
        entry = _episode_entry(item)
        nxt = _next_episode(entry) if entry else None
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
        return
    if not nxt:
        return
    track['next'] = nxt                        # for record_progress: the network may be gone by then
    path = 'plugin://plugin.video.s4me/?' + Item(
        channel=ME, action='play_next', title_id=entry['title_id'], slug=entry['slug'], name=entry['name'],
        season=nxt['season'], episode=nxt['episode'], episode_id=nxt['episode_id'], ep_title=nxt['ep_title'],
        ep_thumb=nxt['ep_thumb'], poster=entry['poster'], fanart=entry['fanart']).tourl()
    label = '%sx%02d' % (nxt['season'], nxt['episode']) + (' · ' + nxt['ep_title'] if nxt['ep_title'] else '')
    import xbmc, xbmcgui  # noqa: E401
    if not xbmc.Player().isPlaying():
        return                                 # stopped while we looked it up
    win = xbmcgui.Window(10000)
    win.setProperty(NEXT_LABEL_PROP, label)
    win.setProperty(NEXT_PROP, path)
    item.bingie_next = path                    # record_progress hides the button when this one ends
    logger.info('%s: next episode %s' % (ME, label))


def _episode_item(title_id, name, season, episode, episode_id, ep_title='', ep_plot='', ep_thumb='',
                  poster='', fanart='', **_):
    """The Stream4Me item that plays one StreamingCommunity episode."""
    se = '%sx%02d' % (season, episode)
    it = Item(channel=SC, action='findvideos', contentType='episode',
              url='%s/it/iframe/%s?episode_id=%s' % (_sc_host(), title_id, episode_id),
              title='%s · %s' % (name, se), fulltitle=name, show=name,
              contentSerieName=name, contentSeason=season, contentEpisodeNumber=episode,
              season=season, episode=episode, plot=ep_plot or '',
              contentThumbnail=poster, contentFanart=fanart)
    it.infoLabels = {'mediatype': 'episode', 'season': season, 'episode': episode,
                     'tvshowtitle': name, 'title': ep_title or se, 'plot': ep_plot or ''}
    it.thumbnail = ep_thumb or poster or ''
    it.fanart = fanart or ''
    return it


def play_next(item):
    """The "Next episode" button: stop this episode, then play the next one."""
    import xbmc
    _clear_next()
    it = _episode_item(item.title_id, item.name, item.season, item.episode, item.episode_id, ep_title=item.ep_title,
                       ep_thumb=item.ep_thumb, poster=item.poster, fanart=item.fanart)
    player = xbmc.Player()
    if player.isPlaying():
        # stop first: S4Me's monitor of this episode then saves where it stopped
        # ("Continue watching") and does not follow the next one
        player.stop()
        for _ in range(50):
            if not player.isPlaying():
                break
            xbmc.sleep(200)
        xbmc.sleep(1500)
    from platformcode import launcher
    launcher.run(it)


# ------------------------------------------------------------ "Episodes" tab

def seasons(item):
    """The seasons of the series whose "Continue watching" item has the path item.cw_from."""
    itemlist = []
    try:
        src = Item().fromurl(item.cw_from or '')
        title_id, name = _title_id(src), src.contentSerieName or src.fulltitle
        old = _load().get('sc:%s' % title_id, {})
        slug = old.get('slug') or _find_slug(title_id, name)
        data = _sc_data('%s/it/titles/%s-%s' % (_sc_host(), title_id, slug))
        import xbmc
        word = xbmc.getLocalizedString(20373) or 'Season'
        for number in sorted(int(s['number']) for s in data['props']['title']['seasons']):
            it = Item(channel=ME, action='season_episodes', title_id=title_id, slug=slug, name=name, season=number,
                      poster=src.contentThumbnail or old.get('poster') or '',
                      backdrop=src.contentFanart or old.get('fanart') or '',
                      title='%s %s' % (word, number), folder=True)
            itemlist.append(it)
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
    if not itemlist:
        _end_empty()
        return None
    return itemlist


def season_episodes(item):
    """The episodes of one season, from the first."""
    itemlist = []
    try:
        _, eps = _season(item.title_id, item.slug, item.season)
        itemlist = [_episode_item(item.title_id, item.name, poster=item.poster, fanart=item.backdrop,
                                  **_ep_info(ep, item.season)) for ep in eps]
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
    if not itemlist:
        _end_empty()
        return None
    return itemlist


# ------------------------------------------------------------ continue watching: the row

def _fmt_left(played, total):
    if not total or not played:
        return ''
    left = max(0, (total - played) // 60)
    return '%s min left' % left if left else ''


def continue_watching(item):
    data = _load()
    itemlist = []
    for key in sorted(data, key=lambda k: data[k].get('ts', 0), reverse=True):
        e = data[key]
        source = e.get('source') or SC             # entries from older versions are StreamingCommunity
        il = dict(e.get('infoLabels') or {})
        ctx = [{'title': REMOVE_LABEL, 'action': 'continue_remove', 'channel': ME, 'cw_key': key}]
        if e['kind'] == 'movie':
            sub = _fmt_left(e.get('played'), e.get('total'))
            il.update({'mediatype': 'movie', 'title': e['name']})
            label = e['name'] + (' · ' + sub if sub else '')
            if source == SC:
                it = Item(channel=SC, action='findvideos', contentType='movie',
                          url='%s/it/iframe/%s' % (_sc_host(), e['title_id']),
                          title=label, fulltitle=e['name'], contentTitle=e['name'], show=e['name'])
            else:
                it = Item(channel=ME, action='open_title', source=source, cw_name=e['name'], kind='movie',
                          title=label, contentType='movie', contentTitle=e['name'], folder=True)
        else:
            se = '%sx%02d' % (e['season'], e['episode'])
            sub = ('Next: ' + se) if e.get('is_next') else se
            left = _fmt_left(e.get('played'), e.get('total'))
            if left:
                sub += ' · ' + left
            if e.get('ep_title'):
                sub += ' · ' + e['ep_title']
            il.update({'mediatype': 'episode', 'season': e['season'], 'episode': e['episode'],
                       'tvshowtitle': e['name'], 'title': e.get('ep_title') or se,
                       'plot': e.get('ep_plot') or il.get('plot', '')})
            label = '%s · %s' % (e['name'], sub)
            if source == SC:
                url = '%s/it/iframe/%s' % (_sc_host(), e['title_id'])
                if e.get('episode_id'):
                    url += '?episode_id=%s' % e['episode_id']
                it = Item(channel=SC, action='findvideos', contentType='episode', url=url,
                          title=label, fulltitle=e['name'], show=e['name'],
                          contentSerieName=e['name'], contentSeason=e['season'], contentEpisodeNumber=e['episode'],
                          season=e['season'], episode=e['episode'],
                          contentThumbnail=e.get('poster'), contentFanart=e.get('fanart'))
                il['tag'] = EPISODES_TAG
            else:
                it = Item(channel=ME, action='open_title', source=source, cw_name=e['name'], kind='tvshow',
                          title=label, contentType='tvshow', contentSerieName=e['name'], folder=True)
        if e.get('total'):
            il['duration'] = e['total']
        il.pop('playcount', None)
        it.infoLabels = il
        it.thumbnail = e.get('poster') or e.get('ep_thumb') or ''
        it.fanart = e.get('fanart') or ''
        it.context = ctx
        itemlist.append(it)

    if not itemlist:
        _end_empty()
        return None
    return itemlist


def open_title(item):
    """Reopen a title of a channel without stable links: search it and open the match."""
    try:
        mod = _module(item.source)
        results = _search(item.source, item.cw_name)
        want = _norm(item.cw_name)
        match = next((r for r in results if want in (_norm(r.contentSerieName), _norm(r.contentTitle),
                                                     _norm(r.fulltitle), _norm(r.title))), None)
        match = match or (results[0] if results else None)
        if match:
            return _browsable(_run(mod, match))
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
    from platformcode import platformtools
    platformtools.dialog_notification(item.cw_name, 'Not found on this source any more')
    _end_empty()
    return None


def continue_remove(item):
    data = _load()
    if data.pop(item.cw_key, None) is not None:
        _save(data)
    _signal_reload()
    import xbmc
    xbmc.executebuiltin('Container.Refresh')


# ------------------------------------------------------------ watchlist

def _watch_item(key, e):
    """The Stream4Me item that opens a watchlist title: a film's sources, a series' episodes."""
    name, il = e['name'], dict(e.get('infoLabels') or {})
    movie = e['kind'] == 'movie'
    if e['source'] != SC:
        it = Item(**e['item'])
    elif movie:
        it = Item(channel=SC, action='findvideos', url='%s/it/iframe/%s' % (_sc_host(), e['title_id']))
    elif e.get('slug'):
        it = Item(channel=SC, action='episodios', url='%s/it/titles/%s-%s' % (_sc_host(), e['title_id'], e['slug']))
    else:                                      # the site did not tell the series' page: search it when opened
        it = Item(channel=ME, action='open_title', source=SC, cw_name=name, kind='tvshow')
    il['mediatype'] = e['kind']
    il['title' if movie else 'tvshowtitle'] = name
    if not movie:
        il['title'] = name                     # what Kodi shows as the title of a series
    it.infoLabels = il
    it.title, it.fulltitle = name, name
    it.thumbnail, it.fanart = e.get('poster') or '', e.get('fanart') or ''
    it.wl_key = key                            # its episodes inherit it: the button then knows the series
    it.context = [{'title': WATCH_REMOVE_LABEL, 'action': 'watchlist_remove', 'channel': ME, 'wl_key': key}]
    return it


def _complete(e):
    """Look up what the button could not know: a series' page on the site and, for one added
    from an episode, the series' own details. True if the entry changed."""
    changed = False
    if e['source'] == SC and e['kind'] != 'movie' and not e.get('slug'):
        try:
            e['slug'] = _load().get('sc:%s' % e['title_id'], {}).get('slug') or _find_slug(e['title_id'], e['name'])
            changed = bool(e['slug'])
        except Exception:
            import traceback
            logger.error(traceback.format_exc())
    if e.get('bare'):
        try:
            from core import tmdb
            it = Item(contentType='tvshow', contentSerieName=e['name'], fulltitle=e['name'], infoLabels=e['infoLabels'])
            it.contentType, it.contentSerieName = 'tvshow', e['name']
            tmdb.set_infoLabels_item(it, True)
            if it.infoLabels['plot']:
                e['infoLabels'] = {k: v for k, v in it.infoLabels.items() if k not in ('fanarts', 'posters')}
                e['poster'], e['fanart'] = e.get('poster') or it.thumbnail, e.get('fanart') or it.fanart
                e['bare'] = False
                changed = True
        except Exception:
            import traceback
            logger.error(traceback.format_exc())
    return changed


def watchlist(item):
    """The titles of the watchlist, the last one added first."""
    _ensure_hook()
    data = _load(WATCH_FILE)
    done = {k: e for k, e in data.items() if _complete(e)}
    if done:
        now = _load(WATCH_FILE)                # the button may have changed the list meanwhile
        now.update({k: e for k, e in done.items() if k in now})
        _save(now, WATCH_FILE)
    itemlist = []
    for key in sorted(data, key=lambda k: data[k].get('ts', 0), reverse=True):
        try:
            itemlist.append(_watch_item(key, data[key]))
        except Exception:                      # one bad entry must not hide the others
            import traceback
            logger.error(traceback.format_exc())
    if not itemlist:
        _end_empty()
        return None
    return itemlist


def watchlist_remove(item):
    data = _load(WATCH_FILE)
    if data.pop(item.wl_key, None) is not None:
        _save(data, WATCH_FILE)
    _signal_reload(WATCH_RELOAD_PROP)
    import xbmc
    xbmc.executebuiltin('Container.Refresh')


# ------------------------------------------------------------
# Keep our small patches in S4Me core files (an S4Me update may
# overwrite them): playback hook + episode content type.
# ------------------------------------------------------------

HOOK_MARK = '# bingie_s4me hook'
HOOK_ANCHOR = '        while platformtools.is_playing():\n            xbmc.sleep(300)\n'
HOOK_CODE = ('        ' + HOOK_MARK + '\n'
             '        try:\n'
             '            from channels import bingie_s4me\n'
             '            bingie_s4me.record_progress(item, actual_time, total_time, marked)\n'
             '        except Exception:\n'
             '            import traceback\n'
             '            logger.error(traceback.format_exc())\n')
# when playback runs: the "Next episode" button
START_MARK = '# bingie_s4me start hook'
START_ANCHOR = ('        while not platformtools.is_playing() and time.time() < time_limit:\n'
                '            time.sleep(1)\n')
START_CODE = ('        ' + START_MARK + '\n'
              '        try:\n'
              '            from channels import bingie_s4me\n'
              '            bingie_s4me.playback_started(item)\n'
              '        except Exception:\n'
              '            import traceback\n'
              '            logger.error(traceback.format_exc())\n')
# the hook of the earlier StreamingCommunity-only version (channels/bingie_sc.py)
OLD_HOOK_CODE = HOOK_CODE.replace('bingie_s4me', 'bingie_sc')
EPISODES_OLD = "        return 'episode', 'tvshows'\n"
EPISODES_NEW = "        return 'episode', 'episodes'  # bingie_s4me\n"


def _patch(path, src):
    """Return the patched source of one S4Me file (unchanged if nothing to do)."""
    name = os.path.basename(path)
    if name == 'xbmc_videolibrary.py':
        if HOOK_MARK not in src:
            if OLD_HOOK_CODE in src:
                src = src.replace(OLD_HOOK_CODE, HOOK_CODE)
            elif src.count(HOOK_ANCHOR) == 1:
                src = src.replace(HOOK_ANCHOR, HOOK_ANCHOR + HOOK_CODE)
            else:
                logger.error('%s: playback hook anchor not found in %s' % (ME, path))
        if START_MARK not in src:
            if src.count(START_ANCHOR) == 1:
                src = src.replace(START_ANCHOR, START_ANCHOR + START_CODE)
            else:
                logger.error('%s: start hook anchor not found in %s' % (ME, path))
        return src
    elif name == 'platformtools.py':
        if "'episode', 'episodes'" in src:      # ours, or the earlier version's
            return src
        if src.count(EPISODES_OLD) == 1:
            return src.replace(EPISODES_OLD, EPISODES_NEW)
    logger.error('%s: patch anchor not found in %s' % (ME, path))
    return src


def _ensure_hook():
    ok = True
    for parts in (('platformcode', 'xbmc_videolibrary.py'), ('platformcode', 'platformtools.py')):
        try:
            path = os.path.join(config.get_runtime_path(), *parts)
            with open(path, encoding='utf-8') as f:
                src = f.read()
            new = _patch(path, src)
            if new != src:
                # several rows run at once: nobody may read a half-written file
                tmp = '%s.%d.%d' % (path, os.getpid(), threading.get_ident())
                with open(tmp, 'w', encoding='utf-8') as f:
                    f.write(new)
                os.replace(tmp, path)
                logger.info('%s: patched %s' % (ME, path))
        except Exception:
            import traceback
            logger.error(traceback.format_exc())
            ok = False
    return ok


def enable_episode_info(item):
    """One-time setup: let S4Me fetch per-episode stills/titles from TMDb."""
    config.set_setting('episode_info', True)
    _ensure_hook()
    logger.info('%s: episode_info enabled' % ME)
