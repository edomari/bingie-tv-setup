# -*- coding: utf-8 -*-
"""An "Episodes" tab in Bingie's info dialog, for the series in "Continue watching".

Pure Python (no Kodi modules), so it can be tested on a computer.

Bingie's own "More episodes" button needs Kodi's library. This adds a button after it
that opens a panel like Bingie's "More like this": the seasons on the left (from the first),
the episodes of the selected season on the right. channels/bingie_s4me.py lists both.
The button shows only for the items that module tags with TAG.

    patch_dialog(text) -> IncludesDialogVideoInfo.xml text (unchanged if already done)
    patch_details(text) -> IncludesBingie.xml text: hides the title's details behind the panel

It also adds the watchlist (resources/lib/watchlist.py keeps it):

    patch_watch(text, script) -> IncludesDialogVideoInfo.xml text: the "Add to watchlist" button
    patch_watch_load(text, script) -> DialogVideoInfo.xml text: asks for the button when the dialog opens
    patch_resume(text) -> IncludesDialogVideoInfo.xml text: "Play" also says where the user stopped
    patch_watch_title(text) -> IncludesBingie.xml text: Bingie's "My list" page is called "Watchlist"
    patch_watch_empty(text) -> Custom_1114_MyList_Hub.xml text: what the empty page says
    patch_watch_list(text) -> IncludesHomeWidgets.xml text: the page's list also stays there when empty
    patch_watch_focus(text) -> IncludesHomeBingie.xml text: lets the empty page have the focus

The service applies them at every Kodi start (a Bingie update replaces the files).
"""
import base64, json, re  # noqa: E401

MARK = '<!-- bingie_s4me episodes -->'
TAG = 'bingie_s4me_episodes'
TAB = 'bingie_s4me_episodes'
BUTTON, SEASONS, EPISODES = 9710, 9711, 9712
SIMILAR = 'String.IsEqual(Window.Property(AdditionalInfo),similar)'
OPEN = 'String.IsEqual(Window.Property(AdditionalInfo),%s)' % TAB
SEASONS_PATH = ('plugin://plugin.video.s4me/?%s&amp;cw_from=$INFO[ListItem.FileNameAndPath]' % base64.b64encode(
    json.dumps({'channel': 'bingie_s4me', 'action': 'seasons'}).encode()).decode().replace('=', '%3D'))

BUTTON_XML = '''
							{mark}
							<control type="radiobutton" id="{button}">
								<visible>String.Contains(ListItem.Tag,{tag})</visible>
								<include>Bingie_InfoDialog_Button_Default_Defs</include>
								<include content="Bingie_InfoDialog_Button_Texture">
									<param name="radiotexture" value="dialogs/videoinfo/info/more_episodes.png"/>
								</include>
								<label>$LOCALIZE[20360]</label>
								<radioposy>22</radioposy>
								<radioposx>18</radioposx>
								<radiowidth>24</radiowidth>
								<radioheight>24</radioheight>
								<onclick>SetProperty(AdditionalInfo,{tab})</onclick>
								<onclick>SetFocus({seasons})</onclick>
							</control>
'''

SEASON_LABEL = '''						<control type="label">
							<width>550</width>
							<height>63</height>
							<aligny>center</aligny>
							<font>Plots</font>
							<textoffsetx>20</textoffsetx>
							<textoffsety>8</textoffsety>
							<label>$INFO[ListItem.Label]</label>
							<textcolor>$INFO[Skin.String({color})]</textcolor>{visible}
						</control>
'''
FRAME = '''						<control type="image">
							<visible>{visible}</visible>
							<width>550</width>
							<height>65</height>
							<texture border="10" background="true" colordiffuse="$INFO[Skin.String({color})]">bingie/border/default_button_focus.png</texture>
						</control>
'''
PANEL_XML = '''			{mark}
			<control type="group">
				<visible allowhiddenfocus="true">{open}</visible>
				<include>Animation_Right_DialogInfo</include>
				<control type="list" id="{seasons}">
					<top>346</top>
					<left>139</left>
					<width>550</width>
					<height>560</height>
					<orientation>vertical</orientation>
					<include>ScrollTime</include>
					<onright>{episodes}</onright>
					<onleft>ClearProperty(AdditionalInfo)</onleft>
					<onleft>SetFocus(8000)</onleft>
					<onback>ClearProperty(AdditionalInfo)</onback>
					<onback>8000</onback>
					<onclick>SetFocus({episodes})</onclick>
					<itemlayout width="550" height="70">
{label}					</itemlayout>
					<focusedlayout width="550" height="70">
{frame_on}{frame_off}{label_on}{label_off}					</focusedlayout>
					<content>{path}</content>
				</control>
				<control type="fixedlist" id="{episodes}">
					<top>-153</top>
					<left>781</left>
					<width>1100</width>
					<height>1280</height>
					<orientation>vertical</orientation>
					<focusposition>1</focusposition>
					<preloaditems>2</preloaditems>
					<include>ScrollTime</include>
					<onleft>{seasons}</onleft>
					<onback>{seasons}</onback>
					<onclick>Dialog.Close(movieinformation)</onclick>
					<onclick>RunPlugin($ESCINFO[Container({episodes}).ListItem.FileNameAndPath])</onclick>
					<animation effect="fade" start="100" end="0" time="0" condition="Container({episodes}).IsUpdating">Conditional</animation>
					<itemlayout width="1050" height="280">
{episode}					</itemlayout>
					<focusedlayout width="1050" height="280">
{episode}					</focusedlayout>
					<content>$INFO[Container({seasons}).ListItem.FolderPath]</content>
				</control>
				<control type="image">
					<visible>Control.HasFocus({episodes}) + Integer.IsGreater(Container({episodes}).NumItems,0)</visible>
					<top>127</top>
					<left>781</left>
					<width>episodes_thumb_width</width>
					<height>episodes_thumb_height</height>
					<texture background="true" border="10">$INFO[Skin.String(thumbsborder_focused),bingie/border/thumb_fo_,.png]</texture>
					<colordiffuse>$INFO[Skin.String(ViewDetailsBorderFocusColor)]</colordiffuse>
					<bordersize>2</bordersize>
				</control>
				<include content="Busy_Spinner">
					<param name="centerleft" value="67%"/>
					<param name="centertop" value="50%"/>
					<param name="visibility" value="{open} + [Container({seasons}).IsUpdating | Container({episodes}).IsUpdating]"/>
					<param name="size" value="100"/>
				</include>
			</control>

'''
EPISODE = '''						<control type="image">
							<width>episodes_thumb_width</width>
							<height>episodes_thumb_height</height>
							<bordersize>8</bordersize>
							<texture background="true" diffuse="diffuse/wide.png" fallback="video.png">$INFO[ListItem.Art(thumb)]</texture>
							<aspectratio scalediffuse="false" align="center" aligny="center">scale</aspectratio>
						</control>
						<control type="group">
							<animation effect="fade" start="100" end="50" time="150" condition="!Control.HasFocus({episodes})">Conditional</animation>
							<left>495</left>
							<control type="label">
								<top>41</top>
								<width>555</width>
								<height>35</height>
								<font>Reg30</font>
								<textcolor>$INFO[Skin.String(BingieLabelTextColor)]</textcolor>
								<label>[B]$INFO[ListItem.Episode,,. ]$INFO[ListItem.Title][/B]</label>
							</control>
							<control type="textbox">
								<top>88</top>
								<width>555</width>
								<height>135</height>
								<font>Reg26</font>
								<textcolor>$INFO[Skin.String(BingiePlotTextColor)]</textcolor>
								<label>$INFO[ListItem.Plot]</label>
							</control>
						</control>
'''

BUTTON_ANCHOR = re.compile(r'[ \t]*<!-- Trailer -->\s*<control type="radiobutton" id="54">')
PANEL_ANCHOR = re.compile(r'[ \t]*<!--Similar List-->\s*<control type="fixedlist" id="352">')


def _hide(text):
    """Wherever the details are hidden while "More like this" is open, hide them for the tab too."""
    both = '[%s | %s]' % (SIMILAR, OPEN)
    return ''.join(line.replace(SIMILAR, both) if 'start="100" end="0"' in line or '!' + SIMILAR in line
                   or '![Skin.HasSetting(UseBingieInfoDialog)' in line else line for line in text.splitlines(True))


def _panel():
    names = dict(mark=MARK, open=OPEN, seasons=SEASONS, episodes=EPISODES, path=SEASONS_PATH)
    focus = 'Control.HasFocus(%d)' % SEASONS

    def label(color, visible=''):
        return SEASON_LABEL.format(color=color, visible=visible and '\n\t\t\t\t\t\t\t<visible>%s</visible>' % visible)
    return PANEL_XML.format(
        label=label('BingieButtonTextColor'),
        frame_on=FRAME.format(visible=focus, color='ViewDetailsBorderFocusColor'),
        frame_off=FRAME.format(visible='!' + focus, color='ViewDetailsBorderUnfocusColor'),
        label_on=label('BingieSecondaryButtonFocusTextColor', focus),
        label_off=label('BingieButtonTextColor', '!' + focus),
        episode=EPISODE.format(episodes=EPISODES), **names)


def patch_dialog(text):
    if MARK in text:
        return text
    start = text.find('<include name="BingieInfo">')
    button = BUTTON_ANCHOR.search(text, start)
    panel = PANEL_ANCHOR.search(text, start)
    if start < 0 or not button or not panel or button.start() > panel.start():
        return text                       # not the Bingie this was written for: leave it alone
    return (text[:start] + _hide(text[start:button.start()]) +
            BUTTON_XML.format(mark=MARK, button=BUTTON, seasons=SEASONS, tag=TAG, tab=TAB) +
            _hide(text[button.start():panel.start()]) + _panel() + text[panel.start():])


def patch_details(text):
    return text if OPEN in text else _hide(text)


# ------------------------------------------------------------ watchlist

WATCH_MARK = '<!-- bingie_s4me watchlist -->'
WATCH_BUTTON = 9713
WATCH_EMPTY = 9714         # has the focus while the watchlist page is empty (also in watchlist.py)
WATCH_LABEL = 'Window(Home).Property(bingie_s4me_watch_label)'   # set by watchlist.py for films and series
WATCH_XML = '''
							{mark}
							<control type="radiobutton" id="{button}">
								<visible>!String.IsEmpty({label})</visible>
								<include>Bingie_InfoDialog_Button_Default_Defs</include>
								<textureradioonfocus colordiffuse="$INFO[Skin.String(BingieSecondaryButtonFocusTextColor)]">{icons}minus.png</textureradioonfocus>
								<textureradioonnofocus colordiffuse="$INFO[Skin.String(BingieButtonTextColor)]">{icons}minus.png</textureradioonnofocus>
								<textureradioofffocus colordiffuse="$INFO[Skin.String(BingieSecondaryButtonFocusTextColor)]">{icons}plus.png</textureradioofffocus>
								<textureradiooffnofocus colordiffuse="$INFO[Skin.String(BingieButtonTextColor)]">{icons}plus.png</textureradiooffnofocus>
								<selected>String.StartsWith({label},Remove)</selected>
								<label>$INFO[{label}]</label>
								<radioposx>19</radioposx>
								<radioposy>22</radioposy>
								<radiowidth>22</radiowidth>
								<radioheight>22</radioheight>
								<onclick>RunScript({script},toggle,$ESCINFO[ListItem.FileNameAndPath])</onclick>
							</control>
'''
LOAD_ANCHOR = re.compile(r'[ \t]*<onload\b')
LOAD_BLOCK = re.compile(r'\t%s\n(?:\t<on(?:un)?load\b[^\n]*(?:bingie_s4me|watchlist\.py)[^\n]*\n)+' % re.escape(WATCH_MARK))
LOAD_XML = '''	{mark}
	<onload>ClearProperty(bingie_s4me_watch_label,Home)</onload>
	<onload>ClearProperty(bingie_s4me_resume,Home)</onload>
	<onload condition="String.StartsWith(ListItem.FileNameAndPath,plugin://plugin.video.s4me/)">RunScript({script},state,$ESCINFO[ListItem.FileNameAndPath])</onload>
	<onunload condition="Window.IsActive(1114)">RunScript({script},closed)</onunload>
	<onunload>ClearProperty(bingie_s4me_watch_label,Home)</onunload>
	<onunload>ClearProperty(bingie_s4me_resume,Home)</onunload>
'''
TITLE_OLD = '<value condition="Window.IsActive(1114)">[CAPITALIZE]$LOCALIZE[31534][/CAPITALIZE]</value>'
TITLE_NEW = '<value condition="Window.IsActive(1114)">Watchlist</value>'
EMPTY_OLD = '<label>$VAR[MyListLabel]</label>'
EMPTY_NEW = ('<label>Your watchlist is empty.[CR]Open a film or a series and choose "Add to watchlist".</label>'
             '<visible>!$EXP[IsMainMenuOpened]</visible>')     # the side menu opens over it


def patch_watch(text, script):
    """After "More episodes" and "Episodes", before "Trailer". script: the path of watchlist.py."""
    start = text.find('<include name="BingieInfo">')
    button = BUTTON_ANCHOR.search(text, start)
    if WATCH_MARK in text:                       # there already; the kit's folder may have changed (Vega OS)
        return re.sub(r'RunScript\([^,()]*watchlist\.py,toggle', lambda m: 'RunScript(%s,toggle' % script, text)
    if start < 0 or not button:
        return text
    return text[:button.start()] + WATCH_XML.format(
        mark=WATCH_MARK, button=WATCH_BUTTON, label=WATCH_LABEL, script=script,
        icons='dialogs/videoinfo/info/') + text[button.start():]


def patch_watch_load(text, script):
    text = LOAD_BLOCK.sub('', text)              # an earlier version of these lines is replaced
    first = LOAD_ANCHOR.search(text)
    if WATCH_MARK in text or not first:
        return text
    return text[:first.start()] + LOAD_XML.format(mark=WATCH_MARK, script=script) + text[first.start():]


RESUME = '$INFO[Window(Home).Property(bingie_s4me_resume), · ,]'      # set by watchlist.py
PLAY_BUTTON = re.compile(r'<control type="radiobutton" id="(?:80|90)">.*?</control>', re.S)
WIDE = '<width>660</width>'                # the other buttons: 550; room for "Play Season 10: Episode 12 · 1:12:05"
BUTTON_LIST = re.compile(r'(<control type="grouplist" id="8000">\s*<width>)550(</width>)')     # cuts its buttons at its width


def patch_resume(text):
    """The time next to the labels of "Play" and "Resume"."""
    def button(m):
        b = m.group(0)
        if RESUME not in b:
            b = b.replace('</label>', RESUME + '</label>', 1)
        if WIDE not in b:                  # before the include with the usual width: Kodi takes the first
            b = b.replace('>', '>\n\t\t\t\t\t\t\t\t' + WIDE, 1)
        return b
    start = text.find('<include name="BingieInfo">')
    if start < 0:
        return text
    return text[:start] + BUTTON_LIST.sub(
        r'\g<1>800\2', PLAY_BUTTON.sub(button, text[start:], count=2), count=1)


def patch_watch_title(text):
    return text.replace(TITLE_OLD, TITLE_NEW)


def patch_watch_empty(text):
    return text.replace(EMPTY_OLD, EMPTY_NEW)


# Bingie hides a row without titles, and Kodi does not load a hidden list again: once emptied, the page
# would show no new title until Kodi restarts
LIST_OLD = ('<visible>Container($PARAM[widgetid]).IsUpdating + Control.IsVisible($PARAM[widgetid]) | '
            'Integer.IsGreater(Container($PARAM[widgetid]).NumItems,0)</visible>')
LIST_NEW = LIST_OLD.replace('</visible>', ' | Window.IsActive(1114)</visible>')


def patch_watch_list(text):
    start = text.find('<include name="widget_base_normal">')
    if start < 0 or LIST_NEW in text:
        return text
    return text[:start] + text[start:].replace(LIST_OLD, LIST_NEW, 1)


FOCUS_ANCHOR = '<include condition="Window.IsActive(1114)">skinshortcuts-template-mylisthub</include>\n'
# An empty list cannot have the focus: without this control the remote does nothing on the empty page and
# Left does not open the side menu. When the last title is taken out, watchlist.py moves the focus here after
# the info dialog closes (LOAD_XML). Only then: SetFocus on this control while it is invisible (there are
# titles) would take the focus away from the list.
FOCUS_XML = '''                {mark}
                <control type="button" id="{focus}">
                    <visible>Window.IsActive(1114) + !Integer.IsGreater(Container(1520).NumItems,0)</visible>
                    <width>1</width>
                    <height>1</height>
                    <texturefocus/>
                    <texturenofocus/>
                    <label/>
                </control>
'''.format(mark=WATCH_MARK, focus=WATCH_EMPTY)


def patch_watch_focus(text):
    if WATCH_MARK in text:
        return text
    return text.replace(FOCUS_ANCHOR, FOCUS_ANCHOR + FOCUS_XML, 1)
