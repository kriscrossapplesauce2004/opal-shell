import json, pathlib, struct, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))
import game_perf, game_stats as gs


def appinfo_v29(apps):
    """Build a small appinfo.vdf in version 29 format. Values are strings or integers; dicts nest."""
    table = []
    def key(name):
        if name not in table: table.append(name)
        return struct.pack('<I', table.index(name))
    def block(node):
        out = b''
        for name, value in node.items():
            if isinstance(value, dict): out += b'\x00' + key(name) + block(value)
            elif isinstance(value, int): out += b'\x02' + key(name) + struct.pack('<i', value)
            else: out += b'\x01' + key(name) + value.encode() + b'\0'
        return out + b'\x08'
    body = b''
    for appid, node in apps.items():
        payload = struct.pack('<IIQ', 2, 0, 0) + b'\0' * 20 + struct.pack('<I', 1) + b'\0' * 20 + block({'appinfo': node})
        body += struct.pack('<II', appid, len(payload)) + payload
    body += struct.pack('<I', 0)
    start = 16 + len(body)
    strings = struct.pack('<I', len(table)) + b''.join(s.encode() + b'\0' for s in table)
    return struct.pack('<IIq', 0x07564429, 1, start) + body + strings


class GameFactsTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.dir.name)
        (self.root / 'appcache').mkdir(); (self.root / 'steamapps').mkdir(); (self.root / 'config').mkdir()
        self.user = self.root / 'userdata/42/config'; (self.user / 'librarycache').mkdir(parents=True)
    def tearDown(self): self.dir.cleanup()

    def write_appinfo(self):
        (self.root / 'appcache/appinfo.vdf').write_bytes(appinfo_v29({
            7: {'common': {'name': 'Other'}},
            9: {'common': {'oslist': 'windows,linux', 'controller_support': 'full', 'review_percentage': 91, 'original_release_date': '1500000000', 'genres': {'0': 23, '1': 28, '2': 999}},
                'extended': {'developer': 'Dev', 'publisher': 'Pub'}}}))

    def test_appinfo_finds_one_app_and_skips_others(self):
        self.write_appinfo()
        self.assertEqual(gs.appinfo(9, self.root)['extended']['developer'], 'Dev')
        self.assertEqual(gs.appinfo(7, self.root)['common']['name'], 'Other')
        self.assertEqual(gs.appinfo(8, self.root), {})

    def test_bad_appinfo_is_not_fatal(self):
        (self.root / 'appcache/appinfo.vdf').write_bytes(b'not a real file')
        self.assertEqual(gs.appinfo(9, self.root), {})
        (self.root / 'appcache/appinfo.vdf').write_bytes(appinfo_v29({9: {'common': {'name': 'x'}}})[:40])
        self.assertEqual(gs.appinfo(9, self.root), {})

    def test_facts(self):
        self.write_appinfo()
        facts = gs.steam_facts(9, self.root)
        self.assertEqual((facts['developer'], facts['publisher'], facts['released'], facts['controller'], facts['rating']), ('Dev', 'Pub', 1500000000, 'Full support', 91))
        self.assertEqual(facts['genres'], ['Indie', 'Simulation'])
        self.assertEqual(facts['runsWith'], 'Native')

    def test_forced_windows_build_runs_with_proton(self):
        self.write_appinfo()
        (self.user / 'compat.vdf').write_text('"platform_overrides" { "9" { "dest" "linux" "src" "windows" } }')
        self.assertEqual(gs.steam_facts(9, self.root)['runsWith'], 'Proton')

    def test_compat_tool_name(self):
        (self.root / 'config/config.vdf').write_text('"InstallConfigStore" { "Software" { "Valve" { "Steam" { "CompatToolMapping" { "9" { "name" "proton_10" } "8" { "name" "proton_experimental" } "7" { "name" "GE-Proton9-20" } } } } } }')
        self.assertEqual(gs.compat_tool(9, self.root), 'Proton 10')
        self.assertEqual(gs.compat_tool(8, self.root), 'Proton Experimental')
        self.assertEqual(gs.compat_tool(7, self.root), 'GE-Proton9-20')
        self.assertEqual(gs.compat_tool(6, self.root), '')

    def test_achievements(self):
        data = {'nTotal': 3, 'nAchieved': 2, 'vecHighlight': [
                    {'strName': 'Old', 'strDescription': 'a', 'bAchieved': True, 'rtUnlocked': 10, 'flAchieved': 50.04},
                    {'strName': 'New', 'strDescription': 'b', 'bAchieved': True, 'bHidden': True, 'rtUnlocked': 20, 'flAchieved': 1.5}],
                'vecUnachieved': [{'strName': 'Secret', 'strDescription': 'c', 'bHidden': True}, {'strName': 'Open', 'strDescription': 'd', 'flAchieved': 9}]}
        (self.user / 'librarycache/9.json').write_text(json.dumps([['achievements', {'version': 2, 'data': data}]]))
        found = gs.achievements(9, self.root)
        self.assertEqual((found['got'], found['total']), (2, 3))
        self.assertEqual([a['name'] for a in found['recent']], ['New', 'Old'])
        self.assertEqual(found['recent'][0]['desc'], 'b')
        self.assertEqual([a['name'] for a in found['locked']], ['Open'])

    def test_empty_achievements_are_none(self):
        (self.user / 'librarycache/9.json').write_text(json.dumps([['achievements', {'data': {'nTotal': 0}}]]))
        self.assertIsNone(gs.achievements(9, self.root))
        self.assertIsNone(gs.achievements(8, self.root))

    def test_detail_lists_only_this_games_captures(self):
        for appid, count in (('9', 2), ('8', 1)):
            folder = self.root / 'userdata/42/760/remote' / appid / 'screenshots'; folder.mkdir(parents=True)
            for i in range(count): (folder / ('%d.jpg' % i)).write_bytes(b'')
        shots = gs.detail('steam:9', self.root)['shots']
        self.assertEqual(len(shots), 2)
        self.assertTrue(all(s['id'] == 'steam:9' for s in shots))


class SteamActionTests(unittest.TestCase):
    def run_action(self, command):
        calls, events = [], []
        game_perf.dispatch(command, events.append, lambda argv, *rest: calls.append(argv))
        return calls, events

    def test_only_known_verbs_and_steam_ids_reach_steam(self):
        if not game_perf.shutil.which('steam'): self.skipTest('steam is not installed')
        self.assertEqual(self.run_action({'action': 'game-steam', 'id': 'steam:9', 'verb': 'validate'})[0], [['steam', 'steam://validate/9']])
        self.assertEqual(self.run_action({'action': 'game-steam', 'id': 'steam:9', 'verb': 'gameproperties'})[0], [['steam', 'steam://gameproperties/9']])
        self.assertEqual(self.run_action({'action': 'game-steam', 'id': 'steam:9', 'verb': 'uninstall'})[0], [])
        self.assertEqual(self.run_action({'action': 'game-steam', 'id': 'steam:9/../x', 'verb': 'validate'})[0], [])
        self.assertEqual(self.run_action({'action': 'game-steam', 'id': 'prism:a', 'verb': 'validate'})[0], [])


if __name__ == '__main__':
    unittest.main()
