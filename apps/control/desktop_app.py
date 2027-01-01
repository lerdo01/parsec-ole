#!/usr/bin/env python3
"""Open Parsec native management UI, using the authenticated local host channel."""
import ctypes, json, os, re, socket, subprocess, threading, sys
from pathlib import Path
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, Gio, GdkPixbuf, Pango
import anti_echo, control, displays, i18n
from i18n import _
from host_channel import Channel

LOGO = Path(__file__).with_name('assets') / 'openparsec.png'
THEME = Path(__file__).with_name('theme.css')
HELPER = '/usr/local/libexec/openparsec-apply'

UNIT = 'open-parsecd.service'
# Config keys of each screen: FPS, bitrate, codec, Mutter connector, DRM connector, role.
SCREENS = (('fps', 'bitrate', 'codec', 'DP-1', 'DP-1', 'Main screen'),
           ('fps2', 'bitrate2', 'codec2', 'HDMI-1', 'HDMI-A-1', 'Second screen'))
PROFILE_KEYS = ('fps', 'fps2', 'bitrate', 'bitrate2', 'codec', 'codec2', 'dual')
BUILTIN = {
    'Gaming': {'fps': 0, 'fps2': 0, 'bitrate': 50, 'bitrate2': 15, 'codec': 'h264', 'codec2': 'h264', 'dual': True},
    'Desktop': {'fps': 60, 'fps2': 60, 'bitrate': 20, 'bitrate2': 10, 'codec': 'h264', 'codec2': 'h264', 'dual': True},
    'Weak connection': {'fps': 60, 'fps2': 30, 'bitrate': 8, 'bitrate2': 4, 'codec': 'hevc', 'codec2': 'h264', 'dual': True},
    'Single screen': {'fps': 0, 'fps2': 60, 'bitrate': 30, 'bitrate2': 15, 'codec': 'h264', 'codec2': 'h264', 'dual': False},
}
CSS = b'''
window, .main { background: #0f1513; color: #ecfdf5; }
'''


def run(argv, timeout=8):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, str(error)


def background(argv, done, timeout=60):
    """Run a command off the UI thread and hand (code, output) back to it."""
    threading.Thread(target=lambda: GLib.idle_add(done, *run(argv, timeout)), daemon=True).start()


def fps_text(value):
    return _('Native') if value == 0 else f'{value} FPS'


def codec_text(value):
    return 'HEVC' if value == 'hevc' else 'H.264'


def mode_text(mode):
    if not mode:
        return '—'
    return f"{mode['width']} × {mode['height']}  ·  {round(mode['refresh'])} Hz" + ('  ·  VRR' if mode['vrr'] else '')


def last_line(output):
    return output.strip().splitlines()[-1] if output.strip() else '?'


class Stats:
    """Live figures read every two seconds from the service journal and the GPU."""
    GUEST = re.compile(r'guest: attempt=\S+ .*?\bcodec=(\w+) mbps=([\d.]+).*?\bencode_ms=([\d.]+).*?\bsrtt=([\d.]+)')
    SECOND = re.compile(r'dual: video 1 .*?\bmbps=([\d.]+)')

    def __init__(self, callback):
        self.callback = callback
        self.active = threading.Event()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            self.active.wait()
            GLib.idle_add(self.callback, self.sample())
            threading.Event().wait(2)

    def sample(self):
        result = {}
        code, out = run(['journalctl', '-u', UNIT, '--since=-5s', '-o', 'cat', '--no-pager'], 4)
        for line in out.splitlines() if code == 0 else []:
            if match := self.GUEST.search(line):
                result.update(mbps=float(match[2]), encode_ms=float(match[3]), rtt=float(match[4]))
            elif match := self.SECOND.search(line):
                result['mbps2'] = float(match[1])
        code, out = run(['nvidia-smi', '--query-gpu=utilization.encoder,encoder.stats.sessionCount,'
                         'encoder.stats.averageLatency', '--format=csv,noheader,nounits'], 4)
        if code == 0 and out:
            parts = [p.strip() for p in out.splitlines()[0].split(',')]
            if len(parts) == 3 and all(p.isdigit() for p in parts):
                result.update(nvenc=int(parts[0]), sessions=int(parts[1]), nvenc_ms=int(parts[2]) / 1000)
        return result


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='org.openparsec.Desktop', flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.directory = Path(GLib.get_user_config_dir()) / 'openparsec'
        self.state = {}; self.online = False; self.stats = {}
        self.config = control.load(self.directory); self.applied = dict(self.config)
        self.loading = False; self.seen_state = False; self.connected = set(); self.guest_names = {}; self.guest_signature = None
        self.background = '--background' in sys.argv
        self.connect('activate', self.activate_ui)

    # ---------- window ----------
    def activate_ui(self, *_args):
        if hasattr(self, 'window'):
            self.window.show_all(); self.window.present(); self.refresh_dirty(); return
        self.hold()
        kick = Gio.SimpleAction.new('kick', GLib.VariantType.new('i'))
        kick.connect('activate', lambda _a, ident: self.request({'kick': ident.get_int32()}))
        self.add_action(kick)
        show = Gio.SimpleAction.new('show', None); show.connect('activate', lambda *_a: self.activate()); self.add_action(show)
        self.window = Gtk.ApplicationWindow(application=self, title='Parsec OLE')
        self.window.set_icon_from_file(str(LOGO)); self.window.set_default_size(1060, 760)
        self.window.connect('delete-event', lambda w, e: (w.hide() or True))
        self.window.connect('notify::visible', lambda *_a: self.watch_stats())
        css = Gtk.CssProvider()
        if THEME.exists():
            css.load_from_path(str(THEME))
        else:
            css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.window.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        header = Gtk.HeaderBar(show_close_button=True, title='Parsec OLE', subtitle=_('Connecting to the service…'))
        self.header = header; self.window.set_titlebar(header)
        self.service_button = Gtk.Button(label=_('Start')); self.service_button.connect('clicked', lambda *_a: self.toggle_service())
        header.pack_end(self.service_button)
        restart = Gtk.Button(label=_('Restart')); restart.connect('clicked', lambda *_a: self.service('restart')); header.pack_end(restart)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); outer.get_style_context().add_class('main'); self.window.add(outer)
        self.pending = Gtk.InfoBar(message_type=Gtk.MessageType.INFO, show_close_button=False)
        self.pending.get_content_area().add(Gtk.Label(label=_('Unapplied changes. Applying restarts the service and disconnects the current session.'), xalign=0, wrap=True))
        self.pending.add_button(_('Cancel'), Gtk.ResponseType.CANCEL)
        apply_button = self.pending.add_button(_('Apply'), Gtk.ResponseType.OK); apply_button.get_style_context().add_class('primary')
        self.pending.connect('response', lambda _b, r: self.apply() if r == Gtk.ResponseType.OK else self.discard())
        self.pending.set_revealed(False); self.pending.set_no_show_all(True)
        outer.pack_start(self.pending, False, False, 0)

        body = Gtk.Box(); outer.pack_start(body, True, True, 0)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        body.pack_start(self.stack, True, True, 0)

        # Painel lateral direito fixo: Clientes conectados (antiga aba Sessoes)
        sessions_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        sessions_panel.get_style_context().add_class('sessions-panel')
        sessions_panel.set_size_request(280, -1)
        sessions_title = Gtk.Label(label=_('Connected clients'), xalign=0)
        sessions_title.get_style_context().add_class('heading')
        sessions_panel.pack_start(sessions_title, False, False, 0)
        sessions_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sessions_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.pending_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.guests = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sessions_inner.pack_start(self.pending_box, False, False, 0)
        sessions_inner.pack_start(self.guests, False, False, 0)
        sessions_scroll.add(sessions_inner)
        sessions_panel.pack_start(sessions_scroll, True, True, 0)
        body.pack_start(sessions_panel, False, False, 0)
        self.pending_id = None
        GLib.timeout_add(500, self.poll_pending)
        GLib.timeout_add_seconds(1, self.follow_echo)
        self.connect('shutdown', lambda *_a: self.stop_echo())

        self.message = Gtk.Label(xalign=0, margin=6, wrap=True); self.message.get_style_context().add_class('dim')
        outer.pack_start(self.message, False, False, 0)

        # Barra de navegacao inferior
        bottom_bar = Gtk.Box(spacing=12)
        bottom_bar.get_style_context().add_class('bottom-bar')
        brand = Gtk.Box(spacing=8)
        brand.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(LOGO), 24, 24, True)), False, False, 0)
        brand_label = Gtk.Label(label='Parsec OLE', xalign=0)
        brand_label.get_style_context().add_class('nav-brand')
        brand.pack_start(brand_label, False, False, 0)
        bottom_bar.pack_start(brand, False, False, 0)

        nav = Gtk.Box(spacing=8)
        nav.set_halign(Gtk.Align.CENTER)
        self.nav_buttons = {}
        nav_items = [
            ('home', 'go-home-symbolic', _('Dashboard')),
            ('friends', 'system-users-symbolic', _('Friends')),
            ('screens', 'video-display-symbolic', _('Screens')),
            ('profiles', 'preferences-other-symbolic', _('Profiles')),
            ('journal', 'utilities-terminal-symbolic', _('Log')),
            ('settings', 'emblem-system-symbolic', _('Settings')),
        ]
        for key, icon_name, tip in nav_items:
            btn = Gtk.Button()
            btn.set_tooltip_text(tip)
            btn.get_style_context().add_class('nav-btn')
            btn.set_image(Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON))
            btn.connect('clicked', lambda _b, k=key: self.switch_page(k))
            nav.pack_start(btn, False, False, 0)
            self.nav_buttons[key] = btn
        bottom_bar.pack_start(nav, True, True, 0)

        quit_btn = Gtk.Button()
        quit_btn.get_style_context().add_class('nav-quit')
        quit_box = Gtk.Box(spacing=6)
        quit_box.pack_start(Gtk.Image.new_from_icon_name('application-exit-symbolic', Gtk.IconSize.BUTTON), False, False, 0)
        quit_box.pack_start(Gtk.Label(label=_('Quit')), False, False, 0)
        quit_btn.add(quit_box)
        quit_btn.connect('clicked', lambda *_a: self.quit())
        bottom_bar.pack_end(quit_btn, False, False, 0)
        outer.pack_end(bottom_bar, False, False, 0)

        self.dashboard_page(); self.friends_page(); self.screens_page(); self.profiles_page()
        self.journal_page(); self.settings_page()
        self.switch_page('home')
        self.fill_sessions([])
        self.tray()
        self.stats_reader = Stats(self.render_stats)
        self.channel = Channel(lambda online, state: GLib.idle_add(self.render, online, state))
        if not self.background:
            self.window.show_all()
        self.background = False
        self.refresh_dirty()

    def switch_page(self, key):
        self.stack.set_visible_child_name(key)
        for k, btn in self.nav_buttons.items():
            ctx = btn.get_style_context()
            if k == key:
                ctx.add_class('nav-active')
            else:
                ctx.remove_class('nav-active')

    def page(self, title, key):
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=24)
        scroll.add(box); self.stack.add_titled(scroll, key, title); return box

    def card(self, parent, title=None, subtitle=None):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10); card.get_style_context().add_class('card')
        parent.pack_start(card, False, False, 0)
        if title:
            label = Gtk.Label(label=title, xalign=0); label.get_style_context().add_class('heading'); card.pack_start(label, False, False, 0)
        if subtitle:
            self.text(card, subtitle, 'dim')
        return card

    def text(self, box, text, style=None):
        label = Gtk.Label(label=text, xalign=0, wrap=True); label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if style: label.get_style_context().add_class(style)
        box.pack_start(label, False, False, 0); return label

    def button(self, box, text, fn, style=None):
        button = Gtk.Button(label=text); button.connect('clicked', lambda *_a: fn())
        if style: button.get_style_context().add_class(style)
        box.pack_start(button, False, False, 0); return button

    def row(self, grid, line, title, widget, hint=None):
        label = Gtk.Label(label=title, xalign=0); label.set_size_request(190, -1); grid.attach(label, 0, line, 1, 1)
        widget.set_hexpand(True); grid.attach(widget, 1, line, 1, 1)
        if hint:
            note = Gtk.Label(label=hint, xalign=0, wrap=True); note.get_style_context().add_class('dim'); grid.attach(note, 1, line + 1, 1, 1)

    def clear(self, box):
        for child in box.get_children(): box.remove(child)

    def tell(self, text): self.message.set_text(text)

    # ---------- settings model ----------
    def change(self, key, value):
        if self.loading: return
        self.config[key] = value; self.refresh_dirty()

    def refresh_dirty(self):
        if not hasattr(self, 'pending'): return
        dirty = self.config != self.applied
        self.pending.set_no_show_all(False); self.pending.set_visible(dirty)
        if dirty: self.pending.show_all()
        self.pending.set_revealed(dirty)

    def discard(self):
        self.config = dict(self.applied); self.fill_screens(); self.fill_settings(); self.refresh_dirty()
        self.tell(_('Changes discarded.'))

    def apply(self, config=None):
        config = config or self.config
        try:
            config = control.save(self.directory, config)
        except (ValueError, OSError) as error:
            self.tell(str(error)); return
        self.config = dict(config)
        if Path(HELPER).exists():
            self.tell(_('Applying settings and restarting the service…'))
            background(['pkexec', HELPER, 'apply'], self.applied_done)
        else:
            source = self.directory / 'settings.env'
            self.terminal(['/bin/sh', '-c', f"sudo install -m 600 '{source}' /etc/openparsec/settings.env && sudo systemctl restart {UNIT}"])
            self.applied = dict(self.config); self.refresh_dirty()

    def applied_done(self, code, output):
        if code == 0:
            self.applied = dict(self.config); self.tell(_('Settings applied, service restarted.'))
            self.hostname.set_text(self.config['name'])
        else:
            self.tell(_('Could not apply: {}').format(last_line(output)))
        self.refresh_dirty(); self.update_dashboard_screens(); self.render(self.online, self.state)

    def service(self, verb):
        def done(code, output):
            if code != 0:
                self.terminal(['sudo', 'systemctl', verb, UNIT]); return
            self.tell({'start': _('Service started.'), 'stop': _('Service stopped.'), 'restart': _('Service restarted.')}[verb])
        argv = ['pkexec', HELPER, verb] if Path(HELPER).exists() else ['systemctl', '--no-ask-password', verb, UNIT]
        background(argv, done)

    def toggle_service(self): self.service('stop' if self.online else 'start')

    def terminal(self, argv):
        for name in ('konsole', 'alacritty', 'kitty', 'foot', 'wezterm', 'x-terminal-emulator', 'gnome-terminal'):
            terminal = GLib.find_program_in_path(name)
            if terminal:
                break
        else:
            self.tell(_('No terminal available for sudo.')); return
        if terminal.endswith(('gnome-terminal', 'wezterm')):
            subprocess.Popen([terminal, '--', *argv])
        else:
            subprocess.Popen([terminal, '-e', *argv])
        self.tell(_('Opened in a terminal: enter your password there.'))

    def request(self, message):
        try: self.channel.request(message); self.tell(_('Request sent to the host.'))
        except (OSError, ValueError) as error: self.tell(str(error))

    # ---------- dashboard ----------
    def dashboard_page(self):
        box = self.page(_('Dashboard'), 'home')
        hero = self.card(box); top = Gtk.Box(spacing=16); hero.pack_start(top, False, False, 0)
        top.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(LOGO), 56, 56, True)), False, False, 0)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4); top.pack_start(names, True, True, 0)
        name_row = Gtk.Box(spacing=8); names.pack_start(name_row, False, False, 0)
        name = self.config['name']
        self.hostname = Gtk.Label(label=name if name != 'Open Parsec' else socket.gethostname(), xalign=0)
        self.hostname.get_style_context().add_class('title'); name_row.pack_start(self.hostname, False, False, 0)
        self.host_badge = Gtk.Label(label=_('Offline')); self.host_badge.get_style_context().add_class('badge-off')
        self.host_badge.set_valign(Gtk.Align.CENTER); name_row.pack_start(self.host_badge, False, False, 0)
        self.status = self.text(names, _('Connecting to the service…'), 'dim')
        self.clip_status = self.text(names, '', 'dim')
        actions = Gtk.Box(spacing=8); actions.set_valign(Gtk.Align.CENTER); top.pack_start(actions, False, False, 0)
        quick_out = Gtk.ComboBoxText()
        quick_out.append('', _('Automatic (top-left display)'))
        for out_id, label in displays.drm_outputs():
            quick_out.append(out_id, label)
        if self.config['output'] and quick_out.set_active_id(self.config['output']) is False:
            quick_out.append(self.config['output'], self.config['output'])
        quick_out.set_active_id(self.config['output'])
        quick_out.connect('changed', lambda c: self.change('output', c.get_active_id() or ''))
        actions.pack_start(quick_out, False, False, 0)
        self.copy_button = self.button(actions, _('Copy invite'), self.copy_invite)
        self.button(actions, _('Parsec client'), self.open_parsec)

        screens = Gtk.Box(spacing=16, homogeneous=True); box.pack_start(screens, False, False, 0)
        self.screen_cards = []
        for _screen in SCREENS:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6); card.get_style_context().add_class('card')
            screens.pack_start(card, True, True, 0)
            title = Gtk.Label(xalign=0); title.get_style_context().add_class('heading'); card.pack_start(title, False, False, 0)
            labels = {'title': title, 'mode': self.text(card, '', 'dim'), 'live': Gtk.Label(xalign=0),
                      'target': self.text(card, '', 'dim'), 'sent': self.text(card, '', 'dim')}
            labels['live'].get_style_context().add_class('value'); card.pack_start(labels['live'], False, False, 4)
            card.reorder_child(labels['live'], 2)
            self.screen_cards.append(labels)

        stats = self.card(box, _('Live performance'), _('Refreshed every 2 seconds while the window is open.'))
        grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True); stats.pack_start(grid, False, False, 0)
        self.stat_values = {}
        for i, (key, title) in enumerate((('nvenc', 'Encoder load'), ('encode_ms', 'Encoding'), ('rtt', 'Network latency'),
                                          ('nvenc_ms', 'Encoder latency'), ('sessions', 'Encoded streams'))):
            metric = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            metric.get_style_context().add_class('metric-box')
            value = Gtk.Label(label='—', xalign=0); value.get_style_context().add_class('value')
            caption = Gtk.Label(label=_(title), xalign=0); caption.get_style_context().add_class('dim')
            metric.pack_start(value, False, False, 0); metric.pack_start(caption, False, False, 0)
            grid.attach(metric, i, 0, 1, 1); self.stat_values[key] = value
        self.update_dashboard_screens()

    def read_monitors(self):
        try: return {m['connector']: m for m in displays.monitors()}
        except GLib.Error as error:
            self.tell(_('Screens unreadable: {}').format(error.message)); return {}

    def update_dashboard_screens(self):
        found = self.read_monitors()
        for labels, (fps_key, rate_key, codec_key, connector, _drm, role) in zip(self.screen_cards, SCREENS):
            monitor = found.get(connector)
            labels['title'].set_text(f"{_(role)}  ·  {connector}" + (f"  ·  {monitor['name']}" if monitor else ''))
            labels['mode'].set_text(_('Screen mode: {}').format(mode_text(monitor and monitor['current'])))
            off = fps_key == 'fps2' and not self.applied['dual']
            labels['target'].set_text(_('Streaming off') if off else _('Target: {}  ·  {} Mbit/s max.  ·  {}').format(
                fps_text(self.applied[fps_key]), self.applied[rate_key], codec_text(self.applied[codec_key])))

    def render_stats(self, stats):
        self.stats = stats
        for key, label in self.stat_values.items():
            value = stats.get(key)
            label.set_text('—' if value is None else {'nvenc': f'{value} %', 'sessions': str(value)}.get(key, f'{value:.1f} ms'))
        for labels, key in zip(self.screen_cards, ('mbps', 'mbps2')):
            value = stats.get(key)
            labels['sent'].set_text(_('Sent: {}').format('—' if value is None else f'{value:.1f} Mbit/s'))

    def watch_stats(self):
        if hasattr(self, 'stats_reader'):
            (self.stats_reader.active.set if self.window.get_visible() else self.stats_reader.active.clear)()

    # ---------- screens ----------
    def screens_page(self):
        box = self.page(_('Screens'), 'screens')
        intro = Gtk.Box(spacing=12); box.pack_start(intro, False, False, 0)
        label = self.text(intro, _('Mode of each screen, and the FPS, bitrate and codec of each stream. A stream never goes above its screen’s refresh rate.'), 'dim')
        label.set_hexpand(True); label.set_halign(Gtk.Align.START)
        self.button(intro, _('Reload screens'), self.fill_screens).set_valign(Gtk.Align.CENTER)
        self.screens_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16); box.pack_start(self.screens_box, False, False, 0)
        self.fill_screens()

    def fill_screens(self):
        self.loading = True; self.clear(self.screens_box)
        found = self.read_monitors()
        customs = self.custom_modes()
        for fps_key, rate_key, codec_key, connector, drm, role in SCREENS:
            monitor = found.get(connector)
            card = self.card(self.screens_box)
            head = Gtk.Box(spacing=12); card.pack_start(head, False, False, 0)
            title = Gtk.Label(label=f"{_(role)}  ·  {connector}  ·  " + (monitor['name'] if monitor else _('not detected')), xalign=0)
            title.get_style_context().add_class('heading'); head.pack_start(title, True, True, 0)
            if fps_key == 'fps2':
                switch = Gtk.Switch(active=self.config['dual'], valign=Gtk.Align.CENTER)
                switch.connect('notify::active', lambda s, _p: self.change('dual', s.get_active()))
                head.pack_end(switch, False, False, 0); head.pack_end(Gtk.Label(label=_('Stream this screen')), False, False, 0)
            grid = Gtk.Grid(column_spacing=16, row_spacing=10); card.pack_start(grid, False, False, 0)
            line = 0
            if monitor:
                modes = Gtk.Box(spacing=8)
                combo = Gtk.ComboBoxText(); combo.set_hexpand(True)
                ordered = sorted(monitor['modes'], key=lambda m: (-m['width'] * m['height'], -m['refresh'], m['vrr']))
                for mode in ordered:
                    combo.append(mode['id'], mode_text(mode) + (_('   (current)') if mode['current'] else '') + ('   ★' if mode['preferred'] else ''))
                if monitor['current']: combo.set_active_id(monitor['current']['id'])
                modes.pack_start(combo, True, True, 0)
                change = Gtk.Button(label=_('Switch mode'))
                change.connect('clicked', lambda _b, c=combo, n=connector: self.change_mode(n, c.get_active_id()))
                modes.pack_start(change, False, False, 0)
                self.row(grid, line, _('Screen mode'), modes, _('Applied right away on this PC, with 15 s to confirm. ★ = recommended mode.')); line += 2
            native = round(monitor['current']['refresh']) if monitor and monitor['current'] else 0
            fps_box = Gtk.Box(spacing=10)
            natif = Gtk.CheckButton(label=_('Native ({} Hz)').format(native) if native else _('Native'))
            spin = Gtk.SpinButton.new_with_range(15, 240, 1)
            spin.set_value(self.config[fps_key] or native or 60); natif.set_active(self.config[fps_key] == 0)
            spin.set_sensitive(self.config[fps_key] != 0)
            def fps_changed(*_a, key=fps_key, n=natif, s=spin):
                s.set_sensitive(not n.get_active()); self.change(key, 0 if n.get_active() else s.get_value_as_int())
            natif.connect('toggled', fps_changed); spin.connect('value-changed', fps_changed)
            fps_box.pack_start(natif, False, False, 0); fps_box.pack_start(spin, True, True, 0)
            self.row(grid, line, _('Stream FPS'), fps_box, _('Above {} Hz the stream stays capped at {} FPS.').format(native, native) if native else None); line += 2
            rate = Gtk.SpinButton.new_with_range(2, 100, 1); rate.set_value(self.config[rate_key])
            rate.connect('value-changed', lambda s, key=rate_key: self.change(key, s.get_value_as_int()))
            self.row(grid, line, _('Max bitrate (Mbit/s)'), rate); line += 1
            codec = Gtk.ComboBoxText()
            codec.append('h264', _('H.264  (most compatible)')); codec.append('hevc', _('HEVC / H.265  (better picture at the same bitrate)'))
            codec.set_active_id(self.config[codec_key]); codec.connect('changed', lambda c, key=codec_key: self.change(key, c.get_active_id()))
            hint = _('Falls back to H.264 if the Parsec client cannot decode HEVC.') if codec_key == 'codec' else \
                _('Falls back to H.264 if the Parsec client does not offer HEVC for this screen. Experimental.')
            self.row(grid, line, _('Codec'), codec, hint); line += 2
            self.custom_section(card, connector, drm, monitor, customs.get(connector, []))
        self.screens_box.show_all(); self.loading = False
        if hasattr(self, 'screen_cards'): self.update_dashboard_screens()

    # ---------- custom resolutions ----------
    def custom_file(self): return self.directory / 'custom-modes.json'

    def custom_modes(self):
        try:
            data = json.loads(self.custom_file().read_text())
            return {k: [m for m in v if isinstance(m, str) and re.fullmatch(r'\d{3,4}x\d{3,4}@\d{2,3}', m)][:6]
                    for k, v in data.items() if isinstance(v, list)} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_custom_modes(self, data):
        control.atomic(self.custom_file(), json.dumps(data, indent=2) + '\n')

    @staticmethod
    def listed(monitor, spec):
        width, height, hz = (int(v) for v in re.split('[x@]', spec))
        return monitor and any(m['width'] == width and m['height'] == height and abs(m['refresh'] - hz) < 0.6 for m in monitor['modes'])

    def custom_section(self, card, connector, drm, monitor, saved):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8); box.get_style_context().add_class('inset')
        card.pack_start(box, False, False, 4)
        title = Gtk.Label(label=_('Custom resolutions'), xalign=0); title.get_style_context().add_class('heading'); box.pack_start(title, False, False, 0)
        self.text(box, _('Added to the screen’s EDID (reduced blanking timings). They disappear when the PC restarts; one click brings them back. A screen may refuse a mode: you have 15 s to confirm.'), 'dim')
        if not saved:
            self.text(box, _('None yet.'), 'dim')
        missing = False
        for spec in saved:
            line = Gtk.Box(spacing=10); box.pack_start(line, False, False, 0)
            line.pack_start(Gtk.Label(label=spec.replace('x', ' × ').replace('@', '  ·  ') + ' Hz', xalign=0), False, False, 0)
            if not self.listed(monitor, spec):
                missing = True
                state = Gtk.Label(label=_('Not active since the last restart')); state.get_style_context().add_class('warn')
                line.pack_start(state, False, False, 0)
            remove = Gtk.Button(label=_('Remove')); remove.get_style_context().add_class('danger')
            remove.connect('clicked', lambda _b, s=spec: self.remove_custom(connector, drm, s))
            line.pack_end(remove, False, False, 0)
        if missing:
            self.button(box, _('Restore my custom resolutions'), lambda: self.push_custom(connector, drm, saved, None), 'primary').set_halign(Gtk.Align.START)
        add = Gtk.Box(spacing=8); box.pack_start(add, False, False, 0)
        current = monitor['current'] if monitor and monitor['current'] else {'width': 1920, 'height': 1080, 'refresh': 60}
        spins = []
        for label, low, high, value in ((_('Width'), 640, 4095, current['width']), (_('Height'), 480, 4095, current['height']),
                                        (_('Hz'), 24, 240, round(current['refresh']))):
            add.pack_start(Gtk.Label(label=label), False, False, 0)
            spin = Gtk.SpinButton.new_with_range(low, high, 1); spin.set_value(value); add.pack_start(spin, True, True, 0); spins.append(spin)
        self.button(add, _('Add and try'), lambda: self.add_custom(connector, drm, *(s.get_value_as_int() for s in spins)), 'primary')

    def add_custom(self, connector, drm, width, height, hz):
        spec = f'{width - width % 8}x{height}@{hz}'
        saved = self.custom_modes().get(connector, [])
        if spec not in saved:
            if len(saved) >= 6: self.tell(_('At most 6 custom resolutions per screen.')); return
            saved = saved + [spec]
        self.push_custom(connector, drm, saved, spec)

    def remove_custom(self, connector, drm, spec):
        saved = [s for s in self.custom_modes().get(connector, []) if s != spec]
        self.push_custom(connector, drm, saved, None)

    def push_custom(self, connector, drm, saved, trying):
        if not Path(HELPER).exists():
            self.tell(_('Needs the one-time install (Settings page).')); return
        self.tell(_('Updating the screen’s modes…'))
        def done(code, output):
            if code != 0:
                self.tell(_('The screen refused: {}').format(last_line(output))); return
            data = self.custom_modes(); data[connector] = saved; self.save_custom_modes(data)
            GLib.timeout_add(2000, lambda: self.after_custom(connector, trying) or False)
        background(['pkexec', HELPER, 'modes', drm, *saved], done, 30)

    def after_custom(self, connector, trying):
        self.fill_screens()
        if not trying: return
        monitor = self.read_monitors().get(connector)
        width, height, hz = (int(v) for v in re.split('[x@]', trying))
        match = monitor and next((m for m in monitor['modes'] if m['width'] == width and m['height'] == height
                                  and abs(m['refresh'] - hz) < 0.6 and not m['vrr']), None)
        if not match:
            self.tell(_('Mode {} was added but GNOME does not list it: the screen or the link refused it.').format(trying)); return
        self.tell(_('Mode {} added.').format(trying))
        self.change_mode(connector, match['id'])

    def change_mode(self, connector, mode_id):
        if not mode_id: return
        try:
            before = displays.snapshot()
            displays.apply(displays.with_mode(connector, mode_id), displays.TEMPORARY)
        except (GLib.Error, ValueError, StopIteration) as error:
            self.tell(_('Mode refused: {}').format(getattr(error, 'message', error))); return
        self.confirm_layout(before, _('{} switches to {}.').format(connector, mode_id))

    def confirm_layout(self, before, what):
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.QUESTION,
                                   buttons=Gtk.ButtonsType.NONE, text=_('Keep this display mode?'))
        dialog.add_buttons(_('Revert'), Gtk.ResponseType.CANCEL, _('Keep'), Gtk.ResponseType.OK)
        remaining = [15]
        def tick():
            remaining[0] -= 1
            dialog.format_secondary_text(what + '\n' + _('Reverting automatically in {} s.').format(remaining[0]))
            if remaining[0] <= 0: dialog.response(Gtk.ResponseType.CANCEL); return False
            return True
        dialog.format_secondary_text(what + '\n' + _('Reverting automatically in {} s.').format(15))
        timer = GLib.timeout_add_seconds(1, tick)
        answer = dialog.run(); dialog.destroy()
        if remaining[0] > 0: GLib.source_remove(timer)
        try:
            if answer == Gtk.ResponseType.OK:
                displays.apply(displays.snapshot(), displays.PERSISTENT); self.tell(_('Display mode saved.'))
            else:
                displays.apply(before, displays.TEMPORARY); self.tell(_('Previous mode restored.'))
        except (GLib.Error, ValueError) as error:
            self.tell(_('Display error: {}').format(getattr(error, 'message', error)))
        GLib.timeout_add(800, lambda: self.fill_screens() or False)

    # ---------- profiles ----------
    def profiles_file(self): return self.directory / 'profiles.json'

    def custom_profiles(self):
        try:
            data = json.loads(self.profiles_file().read_text())
            return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def profiles(self): return BUILTIN | self.custom_profiles()

    def profile_label(self, name): return _(name) if name in BUILTIN else name

    def profiles_page(self):
        box = self.page(_('Profiles'), 'profiles')
        self.text(box, _('A profile changes FPS, bitrate, codecs and dual screen in one click, then restarts the service. A personal profile can also remember the screen modes.'), 'dim')
        self.profiles_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12); box.pack_start(self.profiles_box, False, False, 0)
        save = self.card(box, _('Save the current settings as a profile'))
        line = Gtk.Box(spacing=10); save.pack_start(line, False, False, 0)
        self.profile_name = Gtk.Entry(placeholder_text=_('Profile name')); line.pack_start(self.profile_name, True, True, 0)
        self.profile_modes = Gtk.CheckButton(label=_('Include the screen modes')); line.pack_start(self.profile_modes, False, False, 0)
        self.button(line, _('Save'), self.save_profile, 'primary')
        self.fill_profiles()

    def describe(self, profile):
        parts = [_('Main {} · {} Mbit/s').format(fps_text(profile.get('fps', 0)), profile.get('bitrate', 15)) + ' · ' + codec_text(profile.get('codec', 'h264'))]
        parts.append(_('Second {} · {} Mbit/s').format(fps_text(profile.get('fps2', 60)), profile.get('bitrate2', 15)) + ' · ' + codec_text(profile.get('codec2', 'h264'))
                     if profile.get('dual', True) else _('Second screen off'))
        if profile.get('modes'): parts.append(_('Modes: {}').format(', '.join(f'{k} {v}' for k, v in profile['modes'].items())))
        return '   ·   '.join(parts)

    def fill_profiles(self):
        self.clear(self.profiles_box)
        custom = self.custom_profiles()
        for name, profile in self.profiles().items():
            card = Gtk.Box(spacing=12); card.get_style_context().add_class('card'); self.profiles_box.pack_start(card, False, False, 0)
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4); card.pack_start(texts, True, True, 0)
            title = Gtk.Label(label=self.profile_label(name) + ('' if name in custom else _('   (built-in)')), xalign=0); title.get_style_context().add_class('heading')
            texts.pack_start(title, False, False, 0); self.text(texts, self.describe(profile), 'dim')
            if name in custom: self.button(card, _('Delete'), lambda n=name: self.delete_profile(n), 'danger').set_valign(Gtk.Align.CENTER)
            self.button(card, _('Apply'), lambda n=name: self.apply_profile(n), 'primary').set_valign(Gtk.Align.CENTER)
        self.profiles_box.show_all()
        if hasattr(self, 'profile_menu'): self.fill_profile_menu()

    def save_profile(self):
        name = self.profile_name.get_text().strip()
        if not re.fullmatch(r'[\w .-]{1,40}', name) or name in BUILTIN or name in {_(b) for b in BUILTIN}:
            self.tell(_('Invalid or reserved profile name.')); return
        profile = {k: self.config[k] for k in PROFILE_KEYS}
        if self.profile_modes.get_active():
            try: profile['modes'] = {m['connector']: m['current']['id'] for m in displays.monitors() if m['current']}
            except GLib.Error: pass
        data = self.custom_profiles(); data[name] = profile
        control.atomic(self.profiles_file(), json.dumps(data, indent=2, ensure_ascii=False) + '\n')
        self.profile_name.set_text(''); self.fill_profiles(); self.tell(_('Profile “{}” saved.').format(name))

    def delete_profile(self, name):
        data = self.custom_profiles(); data.pop(name, None)
        control.atomic(self.profiles_file(), json.dumps(data, indent=2, ensure_ascii=False) + '\n')
        self.fill_profiles(); self.tell(_('Profile “{}” deleted.').format(name))

    def apply_profile(self, name):
        profile = self.profiles().get(name)
        if not profile: return
        config = dict(self.config); config.update({k: profile[k] for k in PROFILE_KEYS if k in profile})
        modes = profile.get('modes') or {}
        if modes:
            try:
                before = displays.snapshot()
                for connector, mode_id in modes.items():
                    displays.apply(displays.with_mode(connector, mode_id), displays.TEMPORARY)
                self.confirm_layout(before, _('Profile “{}”: screen modes changed.').format(self.profile_label(name)))
            except (GLib.Error, ValueError, StopIteration) as error:
                self.tell(_('Profile modes refused: {}').format(getattr(error, 'message', error)))
        self.config = config; self.fill_screens(); self.apply()
        self.tell(_('Profile “{}” applied.').format(self.profile_label(name)))

    # ---------- friends ----------
    def friends_file(self):
        return self.directory / 'friends-permissions.json'

    def load_friends_perms(self):
        try:
            data = json.loads(self.friends_file().read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_friends_perms(self, data):
        control.atomic(self.friends_file(), json.dumps(data, indent=2, ensure_ascii=False) + '\n')

    def publish_friends(self, then=None):
        """Hand the rules to the daemon (it cannot read /home), then apply them to who is here."""
        def done(code, output):
            if code == 0:
                self.request({'reload_perms': True}); self.tell(_('Permissions saved.'))
            else:
                self.tell(_('Permissions not applied: {}').format(last_line(output)))
            if then: then()
        background(['pkexec', HELPER, 'friends-sync'], done, 30)

    def friends_page(self):
        box = self.page(_('Friends'), 'friends')
        header_row = Gtk.Box(spacing=12)
        intro_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title = Gtk.Label(label=_('Friends'), xalign=0); title.get_style_context().add_class('heading')
        intro_text.pack_start(title, False, False, 0)
        self.text(intro_text, _('Manage default and per-client permissions (Keyboard, Mouse, Gamepad). Clients appear here automatically after connecting.'), 'dim')
        header_row.pack_start(intro_text, True, True, 0)
        self.button(header_row, _('Refresh'), self.fill_friends).set_valign(Gtk.Align.CENTER)
        card_top = self.card(box)
        card_top.pack_start(header_row, False, False, 0)
        self.friends_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.pack_start(self.friends_box, False, False, 0)
        self.fill_friends()

    def record_known_guests(self, guests):
        cur = self.load_friends_perms()
        default_perms = cur.get('default', {'keyboard': False, 'mouse': False, 'gamepad': True})
        known = cur.get('known', {})
        if not isinstance(known, dict):
            known = {}
        changed = False
        for g in guests:
            if g.get('owner'):
                continue
            name = str(g.get('name') or '').strip()
            uid = g.get('userID')
            gid = str(uid) if uid else name.lower()
            if not gid or not name:
                continue
            if uid and known.pop(name.lower(), None) is not None:
                changed = True  # entry from before accounts were identified by number
            if gid not in known:
                known[gid] = {'id': gid, 'name': name, 'perms': dict(default_perms)}
                changed = True
            elif known[gid].get('name') != name:
                known[gid]['name'] = name
                changed = True
        live_sig = json.dumps(sorted(str(g.get('name') or '') for g in guests if g.get('connected')))
        if changed:
            cur['known'] = known
            self.save_friends_perms(cur)
        if (changed or live_sig != getattr(self, 'friends_live_sig', None)) and hasattr(self, 'friends_box'):
            self.friends_live_sig = live_sig
            self.fill_friends()

    def fill_friends(self):
        self.clear(self.friends_box)
        perms = self.load_friends_perms()
        default_perms = perms.get('default', {'keyboard': False, 'mouse': False, 'gamepad': True})
        if not isinstance(default_perms, dict):
            default_perms = {'keyboard': False, 'mouse': False, 'gamepad': True}

        card = self.card(
            self.friends_box,
            _('Default guest permissions'),
            _('Applied to connected guests unless overridden below.'),
        )
        grid = Gtk.Grid(column_spacing=24, row_spacing=10)
        card.pack_start(grid, False, False, 0)
        for row_idx, (key, label) in enumerate((('keyboard', 'Keyboard'), ('mouse', 'Mouse'), ('gamepad', 'Gamepad'))):
            sw = Gtk.Switch(active=bool(default_perms.get(key, key == 'gamepad')), halign=Gtk.Align.START)
            def on_toggle(s, _p, perm_key=key):
                cur = self.load_friends_perms()
                d = cur.get('default', {'keyboard': False, 'mouse': False, 'gamepad': True})
                d[perm_key] = s.get_active()
                cur['default'] = d
                self.save_friends_perms(cur)
                self.publish_friends()
            sw.connect('notify::active', on_toggle)
            self.row(grid, row_idx, _(label), sw)

        known = perms.get('known', {})
        if not isinstance(known, dict) or not known:
            self.card(
                self.friends_box,
                _('Known clients'),
                _('No guests have connected yet. Anyone who connects to this host will be saved here automatically.'),
            )
        else:
            live_names = {str(g.get('name') or '') for g in self.state.get('guests', []) if g.get('connected')}
            for fid, entry in known.items():
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get('name', fid))
                online = name in live_names
                fp = entry.get('perms', dict(default_perms))
                fcard = self.card(self.friends_box)
                top = Gtk.Box(spacing=10)
                lbl = Gtk.Label(label=name, xalign=0); lbl.get_style_context().add_class('heading')
                top.pack_start(lbl, True, True, 0)
                badge = Gtk.Label(label=_('Online') if online else _('Offline'))
                badge.get_style_context().add_class('badge-ok' if online else 'badge-off')
                top.pack_start(badge, False, False, 0)
                def remove_known(_b, friend_id=fid):
                    cur = self.load_friends_perms()
                    km = cur.get('known', {})
                    km.pop(friend_id, None)
                    cur['known'] = km
                    self.save_friends_perms(cur)
                    self.publish_friends()
                    self.fill_friends()
                    self.tell(_('Client removed.'))
                rm = Gtk.Button(label=_('Remove')); rm.get_style_context().add_class('danger')
                rm.connect('clicked', remove_known)
                top.pack_end(rm, False, False, 0)
                fcard.pack_start(top, False, False, 0)
                fgrid = Gtk.Grid(column_spacing=24, row_spacing=8)
                fcard.pack_start(fgrid, False, False, 0)
                for row_idx, (key, label) in enumerate((('keyboard', 'Keyboard'), ('mouse', 'Mouse'), ('gamepad', 'Gamepad'))):
                    sw = Gtk.Switch(active=bool(fp.get(key, default_perms.get(key, key == 'gamepad'))), halign=Gtk.Align.START)
                    def on_friend_toggle(s, _p, friend_id=fid, perm_key=key):
                        cur = self.load_friends_perms()
                        km = cur.get('known', {})
                        if friend_id in km and isinstance(km[friend_id], dict):
                            p = km[friend_id].get('perms', dict(cur.get('default', {'keyboard': False, 'mouse': False, 'gamepad': True})))
                            p[perm_key] = s.get_active()
                            km[friend_id]['perms'] = p
                            cur['known'] = km
                            self.save_friends_perms(cur)
                            self.publish_friends()
                    sw.connect('notify::active', on_friend_toggle)
                    self.row(fgrid, row_idx, _(label), sw)
                auto = Gtk.Switch(active=entry.get('auto') is True, halign=Gtk.Align.START)
                auto.set_sensitive(fid.isdigit())
                def on_auto(s, _p, friend_id=fid):
                    cur = self.load_friends_perms()
                    cur['known'][friend_id]['auto'] = s.get_active()
                    self.save_friends_perms(cur)
                    self.publish_friends()
                auto.connect('notify::active', on_auto)
                self.row(fgrid, 3, _('Join automatically'), auto)
        self.friends_box.show_all()

    # ---------- sessions ----------

    def poll_pending(self):
        path = Path('/run/lowlatd/pending.json')
        data = None
        if path.exists():
            try:
                data = json.loads(path.read_text())
            except (OSError, ValueError):
                data = None
        aid = data.get('attempt_id') if isinstance(data, dict) else None
        if aid == getattr(self, 'pending_id', None):
            return True
        self.pending_id = aid
        self.clear(self.pending_box)
        if aid:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.get_style_context().add_class('inset')
            title = Gtk.Label(label=_('Connection request'), xalign=0)
            title.get_style_context().add_class('heading')
            card.pack_start(title, False, False, 0)
            sender = str(data.get('name') or data.get('from') or _('Guest'))
            user_id = data.get('user_id')
            id_lbl = Gtk.Label(label=sender, xalign=0, selectable=True)
            id_lbl.set_line_wrap(True)
            id_lbl.set_line_wrap_mode(Pango.WrapMode.CHAR)
            id_lbl.get_style_context().add_class('dim')
            card.pack_start(id_lbl, False, False, 0)
            btns = Gtk.Box(spacing=8)
            self.button(btns, _('Accept'), lambda a=aid: self.decide_guest(a, True), 'primary')
            self.button(btns, _('Decline'), lambda a=aid: self.decide_guest(a, False), 'danger-btn')
            card.pack_start(btns, False, False, 0)
            if user_id:
                self.button(card, _('Always accept'), lambda a=aid, u=str(user_id), n=sender: self.always_accept(a, u, n))
            self.pending_box.pack_start(card, False, False, 0)
            self.window.show_all()
            self.window.present()
        self.pending_box.show_all()
        return True

    def always_accept(self, attempt_id, user_id, name):
        cur = self.load_friends_perms()
        entry = cur.setdefault('known', {}).setdefault(user_id, {
            'id': user_id, 'name': name,
            'perms': dict(cur.get('default', {'keyboard': False, 'mouse': False, 'gamepad': True}))})
        entry['auto'] = True
        self.save_friends_perms(cur)
        self.publish_friends(lambda: (self.decide_guest(attempt_id, True), self.fill_friends()))

    def decide_guest(self, attempt_id, approve):
        try:
            Path('/run/lowlatd/decision.json').write_text(
                json.dumps({'attempt_id': attempt_id, 'approved': bool(approve)})
            )
        except OSError:
            self.request({'approve': attempt_id} if approve else {'deny': attempt_id})
        self.pending_id = None
        self.clear(self.pending_box)
        self.tell(_('Connection accepted.') if approve else _('Connection declined.'))

    def fill_sessions(self, guests):
        signature = json.dumps(guests, sort_keys=True)
        if signature == self.guest_signature: return
        self.guest_signature = signature; self.clear(self.guests)
        if not guests: self.text(self.guests, _('No client connected.'), 'dim').set_halign(Gtk.Align.CENTER)
        for guest in guests:
            card = Gtk.Box(spacing=12); card.get_style_context().add_class('card')
            name = str(guest.get('name') or _('Remote client'))
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4); card.pack_start(texts, True, True, 0)
            title = Gtk.Label(label=name, xalign=0); title.get_style_context().add_class('heading'); texts.pack_start(title, False, False, 0)
            self.text(texts, (_('Owner') if guest.get('owner') else _('Guest')) + '   ·   ' + (_('connected') if guest.get('connected') else _('connecting…')),
                      'ok' if guest.get('connected') else 'warn')
            self.button(card, _('Disconnect'), lambda ident=guest.get('id'): self.request({'kick': ident}), 'danger').set_valign(Gtk.Align.CENTER)
            self.guests.pack_start(card, False, False, 0)
        self.guests.show_all()

    def notify_guests(self, guests):
        now = {g.get('id'): str(g.get('name') or _('Remote client')) for g in guests if g.get('connected')}
        for ident, name in now.items():
            if ident not in self.connected:
                note = Gio.Notification.new(_('Parsec client connected'))
                note.set_body(name + (_(' (owner)') if any(g.get('owner') for g in guests if g.get('id') == ident) else ''))
                note.set_default_action('app.show')
                if isinstance(ident, int): note.add_button_with_target(_('Disconnect'), 'app.kick', GLib.Variant('i', ident))
                self.send_notification(f'guest-{ident}', note)
        for ident in self.connected - set(now):
            self.withdraw_notification(f'guest-{ident}')
            note = Gio.Notification.new(_('Parsec client disconnected')); note.set_body(self.guest_names.get(ident, _('Remote client')))
            self.send_notification(f'left-{ident}', note)
        self.connected = set(now); self.guest_names.update(now)

    # ---------- log ----------
    def journal_page(self):
        box = self.page(_('Log'), 'journal')
        bar = Gtk.Box(spacing=10); box.pack_start(bar, False, False, 0)
        self.journal_filter = Gtk.SearchEntry(placeholder_text=_('Filter…')); self.journal_filter.connect('search-changed', lambda *_a: self.load_journal())
        bar.pack_start(self.journal_filter, True, True, 0)
        self.journal_quiet = Gtk.CheckButton(label=_('Hide repetitive lines'), active=True)
        self.journal_quiet.connect('toggled', lambda *_a: self.load_journal()); bar.pack_start(self.journal_quiet, False, False, 0)
        self.journal_follow = Gtk.CheckButton(label=_('Follow')); bar.pack_start(self.journal_follow, False, False, 0)
        self.button(bar, _('Refresh'), self.load_journal)
        scroll = Gtk.ScrolledWindow(); scroll.set_size_request(-1, 520); box.pack_start(scroll, True, True, 0)
        self.journal_view = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=10, top_margin=8)
        scroll.add(self.journal_view); self.journal_scroll = scroll
        GLib.timeout_add_seconds(3, self.follow_journal)
        self.stack.connect('notify::visible-child-name', lambda *_a: self.load_journal() if self.stack.get_visible_child_name() == 'journal' else None)

    def follow_journal(self):
        if self.journal_follow.get_active() and self.window.get_visible() and self.stack.get_visible_child_name() == 'journal':
            self.load_journal()
        return True

    def load_journal(self):
        wanted = self.journal_filter.get_text().lower(); quiet = self.journal_quiet.get_active()
        noisy = ('the roster', 'suppressed', 'dual: video 1', 'guest: attempt=', 'stages ms', 'refresh over', 'serving ', 'too_large=', 'convert=')
        def done(code, output):
            lines = [l[:400] for l in output.splitlines()
                     if (not wanted or wanted in l.lower()) and not (quiet and any(n in l for n in noisy))]
            self.journal_view.get_buffer().set_text('\n'.join(lines[-400:]) or _('No lines.'))
            adj = self.journal_scroll.get_vadjustment(); GLib.idle_add(lambda: adj.set_value(adj.get_upper()) or False)
        background(['journalctl', '-u', UNIT, '-b', '-n', '1500', '-o', 'short', '--no-pager'], done, 10)

    # ---------- settings ----------
    def settings_page(self):
        box = self.page(_('Settings'), 'settings')
        self.settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16); box.pack_start(self.settings_box, False, False, 0)
        self.fill_settings()

    def fill_settings(self):
        self.loading = True; self.clear(self.settings_box)
        language = self.card(self.settings_box, _('Language'), _('The window restarts in the chosen language.'))
        choice = Gtk.ComboBoxText(halign=Gtk.Align.START)
        for code, label in i18n.LANGUAGES.items(): choice.append(code, label)
        choice.set_active_id(i18n.LANGUAGE); choice.connect('changed', lambda c: self.switch_language(c.get_active_id()))
        language.pack_start(choice, False, False, 0)

        host = self.card(self.settings_box, _('Host'))
        grid = Gtk.Grid(column_spacing=16, row_spacing=10); host.pack_start(grid, False, False, 0)
        name = Gtk.Entry(text=self.config['name']); name.connect('changed', lambda e: self.change('name', e.get_text()))
        self.row(grid, 0, _('PC name'), name)
        guests = Gtk.Switch(active=self.config['allow_guests'], halign=Gtk.Align.START)
        guests.connect('notify::active', lambda s, _p: self.change('allow_guests', s.get_active()))
        self.row(grid, 1, _('Allow Parsec guests'), guests)
        output_choice = Gtk.ComboBoxText(halign=Gtk.Align.START)
        output_choice.append('', _('Automatic (top-left display)'))
        for out_id, label in displays.drm_outputs():
            output_choice.append(out_id, label)
        if self.config['output'] and output_choice.set_active_id(self.config['output']) is False:
            output_choice.append(self.config['output'], self.config['output'])
            output_choice.set_active_id(self.config['output'])
        else:
            output_choice.set_active_id(self.config['output'])
        output_choice.connect('changed', lambda c: self.change('output', c.get_active_id() or ''))
        self.row(grid, 2, _('Primary display'), output_choice)

        clip = self.card(self.settings_box, _('Clipboard'), _('Text only, owner only. Takes effect immediately, no restart.'))
        switch = Gtk.Switch(active=self.state.get('clipboard_ready', False) or self.clipboard_enabled(), halign=Gtk.Align.START)
        switch.connect('notify::active', lambda s, _p: self.toggle_clipboard(s.get_active()))
        line = Gtk.Box(spacing=12); line.pack_start(Gtk.Label(label=_('Sync with my client')), False, False, 0); line.pack_start(switch, False, False, 0)
        clip.pack_start(line, False, False, 0)

        self.echo_card()

        account = self.card(self.settings_box, _('Parsec account'), _('Sign in to make this PC reachable in Parsec.'))
        line = Gtk.Box(spacing=10); account.pack_start(line, False, False, 0)
        self.button(line, _('Sign in'), lambda: self.terminal(['sudo', 'open-parsec-login', '--install']))
        self.button(line, _('Open the Parsec client'), self.open_parsec)

        rights = self.card(self.settings_box, _('Password-free actions'))
        if Path(HELPER).exists():
            self.text(rights, _('Active: settings, service and custom resolutions work without a password.'), 'ok')
        else:
            self.text(rights, _('Inactive: each action opens a terminal for your password. A one-time install fixes that.'), 'warn')
        self.settings_box.show_all(); self.loading = False

    def switch_language(self, code):
        if self.loading or not code or code == i18n.LANGUAGE: return
        i18n.save_language(code)
        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])

    def clipboard_enabled(self):
        return run(['systemctl', '--user', 'is-enabled', '--quiet', 'openparsec-clipboard.service'], 4)[0] == 0

    def toggle_clipboard(self, active):
        if self.loading: return
        code, _out = run(['systemctl', '--user', 'enable' if active else 'disable', '--now', 'openparsec-clipboard.service'], 10)
        self.tell(_('Clipboard updated.') if code == 0 else _('Could not change the clipboard.'))

    def echo_state(self):
        try:
            data = json.loads((self.directory / 'anti-echo.json').read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_echo(self, state):
        control.atomic(self.directory / 'anti-echo.json', json.dumps(state, indent=2) + '\n')

    def follow_echo(self):
        # shortcut: polls once a second, so a new stream of an excluded app can be sent for up to 1 s;
        # follow `pactl subscribe` if that matters.
        state = self.echo_state()
        if state.get('enabled'):
            real = state.get('real')
            try:
                anti_echo.tick(state)
                if state.get('real') != real: self.save_echo(state)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                self.tell(_('Could not update audio sink: {}').format(error))
        return True

    def stop_echo(self):
        state = self.echo_state()
        if state.get('enabled'):
            try: anti_echo.disable(state)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError): pass

    def set_echo(self, enabled):
        if self.loading: return
        state = self.echo_state(); state['enabled'] = enabled
        try:
            if enabled: anti_echo.tick(state)
            else: anti_echo.disable(state)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.tell(_('Could not update audio sink: {}').format(error)); return
        self.save_echo(state)
        self.tell(_('Virtual audio sink enabled.') if enabled else _('Virtual audio sink disabled.'))

    def set_excluded(self, app, excluded):
        if self.loading or not app: return
        state = self.echo_state(); apps = set(state.get('excluded', []))
        apps.add(app) if excluded else apps.discard(app)
        state['excluded'] = sorted(apps); self.save_echo(state); self.follow_echo()

    def echo_card(self):
        state = self.echo_state(); excluded = state.get('excluded', [])
        card = self.card(self.settings_box, _('Anti-echo mode'), _('Apps switched on below stay in your headphones and are not sent to Parsec. An app appears here while it plays sound.'))
        grid = Gtk.Grid(column_spacing=16, row_spacing=8); card.pack_start(grid, False, False, 0)
        enable = Gtk.Switch(active=bool(state.get('enabled')), halign=Gtk.Align.START)
        enable.connect('notify::active', lambda s, _p: self.set_echo(s.get_active()))
        self.row(grid, 0, _('Enable virtual audio sink'), enable)
        try: running = anti_echo.playing()
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError): running = []
        for line, app in enumerate(sorted(set(running) | set(excluded)), 1):
            switch = Gtk.Switch(active=app in excluded, halign=Gtk.Align.START)
            switch.connect('notify::active', lambda s, _p, a=app: self.set_excluded(a, s.get_active()))
            self.row(grid, line, app, switch)
        line = Gtk.Box(spacing=10); card.pack_start(line, False, False, 0)
        entry = Gtk.Entry(placeholder_text=_('Program name'))
        line.pack_start(entry, False, False, 0)
        def add():
            self.set_excluded(entry.get_text().strip(), True); self.fill_settings()
        self.button(line, _('Add'), add)
        self.button(line, _('Refresh'), self.fill_settings)

    def open_parsec(self):
        if Path('/usr/bin/parsecd').exists(): subprocess.Popen(['/usr/bin/parsecd'])
        else: self.tell(_('The official Parsec client is not installed.'))

    def copy_invite(self):
        peer_id = str(self.state.get('peer_id') or self.state.get('host_peer_id') or '').strip()
        if not peer_id:
            try:
                peer_id = Path('/etc/openparsec/host_peer_id').read_text().strip()
            except OSError:
                peer_id = ''
        text = f'https://parsec.app/peer/{peer_id}' if peer_id else self.hostname.get_text()
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        self.tell(_('Invite copied: {}').format(text) if peer_id else _('Host name copied: {}').format(text))
        self.copy_button.set_label(_('Invite copied'))
        GLib.timeout_add(1800, lambda: (self.copy_button.set_label(_('Copy invite')) or False))

    # ---------- live state ----------
    def render(self, online, state):
        self.online = online; self.state = state
        guests = state.get('guests', [])
        owner = any(g.get('owner') and g.get('connected') for g in guests)
        text = (_('Online  ·  {} session(s)').format(len(guests)) if guests else _('Online  ·  waiting for a client')) if online else _('Service stopped or unreachable')
        self.header.set_subtitle(text); self.status.set_text(text)
        self.status.get_style_context().remove_class('ok'); self.status.get_style_context().remove_class('off')
        self.status.get_style_context().add_class('ok' if online else 'off')
        self.service_button.set_label(_('Stop') if online else _('Start'))
        svc_ctx = self.service_button.get_style_context()
        svc_ctx.remove_class('danger-btn'); svc_ctx.remove_class('primary')
        svc_ctx.add_class('danger-btn' if online else 'primary')
        if hasattr(self, 'host_badge'):
            self.host_badge.set_text(_('Online') if online else _('Offline'))
            badge_ctx = self.host_badge.get_style_context()
            badge_ctx.remove_class('badge-ok'); badge_ctx.remove_class('badge-off')
            badge_ctx.add_class('badge-ok' if online else 'badge-off')
        clip = (_('active with the owner') if owner else _('ready')) if state.get('clipboard_ready') and online else _('inactive')
        self.clip_status.set_text(_('Clipboard: {}').format(clip))
        second = state.get('secondary') or {}
        for labels, feed in zip(self.screen_cards, (state, second)):
            w, h = feed.get('width'), feed.get('height')
            if not online: result = _('Offline')
            elif not feed: result = _('Not streamed')
            elif not guests or (feed is second and not owner): result = _('Waiting')
            elif w and h and feed.get('fps') and feed.get('codec'): result = f"{w} × {h}  ·  {feed['fps']} FPS  ·  {feed['codec'].upper()}"
            else: result = _('Connecting…')
            labels['live'].set_text(result)
        self.fill_sessions(guests)
        self.record_known_guests(guests)
        if online and self.seen_state: self.notify_guests(guests)
        elif online: self.connected = {g.get('id') for g in guests if g.get('connected')}; self.seen_state = True
        self.tray_status.set_label(text + (_('  ·  dual screen') if second and owner else ''))
        self.tray_service.set_label(_('Stop the service') if online else _('Start the service'))
        self.lib.app_indicator_set_icon_full(self.indicator, os.fsencode(LOGO), text.encode())

    # ---------- tray ----------
    def tray(self):
        self.lib = ctypes.CDLL('libayatana-appindicator3.so.1')
        self.lib.app_indicator_new.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]; self.lib.app_indicator_new.restype = ctypes.c_void_p
        self.lib.app_indicator_set_status.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.app_indicator_set_menu.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.lib.app_indicator_set_icon_full.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
        ctypes.pythonapi.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]; ctypes.pythonapi.PyCapsule_GetPointer.restype = ctypes.c_void_p
        self.indicator = self.lib.app_indicator_new(b'open-parsec', os.fsencode(LOGO), 0); self.lib.app_indicator_set_status(self.indicator, 1)
        self.menu = Gtk.Menu()
        self.tray_status = Gtk.MenuItem(label='Open Parsec'); self.tray_status.set_sensitive(False); self.menu.append(self.tray_status)
        self.menu.append(Gtk.SeparatorMenuItem())
        profiles = Gtk.MenuItem(label=_('Profiles')); self.profile_menu = Gtk.Menu(); profiles.set_submenu(self.profile_menu); self.menu.append(profiles)
        self.fill_profile_menu()
        self.tray_service = Gtk.MenuItem(label=_('Start the service')); self.tray_service.connect('activate', lambda *_a: self.toggle_service()); self.menu.append(self.tray_service)
        self.menu.append(Gtk.SeparatorMenuItem())
        for title, callback in [(_('Show Open Parsec'), lambda: self.activate()), (_('Parsec client'), self.open_parsec), (_('Quit'), self.quit)]:
            item = Gtk.MenuItem(label=title); item.connect('activate', lambda _i, fn=callback: fn()); self.menu.append(item)
        self.menu.show_all()
        self.lib.app_indicator_set_menu(self.indicator, ctypes.pythonapi.PyCapsule_GetPointer(self.menu.__gpointer__, None))

    def fill_profile_menu(self):
        self.clear(self.profile_menu)
        for name in self.profiles():
            item = Gtk.MenuItem(label=self.profile_label(name)); item.connect('activate', lambda _i, n=name: self.apply_profile(n)); self.profile_menu.append(item)
        self.profile_menu.show_all()


if __name__ == '__main__':
    GLib.set_prgname('org.openparsec.Desktop')
    GLib.set_application_name('Parsec OLE')
    Gtk.Window.set_default_icon_name('org.openparsec.Desktop')
    App().run([arg for arg in sys.argv if arg != '--background'])
