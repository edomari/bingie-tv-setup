# -*- coding: utf-8 -*-
"""Up during a video (keymap written by the service): open the player menu with the focus on
its top row of buttons, instead of Kodi's default 10-minute jump forward."""
import xbmc

xbmc.executebuiltin('ActivateWindow(videoosd)')
for _ in range(80):
    if xbmc.getCondVisibility('Window.IsActive(videoosd)'):
        break
    xbmc.sleep(25)
xbmc.sleep(100)                           # after the menu's own start focus (the play button)
if xbmc.getCondVisibility('Skin.HasSetting(UseBingieOSD)'):
    xbmc.executebuiltin('SetFocus(400)')  # Bingie's top row (the classic layout has none)
