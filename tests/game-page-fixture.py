#!/usr/bin/env python3
"""Write this computer's game data as JSON for tests/game-page-test.qml. Read-only. The file stays in the test's temporary folder."""
import json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))
sys.dont_write_bytecode = True
import game_library, game_stats, game_widgets


def art_index():
    """The same local art the backend indexes for the shell."""
    result = {}
    base = pathlib.Path.home() / '.local/share/Steam/appcache/librarycache'
    for folder in base.glob('*'):
        if not folder.is_dir(): continue
        for path in list(folder.iterdir()) + [q for sub in folder.iterdir() if sub.is_dir() for q in sub.iterdir()]:
            if not path.is_file(): continue
            name = path.name.rsplit('.', 1)[0].lower()
            kind = 'cover' if '600x900' in name or 'library_capsule' in name else 'hero' if 'library_hero' in name and 'blur' not in name else 'header' if 'library_header' in name or name == 'header' else 'logo' if name == 'logo' else None
            if kind: result.setdefault(folder.name, {})[kind] = path.resolve().as_uri()
    return result


games = game_library.library(art_index())
data = {'games': [{k: v for k, v in g.items() if k != 'launch'} for g in games], 'widgets': game_widgets.snapshot(), 'details': {g['id']: game_stats.detail(g['id']) for g in games}}
pathlib.Path(sys.argv[1]).write_text(json.dumps(data))
