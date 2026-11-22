#!/usr/bin/env python3
"""Opal MCP server: lets Claude read and change the running Opal shell over Quickshell IPC. stdio, JSON-RPC 2.0."""
import base64
import json, os, pathlib, socket, subprocess, sys
import assistant_tools

CONFIG = os.environ.get('OPAL_CONFIG_DIR') or str(pathlib.Path(__file__).resolve().parent)
PANELS = ('launcher', 'controls', 'notifications', 'clipboard', 'appearance', 'settings', 'convergence', 'audio', 'quickaccess', 'close')
LAYOUTS = {'phone': 'phone', 'desktop': 'desktop', 'console': 'gaming', 'auto': 'adaptive'}

def ipc(function, *args, target='opal'):
    result = subprocess.run(['quickshell', 'ipc', '-p', CONFIG, 'call', target, function, *map(str, args)], capture_output=True, text=True, timeout=10)
    if result.returncode: raise RuntimeError((result.stderr or result.stdout).strip() or 'Opal is not running')
    return result.stdout.strip()

def schema(properties=None, required=()):
    return {'type': 'object', 'properties': properties or {}, 'required': list(required)}

def list_windows(arguments):
    # Hyprland gives addresses; other compositors fall back to the shell's own list.
    try: return json.dumps(assistant_tools.windows())
    except RuntimeError: return ipc('windows')

def approve(arguments):
    """Permission prompt tool for Claude Code. It asks the user in the Opal assistant panel and denies on any failure."""
    tool_input = arguments.get('input') if isinstance(arguments.get('input'), dict) else {}
    allow = False
    path = os.environ.get('OPAL_APPROVAL_SOCKET')
    if path:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.settimeout(135)
                connection.connect(path)
                connection.sendall((json.dumps({'tool_name': str(arguments.get('tool_name', '')), 'input': tool_input}) + '\n').encode())
                data = b''
                while not data.endswith(b'\n'):
                    chunk = connection.recv(4096)
                    if not chunk: break
                    data += chunk
            allow = json.loads(data.decode()).get('allow') is True
        except (OSError, ValueError): allow = False
    if allow: return json.dumps({'behavior': 'allow', 'updatedInput': tool_input})
    return json.dumps({'behavior': 'deny', 'message': 'The user declined this action in the Opal panel.'})

def workspace_number(value):
    if type(value) is not int or not 1 <= value <= 99: raise ValueError('Workspace must be 1 to 99')
    return value

ACTIVITY_FIELDS = {
    'id': {'type': 'string', 'pattern': '^[A-Za-z0-9._:-]{1,64}$'},
    'title': {'type': 'string'}, 'subtitle': {'type': 'string'}, 'short': {'type': 'string', 'description': 'Short pill label, like 40% or Needs you'},
    'kind': {'type': 'string', 'enum': ['agent', 'system', 'transfer', 'focus', 'device', 'recording', 'neutral']},
    'icon': {'type': 'string', 'description': 'Material Symbols name, like download'},
    'progress': {'type': 'number', 'description': '0 to 1, or -2 for busy without a known end'},
    'progressText': {'type': 'string'}, 'code': {'type': 'string'}, 'ttl': {'type': 'number', 'description': 'Seconds until it goes away'},
    'urgent': {'type': 'boolean'},
}

def activity_fields(arguments):
    return {k: arguments[k] for k in ACTIVITY_FIELDS if k in arguments}

def capture_tool(arguments):
    path = assistant_tools.capture_screen(arguments.get('mode') or 'active', arguments.get('window') or '')
    if arguments.get('inline') is True:
        try:
            raw = pathlib.Path(path).read_bytes()
            return [
                {'type': 'text', 'text': path},
                {'type': 'image', 'data': base64.b64encode(raw).decode(), 'mimeType': 'image/png'},
            ]
        except OSError:
            pass
    return path

def inspect_desktop(arguments):
    data = {}
    try: data['status'] = json.loads(ipc('inspect'))
    except Exception as e: data['status_error'] = str(e)
    try: data['windows'] = assistant_tools.windows()
    except Exception as e: data['windows_error'] = str(e)
    try: data['room3d'] = assistant_tools.room3d('status')
    except Exception: pass
    return json.dumps(data)

def leave_3d(arguments):
    try: ipc('leave3d')
    except Exception: pass
    return assistant_tools.room3d('close')

TOOLS = {
    'get_status': ('Read Opal status: page, layout mode, unread count, volume, battery, network, media.', schema(), lambda a: ipc('inspect')),
    'inspect_desktop': ('Read a complete snapshot of the Opal desktop: shell status, open windows with geometry/focus, and 3D room state.', schema(), inspect_desktop),
    'get_preferences': ('Read Opal preferences (theme, bar style, layout, tiles, sections and more).', schema(), lambda a: ipc('preferences')),
    'set_preference': ('Change one Opal preference. Value is JSON. Examples: light=true, barStyle="dock", iconStyle="themed", dnd=true, sheetSections=["sliders","tiles"]. Invalid values are ignored.',
                       schema({'key': {'type': 'string'}, 'value': {'description': 'JSON value'}}, ('key', 'value')),
                       lambda a: ipc('setPreferenceEncoded', a['key'], base64.b64encode(json.dumps(a['value']).encode()).decode())),
    'open_panel': ('Open or close an Opal panel.', schema({'panel': {'type': 'string', 'enum': list(PANELS)}}, ('panel',)), lambda a: ipc(a['panel'])),
    'set_layout': ('Switch the shell layout.', schema({'layout': {'type': 'string', 'enum': list(LAYOUTS)}}, ('layout',)), lambda a: ipc(LAYOUTS[a['layout']])),
    'list_notifications': ('List notifications in the Opal inbox.', schema(), lambda a: ipc('listNotifications')),
    'list_windows': ('List open windows with address, app, title, workspace, geometry and focus.', schema(), list_windows),
    'list_apps': ('List or search installed desktop applications.', schema({'query': {'type': 'string'}}), lambda a: json.dumps(assistant_tools.list_apps(a.get('query') or ''))),
    'launch_app': ('Launch an installed app by name, like "Firefox".', schema({'name': {'type': 'string'}}, ('name',)), lambda a: assistant_tools.launch_app(a['name'])),
    'pin_app': ('Pin an installed app (by desktop id without .desktop) to the launcher and dock.', schema({'id': {'type': 'string'}}, ('id',)), lambda a: ipc('pinApp', a['id'])),
    'focus_window': ('Bring a window to the front. Match by address, app name or title.', schema({'window': {'type': 'string'}}, ('window',)), lambda a: assistant_tools.focus_window(a['window'])),
    'close_window': ('Close a window. Match by address, app name or title. The user must confirm.', schema({'window': {'type': 'string'}}, ('window',)), lambda a: assistant_tools.close_window(a['window'])),
    'move_window': ('Move a window to a workspace.', schema({'window': {'type': 'string'}, 'workspace': {'type': 'integer', 'minimum': 1, 'maximum': 99}, 'follow': {'type': 'boolean'}}, ('window', 'workspace')),
                    lambda a: assistant_tools.move_window(a['window'], workspace_number(a['workspace']), a.get('follow') is True)),
    'window_action': ('Change a window state or geometry: fullscreen, maximize, float, tile, pin, center, resize, or move.',
                      schema({'window': {'type': 'string'}, 'action': {'type': 'string', 'enum': ['fullscreen', 'maximize', 'float', 'tile', 'pin', 'center', 'resize', 'move']},
                              'x': {'type': 'integer'}, 'y': {'type': 'integer'}, 'width': {'type': 'integer'}, 'height': {'type': 'integer'}}, ('action',)),
                      lambda a: assistant_tools.window_action(a.get('window') or '', a['action'], a.get('x'), a.get('y'), a.get('width'), a.get('height'))),
    'switch_workspace': ('Switch to a workspace by number.', schema({'workspace': {'type': 'integer', 'minimum': 1, 'maximum': 99}}, ('workspace',)), lambda a: assistant_tools.switch_workspace(workspace_number(a['workspace']))),
    'open_target': ('Open a web link, mail link or existing file with the default app. The user must confirm.', schema({'target': {'type': 'string'}}, ('target',)), lambda a: assistant_tools.open_target(a['target'])),
    'capture_screen': ('Capture the focused window, a matched window or the full screen to a PNG file and return its path (and inline image when inline=true).',
                       schema({'mode': {'type': 'string', 'enum': ['active', 'window', 'screen']}, 'window': {'type': 'string'}, 'inline': {'type': 'boolean'}}),
                       capture_tool),
    'clipboard_get': ('Read plain text from the Wayland clipboard (refuses password manager secrets).',
                      schema({'primary': {'type': 'boolean'}}), lambda a: assistant_tools.clipboard_get(a.get('primary') is True)),
    'clipboard_set': ('Copy plain text to the Wayland clipboard.',
                      schema({'text': {'type': 'string'}}, ('text',)), lambda a: assistant_tools.clipboard_set(a['text'])),
    'send_shortcut': ('Send a keyboard shortcut (such as "Alt+Left", "Ctrl+W" or "Escape") to the focused or matched window. The user must confirm.',
                      schema({'shortcut': {'type': 'string'}, 'window': {'type': 'string'}}, ('shortcut',)),
                      lambda a: assistant_tools.send_shortcut(a['shortcut'], a.get('window') or '')),
    'leave_3d': ('Leave the 3D view and return to the 2D desktop immediately.', schema(), leave_3d),
    'room3d': ('Control or inspect the local Opal 3D room: open, close, toggle, leave, status, teleport, or invite_link.',
               schema({'action': {'type': 'string', 'enum': ['open', 'close', 'toggle', 'leave', 'status', 'teleport', 'invite_link']}, 'target': {'type': 'string'}}),
               lambda a: leave_3d(a) if a.get('action') in ('close', 'leave') else assistant_tools.room3d(a.get('action') or 'status', a.get('target') or '')),
    'set_theme': ('Apply an installed Omarchy/Opal theme by folder name.', schema({'name': {'type': 'string'}}, ('name',)), lambda a: ipc('theme', a['name']) or 'Applied'),
    'set_wallpaper': ('Set the desktop wallpaper to an image path.', schema({'path': {'type': 'string'}}, ('path',)), lambda a: ipc('wallpaper', a['path'])),
    'approve': ('Internal permission prompt for the Opal assistant. Do not call it.', schema({'tool_name': {'type': 'string'}, 'input': {'type': 'object'}, 'tool_use_id': {'type': 'string'}}, ('tool_name',)), approve),

    'media': ('Control the active media player.', schema({'action': {'type': 'string', 'enum': ['play-pause', 'next', 'previous']}}, ('action',)), lambda a: ipc('media', a['action'])),
    'set_volume': ('Set output volume, 0 to 100.', schema({'value': {'type': 'integer', 'minimum': 0, 'maximum': 100}}, ('value',)), lambda a: ipc('volume', int(a['value']))),
    'search': ('Open Start with a search query.', schema({'text': {'type': 'string'}}, ('text',)), lambda a: ipc('search', a['text'])),
    'show_message': ('Show a short message in the shell.', schema({'text': {'type': 'string'}}, ('text',)), lambda a: ipc('toast', a['text']) or 'Shown'),
    'lock_screen': ('Lock the session.', schema(), lambda a: ipc('lock') or 'Locked'),
    'activity_start': ('Show a live activity as an Opal pill and card, for example progress of a long task. Send the same id again to change it.',
                       schema(ACTIVITY_FIELDS, ('id', 'title')), lambda a: ipc('start', json.dumps(activity_fields(a)), target='activity') or 'Not accepted'),
    'activity_update': ('Change fields of a live activity.', schema(ACTIVITY_FIELDS, ('id',)),
                        lambda a: ipc('update', a['id'], json.dumps({k: v for k, v in activity_fields(a).items() if k != 'id'}), target='activity') or 'Not accepted'),
    'activity_end': ('Remove a live activity.', schema({'id': {'type': 'string'}}, ('id',)), lambda a: ipc('end', a['id'], target='activity') or 'Ended'),
    'activity_list': ('List the live activities that Opal shows now.', schema(), lambda a: ipc('list', target='activity')),
}

def handle(message):
    method, ident = message.get('method'), message.get('id')
    if method == 'initialize':
        result = {'protocolVersion': message.get('params', {}).get('protocolVersion', '2025-06-18'), 'capabilities': {'tools': {}},
                  'serverInfo': {'name': 'opal', 'version': '1.0'}, 'instructions': 'Tools for the Opal desktop shell. Read status or preferences before changing things.'}
    elif method == 'tools/list':
        result = {'tools': [{'name': n, 'description': d, 'inputSchema': s} for n, (d, s, _) in TOOLS.items()]}
    elif method == 'tools/call':
        params = message.get('params', {})
        tool = TOOLS.get(params.get('name'))
        if not tool: return {'jsonrpc': '2.0', 'id': ident, 'error': {'code': -32602, 'message': 'Unknown tool'}}
        try: out, error = tool[2](params.get('arguments') or {}) or 'Done', False
        except (RuntimeError, KeyError, ValueError, OSError, subprocess.SubprocessError) as problem: out, error = str(problem), True
        content = out if isinstance(out, list) else [{'type': 'text', 'text': str(out)}]
        result = {'content': content, 'isError': error}
    elif method == 'ping':
        result = {}
    elif ident is None:
        return None
    else:
        return {'jsonrpc': '2.0', 'id': ident, 'error': {'code': -32601, 'message': 'Method not found'}}
    return {'jsonrpc': '2.0', 'id': ident, 'result': result}

def main():
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        try: reply = handle(json.loads(line))
        except ValueError: reply = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + '\n'); sys.stdout.flush()

if __name__ == '__main__':
    main()
