#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bingie TV Setup: a classic setup wizard (Back / Next / Cancel) around the
installer engine in bingie_tv_installer.py. Standard library only (tkinter).

Install:  Welcome › Notice › Channels › Prepare the TV › Connect › Ready › Installing › Finish
Update:   Welcome › Prepare the TV › Connect › Ready › Updating › Finish
Restore:  Welcome › Backups › Connect › Ready › Restoring › Finish
"""
import os, queue, subprocess, sys, threading, traceback, webbrowser  # noqa: E401

import tkinter as tk
from tkinter import messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bingie_tv_installer as E  # noqa: E402

APP = 'Bingie TV Setup'
W, H = 660, 480
BANNER_W = 170
WIN = sys.platform.startswith('win')
FONT = ('Segoe UI', 9)                 # set from the system font in set_fonts() on other systems
BOLD = (FONT[0], FONT[1], 'bold')
BIG = (FONT[0], FONT[1] + 6, 'bold')
BAR = 52                               # height of the button bar
NOTICE = (
    'Bingie TV Setup is an unofficial tool. It is not affiliated with Kodi, Bingie, '
    'Stream4Me, or any of the channels it can set up.\n\n'
    'It installs Kodi (from kodi.tv), Stream4Me (from its GitHub page) and the Bingie '
    'skin on your TV, and changes Kodi\'s settings. A backup of the current Kodi settings '
    'is saved on this PC first, and can be restored with this program.\n\n'
    'You are responsible for the content you access with Kodi and its add-ons, and for '
    'respecting the rights of its owners and the laws of your country.')


# ------------------------------------------------------------------ engine bridge

class GuiUI:
    """Receives the engine's output (from the worker thread) and queues it for the GUI."""

    def __init__(self, q):
        self.q = q

    def say(self, msg, col=None):
        self.q.put(('say', msg, col))

    def step(self, n, total, title):
        self.q.put(('phase', title))

    def progress(self, frac, text):
        self.q.put(('progress', frac, text))

    def progress_done(self):
        self.q.put(('progress', None, ''))


class Cancelled(E.Stop):
    pass


# ------------------------------------------------------------------ wizard

class Wizard(tk.Tk):
    def __init__(self):
        super().__init__()
        set_fonts()
        self.title(APP)
        self.geometry('%dx%d' % (W, H))
        self.resizable(False, False)
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        style = ttk.Style(self)
        if WIN and 'vista' in style.theme_names():
            style.theme_use('vista')
        elif 'clam' in style.theme_names():
            style.theme_use('clam')
        for cls in ('Text', 'Listbox', 'Radiobutton', 'Checkbutton', 'Entry'):   # classic tk widgets only:
            self.option_add('*%s.font' % cls, FONT)             # a font option would override ttk styles
            # the wizard is always light: in macOS dark mode classic tk widgets would otherwise
            # take the system's white text (invisible on the white pages) or a dark background
            self.option_add('*%s.foreground' % cls, 'black')
            self.option_add('*%s.background' % cls, 'white')
        for opt in ('*Radiobutton.activeForeground', '*Checkbutton.activeForeground',
                    '*Text.insertBackground', '*Entry.insertBackground'):
            self.option_add(opt, 'black')
        for opt in ('*Radiobutton.selectColor', '*Checkbutton.selectColor', '*Radiobutton.activeBackground',
                    '*Checkbutton.activeBackground'):
            self.option_add(opt, 'white')
        style.configure('.', font=FONT)
        style.configure('Treeview.Heading', font=BOLD)
        style.configure('TLabel', font=FONT)
        style.configure('Title.TLabel', font=BOLD, background='white')
        style.configure('Sub.TLabel', background='white')
        style.configure('White.TFrame', background='white')
        style.configure('Big.TLabel', font=BIG, background='white')
        style.configure('Body.TLabel', background='white')
        style.configure('Attn.TLabel', background='#fff4c2', foreground='#5a4300', font=BOLD, padding=6)

        self.q = queue.Queue()
        E.UI = GuiUI(self.q)
        self.busy = False
        self.cancel_requested = False
        self.state = {'mode': 'install', 'chosen': [], 'presets': None, 'adb': None, 'dev': None, 'update': None,
                      'kodi': None, 'backup': None, 'result': None, 'error': None}

        self.body = ttk.Frame(self)
        self.body.place(x=0, y=0, width=W, height=H - BAR - 1)
        ttk.Separator(self).place(x=0, y=H - BAR - 1, width=W)
        bar = ttk.Frame(self)
        bar.place(x=0, y=H - BAR, width=W, height=BAR)
        self.btn_cancel = ttk.Button(bar, text='Cancel', command=self.cancel, width=11)
        self.btn_cancel.pack(side='right', padx=(6, 12))
        self.btn_next = ttk.Button(bar, text='Next >', command=self.next, width=11)
        self.btn_next.pack(side='right')
        self.btn_back = ttk.Button(bar, text='< Back', command=self.back, width=11)
        self.btn_back.pack(side='right')
        self.brand = ttk.Label(bar, text='Bingie TV Setup ' + self.version(), foreground='#888')
        self.brand.pack(side='left', padx=12)

        self.pages, self.index, self.page = [], 0, None
        self.set_flow('install')
        self.show(0)
        self.after(100, self.pump)

    # ---------------------------------------------------------- flow
    @staticmethod
    def version():
        try:
            z = os.path.basename(E.find_kit_zip(E.KIT_DIR) or '')
            return z[len(E.KIT) + 1:-4] if z else ''
        except Exception:
            return ''

    def set_flow(self, mode):
        self.state['mode'] = mode
        if mode == 'install':
            names = [WelcomePage, NoticePage, ChannelsPage, TvPage, ConnectPage, ReadyPage, WorkPage, FinishPage]
        elif mode == 'update':
            names = [WelcomePage, TvPage, ConnectPage, ReadyPage, WorkPage, FinishPage]
        elif mode == 'here_update':
            names = [WelcomePage, ReadyPage, WorkPage, FinishPage]
        elif mode == 'here':
            names = [WelcomePage, NoticePage, ChannelsPage, ReadyPage, WorkPage, FinishPage]
        else:
            names = [WelcomePage, BackupsPage, ConnectPage, ReadyPage, WorkPage, FinishPage]
        old = {type(p): p for p in self.pages}
        self.pages = [old.get(cls) or cls(self) for cls in names]

    def show(self, i):
        if self.page:
            self.page.frame.place_forget()
        self.index = i
        self.page = self.pages[i]
        self.page.frame.place(x=0, y=0, width=W, height=H - BAR - 1)
        self.page.enter()
        self.refresh_buttons()

    def refresh_buttons(self):
        p = self.page
        last = self.index == len(self.pages) - 1
        self.btn_back.state(['!disabled'] if self.index > 0 and p.can_back and not self.busy else ['disabled'])
        self.btn_next.configure(text='Finish' if last else p.next_label)
        self.btn_next.state(['!disabled'] if p.can_next() and not self.busy else ['disabled'])
        self.btn_cancel.state(['disabled'] if last else ['!disabled'])

    def next(self):
        if self.busy or not self.page.can_next():
            return
        if self.index == len(self.pages) - 1:
            self.page.finish()
            self.destroy()
            return
        self.page.leave(lambda: self.show(self.index + 1))

    def back(self):
        if not self.busy and self.index > 0:
            self.show(self.index - 1)

    def cancel(self):
        if self.index == len(self.pages) - 1:
            self.destroy()
            return
        if isinstance(self.page, WorkPage) and self.busy:
            if messagebox.askyesno(APP, 'Stop the setup after the current step?\n\n'
                                        'Your TV may be left half set up; you can run Setup again later.', parent=self):
                self.cancel_requested = True
            return
        if messagebox.askyesno(APP, 'Are you sure you want to quit Bingie TV Setup?', parent=self):
            self.destroy()

    # ---------------------------------------------------------- background work
    def run(self, fn, done, failed=None):
        """Run fn() in a worker thread; then done(result) or failed(message) in the GUI thread."""
        self.busy = True
        self.refresh_buttons()

        def work():
            try:
                res = fn()
                self.q.put(('call', done, res))
            except E.Stop as e:
                self.q.put(('call', failed or self.error, str(e)))
            except Exception as e:
                E.log(traceback.format_exc())
                self.q.put(('call', failed or self.error, 'Unexpected error: %s' % e))
        threading.Thread(target=work, daemon=True).start()

    def error(self, msg):
        messagebox.showerror(APP, msg + '\n\nDetails are in the log:\n' + E.LOG, parent=self)

    def pump(self):
        try:
            while True:
                ev = self.q.get_nowait()
                if ev[0] == 'call':
                    self.busy = False
                    ev[1](ev[2])
                    self.refresh_buttons()
                elif hasattr(self.page, 'on_' + ev[0]):
                    getattr(self.page, 'on_' + ev[0])(*ev[1:])
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(80, self.pump)


# ------------------------------------------------------------------ page types

class Page:
    title = ''
    subtitle = ''
    next_label = 'Next >'
    can_back = True
    banner = False                       # Welcome/Finish style (left banner) instead of a header band

    def __init__(self, wiz):
        self.wiz, self.st = wiz, wiz.state
        self.frame = ttk.Frame(wiz.body)
        if self.banner:
            draw_banner(self.frame)
            self.inner = ttk.Frame(self.frame, style='White.TFrame', padding=(18, 18, 18, 10))
            self.inner.place(x=BANNER_W, y=0, width=W - BANNER_W, height=H - BAR - 1)
        else:
            head = ttk.Frame(self.frame, style='White.TFrame')
            head.place(x=0, y=0, width=W, height=58)
            self.title_lbl = ttk.Label(head, text=self.title, style='Title.TLabel')
            self.title_lbl.place(x=20, y=10)
            self.sub_lbl = ttk.Label(head, text=self.subtitle, style='Sub.TLabel')
            self.sub_lbl.place(x=34, y=31)
            logo(head).place(x=W - 58, y=7)
            ttk.Separator(self.frame).place(x=0, y=58, width=W)
            self.inner = ttk.Frame(self.frame, padding=(34, 14, 30, 8))
            self.inner.place(x=0, y=60, width=W, height=H - BAR - 1 - 60)
        self.build()

    def build(self):
        pass

    def set_header(self, title, subtitle):
        self.title_lbl.configure(text=title)
        self.sub_lbl.configure(text=subtitle)

    def enter(self):
        pass

    def can_next(self):
        return True

    def leave(self, go):
        go()

    def changed(self, *_):
        self.wiz.refresh_buttons()

    def finish(self):
        pass


def set_fonts():
    """Use the system's UI font (Segoe UI on Windows) for every widget and style."""
    global FONT, BOLD, BIG
    if not WIN:
        import tkinter.font as tkfont
        f = tkfont.nametofont('TkDefaultFont').actual()
        FONT = (f['family'], 10)
        BOLD = (FONT[0], FONT[1], 'bold')
        BIG = (FONT[0], FONT[1] + 5, 'bold')


def draw_banner(parent):
    c = tk.Canvas(parent, width=BANNER_W, height=H - BAR - 1, highlightthickness=0, bd=0)
    c.place(x=0, y=0)
    top, bottom = (20, 20, 28), (150, 16, 34)
    steps = H - BAR - 1
    for y in range(steps):
        t = y / steps
        col = '#%02x%02x%02x' % tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        c.create_line(0, y, BANNER_W, y, fill=col)
    c.create_text(20, 40, text='Bingie', anchor='nw', fill='white', font=(FONT[0], 24, 'bold'))
    c.create_text(22, 80, text='TV  SETUP', anchor='nw', fill='#ffb3bf', font=(FONT[0], 10, 'bold'))
    for i, (x, y, w, h) in enumerate([(20, 300, 60, 34), (86, 300, 60, 34), (20, 340, 60, 34), (86, 340, 60, 34)]):
        c.create_rectangle(x, y, x + w, y + h, outline='', fill='#ffffff' if i == 0 else '#e8a0ad')
    c.create_text(50, 317, text='▶', fill='#96101f', font=(FONT[0], 12, 'bold'))
    return c


def logo(parent):
    c = tk.Canvas(parent, width=44, height=44, highlightthickness=0, bd=0, bg='white')
    c.create_rectangle(2, 2, 42, 42, outline='', fill='#96101f')
    c.create_text(22, 22, text='B', fill='white', font=(FONT[0], 18, 'bold'))
    return c


def wrap_label(parent, text, style='TLabel', width=None, **kw):
    lb = ttk.Label(parent, text=text, style=style, wraplength=width or (W - 80), justify='left', **kw)
    return lb


# ------------------------------------------------------------------ pages

class WelcomePage(Page):
    banner = True

    def build(self):
        f = self.inner
        ttk.Label(f, text='Welcome to the Bingie TV\nSetup Wizard', style='Big.TLabel', justify='left').pack(anchor='w')
        wrap_label(f, 'This will set up your Android TV, Google TV or Fire TV from this PC,\n'
                      'or Kodi on this computer:\n'
                      '  •  Kodi 21, if it is not installed yet\n'
                      '  •  Stream4Me, with the channels you choose\n'
                      '  •  the Bingie skin, with "Continue watching" and a watchlist\n\n'
                      'For a TV, keep its remote at hand.',
                   style='Body.TLabel', width=W - BANNER_W - 40).pack(anchor='w', pady=(10, 8))
        self.mode = tk.StringVar(value='install')
        rb = ttk.Frame(f, style='White.TFrame')
        rb.pack(anchor='w')
        for val, text in (('install', 'Install Bingie on my TV, or change its channels'),
                          ('update', 'Update Bingie on my TV (keeps channels, lists and settings)'),
                          ('here', 'Install Bingie in Kodi on this computer, or change its channels'),
                          ('here_update', 'Update Bingie in Kodi on this computer'),
                          ('restore', 'Restore a backup of my Kodi settings on my TV')):
            tk.Radiobutton(rb, text=text, variable=self.mode, value=val, bg='white', activebackground='white',
                           anchor='w', highlightthickness=0).pack(anchor='w')
        self.status = ttk.Label(f, text='', style='Body.TLabel', foreground='#555')
        self.status.pack(side='bottom', anchor='w')
        self.bar = ttk.Progressbar(f, mode='indeterminate', length=W - BANNER_W - 40)
        ttk.Label(f, text='Click Next to continue, or Cancel to exit Setup.', style='Body.TLabel').pack(
            side='bottom', anchor='w', pady=(0, 8))

    def on_say(self, msg, col=None):
        self.status.configure(text=msg.strip()[:90])

    def on_progress(self, frac, text):
        if text:
            self.status.configure(text=text[:90])

    def leave(self, go):
        mode = self.mode.get()
        self.wiz.set_flow(mode)
        self.bar.pack(side='bottom', anchor='w', pady=4)
        self.bar.start(12)
        self.status.configure(text='Preparing…')

        def prepare():
            self.st['update'] = None
            if mode in ('here', 'here_update'):
                if self.st['presets'] is None:
                    E.kit_zip()
                    self.st['presets'] = E.kit_presets()
                local = E.LocalKodi()
                self.st['local'] = local
                self.st['kodi'] = local.version() if local.kind and local.kind != 'winstore' else \
                    ('store' if local.kind == 'winstore' else None)
                self.st['dev'] = {'here': True, 'data_closed': False, 'model': 'computer'}
                if mode == 'here_update':
                    self.st['update'] = E.check_update(local)
                return True
            if self.st['adb'] is None:
                adb = E.Adb(E.find_adb())
                rc, out = adb.run('version', serial=False)
                if rc != 0:
                    raise E.Stop('adb does not start:\n%s' % out)
                adb.run('start-server', serial=False, timeout=30)
                self.st['adb'] = adb
            if mode in ('install', 'update') and self.st['presets'] is None:
                E.kit_zip()
                self.st['presets'] = E.kit_presets()
            return True

        def done(_):
            self.bar.stop()
            self.bar.pack_forget()
            self.status.configure(text='')
            go()

        def failed(msg):
            self.bar.stop()
            self.bar.pack_forget()
            self.status.configure(text='')
            self.wiz.error(msg)
        self.wiz.run(prepare, done, failed)


class NoticePage(Page):
    title = 'Important information'
    subtitle = 'Please read the following before continuing.'

    def build(self):
        t = tk.Text(self.inner, height=11, wrap='word', relief='solid', bd=1, padx=8, pady=6)
        t.insert('1.0', NOTICE)
        t.configure(state='disabled')
        t.pack(fill='x')
        self.accept = tk.StringVar(value='no')
        ttk.Radiobutton(self.inner, text='I understand and want to continue', variable=self.accept, value='yes',
                        command=self.changed).pack(anchor='w', pady=(10, 0))
        ttk.Radiobutton(self.inner, text='I do not want to continue', variable=self.accept, value='no',
                        command=self.changed).pack(anchor='w')

    def can_next(self):
        return self.accept.get() == 'yes'


class ChannelsPage(Page):
    title = 'Choose channels'
    subtitle = 'Which Stream4Me channels should Bingie show?'

    def build(self):
        wrap_label(self.inner, 'Tick the channels you want. Bingie gets rows, a menu entry and search results '
                               'for each one; the channel at the top gets the first rows on the Home screen.'
                   ).pack(anchor='w')
        row = ttk.Frame(self.inner)
        row.pack(fill='both', expand=True, pady=(8, 0))
        self.tree = ttk.Treeview(row, columns=('rows',), show='tree headings', height=8, selectmode='browse')
        self.tree.heading('#0', text='Channel')
        self.tree.heading('rows', text='Rows')
        self.tree.column('#0', width=200, stretch=False)
        self.tree.column('rows', width=300)
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.bind('<Button-1>', self.click)
        self.tree.bind('<space>', lambda e: self.toggle(self.tree.focus()))
        side = ttk.Frame(row)
        side.pack(side='left', fill='y', padx=(8, 0))
        ttk.Button(side, text='Move up', command=lambda: self.move(-1)).pack(fill='x')
        ttk.Button(side, text='Move down', command=lambda: self.move(1)).pack(fill='x', pady=(4, 0))
        self.loaded = False

    def enter(self):
        if self.loaded or not self.st['presets']:
            return
        p = self.st['presets']
        default = [s for s in p['default'] if s in p['sources']]
        order = default + [s for s in p['sources'] if s not in default]
        for s in order:
            src = p['sources'][s]
            self.tree.insert('', 'end', iid=s, text=self.mark(s in default) + src['name'],
                             values=(E.source_summary(src),))
        self.loaded = True

    @staticmethod
    def mark(on):
        return ('☑  ' if on else '☐  ')

    def checked(self, iid):
        return self.tree.item(iid, 'text').startswith('☑')

    def toggle(self, iid):
        if iid:
            name = self.tree.item(iid, 'text')[3:]
            self.tree.item(iid, text=self.mark(not self.checked(iid)) + name)
            self.changed()

    def click(self, ev):
        iid = self.tree.identify_row(ev.y)
        if iid and self.tree.identify_column(ev.x) == '#0':
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.toggle(iid)
            return 'break'

    def move(self, d):
        iid = self.tree.focus()
        if iid:
            self.tree.move(iid, '', max(0, self.tree.index(iid) + d))

    def can_next(self):
        return self.loaded and any(self.checked(i) for i in self.tree.get_children())

    def leave(self, go):
        self.st['chosen'] = [i for i in self.tree.get_children() if self.checked(i)]
        E.log('chosen sources: %s' % self.st['chosen'])
        go()


class TvPage(Page):
    title = 'Prepare your TV'
    subtitle = 'Turn on debugging, so this PC can install Kodi on the TV.'

    def build(self):
        wrap_label(self.inner, 'The TV and this PC must be on the same network (same Wi-Fi or router). '
                               'Choose your TV and follow the steps with the remote:').pack(anchor='w')
        self.kind = tk.StringVar(value='1')
        rb = ttk.Frame(self.inner)
        rb.pack(anchor='w', pady=6)
        for k, (name, _) in E.TV_GUIDES.items():
            ttk.Radiobutton(rb, text=name, variable=self.kind, value=k, command=self.show_guide).pack(anchor='w')
        self.text = tk.Text(self.inner, height=10, wrap='word', relief='solid', bd=1, padx=8, pady=6)
        self.text.pack(fill='both', expand=True)
        self.show_guide()

    def show_guide(self):
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(line for line in E.TV_GUIDES[self.kind.get()][1]))
        self.text.configure(state='disabled')


class ConnectPage(Page):
    title = 'Connect to your TV'
    subtitle = 'Choose your TV from the list, or type its IP address.'

    def build(self):
        f = self.inner
        top = ttk.Frame(f)
        top.pack(fill='x')
        ttk.Label(top, text='TVs found on your network:').pack(side='left')
        self.btn_scan = ttk.Button(top, text='Search again', command=self.scan)
        self.btn_scan.pack(side='right')
        self.lst = tk.Listbox(f, height=5, activestyle='none', exportselection=False)
        self.lst.pack(fill='x', pady=(4, 8))
        self.lst.bind('<<ListboxSelect>>', lambda e: (self.ip.set(''), self.changed()))
        row = ttk.Frame(f)
        row.pack(fill='x')
        ttk.Label(row, text='Or type the TV\'s IP address:').pack(side='left')
        self.ip = tk.StringVar()
        self.ip.trace_add('write', self.typed)
        ttk.Entry(row, textvariable=self.ip, width=24).pack(side='left', padx=8)
        ttk.Button(row, text='Pair with code…', command=self.pair).pack(side='right')
        self.attn = ttk.Label(f, text='', style='Attn.TLabel', wraplength=W - 90)
        self.status = ttk.Label(f, text='', foreground='#555', wraplength=W - 90)
        self.status.pack(side='bottom', anchor='w')
        self.bar = ttk.Progressbar(f, mode='indeterminate')
        self.targets = []
        self.scanned = False

    def enter(self):
        if not self.scanned:
            self.scan()

    def typed(self, *_):
        if self.ip.get().strip():
            self.lst.selection_clear(0, 'end')
        self.changed()

    def busy(self, on, text=''):
        if on:
            self.bar.pack(side='bottom', fill='x', pady=4)
            self.bar.start(12)
        else:
            self.bar.stop()
            self.bar.pack_forget()
        self.status.configure(text=text)

    def scan(self):
        self.scanned = True
        self.busy(True, 'Looking for TVs with debugging turned on…')
        adb = self.st['adb']

        def find():
            rc, out = adb.run('devices', '-l', serial=False)
            attached = [ln.split()[0] for ln in out.splitlines()[1:] if ln.strip() and ln.split()[1:2] == ['device']]
            found = []
            for d in attached:
                adb.serial = d
                found.append((d, '%s  (%s, already connected)' % (adb.sh('getprop ro.product.model 2>/dev/null') or 'Device', d)))
            adb.serial = None
            known = {d.split(':')[0] for d in attached}
            ips = [ip for ip in E.scan_lan() if ip not in known]
            names = E.device_names(ips)
            found += [(ip + ':5555', E.device_label(ip, names)) for ip in ips]
            return found

        def done(found):
            self.busy(False, '' if found else 'No TV found automatically. Check that debugging is on, '
                                              'or type the TV\'s IP address.')
            self.targets = [t for t, _ in found]
            self.lst.delete(0, 'end')
            for _, label in found:
                self.lst.insert('end', '  ' + label)
            if len(found) == 1 and not self.ip.get().strip():
                self.lst.selection_set(0)
            self.changed()

        def failed(msg):
            self.busy(False, msg)
        self.wiz.run(find, done, failed)

    def target(self):
        ip = self.ip.get().strip()
        if ip:
            return ip if ':' in ip else ip + ':5555'
        sel = self.lst.curselection()
        return self.targets[sel[0]] if sel else None

    def can_next(self):
        return bool(self.target())

    def on_say(self, msg, col=None):
        if col == 'y':
            self.attn.configure(text=msg.strip().lstrip('➜ '))
            self.attn.pack(fill='x', pady=(8, 0))
        else:
            self.status.configure(text=msg.strip())

    def leave(self, go, target=None):
        adb = self.st['adb']
        target = target or self.target()
        self.busy(True, 'Connecting to %s…' % target)

        def connect():
            adb.serial = None
            if target.count(':') == 1 and target.split(':')[0].replace('.', '').isdigit():
                if not E.adb_connect(adb, target):
                    raise E.Stop('Could not connect to %s.\n\nCheck that debugging is on and the address is right. '
                                 'If you said No to the prompt on the TV, turn "USB debugging" off and on again '
                                 'and try once more.' % target)
            else:                                     # a USB / already attached device
                adb.serial = target
                if not E.wait_authorized(adb, 60):
                    raise E.Stop('The TV did not allow the connection.')
            update = self.st['mode'] == 'update'
            dev = E.step_device(adb, update=update)
            self.st['update'] = E.check_update(adb, dev) if update else None
            return dev, dev['kodi'] if dev.get('vega') else E.kodi_version(adb)

        def done(res):
            self.attn.pack_forget()
            self.busy(False, '')
            self.st['dev'], self.st['kodi'] = res
            go()

        def failed(msg):
            self.attn.pack_forget()
            self.busy(False, '')
            self.wiz.error(msg)
        self.wiz.run(connect, done, failed)

    def pair(self):
        d = tk.Toplevel(self.wiz)
        d.title('Pair with code')
        d.transient(self.wiz)
        d.resizable(False, False)
        fr = ttk.Frame(d, padding=14)
        fr.pack()
        wrap_label(fr, 'On the TV: Developer options › Wireless debugging › "Pair device with pairing code". '
                       'Type what the TV shows:', width=360).grid(row=0, column=0, columnspan=2, sticky='w')
        v = [tk.StringVar() for _ in range(3)]
        for i, text in enumerate(('Pairing IP address and port:', 'Pairing code:', 'IP address and port\n'
                                  '(on the "Wireless debugging" screen):')):
            ttk.Label(fr, text=text).grid(row=i + 1, column=0, sticky='w', pady=4)
            ttk.Entry(fr, textvariable=v[i], width=22).grid(row=i + 1, column=1, sticky='w', padx=6)

        def go():
            addr, code, target = (x.get().strip() for x in v)
            if not (addr and code and target):
                return
            d.destroy()
            adb = self.st['adb']
            self.busy(True, 'Pairing…')

            def do_pair():
                rc, out = adb.run('pair', addr, code, serial=False, timeout=30)
                if 'Successfully paired' not in out:
                    raise E.Stop('Pairing failed:\n%s' % out.strip()[:300])
                return True

            def paired(_):
                self.busy(False, '')
                self.leave(lambda: self.wiz.show(self.wiz.index + 1), target)

            def failed(msg):
                self.busy(False, '')
                self.wiz.error(msg)
            self.wiz.run(do_pair, paired, failed)
        ttk.Button(fr, text='Pair and connect', command=go).grid(row=4, column=1, sticky='e', pady=(10, 0))
        d.grab_set()


class BackupsPage(Page):
    title = 'Choose a backup'
    subtitle = 'Which Kodi settings should be put back on the TV?'

    def build(self):
        wrap_label(self.inner, 'Backups made by this program on this PC:').pack(anchor='w')
        self.lst = tk.Listbox(self.inner, height=10, activestyle='none', exportselection=False)
        self.lst.pack(fill='both', expand=True, pady=6)
        self.lst.bind('<<ListboxSelect>>', self.changed)
        self.items = []

    def enter(self):
        self.items = E.list_backups()
        self.lst.delete(0, 'end')
        for b in self.items:
            self.lst.insert('end', '  ' + os.path.basename(b))
        if self.items:
            self.lst.selection_set(len(self.items) - 1)
        else:
            self.lst.insert('end', '  (no backups yet: they are made when Setup changes Kodi)')

    def can_next(self):
        return bool(self.items and self.lst.curselection())

    def leave(self, go):
        self.st['backup_src'] = self.items[self.lst.curselection()[0]]
        go()


class ReadyPage(Page):
    title = 'Ready to install'
    subtitle = 'Setup is ready to set up Bingie on your TV.'
    next_label = 'Install'

    def build(self):
        self.text = tk.Text(self.inner, height=11, wrap='word', relief='solid', bd=1, padx=8, pady=6)
        self.text.pack(fill='x')
        self.opts = ttk.Frame(self.inner)
        self.opts.pack(fill='x', pady=(8, 0))
        self.upgrade = tk.BooleanVar(value=True)
        self.backup = tk.BooleanVar(value=True)
        self.confirm = tk.BooleanVar(value=False)
        self.fresh = tk.BooleanVar(value=False)
        self.cb_upgrade = ttk.Checkbutton(self.opts, variable=self.upgrade, command=self.changed,
                                          text='Update Kodi to %s (its settings and add-ons are kept)' % E.KODI_VERSION)
        self.cb_backup = ttk.Checkbutton(self.opts, variable=self.backup,
                                         text='Save a backup of the current Kodi settings on this PC (recommended)')
        self.cb_confirm = ttk.Checkbutton(self.opts, variable=self.confirm, command=self.changed,
                                          text='Replace the current Kodi settings on the TV with this backup')
        self.cb_fresh = ttk.Checkbutton(self.opts, variable=self.fresh, command=self.changed,
                                        text='Start Kodi from scratch: this TV does not let the PC read its current '
                                             'settings\nand add-ons (they stay on the TV, unused, and cannot be backed up)')

    def enter(self):
        dev, kodi, restore = self.st['dev'], self.st['kodi'], self.st['mode'] == 'restore'
        for w in (self.cb_upgrade, self.cb_backup, self.cb_confirm, self.cb_fresh):
            w.pack_forget()
        if self.st['update']:
            self.enter_update()
            return
        if dev.get('here'):
            self.enter_here()
            return
        vega = dev.get('vega')
        if vega:
            lines = ['TV:', '      Amazon Fire TV with Vega OS, CPU %s' % dev['abi']]
        else:
            lines = ['TV:', '      %s %s, Android %s' % (dev['brand'], dev['model'], dev['android'])]
        if dev.get('free_mb') is not None:
            lines.append('      %d MB free' % dev['free_mb'])
        if restore:
            self.next_label = 'Restore'
            self.set_header('Ready to restore', 'Setup is ready to put the backup back on your TV.')
            lines += ['', 'Backup:', '      ' + os.path.basename(self.st['backup_src']), '',
                      'Kodi will be closed, its settings replaced and then restarted.']
            self.cb_confirm.pack(anchor='w')
        else:
            self.next_label = 'Install'
            self.set_header('Ready to install', 'Setup is ready to set up Bingie on your TV.')
            srcs, chosen = self.st['presets']['sources'], self.st['chosen']
            if vega:
                chosen = E.vega_channels(srcs, chosen)
            names = [srcs[s]['name'] for s in chosen]
            if vega:
                lines += ['', 'Kodi:', '      Kodi for Vega OS with Bingie and Stream4Me inside will be installed',
                          '      ' + ('(it updates the Kodi already there; its settings and add-ons are kept)'
                                      if kodi else '(downloaded first if it is not on this PC)'),
                          '', 'Channels, in this order:', '      ' + (', '.join(names) or 'none: go back and choose some')]
                if len(chosen) < len(self.st['chosen']):
                    lines.append('      (Live TV is not available on Vega OS)')
                self.text.configure(state='normal')
                self.text.delete('1.0', 'end')
                self.text.insert('1.0', '\n'.join(lines))
                self.text.configure(state='disabled')
                return
            old = kodi and E.vtuple(kodi) < E.KODI_MIN
            lines += ['', 'Kodi:', '      ' + ('%s will be installed' % E.KODI_VERSION if not kodi else
                                              '%s is installed' % kodi + (' (too old)' if old else ''))]
            lines += ['', 'Channels, in this order:', '      ' + ', '.join(names), '',
                      'Also installed: Stream4Me, the Bingie skin and its add-ons.']
            if old:
                self.cb_upgrade.pack(anchor='w')
            if kodi and dev['data_closed']:
                self.cb_fresh.pack(anchor='w')
            elif kodi:
                self.cb_backup.pack(anchor='w')
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(lines))
        self.text.configure(state='disabled')

    def enter_update(self):
        dev, up = self.st['dev'], self.st['update']
        here, vega = dev.get('here'), dev.get('vega')
        self.next_label = 'Update'
        self.set_header('Ready to update', 'Setup is ready to update Bingie %s.'
                        % ('in Kodi on this computer' if here else 'on your TV'))
        lines = [] if here else ['TV:  %s %s' % (dev['brand'], dev['model']), '']
        lines += ['Bingie setup:', '      ' + ('version %s › %s' % (up['kit'], up['new']) if up['kit'] else
                                               'version %s will be installed' % up['new'])]
        if not vega and not here and E.vtuple(up['kodi']) < E.vtuple(E.KODI_VERSION):
            lines += ['Kodi:', '      version %s › %s' % (up['kodi'], E.KODI_VERSION)]
        srcs = self.st['presets']['sources']
        lines += ['', 'Kept as they are:', '      your channels' + (
            ' (%s)' % ', '.join(srcs[s]['name'] for s in up['chosen']) if up['chosen'] else ''),
            '      "Continue watching", the watchlist and all the settings', '',
            'Kodi will be closed and restarted.']
        if not vega:
            self.cb_backup.pack(anchor='w')
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(lines))
        self.text.configure(state='disabled')

    def enter_here(self):
        kodi = self.st['kodi']
        self.next_label = 'Install'
        self.set_header('Ready to install', 'Setup is ready to set up Bingie in Kodi on this computer.')
        names = [self.st['presets']['sources'][s]['name'] for s in self.st['chosen']]
        if kodi == 'store':
            have = 'Kodi from the Microsoft Store is installed'
        elif kodi:
            have = 'Kodi %s is installed' % kodi + (' (too old)' if E.vtuple(kodi) < E.KODI_MIN else '')
        elif E.here_can_install_kodi():
            have = 'Kodi %s will be downloaded from kodi.tv and installed' % E.KODI_VERSION
        else:
            have = ('Kodi is not installed. Install Kodi 21 first (for example:\n'
                    '      flatpak install flathub tv.kodi.Kodi), then run Setup again.')
        lines = ['Computer:', '      this one', '', 'Kodi:', '      ' + have,
                 '', 'Channels, in this order:', '      ' + ', '.join(names), '',
                 'Also installed: Stream4Me, the Bingie skin and its add-ons.',
                 'If Kodi is open, Setup closes it first.']
        if kodi and kodi != 'store' and E.vtuple(kodi) < E.KODI_MIN:
            self.cb_upgrade.pack(anchor='w')
        if kodi:
            self.cb_backup.pack(anchor='w')
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', '\n'.join(lines))
        self.text.configure(state='disabled')

    def can_next(self):
        if self.st['mode'] == 'restore':
            return self.confirm.get()
        if self.st['update']:
            return True
        if self.st['dev'].get('here'):
            kodi = self.st['kodi']
            if not kodi:
                return E.here_can_install_kodi()
            return kodi == 'store' or E.vtuple(kodi) >= E.KODI_MIN or \
                (self.upgrade.get() and E.here_can_install_kodi())
        if self.st['dev'].get('vega'):
            return True
        kodi = self.st['kodi']
        if kodi and self.st['dev']['data_closed'] and not self.fresh.get():
            return False
        return not (kodi and E.vtuple(kodi) < E.KODI_MIN and not self.upgrade.get())

    def leave(self, go):
        self.st['do_backup'] = bool(self.st['kodi']) and self.backup.get() \
            and not self.st['dev'].get('vega') and not self.st['dev']['data_closed']
        self.st['do_upgrade'] = self.upgrade.get()
        go()


class WorkPage(Page):
    title = 'Installing'
    subtitle = 'Please wait while Setup sets up your TV.'
    can_back = False

    def build(self):
        f = self.inner
        self.phase = ttk.Label(f, text='Starting…')
        self.phase.pack(anchor='w')
        self.total = ttk.Progressbar(f, mode='determinate', maximum=100)
        self.total.pack(fill='x', pady=(4, 10))
        self.detail = ttk.Label(f, text='', foreground='#555')
        self.detail.pack(anchor='w')
        self.sub = ttk.Progressbar(f, mode='determinate', maximum=1.0)
        self.sub.pack(fill='x', pady=(2, 8))
        self.attn = ttk.Label(f, text='', style='Attn.TLabel', wraplength=W - 90)
        self.logbox = tk.Text(f, height=8, wrap='word', relief='solid', bd=1, padx=6, pady=4, foreground='#333')
        self.logbox.pack(fill='both', expand=True, side='bottom')
        self.started = False

    def enter(self):
        if self.started:
            return
        self.started = True
        restore = self.st['mode'] == 'restore'
        if restore:
            self.set_header('Restoring', 'Please wait while Setup puts the backup back on your TV.')
        elif self.st['mode'] == 'here':
            self.set_header('Installing', 'Please wait while Setup sets up Kodi on this computer.')
        elif self.st['update']:
            self.set_header('Updating', 'Please wait while Setup updates Bingie. Your lists and settings are kept.')
        self.wiz.run(self.work_restore if restore else self.work_install, self.done, self.failed)

    # engine events
    def on_say(self, msg, col=None):
        msg = msg.strip()
        if not msg:
            return
        self.logbox.insert('end', msg + '\n')
        self.logbox.see('end')
        if col == 'y':
            where = 'Look at your screen: ' if self.st['dev'].get('here') else 'Look at your TV: '
            self.attn.configure(text=where + msg.lstrip('➜ ').strip())
            self.attn.pack(fill='x', pady=(0, 8), before=self.logbox)
        elif msg.startswith('✔'):
            self.attn.pack_forget()
        if not msg.startswith('✔'):
            self.detail.configure(text=msg[:100])

    def on_progress(self, frac, text):
        if frac is None and not text:
            self.sub.configure(mode='determinate', value=0)
            return
        if frac is None:
            self.sub.configure(mode='indeterminate')
            self.sub.start(12)
        else:
            self.sub.stop()
            self.sub.configure(mode='determinate', value=frac)
        if text:
            self.detail.configure(text=text[:100])

    def on_phase(self, title):
        self.phase.configure(text=title + '…')

    def mark(self, n, of, title):
        self.wiz.q.put(('phase', title))
        self.wiz.q.put(('total', 100 * n / of))
        if self.wiz.cancel_requested:
            raise Cancelled('Setup was stopped before it finished.')

    def on_total(self, value):
        self.total.configure(value=value)

    # the work (worker thread)
    def work_install(self):
        adb, dev, st = self.st['adb'], self.st['dev'], self.st
        update = bool(st['update'])
        if dev.get('here'):
            return self.work_here()
        if dev.get('vega'):
            chosen = None if update else E.vega_channels(st['presets']['sources'], st['chosen'])
            self.mark(0, 3, 'Installing Kodi with Bingie and Stream4Me')
            E.vega_install(adb, chosen)
            self.mark(2, 3, 'Starting Kodi and checking')
            ok, received = E.vega_start(adb, None, chosen)
            st['channels_received'] = received
            self.wiz.q.put(('total', 100))
            return ok
        plan = 6
        self.mark(0, plan, 'Checking Kodi')
        fresh = False
        if update:
            E.update_kodi(adb, dev)
        elif not st['kodi'] or E.vtuple(st['kodi']) < E.KODI_MIN:
            self.mark(0, plan, 'Installing Kodi')
            E.install_kodi(adb, dev)
            fresh = not st['kodi']
        self.mark(1, plan, 'Starting Kodi for the first time')
        E.step_first_run(adb)
        if st.get('do_backup') and not fresh:
            self.mark(2, plan, 'Saving a backup of the Kodi settings')
            st['backup'] = E.make_backup(adb, dev)
        self.mark(3, plan, 'Updating Bingie' if update else 'Installing Stream4Me and Bingie')
        kit = E.step_install(adb, st['chosen'], update)
        self.mark(5, plan, 'Starting Kodi and checking')
        ok = E.step_start(adb, kit)
        self.wiz.q.put(('total', 100))
        return ok

    def work_here(self):
        st, local = self.st, self.st['local']
        plan = 6
        self.mark(0, plan, 'Checking Kodi')
        kodi = st['kodi']
        fresh = False
        if not kodi or (kodi != 'store' and E.vtuple(kodi) < E.KODI_MIN):
            self.mark(0, plan, 'Installing Kodi')
            E.install_kodi_local(local)
            fresh = not kodi
        local.stop()
        self.mark(1, plan, 'Starting Kodi for the first time')
        E.local_first_run(local)
        if st.get('do_backup') and not fresh:
            self.mark(2, plan, 'Saving a backup of the Kodi settings')
            st['backup'] = E.local_backup(local)
        self.mark(3, plan, 'Updating Bingie' if st['update'] else 'Installing Stream4Me and Bingie')
        kit = E.step_install(local, st['chosen'], bool(st['update']))
        self.mark(5, plan, 'Starting Kodi and checking')
        ok = E.step_start(local, kit)
        self.wiz.q.put(('total', 100))
        return ok

    def work_restore(self):
        self.mark(0, 2, 'Restoring the backup')
        E.restore_backup(self.st['adb'], self.st['backup_src'])
        self.wiz.q.put(('total', 100))
        return True

    def done(self, ok):
        self.st['result'] = 'ok' if ok else 'unconfirmed'
        self.wiz.show(self.wiz.index + 1)

    def failed(self, msg):
        self.st['result'] = 'failed'
        self.st['error'] = msg
        self.wiz.show(self.wiz.index + 1)


class FinishPage(Page):
    banner = True
    can_back = False

    def build(self):
        f = self.inner
        self.head = ttk.Label(f, text='', style='Big.TLabel', justify='left')
        self.head.pack(anchor='w')
        self.body = wrap_label(f, '', style='Body.TLabel', width=W - BANNER_W - 40)
        self.body.pack(anchor='w', pady=(14, 10))
        self.show_log = tk.BooleanVar(value=False)
        tk.Checkbutton(f, text='Show the setup log', variable=self.show_log, bg='white', activebackground='white',
                       highlightthickness=0).pack(side='bottom', anchor='w')
        ttk.Label(f, text='Click Finish to exit Setup.', style='Body.TLabel').pack(side='bottom', anchor='w', pady=8)

    def enter(self):
        st, restore = self.st, self.st['mode'] == 'restore'
        res = st['result']
        if res == 'failed':
            self.head.configure(text='Setup did not finish')
            self.body.configure(text=st['error'] + '\n\nYou can run Setup again: it continues where it stopped. '
                                                   'The log has the details.')
            self.show_log.set(True)
            return
        if restore:
            self.head.configure(text='Backup restored')
            self.body.configure(text='Kodi on your TV has its previous settings again and has been restarted.\n\n'
                                     'For safety you can now turn "USB debugging" off on the TV.')
            return
        if st['update']:
            self.head.configure(text='Bingie is up to date' if res == 'ok' else 'Almost done')
            text = ('Version %s is installed. Your channels, "Continue watching", watchlist and settings are as '
                    'they were.' % st['update']['new'] if res == 'ok' else
                    'Everything was copied, but Kodi did not confirm the end of the update. '
                    'Usually closing and opening Kodi is enough.')
            if not st['dev'].get('here'):
                text += '\n\nFor safety you can now turn "USB debugging" off on the TV.'
            if st.get('backup'):
                text += '\n\nBackup of the old settings: ' + os.path.basename(st['backup'])
            self.body.configure(text=text)
            return
        srcs, chosen = st['presets']['sources'], st['chosen']
        if st['dev'].get('vega'):
            chosen = E.vega_channels(srcs, chosen)
        names = ', '.join(srcs[s]['name'] for s in chosen)
        if st.get('channels_received') is False:
            names = 'the channels Kodi already had (the default ones on a first install)'
        self.head.configure(text='Completing the Bingie TV\nSetup Wizard' if res == 'ok' else 'Almost done')
        here = st['mode'] == 'here'
        where = 'in Kodi on this computer' if here else 'on your TV'
        text = ('Bingie is installed %s.\n\n' % where if res == 'ok' else
                'Everything was copied, but Kodi did not confirm the end of the setup. '
                'Usually closing and opening Kodi%s is enough.\n\n' % ('' if here else ' on the TV'))
        text += ('Home has rows from %s. "Continue watching" appears after the first movie or episode.\n\n'
                 'To change the channels, run Setup again.' % names)
        if not here:
            text += ' For safety you can now turn "USB debugging" off on the TV.'
        if st.get('backup'):
            text += '\n\nBackup of the old settings: ' + os.path.basename(st['backup'])
        self.body.configure(text=text)

    def finish(self):
        if self.show_log.get():
            open_file(E.LOG)


def open_file(path):
    try:
        if WIN:
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
    except Exception:
        webbrowser.open('file://' + path)


def check():
    """--check: verify the bundled files (used after building the exe). Exit code 0 = fine."""
    lines = ['frozen=%s app=%s data=%s' % (E.FROZEN, E.APP_DIR, E.WORK)]
    z = E.find_kit_zip(E.KIT_DIR) if not E.IN_REPO else E.kit_zip()
    lines.append('kit=%s' % z)
    presets = E.kit_presets()
    lines.append('channels=%s' % ','.join(presets['sources']))
    for t in ('s4me_settings.xml', 'streamingcommunity_data.json'):
        if not os.path.exists(os.path.join(E.TEMPLATES, t)):
            raise SystemExit('missing template %s' % t)
    lines.append('tk=%s' % tk.TkVersion)
    if WIN or sys.platform == 'darwin' or os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'):
        w = Wizard()                                  # the real window: fonts, styles, pages
        w.update()
        lines.append('window=%dx%d' % (w.winfo_width(), w.winfo_height()))
        w.destroy()
    E.log('check: ' + ' | '.join(lines))
    if sys.stdout:
        print('\n'.join(lines))


def main():
    if '--check' in sys.argv:
        try:
            check()
        except SystemExit:
            raise
        except Exception as e:
            E.log('check failed: %r' % e)
            raise SystemExit('check failed: %r' % e)
        return
    os.makedirs(E.WORK, exist_ok=True)
    E.log('==== GUI start, Python %s' % sys.version.split()[0])
    Wizard().mainloop()


if __name__ == '__main__':
    main()
