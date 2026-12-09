import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'src'))

from hypr_events import _drain_events, fullscreen_monitors, new_state


class HyprEventTests(unittest.TestCase):
    def test_burst_keeps_order_and_defers_one_refresh(self):
        emitted = []
        queries = []
        buffer = bytearray(
            b'activewindow>>kitty,First\n'
            b'openwindow>>0x1,1,kitty,First\n'
            b'activewindowv2>>0x1\n'
            b'focusedmonv2>>DP-1,3\n'
        )

        def query(name):
            queries.append(name)
            return {'id': 99}

        self.assertTrue(_drain_events(buffer, emitted.append, query))
        self.assertEqual(buffer, b'')
        self.assertEqual(queries, [])
        self.assertEqual(emitted, [
            {'title': 'First'},
            {'activeAddress': '0x1'},
            {'workspace': 3, 'activeMonitor': 'DP-1'},
        ])

    def test_fullscreen_is_output_and_workspace_specific(self):
        monitors = [{'id': 0, 'name': 'DP-1', 'activeWorkspace': {'id': 1}},
                    {'id': 1, 'name': 'DP-2', 'activeWorkspace': {'id': 2}}]
        client = {'mapped': True, 'monitor': 0, 'workspace': {'id': 1}, 'fullscreen': 2}
        self.assertEqual(fullscreen_monitors(monitors, [client]), ['DP-1'])
        self.assertEqual(fullscreen_monitors(monitors, [dict(client, fullscreen=True)]), ['DP-1'])
        self.assertEqual(fullscreen_monitors(monitors, [dict(client, fullscreen=3)]), ['DP-1'])
        for change in ({'fullscreen': 1}, {'fullscreen': False}, {'mapped': False}, {'workspace': {'id': 3}}, {'hidden': True}):
            self.assertEqual(fullscreen_monitors(monitors, [dict(client, **change)]), [])
        monitors[0]['specialWorkspace'] = {'id': -99}
        self.assertEqual(fullscreen_monitors(monitors, [client]), [])

    def test_non_integer_workspace_events_do_not_crash(self):
        emitted = []
        refresh = _drain_events(
            bytearray(b'workspacev2>>special:magic,magic\nfocusedmonv2>>DP-1,special:scratch\n'),
            emitted.append, lambda _: {'id': 1}, new_state(),
        )
        self.assertTrue(refresh)
        self.assertEqual(emitted, [
            {'workspaceName': 'magic'},
            {'activeMonitor': 'DP-1'},
        ])

    def test_activelayout_caches_main_keyboard_and_resets_on_reload(self):
        emitted = []
        queries = []
        state = new_state()

        def query(name):
            queries.append(name)
            return {'keyboards': [{'name': 'main-kb', 'main': True}, {'name': 'virt-kb', 'main': False}]}

        buf = bytearray(
            b'activelayout>>main-kb,English (US)\n'
            b'activelayout>>virt-kb,French\n'
            b'activelayout>>main-kb,German\n'
            b'configreloaded>>\n'
            b'activelayout>>main-kb,Spanish\n'
        )
        self.assertTrue(_drain_events(buf, emitted.append, query, state))
        self.assertEqual(queries, ['devices', 'devices'])
        self.assertEqual(emitted, [
            {'keyboardLayout': 'English (US)'},
            {'keyboardLayout': 'German'},
            {'keyboardLayout': 'Spanish'},
        ])

    def test_fullscreen_event_requests_refresh(self):
        self.assertTrue(_drain_events(bytearray(b'fullscreen>>1\n'), lambda _: None, lambda _: None))

    def test_incomplete_line_waits_for_the_next_burst(self):
        emitted = []
        buffer = bytearray(b'activewindow>>foot,Part')
        self.assertFalse(_drain_events(buffer, emitted.append, lambda _: None))
        self.assertEqual(emitted, [])
        self.assertEqual(buffer, b'activewindow>>foot,Part')
        buffer.extend(b'ial\nactivewindowv2>>\n')
        self.assertFalse(_drain_events(buffer, emitted.append, lambda _: None))
        self.assertEqual(buffer, b'')
        self.assertEqual(emitted, [{'title': 'Partial'}, {'activeAddress': ''}])

    def test_legacy_focus_queries_workspace_once(self):
        emitted = []
        queries = []

        def query(name):
            queries.append(name)
            return {'id': 7}

        self.assertTrue(_drain_events(bytearray(b'focusedmon>>HDMI-A-1,unused\n'), emitted.append, query))
        self.assertEqual(queries, ['activeworkspace'])
        self.assertEqual(emitted, [{'workspace': 7, 'activeMonitor': 'HDMI-A-1'}])

    def test_large_mixed_burst_preserves_every_event_in_order(self):
        event_count = 4_096
        titles = [f'Window {index}' for index in range(event_count)]
        buffer = bytearray(b''.join(
            f'activewindow>>app,{title}\nactivewindowv2>>0x{index:x}\n'.encode()
            for index, title in enumerate(titles)
        ))
        emitted = []

        self.assertFalse(_drain_events(buffer, emitted.append, lambda _: None))
        self.assertEqual(buffer, b'')
        self.assertEqual(len(emitted), event_count * 2)
        self.assertEqual(
            emitted,
            [item for index, title in enumerate(titles) for item in (
                {'title': title}, {'activeAddress': f'0x{index:x}'},
            )],
        )

    def drain(self, data, state=None):
        emitted = []
        refresh = _drain_events(bytearray(data), emitted.append, lambda _: {'id': 1}, state)
        return emitted, refresh

    def test_urgent_clears_on_focus_and_close(self):
        state = new_state()
        emitted, refresh = self.drain(b'urgent>>abc\nurgent>>abc\nurgent>>def\nactivewindowv2>>abc\nclosewindow>>def\n', state)
        self.assertTrue(refresh)
        self.assertEqual(emitted, [{'urgent': ['0xabc']}, {'urgent': ['0xabc', '0xdef']},
                                   {'activeAddress': '0xabc'}, {'urgent': ['0xdef']}, {'urgent': []}])
        self.assertEqual(state['urgent'], [])

    def test_submap_is_published_without_refresh(self):
        emitted, refresh = self.drain(b'submap>>resize\nsubmap>>\n')
        self.assertFalse(refresh)
        self.assertEqual(emitted, [{'submap': 'resize'}, {'submap': ''}])

    def test_special_workspace_per_monitor(self):
        state = new_state()
        emitted, refresh = self.drain(b'activespecialv2>>-98,special:magic,DP-1\nactivespecialv2>>0,,DP-1\n'
                                    b'activespecial>>special:term,HDMI-A-1\n', state)
        self.assertTrue(refresh)
        self.assertEqual(emitted[0], {'special': {'DP-1': 'special:magic'}})
        self.assertEqual(emitted[1], {'special': {'DP-1': ''}})
        self.assertEqual(emitted[2], {'special': {'DP-1': '', 'HDMI-A-1': 'special:term'}})

    def test_title_update_skips_refresh(self):
        emitted, refresh = self.drain(b'windowtitlev2>>1f,Hello, world\n')
        self.assertFalse(refresh)
        self.assertEqual(emitted, [{'windowTitle': {'address': '0x1f', 'title': 'Hello, world'}}])

    def test_minimized_toggles(self):
        state = new_state()
        emitted, _ = self.drain(b'minimized>>a1,1\nminimized>>a1,1\nminimized>>a1,0\n', state)
        self.assertEqual(emitted, [{'minimized': ['0xa1']}, {'minimized': []}])

    def test_listen_survives_transient_query_error(self):
        import os
        import socket
        import tempfile
        import threading
        from hypr_events import listen

        with tempfile.TemporaryDirectory() as td:
            sig = 'test-sig'
            sock_dir = pathlib.Path(td) / 'hypr' / sig
            sock_dir.mkdir(parents=True)
            s2 = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s2.bind(str(sock_dir / '.socket2.sock'))
            s2.listen(1)
            s1 = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s1.bind(str(sock_dir / '.socket.sock'))
            s1.listen(4)

            events = []
            stop = threading.Event()

            def serve_s1():
                count = 0
                while not stop.is_set():
                    try:
                        s1.settimeout(0.2)
                        conn, _ = s1.accept()
                    except TimeoutError:
                        continue
                    except OSError:
                        break
                    with conn:
                        req = conn.recv(256)
                        count += 1
                        if count == 2:
                            # Send broken JSON once to simulate a transient IPC hiccup.
                            conn.sendall(b'{broken')
                        elif req == b'j/clients':
                            conn.sendall(b'[]')
                        elif req == b'j/monitors':
                            conn.sendall(b'[]')
                        elif req == b'j/workspaces':
                            conn.sendall(b'[]')
                        elif req == b'j/activewindow':
                            conn.sendall(b'{"title":"Hi","address":"0x1"}')
                        elif req == b'j/activeworkspace':
                            conn.sendall(b'{"id":1,"monitor":"DP-1"}')
                        elif req == b'j/devices':
                            conn.sendall(b'{"keyboards":[{"name":"kb","main":true,"active_keymap":"US"}]}')

            t1 = threading.Thread(target=serve_s1, daemon=True)
            t1.start()

            old_env = {k: os.environ.get(k) for k in ('HYPRLAND_INSTANCE_SIGNATURE', 'XDG_RUNTIME_DIR')}
            os.environ['HYPRLAND_INSTANCE_SIGNATURE'] = sig
            os.environ['XDG_RUNTIME_DIR'] = td

            def emit(msg):
                events.append(msg['data'])

            t_listen = threading.Thread(target=listen, args=(emit,), daemon=True)
            t_listen.start()
            conn2, _ = s2.accept()
            conn2.sendall(b'activewindow>>kitty,Term\n')
            # Wait briefly for initial retry + event delivery without dropping hypr.
            import time
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline and not any(e.get('hypr') is True and 'windows' in e for e in events):
                time.sleep(0.02)
            stop.set()
            conn2.close()
            s2.close()
            s1.close()
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            self.assertFalse(any(e.get('hypr') is False for e in events))
            self.assertTrue(any(e.get('hypr') is True for e in events))


if __name__ == '__main__':
    unittest.main()
