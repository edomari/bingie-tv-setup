# -*- coding: utf-8 -*-
"""An "Episodes" tab in Bingie's info dialog, for the series in "Continue watching".

Pure Python (no Kodi modules), so it can be tested on a computer.

Bingie's own "More episodes" button needs Kodi's library. This adds a button after it
that opens a panel like Bingie's "More like this": the seasons on the left (from the first),
the episodes of the selected season on the right. channels/bingie_s4me.py lists both.
The button shows only for the items that module tags with TAG.

    patch_dialog(text) -> IncludesDialogVideoInfo.xml text (unchanged if already done)
    patch_details(text) -> IncludesBingie.xml text: hides the title's details behind the panel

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
