"""Event-driven Hyprland adapter; independent of slow system-status polling."""
import json
import os
import pathlib
import select
import socket
import time


REFRESH_EVENTS = frozenset({
    'createworkspace', 'createworkspacev2', 'destroyworkspace',
    'destroyworkspacev2', 'moveworkspace', 'moveworkspacev2',
    'renameworkspace', 'openwindow', 'closewindow', 'movewindow',
    'movewindowv2', 'monitoradded',
    'monitorremoved', 'configreloaded', 'fullscreen', 'workspace', 'workspacev2',
    'focusedmon', 'focusedmonv2', 'activespecial', 'activespecialv2',
})


def _parse_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _fullscreen_mode(value):
    if isinstance(value, bool):
        return 2 if value else 0
    if isinstance(value, (int, float)):
        return int(value)
    return 0


def fullscreen_monitors(monitors, clients):
    """Return outputs with a true fullscreen client on a visible workspace."""
    result = []
    for monitor in monitors:
        if not isinstance(monitor, dict):
            continue
        name = monitor.get('name', '')
        if not name:
            continue
        special = (monitor.get('specialWorkspace') or {}).get('id', 0)
        workspace = special or (monitor.get('activeWorkspace') or {}).get('id')
        if any(isinstance(client, dict) and client.get('mapped') and not client.get('hidden', False)
               and client.get('monitor') == monitor.get('id')
               and (client.get('workspace') or {}).get('id') == workspace
               and (_fullscreen_mode(client.get('fullscreen')) & 2) for client in clients):
            result.append(name)
    return result


def _address(text):
    return '0x' + text.removeprefix('0x') if text else ''


def _drop_urgent(state, address, patch):
    # A focused or closed window is no longer urgent.
    if address in state['urgent']:
        state['urgent'].remove(address)
        patch({'urgent': list(state['urgent'])})


def _handle_state_event(event, payload, patch, state):
    """Handle events that keep small state in the adapter; return True if handled."""
    if event == 'urgent':
        address = _address(payload)
        if address and address not in state['urgent']:
            state['urgent'].append(address)
            patch({'urgent': list(state['urgent'])})
    elif event == 'closewindow':
        address = _address(payload)
        _drop_urgent(state, address, patch)
        if address in state['minimized']:
            state['minimized'].remove(address)
            patch({'minimized': list(state['minimized'])})
        return False
    elif event == 'submap':
        patch({'submap': payload.strip()})
    elif event in ('activespecialv2', 'activespecial'):
        # The v2 payload is id,name,monitor; the old one is name,monitor.
        fields = payload.split(',')
        name, monitor = (fields[1], fields[-1]) if event == 'activespecialv2' and len(fields) >= 3 else (fields[0], fields[-1])
        if event == 'activespecial' and len(fields) < 2:
            return False
        state['special'][monitor] = name
        patch({'special': dict(state['special'])})
        return False
    elif event == 'opalwindrag':
        # From the opal-windowing plugin: begin,ADDRESS / zone,ZONE,MONITOR / end,ADDRESS,ZONE,MONITOR / unsnap,ADDRESS.
        fields = payload.strip().split(',')
        kind = fields[0]
        if kind == 'zone':
            patch({'windowDrag': {'kind': 'zone', 'zone': fields[1] if len(fields) > 1 else '', 'monitor': fields[2] if len(fields) > 2 else ''}})
        elif kind in ('begin', 'end', 'unsnap') and len(fields) > 1:
            patch({'windowDrag': {'kind': kind, 'address': _address(fields[1]), 'zone': fields[2] if len(fields) > 2 else '', 'monitor': fields[3] if len(fields) > 3 else ''}})
    elif event == 'windowtitlev2':
        address, _, title = payload.partition(',')
        patch({'windowTitle': {'address': _address(address), 'title': title}})
    elif event == 'minimized':
        address, _, flag = payload.partition(',')
        address = _address(address)
        known = address in state['minimized']
        if flag.strip() == '1' and not known:
            state['minimized'].append(address)
        elif flag.strip() != '1' and known:
            state['minimized'].remove(address)
        else:
            return True
        patch({'minimized': list(state['minimized'])})
    else:
        return False
    return True


def new_state():
    return {'urgent': [], 'special': {}, 'minimized': [], 'mainKeyboard': None, 'knownKeyboards': set()}


def _main_keyboard(devices):
    """Return the keyboard Hyprland calls main, or an empty dict when there is none."""
    if not isinstance(devices, dict):
        return {}
    return next((k for k in devices.get('keyboards', []) if isinstance(k, dict) and k.get('main')), {})


def _cache_keyboards(devices, state):
    # Cache keyboard names from devices so repeated activelayout events avoid IPC queries.
    if not isinstance(devices, dict):
        return None
    keyboards = devices.get('keyboards')
    if not isinstance(keyboards, list):
        return None
    state['knownKeyboards'] = {k.get('name') for k in keyboards if isinstance(k, dict) and k.get('name')}
    main = _main_keyboard(devices).get('name') or ''
    state['mainKeyboard'] = main
    return main


def _handle_event(event, payload, patch, query, state=None):
    state = state if state is not None else new_state()
    if _handle_state_event(event, payload, patch, state) and event != 'closewindow':
        return False
    if event == 'workspacev2':
        number, _, name = payload.partition(',')
        num = _parse_int(number)
        data = {'workspaceName': name}
        if num is not None:
            data['workspace'] = num
        patch(data)
    elif event == 'focusedmonv2':
        monitor, _, workspace = payload.partition(',')
        num = _parse_int(workspace)
        data = {'activeMonitor': monitor}
        if num is not None:
            data['workspace'] = num
        patch(data)
    elif event == 'focusedmon':
        # This event has no workspace number on older Hyprland releases.
        ws = query('activeworkspace')
        ws_id = ws.get('id') if isinstance(ws, dict) else None
        data = {'activeMonitor': payload.split(',', 1)[0]}
        if ws_id is not None:
            data['workspace'] = ws_id
        patch(data)
    elif event == 'activelayout':
        # Only the main keyboard updates the displayed layout; virtual keyboards are ignored.
        keyboard, _, layout = payload.partition(',')
        if layout:
            main_kb = state.get('mainKeyboard')
            known_kbs = state.get('knownKeyboards') or set()
            if main_kb is None or (known_kbs and keyboard not in known_kbs):
                queried = _cache_keyboards(query('devices'), state)
                if queried is not None:
                    main_kb = queried
            if (main_kb or keyboard) == keyboard:
                patch({'keyboardLayout': layout})
    elif event == 'configreloaded':
        state['mainKeyboard'] = None
        state['knownKeyboards'] = set()
    elif event == 'activewindow':
        patch({'title': payload.partition(',')[2] or 'Your desktop'})
    elif event == 'activewindowv2':
        patch({'activeAddress': _address(payload)})
        _drop_urgent(state, _address(payload), patch)
    return event in REFRESH_EVENTS


def _drain_events(buffer, patch, query, state=None):
    """Handle complete lines and keep one incomplete line."""
    state = state if state is not None else new_state()
    start = 0
    needs_refresh = False
    while (newline := buffer.find(b'\n', start)) >= 0:
        event, _, payload = buffer[start:newline].decode(errors='replace').partition('>>')
        needs_refresh = _handle_event(event, payload, patch, query, state) or needs_refresh
        start = newline + 1
    if start:
        del buffer[:start]
    return needs_refresh


def listen(emit):
    signature = os.environ.get('HYPRLAND_INSTANCE_SIGNATURE')
    if not signature:
        return
    base = pathlib.Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'hypr' / signature
    if not (base / '.socket2.sock').exists():
        base = pathlib.Path('/tmp/hypr') / signature

    def query(name):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(0.5)
            client.connect(str(base / '.socket.sock'))
            client.sendall(('j/' + name).encode())
            chunks = []
            while True:
                chunk = client.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            return json.loads(b''.join(chunks))

    def patch(data):
        emit({'event': 'compositor', 'data': data})

    state = new_state()

    def refresh(initial=False):
        # Do not overwrite event-driven focus with a background snapshot.
        clients = query('clients')
        monitors = query('monitors')
        workspaces = query('workspaces')
        if not isinstance(clients, list) or not isinstance(monitors, list) or not isinstance(workspaces, list):
            return False
        names = {m.get('id'): m.get('name', '') for m in monitors if isinstance(m, dict)}
        data = {
            'workspaces': [w['id'] for w in workspaces if isinstance(w, dict) and isinstance(w.get('id'), int) and w['id'] > 0],
            'fullscreenMonitors': fullscreen_monitors(monitors, clients),
            # Monitor names and active workspaces let the phone home show and move windows between screens.
            # Geometry lets Rooms draw each workspace with its real tiling.
            'monitors': [
                {'name': m.get('name', ''),
                 'workspace': (m.get('activeWorkspace') or {}).get('id', 0),
                 'workspaceName': (m.get('activeWorkspace') or {}).get('name', ''),
                 'x': m.get('x', 0), 'y': m.get('y', 0), 'width': m.get('width', 0), 'height': m.get('height', 0),
                 'scale': m.get('scale', 1) or 1, 'transform': m.get('transform', 0)}
                for m in monitors if isinstance(m, dict)
            ],
            'windows': [
                {'title': w.get('title', ''), 'className': w.get('class', ''),
                 'address': w.get('address', ''),
                 'workspace': (w.get('workspace') or {}).get('id', 0),
                 'workspaceName': (w.get('workspace') or {}).get('name', ''),
                 'monitor': names.get(w.get('monitor'), ''),
                 'at': w.get('at', [0, 0]), 'size': w.get('size', [0, 0]),
                 'floating': bool(w.get('floating')), 'fullscreen': _fullscreen_mode(w.get('fullscreen', 0)), 'pid': w.get('pid', 0),
                 'focus': w.get('focusHistoryID', 0)}
                for w in clients if isinstance(w, dict) and w.get('mapped')
            ],
        }
        live = {w.get('address', '') for w in clients if isinstance(w, dict) and w.get('mapped')}
        for key in ('urgent', 'minimized'):
            state[key] = [a for a in state[key] if a in live]
        data.update(urgent=list(state['urgent']), minimized=list(state['minimized']))
        if initial:
            focused = query('activewindow')
            workspace = query('activeworkspace')
            devices = query('devices')
            _cache_keyboards(devices, state)
            data.update(hypr=True,
                        activeMonitor=workspace.get('monitor', '') if isinstance(workspace, dict) else '',
                        title=focused.get('title', 'Your desktop') if isinstance(focused, dict) else 'Your desktop',
                        activeAddress=focused.get('address', '') if isinstance(focused, dict) else '',
                        keyboardLayout=_main_keyboard(devices).get('active_keymap', ''))
            ws_id = workspace.get('id') if isinstance(workspace, dict) else None
            if ws_id is not None:
                data['workspace'] = ws_id
        patch(data)
        return True

    while True:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as events:
                events.connect(str(base / '.socket2.sock'))
                # Subscribe first so transitions during initialization aren't lost.
                need_initial = True
                try:
                    need_initial = not refresh(initial=True)
                except (OSError, ValueError, KeyError, TypeError):
                    patch({'hypr': True})
                buffer = bytearray()
                deadline = time.monotonic() + 0.05 if need_initial else None
                while True:
                    timeout = None if deadline is None else max(0, deadline - time.monotonic())
                    if select.select([events], [], [], timeout)[0]:
                        chunk = events.recv(65536)
                        if not chunk:
                            break
                        buffer.extend(chunk)
                        try:
                            if _drain_events(buffer, patch, query, state) and deadline is None:
                                deadline = time.monotonic() + 0.025
                        except (OSError, ValueError, KeyError, TypeError):
                            pass
                    if deadline is not None and time.monotonic() >= deadline:
                        try:
                            if refresh(initial=need_initial):
                                need_initial = False
                            deadline = None
                        except (OSError, ValueError, KeyError, TypeError):
                            deadline = time.monotonic() + 0.1
        except (OSError, ValueError, KeyError, TypeError):
            pass
        state.update(new_state())
        patch({'hypr': False, 'fullscreenMonitors': [], 'urgent': [], 'submap': '', 'special': {}, 'minimized': []})
        # Reconnect without busy-looping if the compositor socket goes away.
        time.sleep(1)
