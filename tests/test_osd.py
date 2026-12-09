import importlib.util
import os
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = pathlib.Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(SOURCE))
from hypr_events import _drain_events, new_state


class OsdSourceTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix='opal-osd-')
        self.addCleanup(self.home.cleanup)
        with patch.dict(os.environ, {'HOME': self.home.name}):
            spec = importlib.util.spec_from_file_location('tested_backend', SOURCE / 'backend.py')
            self.backend = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.backend)

    def test_audio_fields_read_wpctl(self):
        fields = self.backend.audio_fields('Volume: 0.20 [MUTED]', '  * node.description = "Opal test speakers"', 'Volume: 1.00')
        self.assertEqual(fields, {'muted': True, 'micMuted': False, 'volume': 20, 'audioOutput': 'Opal test speakers'})

    def test_failed_wpctl_reports_nothing(self):
        self.assertEqual(self.backend.audio_fields('', '', ''), {})

    def test_audio_events_ignore_streams_and_clients(self):
        event = self.backend.AUDIO_EVENT
        for line in ("Event 'change' on sink #53", "Event 'change' on source #54", "Event 'change' on server #0"):
            self.assertTrue(event.search(line), line)
        for line in ("Event 'change' on sink-input #90", "Event 'new' on client #23", "Event 'change' on source-output #7"):
            self.assertFalse(event.search(line), line)

    def test_only_a_server_event_changes_the_output(self):
        self.assertTrue(self.backend.OUTPUT_EVENT.search("Event 'change' on server #0"))
        self.assertFalse(self.backend.OUTPUT_EVENT.search("Event 'change' on sink #53"))

    def make_sysfs(self, root):
        for name, value in (
            ('leds/input5::capslock/brightness', '0'), ('leds/input6::capslock/brightness', '1'),
            ('leds/input5::numlock/brightness', '0'),
            ('leds/tpacpi::kbd_backlight/brightness', '1'), ('leds/tpacpi::kbd_backlight/max_brightness', '2'),
            ('backlight/panel/brightness', '30'), ('backlight/panel/max_brightness', '120'),
        ):
            path = pathlib.Path(root, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)

    def test_fast_state_reads_lock_keys_and_lights(self):
        with tempfile.TemporaryDirectory() as root:
            self.make_sysfs(root)
            state = self.backend.fast_state(self.backend.find_fast_paths(root))
        self.assertEqual(state, {'capsLock': True, 'numLock': False, 'brightness': 25, 'keyboardLight': 50})

    def test_fast_state_is_empty_without_hardware(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(self.backend.fast_state(self.backend.find_fast_paths(root)), {})

    def test_failed_radio_probe_keeps_the_last_state(self):
        answers = {'wifi': 'enabled', 'bluetooth': 'Powered: yes'}
        def probe(specs):
            return {spec[0]: answers.get(spec[0], '') for spec in specs}
        with patch.object(self.backend, 'status_probe', probe), patch.object(self.backend, 'system_batteries', lambda: []):
            first = self.backend.status()
            answers.clear()
            second = self.backend.status()
        self.assertTrue(first['wifi'] and first['bluetooth'])
        self.assertTrue(second['wifi'] and second['bluetooth'])

    def test_radio_that_never_answered_is_left_out(self):
        def probe(specs):
            return {spec[0]: '' for spec in specs}
        with patch.object(self.backend, 'status_probe', probe), patch.object(self.backend, 'system_batteries', lambda: []):
            state = self.backend.status()
        self.assertNotIn('wifi', state)
        self.assertNotIn('bluetooth', state)

    def test_failed_audio_probe_keeps_the_last_state(self):
        answers = {'volume': 'Volume: 0.35 [MUTED]', 'audioOutput': 'node.description = "Opal test speakers"', 'mic': 'Volume: 1.00 [MUTED]'}
        def probe(specs):
            return {spec[0]: answers.get(spec[0], '') for spec in specs}
        with patch.object(self.backend, 'status_probe', probe), patch.object(self.backend, 'system_batteries', lambda: []):
            self.backend.status()
            answers.clear()
            state = self.backend.status()
        self.assertEqual((state['volume'], state['muted'], state['micMuted'], state['audioOutput']), (35, True, True, 'Opal test speakers'))


class LayoutEventTests(unittest.TestCase):
    def test_layout_name_keeps_its_comma(self):
        emitted = []
        _drain_events(bytearray(b'activelayout>>opal-test-keyboard,English (UK), extended\n'), emitted.append, lambda name: {}, new_state())
        self.assertIn({'keyboardLayout': 'English (UK), extended'}, emitted)

    def test_only_the_main_keyboard_changes_the_layout(self):
        devices = {'keyboards': [{'name': 'opal-test-typing-tool', 'main': False}, {'name': 'opal-test-keyboard', 'main': True}]}
        emitted = []
        _drain_events(bytearray(b'activelayout>>opal-test-typing-tool,(unnamed)\nactivelayout>>opal-test-keyboard,English (UK)\n'), emitted.append, lambda name: devices, new_state())
        self.assertNotIn({'keyboardLayout': '(unnamed)'}, emitted)
        self.assertIn({'keyboardLayout': 'English (UK)'}, emitted)


if __name__ == '__main__':
    unittest.main()
