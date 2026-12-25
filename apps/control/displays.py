"""Display modes through Mutter (GNOME) or kscreen-doctor (KDE), plus DRM listing."""
import json
from pathlib import Path
import shutil
import subprocess
from gi.repository import Gio, GLib

FACE = 'org.gnome.Mutter.DisplayConfig'
PATH = '/org/gnome/Mutter/DisplayConfig'
SIGNATURE = '(uua(iiduba(ssa{sv}))a{sv})'
TEMPORARY, PERSISTENT = 1, 2


def call(method, value=None):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    return bus.call_sync(FACE, PATH, FACE, method, value, None,
                         Gio.DBusCallFlags.NONE, 3000, None).unpack()


def drm_outputs():
    """Connected DRM outputs as (id, label), e.g. ('card1:HDMI-A-1', 'HDMI-A-1 (card1)')."""
    found = []
    drm = Path('/sys/class/drm')
    if not drm.exists():
        return found
    for status_file in sorted(drm.glob('card[0-9]*-*/status')):
        try:
            if status_file.read_text().strip() != 'connected':
                continue
        except OSError:
            continue
        card, connector = status_file.parent.name.split('-', 1)
        out_id = f'{card}:{connector}'
        found.append((out_id, f'{connector} ({card})'))
    return found


def kde_monitors():
    """Read active monitors on KDE Plasma via `kscreen-doctor -j`."""
    if not shutil.which('kscreen-doctor'):
        return None
    try:
        proc = subprocess.run(['kscreen-doctor', '-j'], capture_output=True, text=True, timeout=4, check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        data = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    found = []
    for out in data.get('outputs', []):
        if not out.get('connected') or not out.get('enabled'):
            continue
        name = out.get('name', 'unknown')
        current_id = out.get('currentModeId')
        modes = []
        for mode in out.get('modes', []):
            size = mode.get('size', {})
            mid = str(mode.get('id', ''))
            modes.append({
                'id': mid,
                'width': int(size.get('width', 0)),
                'height': int(size.get('height', 0)),
                'refresh': float(mode.get('refreshRate', 60.0)),
                'vrr': False,
                'current': mid == str(current_id),
                'preferred': mid == str(out.get('preferredModes', [''])[0] if out.get('preferredModes') else ''),
            })
        current = next((m for m in modes if m['current']), None)
        found.append({'connector': name, 'name': name, 'vendor': '', 'product': '', 'modes': modes, 'current': current})
    return found


def current_config(state):
    active = {spec[0]: next(m[0] for m in modes if m[6].get('is-current', False))
              for spec, modes, props in state[1]
              if any(m[6].get('is-current', False) for m in modes)}
    return [[x, y, scale, turn, primary, [[s[0], active[s[0]], {}] for s in specs]]
            for x, y, scale, turn, primary, specs, props in state[2]]


def monitors():
    """Each lit monitor: connector, display name and its modes, current first."""
    try:
        state = call('GetCurrentState')
    except GLib.Error:
        kde = kde_monitors()
        if kde is not None:
            return kde
        raise
    found = []
    for spec, modes, props in state[1]:
        listed = []
        for ident, width, height, refresh, _scale, _scales, extra in modes:
            listed.append({'id': ident, 'width': width, 'height': height,
                           'refresh': refresh, 'vrr': ident.endswith('+vrr'),
                           'current': bool(extra.get('is-current', False)),
                           'preferred': bool(extra.get('is-preferred', False))})
        current = next((m for m in listed if m['current']), None)
        found.append({'connector': spec[0], 'name': props.get('display-name', spec[0]),
                      'vendor': spec[1], 'product': spec[2], 'modes': listed, 'current': current})
    return found


def snapshot():
    return current_config(call('GetCurrentState'))


def apply(config, method):
    state = call('GetCurrentState')
    props = {'layout-mode': GLib.Variant('u', state[3]['layout-mode'])} if 'layout-mode' in state[3] else {}
    call('ApplyMonitorsConfig', GLib.Variant(SIGNATURE, (state[0], method, config, props)))


def with_mode(connector, mode_id):
    """The current layout with one monitor switched to another mode.

    Screens to its right move by the change in width so nothing overlaps.
    """
    state = call('GetCurrentState')
    monitor = next((m for m in state[1] if m[0][0] == connector), None)
    if monitor is None:
        raise ValueError('Écran introuvable : ' + connector)
    old = next(m for m in monitor[1] if m[6].get('is-current', False))
    new = next((m for m in monitor[1] if m[0] == mode_id), None)
    if new is None:
        raise ValueError('Mode indisponible : ' + mode_id)
    config = current_config(state)
    logical = next(c for c in config if any(o[0] == connector for o in c[5]))
    if len(logical[5]) != 1:
        raise ValueError('Écrans en miroir : à régler dans GNOME')
    turned = logical[3] % 2
    delta = round(((new[2] if turned else new[1]) - (old[2] if turned else old[1])) / logical[2])
    for c in config:
        if c is not logical and c[0] > logical[0]:
            c[0] += delta
    logical[5][0][1] = mode_id
    return config
