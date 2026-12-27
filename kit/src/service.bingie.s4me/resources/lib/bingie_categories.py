# -*- coding: utf-8 -*-
"""Bingie's "Categories" page with StreamingCommunity's titles.

Pure Python (no Kodi modules), so it can be tested on a computer.

Bingie fills the page from TMDb, whose titles open nothing without a library. This puts
StreamingCommunity's archive, filtered by genre, first in each category's path variable;
channels/bingie_s4me.py (action "category") lists the titles. A category the user has given
another path in Bingie's settings keeps it.

    patch(text, on) -> IncludesPaths.xml text; on False (channel not chosen) takes the lines out

The service applies it at every Kodi start (a Bingie update replaces the file).
"""
import re

from bingie_menus import MODULE, s4me

MARK = '<!-- bingie_s4me category -->'
JAPAN = 110                              # the site's country id
# Bingie's variable: (kind, the site's genre ids, any of them)
CATEGORIES = {
    'ActionAdvantureMovies': ('movie', [4, 11]),
    'DramaMovies': ('movie', [1]),
    'ComedyMovies': ('movie', [12]),
    'FamilyMovies': ('movie', [16]),
    'HorrorMovies': ('movie', [7]),
    'DocumentaryMovies': ('movie', [24]),
    'AnimeMovies': ('movie', [19], JAPAN),
    'CrimeMovies': ('movie', [2]),
    'FantasyMovies': ('movie', [8]),
    'HistoryWarMovies': ('movie', [22, 9]),
    'AnimationMovies': ('movie', [19]),
    'MusicMovies': ('movie', [14]),
    'RomanceMovies': ('movie', [15]),
    'SciFiMovies': ('movie', [10]),
    'MysteryMovies': ('movie', [6]),
    'ThrillerMovies': ('movie', [5]),
    'WesternMovies': ('movie', [20]),
    'ActionAdvantureTVShows': ('tv', [13]),
    'DramaTVShows': ('tv', [1]),
    'ComedyTVShows': ('tv', [12]),
    'FamilyTVShows': ('tv', [16, 25]),
    'DocumentaryTVShows': ('tv', [24]),
    'CrimeTVShows': ('tv', [2]),
    'SciFiFantasyTVShows': ('tv', [3]),
    'WarPoliticsTVShows': ('tv', [17]),
    'AnimationTVShows': ('tv', [19]),
    'MysteryTVShows': ('tv', [6]),
    'WesternTVShows': ('tv', [20]),
}
OURS = re.compile(r'[ \t]*%s<value>[^\n]*\n' % re.escape(MARK))


def path(kind, genres, country=None):
    d = {'channel': MODULE, 'action': 'category', 'kind': kind, 'genres': genres}
    if country:
        d['country'] = country
    return s4me(d)


def patch(text, on=True):
    text = OURS.sub('', text)
    if not on:
        return text
    for name, args in CATEGORIES.items():
        # Path_Param_Limit adds &limit=3 while the list of categories is open: it only needs a background
        line = '\t\t%s<value>%s$VAR[Path_Param_Limit]</value>\n' % (MARK, path(*args))
        text = re.sub(r'(<variable name="%s">[ \t]*\r?\n)' % name, lambda m: m.group(1) + line, text, count=1)
    return text
