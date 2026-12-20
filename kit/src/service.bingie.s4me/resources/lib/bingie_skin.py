# -*- coding: utf-8 -*-
"""Skip Bingie's first-run wizard ("Set recommended options", "Get started with Bingie").

Pure Python (no Kodi modules): used by the add-on's service on the TV and by
the PC installer, so both always do the same.

The wizard's buttons only save that they were pressed, in Bingie's own settings,
and change a few Kodi options. Its other recommended options (first unwatched
episode, flattened seasons, resume) are left out: Bingie sends their values to
Kodi as text, Kodi refuses them, so the wizard never changed them.
"""
import re

DONE = ('BingieFirstStartupDone', 'BingieSecondStartupDone')


def skip_wizard(text):
    """Bingie's settings.xml text (or '') with the wizard marked as done. Unchanged if it already is."""
    if not re.search(r'<settings\b[^>]*[^/]>|<settings>', text or ''):
        text = '<settings>\n</settings>\n'
    for sid in DONE:
        line = '<setting id="%s" type="bool">true</setting>' % sid
        pat = r'(?i)<setting\s+id="%s"[^>]*?(?:/>|>([^<]*)</setting>)' % sid      # Kodi may write ids in lower case
        m = re.search(pat, text)
        if not m:
            text = re.sub(r'(<settings\b[^>]*>)', lambda m: m.group(1) + '\n    ' + line, text, count=1)
        elif (m.group(1) or '').strip().lower() != 'true':
            text = text[:m.start()] + line + text[m.end():]
    return text


def kodi_options(tv):
    """The Kodi options the wizard sets: no ".." entry in lists and, on a TV, no mouse pointer
    (on a computer the mouse stays on)."""
    options = {'filelists.showparentdiritems': False}
    if tv:
        options['input.enablemouse'] = False
    return options
