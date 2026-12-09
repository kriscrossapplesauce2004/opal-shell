"""Local game details for the game page. Read-only: Steam localconfig.vdf, app manifests, appinfo.vdf, the achievement cache and screenshots."""
import json, pathlib, re, struct

import game_library
import game_widgets

GENRES = {1: 'Action', 2: 'Strategy', 3: 'RPG', 4: 'Casual', 9: 'Racing', 18: 'Sports', 23: 'Indie', 25: 'Adventure', 28: 'Simulation', 29: 'MMO', 37: 'Free to play', 70: 'Early access'}
CONTROLLER = {'full': 'Full support', 'partial': 'Partial support'}
SHOT_LIMIT = 12


def _ci(mapping, key):
    """Look up a key without caring about letter case. Steam changes the case between versions."""
    if not isinstance(mapping, dict): return {}
    for name, value in mapping.items():
        if name.lower() == key.lower(): return value
    return {}


def steam_playtime(appid, root=None):
    """Return minutes played and the last play time for one Steam app, or None when no config is readable."""
    root = root or game_library.steam_root()
    if not root: return None
    best = None
    for path in sorted(pathlib.Path(root, 'userdata').glob('*/config/localconfig.vdf')):
        try: data = game_library.text_vdf(path.read_text(errors='replace'))
        except (OSError, ValueError): continue
        store = _ci(data, 'UserLocalConfigStore')
        apps = _ci(_ci(_ci(_ci(store, 'Software'), 'Valve'), 'Steam'), 'apps')
        entry = _ci(apps, str(appid))
        if not isinstance(entry, dict) or not entry: continue
        minutes = int(_ci(entry, 'Playtime') or 0) if str(_ci(entry, 'Playtime') or '0').isdigit() else 0
        last = int(_ci(entry, 'LastPlayed') or 0) if str(_ci(entry, 'LastPlayed') or '0').isdigit() else 0
        if best is None or minutes > best['minutes']: best = {'minutes': minutes, 'lastPlayed': last}
    return best


def steam_size(appid, root=None):
    """Return the installed size in bytes from the app manifest, or 0."""
    root = root or game_library.steam_root()
    if not root: return 0
    roots = {pathlib.Path(root)}
    try:
        folders = game_library.text_vdf(pathlib.Path(root, 'steamapps/libraryfolders.vdf').read_text(errors='replace')).get('libraryfolders', {})
        roots.update(pathlib.Path(v['path']) for v in folders.values() if isinstance(v, dict) and v.get('path'))
    except (OSError, ValueError): pass
    for library in roots:
        try: state = game_library.text_vdf((library / ('steamapps/appmanifest_%s.acf' % appid)).read_text(errors='replace')).get('AppState', {})
        except (OSError, ValueError): continue
        size = state.get('SizeOnDisk', '0')
        if size.isdigit(): return int(size)
    return 0


def steam_install(appid, root=None):
    """Return the install folder of one Steam app, or an empty string."""
    for library in game_widgets.steam_libraries(root):
        try: state = game_library.text_vdf((library / ('steamapps/appmanifest_%s.acf' % appid)).read_text(errors='replace')).get('AppState', {})
        except (OSError, ValueError): continue
        folder = library / 'steamapps/common' / state.get('installdir', '')
        if state.get('installdir') and folder.is_dir(): return str(folder)
    return ''


def appinfo(appid, root=None):
    """Return one app's section from Steam's binary appinfo.vdf, or an empty dict. Versions 28 and 29 are read."""
    root = root or game_library.steam_root()
    if not root: return {}
    try: data = pathlib.Path(root, 'appcache/appinfo.vdf').read_bytes()
    except OSError: return {}
    try:
        magic = struct.unpack_from('<I', data, 0)[0]
        offset, table = 8, None
        if magic == 0x07564429:
            start = struct.unpack_from('<q', data, 8)[0]
            offset, count, cursor, table = 16, struct.unpack_from('<I', data, start)[0], start + 4, []
            for _ in range(count):
                end = data.index(b'\0', cursor)
                table.append(data[cursor:end].decode('utf-8', 'replace'))
                cursor = end + 1
        elif magic != 0x07564428: return {}
        def cstring(position):
            end = data.index(b'\0', position)
            return data[position:end].decode('utf-8', 'replace'), end + 1
        def block(position):
            result = {}
            while True:
                kind = data[position]; position += 1
                if kind == 0x08: return result, position
                if table is None: key, position = cstring(position)
                else: key = table[struct.unpack_from('<I', data, position)[0]]; position += 4
                if kind == 0x00: result[key], position = block(position)
                elif kind == 0x01: result[key], position = cstring(position)
                elif kind == 0x02: result[key] = struct.unpack_from('<i', data, position)[0]; position += 4
                elif kind == 0x07: result[key] = struct.unpack_from('<Q', data, position)[0]; position += 8
                else: raise ValueError('Unknown appinfo type %d' % kind)
        wanted = int(appid)
        while True:
            current = struct.unpack_from('<I', data, offset)[0]
            if current == 0: return {}
            size = struct.unpack_from('<I', data, offset + 4)[0]
            if current == wanted: return block(offset + 68)[0].get('appinfo', {})
            offset += 8 + size
    except (struct.error, ValueError, IndexError, KeyError):
        return {}


def achievements(appid, root=None):
    """Return unlocked counts and names from Steam's achievement cache, or None when the game has none."""
    root = root or game_library.steam_root()
    if not root: return None
    best = None
    for path in sorted(pathlib.Path(root, 'userdata').glob('*/config/librarycache/%s.json' % appid)):
        try: sections = json.loads(path.read_text())
        except (OSError, ValueError): continue
        for section in sections if isinstance(sections, list) else []:
            if not (isinstance(section, list) and len(section) == 2 and section[0] == 'achievements' and isinstance(section[1], dict)): continue
            data = section[1].get('data') or {}
            if not data.get('nTotal'): continue
            unlocked = sorted((a for a in data.get('vecHighlight') or [] if a.get('bAchieved')), key=lambda a: -int(a.get('rtUnlocked') or 0))
            found = {'got': int(data.get('nAchieved') or 0), 'total': int(data['nTotal']),
                     'recent': [{'name': a.get('strName', ''), 'desc': a.get('strDescription', ''), 'at': int(a.get('rtUnlocked') or 0), 'rarity': round(float(a.get('flAchieved') or 0), 1)} for a in unlocked[:6]],
                     'locked': [{'name': a.get('strName', ''), 'desc': a.get('strDescription', ''), 'rarity': round(float(a.get('flAchieved') or 0), 1)} for a in (data.get('vecUnachieved') or []) if not a.get('bHidden')][:6]}
            if best is None or found['got'] > best['got']: best = found
    return best


def compat_tool(appid, root=None):
    """Return the name of the compatibility tool set for one app, as people call it, or an empty string."""
    root = root or game_library.steam_root()
    if not root: return ''
    try: config = game_library.text_vdf(pathlib.Path(root, 'config/config.vdf').read_text(errors='replace'))
    except (OSError, ValueError): return ''
    node = config
    for key in ('InstallConfigStore', 'Software', 'Valve', 'Steam', 'CompatToolMapping'): node = _ci(node, key)
    name = _ci(_ci(node, str(appid)), 'name')
    if not isinstance(name, str) or not name: return ''
    match = re.fullmatch(r'proton_?(\w+)', name, re.I)
    if not match: return name
    return 'Proton ' + match.group(1).capitalize()


def forced_windows(appid, root=None):
    """True when Steam is set to run the Windows build of one app on this computer."""
    root = root or game_library.steam_root()
    if not root: return False
    for path in pathlib.Path(root, 'userdata').glob('*/config/compat.vdf'):
        try: overrides = _ci(game_library.text_vdf(path.read_text(errors='replace')), 'platform_overrides')
        except (OSError, ValueError): continue
        if _ci(_ci(overrides, str(appid)), 'src') == 'windows': return True
    return False


def steam_facts(appid, root=None):
    """Return store facts for one app from appinfo.vdf and what it runs with on this computer."""
    info = appinfo(appid, root)
    common, extended = info.get('common') or {}, info.get('extended') or {}
    genres = common.get('genres') if isinstance(common.get('genres'), dict) else {}
    released = common.get('original_release_date') or common.get('steam_release_date') or 0
    tool = compat_tool(appid, root)
    native = 'linux' in str(common.get('oslist') or '') and not forced_windows(appid, root)
    return {'developer': str(extended.get('developer') or ''), 'publisher': str(extended.get('publisher') or ''),
            'released': int(released) if str(released).isdigit() else 0,
            'genres': [GENRES[int(v)] for v in genres.values() if str(v).isdigit() and int(v) in GENRES],
            'controller': CONTROLLER.get(common.get('controller_support'), ''),
            'rating': int(common.get('review_percentage') or 0) if str(common.get('review_percentage') or '0').isdigit() else 0,
            'runsWith': tool or ('Native' if native else 'Proton' if common else '')}


def detail(game_id, root=None):
    """Return the facts for one game. Other launchers report only what is known locally."""
    result = {'id': game_id if isinstance(game_id, str) else '', 'playtimeMinutes': None, 'lastPlayed': 0, 'sizeBytes': 0, 'uninstallable': False,
              'developer': '', 'publisher': '', 'released': 0, 'genres': [], 'controller': '', 'rating': 0, 'runsWith': '', 'achievements': None, 'shots': [], 'installPath': ''}
    shots = game_widgets.captures(root, limit=100000).get('items', [])
    result['shots'] = [s for s in shots if s['id'] == result['id']][:SHOT_LIMIT]
    shortcut = re.fullmatch(r'shortcut:(\d+)', result['id'])
    if shortcut: result['runsWith'] = compat_tool(shortcut.group(1), root)
    match = re.fullmatch(r'steam:(\d+)', result['id'])
    if not match: return result
    appid = match.group(1)
    result['uninstallable'] = True
    played = steam_playtime(appid, root)
    if played:
        result['playtimeMinutes'], result['lastPlayed'] = played['minutes'], played['lastPlayed']
    result['sizeBytes'] = steam_size(appid, root)
    result['installPath'] = steam_install(appid, root)
    result['achievements'] = achievements(appid, root)
    result.update(steam_facts(appid, root))
    return result
