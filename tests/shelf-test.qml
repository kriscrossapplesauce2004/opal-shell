import QtQuick
import QtQuick.Window
import Quickshell
import "src" as Opal

// The live desktop bar with fixture data, from quiet to everything at once, and on smaller screens.
ShellRoot {
    Component.onCompleted: Quickshell.watchFiles = false
    Window {
        id: win
        width: 1920; height: 200; visible: true; color: "black"
        readonly property string out: Quickshell.env("OPAL_TEST_OUTPUT")
        readonly property var media: ({id: "media", kind: "media", icon: "music", title: "snowfall", short: "snowfall", subtitle: "lofi girl", progress: -1, playing: true})
        readonly property var focus: ({id: "focus", kind: "focus", icon: "timer", title: "Focus", short: "12:00", progress: .4})
        readonly property var update: ({id: "pacman", kind: "system", icon: "system_update", title: "Updating 12 packages", short: "12", progress: .64})
        readonly property var record: ({id: "recording", kind: "recording", icon: "fiber_manual_record", title: "Screen recording", short: "Rec", progress: -1})
        readonly property var extra: ({id: "device", kind: "device", icon: "headphones", title: "Headphones", short: "80%", progress: -1})
        readonly property var cases: [
            {name: "shelf-quiet", w: 1920, live: []},
            {name: "shelf-busy", w: 1920, live: [media, focus], notes: true},
            {name: "shelf-event-soon", w: 1920, live: [], event: "soon"},
            {name: "shelf-event-now", w: 1920, live: [media], event: "now"},
            {name: "shelf-clock-open", w: 1920, live: [media], page: "clock"},
            {name: "shelf-maxed", w: 1920, live: [media, focus, update, record, extra], notes: true, event: "soon"},
            {name: "shelf-osd", w: 1920, live: [media], osd: true},
            {name: "shelf-many-apps", w: 1280, live: [media, focus], apps: 16},
            {name: "shelf-small", w: 1024, live: [media, focus], apps: 16},
            {name: "shelf-front-hidden", w: 1024, live: [], apps: 16, front: 15}
        ]
        property int step: -1
        function note(app, summary, id) {
            return {received: Date.now(), read: false, notification: {id: id, appName: app, appIcon: "", summary: summary, body: "", actions: [], hints: {}, resident: false, transient: false, lastGeneration: false}};
        }
        function fixture(test) {
            const names = ["Firefox", "Files", "Terminal", "Code", "Music", "Notes", "Blender", "Krita", "Calculator", "Discover", "Steam", "Prism", "Sober", "Waydroid", "Bitwarden", "Settings"].slice(0, test.apps || 6);
            const front = test.front === undefined ? 1 : test.front;
            const windows = names.map((n, i) => ({title: n, className: n.toLowerCase(), address: "a" + i, workspace: 2, size: [800, 600]}));
            Opal.Hub.compositorActive = false;
            Opal.Hub.windows = windows;
            Opal.Hub.status = Object.assign({}, Opal.Hub.status, {hypr: true, workspace: 2, workspaces: [1, 2, 3], activeAddress: "a" + front, volume: 62, muted: false, wifi: true, network: "Home", battery: -1, track: test.live.indexOf(media) >= 0 ? "snowfall" : "", artist: "lofi girl", playing: true});
            Opal.Hub.page = test.page || "";
            Opal.Hub.targetScreen = null;
            Opal.Hub.osd = test.osd ? "volume" : "";
            Opal.Hub.osdScreen = null;
            Opal.Activities.fixture = test.live;
            Opal.Notifier.entries = test.notes ? [win.note("Discord", "are you on tonight?", 1), win.note("Steam", "Update ready", 2)] : [];
            const now = Date.now();
            Opal.HomeData.events = test.event === "soon" ? [{title: "Dentist", start: now + 8 * 60000, end: now + 40 * 60000}] : test.event === "now" ? [{title: "Standup", start: now - 60000, end: now + 20 * 60000, join: "https://example.invalid/standup"}] : [];
        }
        Item {
            id: stage
            width: win.step >= 0 && win.step < win.cases.length ? win.cases[win.step].w : 1920
            height: 200
            Opal.Wallpaper { anchors.fill: parent; showWidgets: false }
            Opal.LiveShelf { id: shelf; anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 56 }
        }
        function fail(text) { console.error("ASSERTION_FAILED: " + text); }
        function check(test) {
            const left = shelf.leftIsland, right = shelf.rightIsland;
            if (left.x + left.width > right.x - 4) fail(test.name + ": the app island runs into the system island");
            if (right.x < 0 || right.x + right.width > stage.width) fail(test.name + ": the right side leaves the screen");
            if (test.apps && test.front === undefined && shelf.strip.hiddenGroups.length === 0) fail(test.name + ": many apps need an overflow");
            const strip = shelf.strip, front = strip.frontGroup ? strip.groups.findIndex(g => g.key === strip.frontGroup.key) : -1;
            if (strip.frame.end - strip.frame.start + strip.hiddenGroups.length !== strip.groups.length) fail(test.name + ": every app is shown or counted");
            if (front < strip.frame.start || front >= strip.frame.end) fail(test.name + ": the front app stays visible");
            if (shelf.strip.width > strip.availableWidth) fail(test.name + ": the strip stays inside its room");
        }
        function advance() {
            step++;
            if (step >= cases.length) { console.log("OFFSCREEN_TESTS_COMPLETE"); Qt.quit(); return; }
            fixture(cases[step]);
            settle.restart();
        }
        // The grab is asynchronous, so the next case starts only once this one is saved.
        Timer {
            id: settle; interval: 1400
            onTriggered: {
                const test = win.cases[win.step];
                win.check(test);
                stage.grabToImage(r => { r.saveToFile(win.out + "/" + test.name + ".png"); win.advance(); });
            }
        }
        Component.onCompleted: advance()
    }
}
