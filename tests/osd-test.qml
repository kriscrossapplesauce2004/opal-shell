import QtQuick
import QtQuick.Window
import Quickshell
import "src" as Opal

// Every OSD on a plain backdrop, plus the rules for when one opens.
ShellRoot {
    Component.onCompleted: Quickshell.watchFiles = false
    Window {
        id: win
        width: 1120; height: 620; visible: true; color: "#26303a"
        readonly property string out: Quickshell.env("OPAL_TEST_OUTPUT")
        readonly property var fixture: ({volume: 20, muted: false, audioOutput: "Opal test speakers", brightness: 62, keyboardLight: 40, micMuted: true, capsLock: true, numLock: false, keyboardLayout: "English (UK)", profile: "power-saver", wifi: false, bluetooth: true, battery: 73, charging: true, track: "Opal test track", artist: "Opal test artist", art: "", playing: true})
        function shown(kind, extra) { return Opal.OsdState.describe(kind, Object.assign({}, fixture, extra || {}), true); }
        property int failures: 0
        function fail(text) { failures++; console.log("OSD_TEST_FAIL " + text); }
        function expect(kind, text) {
            if (Opal.Hub.osd !== kind) fail(text + ": expected " + (kind || "nothing") + ", got " + (Opal.Hub.osd || "nothing"));
            Opal.Hub.osd = "";
        }
        function change(fields) { Opal.Hub.status = Object.assign({}, Opal.Hub.status, fields); }
        function rules() {
            Opal.Hub.page = ""; Opal.Hub.osd = "";
            Opal.Hub.statusReady = false; Opal.Hub.preferencesLoaded = true;
            change(fixture);
            expect("", "startup values");
            Opal.Hub.statusReady = true;
            change({volume: 21}); expect("volume", "volume change");
            change({muted: true}); expect("volume", "mute");
            change({audioOutput: "Opal test headphones"}); expect("volume", "new output");
            change({micMuted: false}); expect("mic", "mic");
            change({capsLock: false}); expect("caps", "caps");
            change({numLock: true}); expect("num", "num");
            change({keyboardLayout: "Opal test layout"}); expect("layout", "layout");
            change({profile: "balanced"}); expect("profile", "profile");
            change({wifi: true}); expect("wifi", "wifi");
            change({bluetooth: false}); expect("bluetooth", "bluetooth");
            change({charging: false}); expect("charging", "charging");
            change({battery: -1, charging: true}); expect("", "charging on a desktop");
            change({battery: 73, track: "Opal test next"}); expect("", "a track ends by itself");
            Opal.OsdState.mediaUntil = Date.now() + 3000;
            change({track: "Opal test key"}); expect("media", "track after a media key");
            change({brightness: 40}); expect("", "idle dimming");
            Opal.OsdState.key("brightness"); expect("brightness", "brightness key");
            Opal.OsdState.key("volume"); expect("volume", "volume key at the limit");
            if (shown("brightness", {brightness: -1}).detail !== "Not available") fail("brightness without a backlight");
            if (shown("keyboardLight", {keyboardLight: undefined}).detail !== "Not available") fail("keyboard light without a light");
            Opal.OsdState.mediaUntil = 0;
            change({capsLock: true, volume: 30}); expect("volume", "volume wins over caps");
            Opal.Hub.page = "controls";
            change({wifi: false}); expect("", "state behind an open panel");
            change({volume: 40}); expect("volume", "level behind an open panel");
            Opal.Hub.page = "";
        }
        readonly property var kinds: [
            {k: "volume"}, {k: "volume", x: {volume: 64}}, {k: "volume", x: {muted: true}},
            {k: "volume", x: {volume: 100, audioOutput: "A very long output name from a docking station and an HDMI monitor"}},
            {k: "brightness"}, {k: "keyboardLight"}, {k: "brightness", x: {brightness: -1}}, {k: "keyboardLight", x: {keyboardLight: undefined}},
            {k: "mic"}, {k: "mic", x: {micMuted: false}}, {k: "caps"}, {k: "caps", x: {capsLock: false}},
            {k: "num"}, {k: "layout"}, {k: "profile"}, {k: "wifi"}, {k: "bluetooth"}, {k: "dnd"},
            {k: "charging"}, {k: "charging", x: {charging: false}}, {k: "media"}, {k: "media", x: {playing: false, track: "A very long track title that has to stop before the edge of the card"}}, {k: "media", x: {track: ""}}
        ]
        Rectangle { anchors.fill: parent; color: "#26303a" }
        Flow {
            anchors { fill: parent; margins: 24 } spacing: 16
            Repeater {
                model: win.kinds
                Opal.OsdCard {
                    required property var modelData
                    card: win.shown(modelData.k, modelData.x)
                    held: true
                }
            }
        }
        function capture(name, then) { win.contentItem.grabToImage(r => { r.saveToFile(win.out + "/" + name + ".png"); then(); }); }
        Timer {
            interval: 1200; running: true
            onTriggered: {
                win.rules();
                win.capture("osd-dark", () => { Opal.Hub.prefs = Object.assign({}, Opal.Hub.prefs, {light: true}); lightShot.start(); });
            }
        }
        Timer {
            id: lightShot; interval: 700
            onTriggered: win.capture("osd-light", () => {
                console.log(win.failures ? "OSD_TEST_FAILED " + win.failures : "OFFSCREEN_TESTS_COMPLETE");
                Qt.quit();
            })
        }
    }
}
