import QtQuick
import QtQuick.Window
import Quickshell
import "src" as Opal

// The desktop Start menu with fixture data: full, All apps, search, empty, and a small screen.
ShellRoot {
    Component.onCompleted: Quickshell.watchFiles = false
    Window {
        id: win
        width: 1920; height: 1080; visible: true; color: "black"
        readonly property string out: Quickshell.env("OPAL_TEST_OUTPUT")
        readonly property var cases: [
            {name: "start-full", w: 1920, h: 1080, section: "pinned"},
            {name: "start-all-apps", w: 1920, h: 1080, section: "all"},
            {name: "start-games", w: 1920, h: 1080, section: "Games"},
            {name: "start-search", w: 1920, h: 1080, section: "pinned", query: "fire"},
            {name: "start-empty", w: 1920, h: 1080, section: "pinned", empty: true},
            {name: "start-laptop", w: 1280, h: 720, section: "pinned"},
            {name: "start-small", w: 800, h: 600, section: "pinned"}
        ]
        property int step: -1
        function fixture(test) {
            const apps = ["Firefox", "Files", "Terminal", "Code", "Music", "Notes", "Blender", "Krita", "Calculator", "Discover", "Steam", "Volume", "About", "Archive"].map(n => ({id: n.toLowerCase(), name: n, genericName: "Application", icon: n.toLowerCase(), keywords: [], categories: [n === "Steam" ? "Game" : "Utility"], execute: () => {}}));
            Opal.Hub.apps = apps;
            Opal.Hub.prefs = Object.assign({}, Opal.Hub.prefs, {favorites: test.empty ? [] : ["firefox", "files", "terminal", "code", "music", "notes", "blender", "krita"], pinsConfigured: true, recent: test.empty ? [] : ["calculator", "discover", "firefox", "steam", "volume"]});
            const live = test.empty ? [] : [{title: "Notes", className: "notes", address: "a", workspace: 1, size: [800, 600]}, {title: "Code", className: "code", address: "b", workspace: 2, size: [800, 600]}, {title: "Unknown", className: "mystery", address: "c", workspace: 3, size: [800, 600]}];
            Opal.Hub.compositorActive = true; Opal.Hub.compositorWindows = live;
            Opal.Hub.status = Object.assign({}, Opal.Hub.status, {hypr: true, workspace: 2, workspaces: test.empty ? [] : [1, 2, 3, 4], track: test.empty ? "" : "A little evening music", artist: test.empty ? "" : "Local player", playing: !test.empty});
            Opal.Hub.games = test.empty ? [] : [{id: "steam:1", title: "Deltarune", lastPlayed: 1790000000, windowClass: "steam_app_1"}, {id: "steam:2", title: "Older game", lastPlayed: 1700000000, windowClass: "steam_app_2"}];
            Opal.HomeData.weather = test.empty ? null : {place: "Swanley", temp: 8, unit: "°", text: "Cloudy", icon: "cloud", high: 10, low: 7};
            Opal.Hub.query = test.query || "";
            Opal.Hub.page = "launcher"; Opal.Hub.launcherSection = "apps";
        }
        Item {
            id: stage
            width: win.step >= 0 && win.step < win.cases.length ? win.cases[win.step].w : 1920
            height: win.step >= 0 && win.step < win.cases.length ? win.cases[win.step].h : 1080
            Opal.Wallpaper { anchors.fill: parent; showWidgets: false }
            Opal.Surface {
                x: 18; y: parent.height - height - 72; radius: 36
                width: Math.min(1040, parent.width - 36); height: Math.min(680, parent.height - 88)
                Opal.StartMenu { id: menu; anchors.fill: parent }
            }
            Opal.DesktopShelf { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 64 }
        }
        function fail(text) { console.error("ASSERTION_FAILED: " + text); }
        function check(test) {
            if (menu.featuredGame && menu.featuredGame.title !== "Deltarune") fail("featured game is the one played last");
            if (!test.empty && menu.recent.some(a => Opal.Hub.pinned(a))) fail("recents repeat a pinned app");
            if (test.name === "start-all-apps") {
                if (menu.libraryRows[0].letter !== "A") fail("All apps starts with a heading");
                if (menu.libraryRows.filter(r => r.apps.length).reduce((n, r) => n + r.apps.length, 0) !== menu.library.length) fail("every app has a row");
                menu.appCursor = 0; menu.moveCursor(0, 1);
                if (menu.appCursor === 0) fail("Down moves through the list");
                menu.moveCursor(0, -1);
                if (menu.appCursor !== 0) fail("Up returns through the list");
            }
            if (test.name === "start-games" && menu.library.some(a => a.name === "Firefox")) fail("the rail filters by category");
            if (test.name === "start-search" && !menu.searching) fail("search takes over the page");
        }
        function advance() {
            step++;
            if (step >= cases.length) { console.log("OFFSCREEN_TESTS_COMPLETE"); Qt.quit(); return; }
            fixture(cases[step]);
            menu.section = cases[step].section;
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
        // Hub loads its own preferences at startup, which would replace the fixture.
        Timer { interval: 300; repeat: true; running: true; onTriggered: if (Opal.Hub.preferencesLoaded) { running = false; firstCase.start(); } }
        Timer { id: firstCase; interval: 1500; onTriggered: win.advance() }
    }
}
