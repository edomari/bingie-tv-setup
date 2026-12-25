# -*- coding: utf-8 -*-
"""Build Bingie's Skin Shortcuts menu files for the chosen Stream4Me sources.

Pure Python (no Kodi modules): used by the add-on's service on the TV and by
the PC installer, so both always write the same menus.

    menus(presets, chosen, light=False, live_rows=()) -> {file name: xml text}

presets is the parsed sources.json; chosen is the ordered list of source ids
(the first one gets the first rows). light (TVs with little memory): only the
first home row of each source on the home screen; the hubs keep every row.
Live sources (with "live" in sources.json) are not Stream4Me channels: together
they add one "Live TV" row of Kodi's TV channels and a Live TV menu entry.
live_rows: more (label, path) rows of TV channels after it, e.g. one channel group
(the service finds the group's path once Kodi has loaded the channels).
"""
import base64, json  # noqa: E401
from xml.sax.saxutils import escape

try:
    from urllib.parse import quote
except ImportError:                       # Python 2 (old Kodi)
    from urllib import quote

MODULE = 'bingie_s4me'                    # the Stream4Me channel module of this kit
RELOAD = '&reload=$INFO[Window(Home).Property(bingie_s4me_reload)]'


def s4me(d):
    return 'plugin://plugin.video.s4me/?' + quote(base64.b64encode(json.dumps(d).encode()).decode())


def row_path(source, row):
    return s4me({'channel': MODULE, 'action': 'widget', 'source': source, 'row': row})


CONTINUE = (s4me({'channel': MODULE, 'action': 'widget', 'row': 'continue'}) + RELOAD)
CONTINUE_LABEL = 'Continue watching'
WATCHLIST = (s4me({'channel': MODULE, 'action': 'watchlist'}) +
             '&reload=$INFO[Window(Home).Property(bingie_s4me_watch_reload)]')
WATCHLIST_LABEL = 'Watchlist'
UPDATES = 'RunScript(service.bingie.s4me)'       # updates.py
LIVE = 'pvr://channels/tv/*'              # every TV channel of every PVR add-on
LIVE_LABEL = 'Live TV'
SEARCH_FIRST = 'streamingcommunity'       # when chosen, the search window shows only its results


def shortcut(label, action, icon='', default_id=None):
    d = '\t\t<defaultID>%s</defaultID>\n' % default_id if default_id else ''
    return ('\t<shortcut>\n\t\t<label>%s</label>\n\t\t<label2 />\n%s\t\t<icon>%s</icon>\n'
            '\t\t<thumb />\n\t\t<action>%s</action>\n\t</shortcut>\n'
            % (escape(label), d, escape(icon), escape(action)))


HEADER = '<?xml version="1.0" encoding="utf-8"?>\n<shortcuts>\n'


def doc(items):
    return HEADER + '%s</shortcuts>\n' % ''.join(items)


def ours(text):
    """True if this kit wrote the menu file; Bingie's own menu editor starts it differently
    (<?xml version='1.0' encoding='UTF-8'?>), so a menu the user has edited is recognised."""
    return text.replace('\r\n', '\n').startswith(HEADER)


def menus(presets, chosen, light=False, live_rows=()):
    srcs = presets['sources']
    live = [s for s in chosen if s in srcs and srcs[s].get('live')]
    chosen = [s for s in chosen if s in srcs and not srcs[s].get('live')]

    def row(s, r):
        return shortcut('%s: %s' % (srcs[s]['name'], r['label']), row_path(s, r['id']))

    def hub(kind):                       # every row of that kind, source by source
        return [row(s, r) for s in chosen for r in srcs[s]['rows'] if r['kind'] == kind]

    home = []                            # each source's home rows, in the configured order
    for s in chosen:
        by_id = {r['id']: r for r in srcs[s]['rows']}
        ids = [i for i in srcs[s].get('home', []) if i in by_id]
        home += [row(s, by_id[i]) for i in (ids[:1] if light else ids)]
    if live:
        home.append(shortcut(LIVE_LABEL, LIVE))
        home += [shortcut(label, path) for label, path in live_rows]

    # Only rows that play: Bingie's own default rows (Trakt trending and popular, IMDb top rated)
    # come from TMDb and open nothing without a library, so they are left out
    files = {
        'skin.bingie-10000-1.DATA.xml': doc([shortcut(CONTINUE_LABEL, CONTINUE)] + home),
        'skin.bingie-moviehub.DATA.xml': doc(hub('movie')),
        'skin.bingie-tvshowhub.DATA.xml': doc([shortcut(CONTINUE_LABEL, CONTINUE)] + hub('tv')),
    }

    # Bingie's "My list" page: the watchlist (Bingie's own needs Kodi's library or a Trakt account)
    files['skin.bingie-mylisthub.DATA.xml'] = doc([shortcut(WATCHLIST_LABEL, WATCHLIST)])

    # Side menu: Bingie's entries + one entry per source opening the full channel
    side = [
        shortcut('$LOCALIZE[137]', 'ActivateWindow(1109,return)', 'shortcuts/search.png'),
        shortcut('$LOCALIZE[10000]', 'ActivateWindow(home,return)', 'shortcuts/home.png'),
        shortcut('$LOCALIZE[31227]', 'ActivateWindow(1112,return)', 'shortcuts/new.png'),
        shortcut('$LOCALIZE[31566]', 'ActivateWindow(1110,return)', 'shortcuts/tv.png', 'shows'),
        shortcut('$LOCALIZE[342]', 'ActivateWindow(1111,return)', 'shortcuts/clapperboard.png', 'movies'),
    ]
    side += [shortcut(srcs[s]['name'], 'ActivateWindow(Videos,"%s",return)' % s4me({'channel': s, 'action': 'mainlist'}),
                      'shortcuts/antenna.png') for s in chosen]
    if live:                             # Bingie's own Live TV page (channels, guide, search)
        side.append(shortcut('$LOCALIZE[31088]', 'ActivateWindow(1116,return)', 'shortcuts/antenna.png'))
    side += [
        shortcut('$LOCALIZE[31025]', 'ActivateWindow(1119,return)', 'shortcuts/categories.png'),
        shortcut(WATCHLIST_LABEL, 'ActivateWindow(1114,return)', 'shortcuts/mylist.png'),
        shortcut('Updates', UPDATES, 'common/check-updates.png'),
    ]
    files['skin.bingie-mainmenu.DATA.xml'] = doc(side)

    # Search window: results only from the sources (Bingie appends the typed term). With
    # StreamingCommunity chosen, only its row: the other sources' search results are poor.
    # Bingie shows searchmenu when Kodi's library has films or series and tmdbsearchmenu (TMDb
    # results by default, which open nothing) when it has none: both get the same rows.
    searched = [SEARCH_FIRST] if SEARCH_FIRST in chosen else chosen
    search = doc([shortcut(srcs[s]['name'], s4me({'channel': MODULE, 'action': 'search_row', 'source': s}) + '&text=')
                  for s in searched])
    files['skin.bingie-searchmenu.DATA.xml'] = search
    files['skin.bingie-tmdbsearchmenu.DATA.xml'] = search
    return files
