# -*- coding: utf-8 -*-
"""The "Updates" page of Bingie's side menu: RunScript(service.bingie.s4me).

Shows the installed and the latest version with its notes, and installs it (resources/lib/bingie_update.py).
The page's look is resources/skins/Default/1080i/bingie-updates.xml.
"""
import json, os, re, shutil, sys, threading, time, traceback  # noqa: E401

import xbmc, xbmcaddon, xbmcgui, xbmcvfs  # noqa: E401

ADDON_ID = 'service.bingie.s4me'
HERE = xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo('path'))
sys.path.insert(0, os.path.join(HERE, 'resources', 'lib'))
import bingie_update as U  # noqa: E402

ADDONS_DIR = xbmcvfs.translatePath('special://home/addons/')
PACKAGED = xbmcvfs.translatePath('special://xbmc/addons/%s/' % ADDON_ID)       # only on Vega OS
WORK = os.path.join(ADDONS_DIR, 'packages', 'bingie-update')
STATE = os.path.join(xbmcvfs.translatePath('special://profile/addon_data/%s/' % ADDON_ID), 'state.json')
OPEN_PROP = 'bingie_s4me_updates'         # set on the home window while the page is open: see service.py
MAIN, CLOSE = 9101, 9102
BACK = (9, 10, 92, 216)


def log(msg, level=xbmc.LOGINFO):
    xbmc.log('[%s] updates: %s' % (ADDON_ID, msg), level)


def addon_version(folder):
    try:
        with open(os.path.join(folder, 'addon.xml'), encoding='utf-8') as f:
            return re.search(r'<addon[^>]*\sversion="([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError):
        return None


def installed_kit():
    """The version whose setup has run, from the service's state file."""
    try:
        with open(STATE, encoding='utf-8') as f:
            return json.load(f).get('kit')
    except (OSError, ValueError):
        return None


def setup_note(folder):
    packaged = addon_version(PACKAGED)
    if packaged is None and not xbmc.getCondVisibility('System.Platform.Android'):
        return ''                                      # on a computer Kodi is updated like any program
    try:
        with open(os.path.join(folder, 'resources', 'payload', 'setup.json'), encoding='utf-8') as f:
            return U.setup_needed(json.load(f), xbmc.getInfoLabel('System.BuildVersion').split(' ')[0], packaged)
    except (OSError, ValueError, KeyError):
        return ''


class Page(xbmcgui.WindowXMLDialog):
    def onInit(self):
        if getattr(self, 'started', False):           # called again when a dialog over the page closes
            return
        self.started, self.closing, self.busy, self.release = True, False, False, None
        self.version = addon_version(HERE)
        self.setProperty('installed', self.version)
        self.run(self.check)

    def show(self, status, button='', notes=None, percent=None):
        self.setProperty('status', status)
        self.setProperty('percent', '' if percent is None else '%d%%' % percent)
        if notes is not None:
            self.setProperty('notes', notes)
        # Kodi drops the focus if it is given to a hidden control, or its control is hidden
        if not button:
            self.setFocusId(CLOSE)
        self.setProperty('button', button)
        for _ in range(20 if button else 0):
            if xbmc.getCondVisibility('Control.IsVisible(%d)' % MAIN):
                self.setFocusId(MAIN)
                break
            xbmc.sleep(50)

    def run(self, work):
        if not self.busy:
            self.busy = True
            threading.Thread(target=self.guard, args=(work,)).start()

    def guard(self, work):
        done = False
        try:
            work()
            done = True
        except U.Cancelled:
            log('cancelled')
        except U.UpdateError as e:
            log('%s (%s)' % (e, e.__cause__), xbmc.LOGWARNING)
            self.show(str(e), 'Try again')
        except Exception:
            log(traceback.format_exc(), xbmc.LOGERROR)
            self.show('The update did not work. Bingie still works: try again, or run Bingie TV Setup on a PC.',
                      'Try again')
        if not done:
            self.release = None                        # "Try again" asks GitHub again
        self.busy = False

    def check(self):
        self.release = None
        self.setProperty('latest', '')
        self.show('Looking for a new version…', notes='')
        rel = U.latest()
        self.setProperty('latest', rel['version'])
        log('installed %s, latest %s' % (self.version, rel['version']))
        note = setup_note(HERE)
        if U.vtuple(rel['version']) <= U.vtuple(self.version):
            self.show('Bingie is up to date.' + ('\n' + note if note else ''), 'Check again', rel['notes'])
        elif not rel['url']:
            self.show('Version %s is available. To install it, run Bingie TV Setup on a PC and choose "Update".'
                      % rel['version'], 'Check again', rel['notes'])
        else:
            self.release = rel
            self.show('Version %s is available.' % rel['version'], 'Update now', rel['notes'])

    def update(self):
        rel = self.release
        stop = lambda: self.closing or xbmc.Monitor().abortRequested()  # noqa: E731
        self.show('Downloading version %s…' % rel['version'], percent=0)
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK)
        zpath = os.path.join(WORK, 'update.zip')
        U.download(rel['url'], rel['sha256'], zpath, U.MAX_ZIP,
                   lambda done: self.setProperty('percent', '%d%%' % min(100, done * 100 // max(1, rel['size']))), stop)
        self.show('Installing version %s…' % rel['version'])
        zip_dirs = [os.path.join(d, 'resources', 'payload', 'addons')
                    for d in (os.path.join(ADDONS_DIR, ADDON_ID), PACKAGED)]
        U.install(zpath, rel['version'], ADDONS_DIR, WORK, zip_dirs,
                  lambda done: self.setProperty('percent', '%d MB' % (done // 2 ** 20)), stop)
        log('version %s unpacked' % rel['version'])
        # Kodi starts a service only when it starts: run the new one here, it applies the new version
        xbmc.executebuiltin('UpdateLocalAddons', True)
        new = os.path.join(ADDONS_DIR, ADDON_ID)
        xbmc.executebuiltin('RunScript(%s)' % os.path.join(new, 'service.py'))
        self.show('Finishing…')
        deadline = time.time() + 180
        while installed_kit() != rel['version']:
            if xbmc.Monitor().waitForAbort(1):
                return
            if time.time() > deadline:
                self.show('Version %s is installed. Close Kodi and open it again to finish.' % rel['version'])
                return
        self.version = rel['version']
        self.setProperty('installed', self.version)
        self.release = None
        note = setup_note(new)
        log('version %s ready' % self.version)
        self.show('Bingie is now at version %s.' % self.version + ('\n' + note if note else ''))

    def onClick(self, control):
        if control == CLOSE:
            self.leave()
        elif control == MAIN:
            self.run(self.update if self.release else self.check)

    def onAction(self, action):
        if action.getId() in BACK:
            self.leave()

    def leave(self):
        self.closing = True
        self.close()


def main():
    home = xbmcgui.Window(10000)
    if home.getProperty(OPEN_PROP):
        return
    home.setProperty(OPEN_PROP, '1')
    try:
        page = Page('bingie-updates.xml', HERE, 'Default', '1080i')
        page.doModal()
        del page
    finally:
        home.clearProperty(OPEN_PROP)


if __name__ == '__main__':
    main()
