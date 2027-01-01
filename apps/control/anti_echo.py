"""Anti-echo: keep chosen apps out of what Parsec captures (PipeWire/PulseAudio).

A virtual sink becomes the default, so the host captures only what plays into it,
and a loopback plays it on the real device. Excluded apps are moved straight to
the real device: heard here, never sent.
"""
import json, os, subprocess

SINK = 'parsec_share'


def pactl(*args):
    # C.UTF-8: a comma decimal locale (pt_BR) can break pactl's JSON.
    done = subprocess.run(['pactl', *args], capture_output=True, text=True, timeout=4,
                          env=os.environ | {'LC_ALL': 'C.UTF-8'})
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or 'pactl failed')
    return done.stdout


def listing(kind):
    return json.loads(pactl('-f', 'json', 'list', kind))


def app_key(stream):
    props = stream.get('properties', {})
    # The binary first: Discord and browsers report generic application names.
    return props.get('application.process.binary') or props.get('application.name') or ''


def playing():
    """Keys of the apps that have an audio stream right now."""
    return sorted({app_key(s) for s in listing('sink-inputs')} - {''})


def plan(streams, names, excluded, real):
    """Moves to make, as (stream index, sink). `names` maps sink index to name."""
    moves = []
    for stream in streams:
        key, on = app_key(stream), names.get(stream.get('sink'))
        if not key:  # loopbacks and other server streams have no application
            continue
        if key in excluded:
            if on != real:
                moves.append((stream['index'], real))
        elif on == real:  # a stream sent to a third device is left alone
            moves.append((stream['index'], SINK))
    return moves


def modules():
    """Ids and arguments of the modules this file loaded."""
    found = []
    for line in pactl('list', 'short', 'modules').splitlines():
        parts = line.split('\t')
        args = parts[2].split() if len(parts) > 2 else []
        if f'sink_name={SINK}' in args or f'source={SINK}.monitor' in args:
            found.append((parts[0], args))
    return found


def tick(state):
    """Make the routing match `state` ({'excluded': [...], 'real': name}). Safe to repeat."""
    names = {s['index']: s['name'] for s in listing('sinks')}
    others = [n for n in names.values() if n != SINK]
    default = pactl('get-default-sink').strip()
    # A default that is not ours is the device the user wants to hear (first run, or changed since).
    real = default if default != SINK else state.get('real')
    if real not in others:
        if not others:
            raise RuntimeError('no audio output found')
        real = others[0]
    state['real'] = real
    if SINK not in names.values():
        pactl('load-module', 'module-null-sink', f'sink_name={SINK}', f'sink_properties=device.description={SINK}')
    loops = [(i, a) for i, a in modules() if f'source={SINK}.monitor' in a]
    if len(loops) != 1 or f'sink={real}' not in loops[0][1]:
        for ident, _args in loops:
            pactl('unload-module', ident)
        pactl('load-module', 'module-loopback', f'source={SINK}.monitor', f'sink={real}', 'latency_msec=20')
    if default != SINK:
        pactl('set-default-sink', SINK)
    names = {s['index']: s['name'] for s in listing('sinks')}
    moves = plan(listing('sink-inputs'), names, set(state.get('excluded', [])), real)
    for index, target in moves:
        try:
            pactl('move-sink-input', str(index), target)
        except RuntimeError:
            pass  # the stream ended between the listing and the move


def disable(state):
    """Give the desktop its output back and remove only what tick() created."""
    names = {s['index']: s['name'] for s in listing('sinks')}
    if SINK not in names.values():
        return
    others = [n for n in names.values() if n != SINK]
    real = state.get('real') if state.get('real') in others else next(iter(others), None)
    if real:
        if pactl('get-default-sink').strip() == SINK:
            pactl('set-default-sink', real)
        for stream in listing('sink-inputs'):
            if app_key(stream) and names.get(stream.get('sink')) == SINK:
                try:
                    pactl('move-sink-input', str(stream['index']), real)
                except RuntimeError:
                    pass
    # Loopback first: it reads from the sink.
    for ident, _args in sorted(modules(), key=lambda m: f'sink_name={SINK}' in m[1]):
        pactl('unload-module', ident)


if __name__ == '__main__':  # self-check of the routing decision
    names = {1: 'card', 2: SINK, 3: 'tv'}
    stream = lambda i, sink, binary: {'index': i, 'sink': sink, 'properties': {'application.process.binary': binary}}
    streams = [stream(10, 2, 'Discord'), stream(11, 1, 'game'), stream(12, 3, 'mpv'),
               {'index': 13, 'sink': 1, 'properties': {}}, stream(14, 1, 'Discord')]
    assert plan(streams, names, {'Discord'}, 'card') == [(10, 'card'), (11, SINK)]
    print('ok')
