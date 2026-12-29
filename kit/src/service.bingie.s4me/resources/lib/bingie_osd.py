# -*- coding: utf-8 -*-
"""A "Next episode" button in Bingie's player menu (OSD).

Pure Python (no Kodi modules), so it can be tested on a computer.

Stream4Me plays one episode at a time: Kodi's own "Next" button has no playlist to
move on. When an episode of a series starts, channels/bingie_s4me.py works out the
next one and puts a plugin path that plays it in the home window property NEXT_PROP
(and its name in NEXT_LABEL_PROP). The button shows only while that property is set
and runs that path.

    patch(text) -> IncludesOSD.xml text with the button (unchanged if it already has it)
    patch_stop(text) -> VideoFullScreen.xml text that stops the video whenever it is left

The service applies it at every Kodi start (a Bingie update replaces the file).
"""
import re

MARK = '<!-- bingie_s4me next episode -->'
NEXT_PROP = 'bingie_s4me_next'
NEXT_LABEL_PROP = 'bingie_s4me_next_label'
BUTTON_ID = 9701
HAS_NEXT = '!String.IsEmpty(Window(Home).Property(%s)) + !VideoPlayer.Content(livetv)' % NEXT_PROP
RUN_NEXT = 'RunPlugin($INFO[Window(Home).Property(%s)])' % NEXT_PROP

# Bingie's own layout (the default): an icon in the top row, after "Play from beginning"
BINGIE_ANCHOR = re.compile(r'([ \t]*)<control type="button" id="209">\s*<description>Play From Beginning</description>'
                           r'.*?</control>\n', re.S)
BUTTON = '''{i}{mark}
{i}<control type="button" id="{id}">
{i}\t<description>Next episode</description>
{i}\t<width>$PARAM[topsize]</width>
{i}\t<height>$PARAM[topsize]</height>
{i}\t<font/>
{i}\t<label/>
{i}\t<texturefocus colordiffuse="$INFO[Skin.String(OSDBingieButtonsFocusColor)]">osd/slim/nexttrack_fo.png</texturefocus>
{i}\t<texturenofocus colordiffuse="$INFO[Skin.String(OSDBingieButtonsColor)]">osd/slim/nexttrack.png</texturenofocus>
{i}\t<onclick>Dialog.Close(VideoOSD)</onclick>
{i}\t<onclick>{run}</onclick>
{i}\t<visible>{has}</visible>
{i}</control>
'''
# the text under the top row while a button has the focus
DESC_ANCHOR = re.compile(r'([ \t]*)<variable name="osd_button_description">\n')
DESC = ('\t\t{mark}\n\t\t<value condition="Control.HasFocus({id})">[UPPERCASE]Next episode[/UPPERCASE]'
        '$INFO[Window(Home).Property({label}), · ,]</value>\n')
# the classic layout: its "Next" button
CLASSIC_NEXT = '<onclick condition="!VideoPlayer.Content(livetv)">PlayerControl(Next)</onclick>'
CLASSIC_NEW = ('<onclick condition="!VideoPlayer.Content(livetv) + String.IsEmpty(Window(Home).Property({p}))">'
               'PlayerControl(Next)</onclick>{mark}<onclick condition="{has}">{run}</onclick>')


def patch(text):
    if MARK in text:
        return text
    m = BINGIE_ANCHOR.search(text)
    d = DESC_ANCHOR.search(text)
    if not m or not d or text.count(CLASSIC_NEXT) != 1:
        return text                       # not the Bingie this was written for: leave it alone
    fmt = dict(mark=MARK, id=BUTTON_ID, run=RUN_NEXT, has=HAS_NEXT, label=NEXT_LABEL_PROP, p=NEXT_PROP)
    # from the end of the file backwards, so the earlier positions stay valid
    edits = sorted([(m.end(), BUTTON.format(i=m.group(1), **fmt)),
                    (d.end(), DESC.format(i=d.group(1), **fmt))], reverse=True)
    for pos, add in edits:
        text = text[:pos] + add + text[pos:]
    return text.replace(CLASSIC_NEXT, CLASSIC_NEW.format(**fmt))


# Leaving a video stops it (Bingie's "ForceVideoPlaybackStop"), except while the player menu's info
# panel is on: the video then stayed paused behind the lists and "Continue watching" never got it.
STOP_OLD = ('condition="!VideoPlayer.Content(livetv) + Skin.HasSetting(ForceVideoPlaybackStop) + '
            '![Skin.HasSetting(EnableOSDInfo)]"')
STOP_NEW = 'condition="!VideoPlayer.Content(livetv) + Skin.HasSetting(ForceVideoPlaybackStop)"'


def patch_stop(text):
    return text.replace(STOP_OLD, STOP_NEW)
