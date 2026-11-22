import QtQuick
import QtQuick.Window
import Quickshell
import "src" as Opal

// Drives the console library and the game page with this computer's games through the controller input path. It logs PASS and FAIL lines and saves images.
ShellRoot {
    id: root
    Component.onCompleted: Quickshell.watchFiles = false
    property var fixtureData: ({games: [], widgets: {}, details: {}})
    function loadFixture() {
        const request = new XMLHttpRequest();
        request.open("GET", "file://" + Quickshell.env("OPAL_TEST_FIXTURE"), false);
        request.send();
        fixtureData = JSON.parse(request.responseText);
    }
    Window {
        id: fixture
        width: Number(Quickshell.env("OPAL_TEST_W") || 1920); height: Number(Quickshell.env("OPAL_TEST_H") || 1080); visible: true; color: "#000000"
        Loader { id: view; anchors.fill: parent; active: false; sourceComponent: Opal.ConsoleHome {} }
        property var home: view.item
        property int passes: 0
        property int fails: 0
        function check(name, ok, extra) { if (ok) passes++; else fails++; console.log((ok ? "PASS " : "FAIL ") + name + (extra !== undefined ? " [" + extra + "]" : "")); }
        function holdData() {
            if (Opal.Hub.games !== root.fixtureData.games) Opal.Hub.games = root.fixtureData.games;
            if (Opal.GameState.widgets !== root.fixtureData.widgets) Opal.GameState.widgets = root.fixtureData.widgets;
            const want = root.fixtureData.details[Opal.GameState.detail.id];
            if (want && Opal.GameState.detail !== want) Opal.GameState.detail = want;
        }
        // The sandbox backend publishes its own empty library; keep the fixture in place.
        Timer { interval: 40; repeat: true; running: view.active; onTriggered: fixture.holdData() }
        function find(item, test) { for (const child of item.children) { if (test(child)) return child; const inner = find(child, test); if (inner) return inner; } return null; }
        function findPage() { return find(home, x => x.tabs !== undefined && x.shotIndex !== undefined); }
        function findPlay() { return find(findPage(), x => x.controllerActivate !== undefined && x.Accessible.name === (findPage().running ? "Resume" : "Play")); }
        function pageFocus() { return find(findPage(), x => x.ringVisible !== undefined); }
        function pageFlick() { return find(findPage(), x => x.controllerTopInset !== undefined); }
        function pageFlight() { return find(findPage(), x => x.fromW !== undefined && x.corner !== undefined); }
        function leftOf(item) { return item.mapToItem(fixture.contentItem, 0, 0).x; }
        function press(name) { Opal.ControllerNav.input(name); }
        property var script: []
        property int at: 0
        Timer { id: stepper; interval: 450; onTriggered: {
            if (fixture.at >= fixture.script.length) { console.log("RESULT " + fixture.passes + " passed, " + fixture.fails + " failed"); console.log("OFFSCREEN_TESTS_COMPLETE"); Qt.quit(); return; }
            const s = fixture.script[fixture.at++];
            try {
                if (s.shot) { fixture.contentItem.grabToImage(r => { r.saveToFile(Quickshell.env("OPAL_TEST_OUTPUT") + "/" + s.shot + ".png"); stepper.interval = 60; stepper.restart(); }); return; }
                s.run();
            } catch (error) { fixture.check("step " + fixture.at + " threw", false, error); }
            stepper.interval = s.wait || 450; stepper.restart();
        } }
        function start() {
            root.loadFixture();
            Opal.Hub.prefs = Object.assign({}, Opal.Hub.prefs, {mode: "console", gamePins: ["prism:1.21", "steam:1671210"], gameProfiles: {}, gameProfileNext: "balanced"});
            Opal.ControllerNav.usingController = true;
            holdData();
            view.active = true;
            const entryId = id => home.libraryPage.library.find(e => e.id === id);
            script = [
                {wait: 1800, run: () => { home.railPick("library"); Opal.ControllerNav.usingController = false; }},
                {shot: "01-library"},
                {run: () => {
                    const lib = home.libraryPage;
                    check("minecraft is one title", lib.library.filter(e => e.source === "Minecraft").length === 1, lib.library.filter(e => e.source === "Minecraft").length);
                    check("tools stay out of All", !lib.library.some(e => e.source === "Tools"));
                    check("filters", lib.tabs.indexOf("Tools") >= 0 && lib.tabs.indexOf("Steam") >= 0, lib.tabs.join());
                    check("covers line up with the title", Math.abs(leftOf(lib.coverFor(lib.library[0])) - home.contentX) < 1, leftOf(lib.coverFor(lib.library[0])) + " vs " + home.contentX);
                    const a = lib.coverFor(lib.library[0]), b = lib.coverFor(lib.library[1]);
                    check("first row is level", Math.abs(a.mapToItem(null, 0, 0).y - b.mapToItem(null, 0, 0).y) < .5);
                    const last = lib.coverFor(lib.library[lib.columns - 1]);
                    check("last column ends at the status edge", Math.abs(last.mapToItem(null, 0, 0).x + last.width - (fixture.width - 40)) < 1.5, last.mapToItem(null, 0, 0).x + last.width);
                }},
                {run: () => { Opal.ControllerNav.usingController = true; press("down"); press("right"); }},
                {shot: "02-library-controller"},
                {run: () => { const lib = home.libraryPage; check("down and right move the selection", lib.selection === lib.columns + 1, lib.selection); press("accept"); }, wait: 900},
                {run: () => {
                    check("accept opens the page and launches nothing", !!findPage().open && !findPage().starting);
                    const current = pageFocus().current;
                    check("focus starts on play", !!current && current.Accessible.name === "Play", current ? current.Accessible.name : "none");
                    check("the cover flight has landed", !pageFlight().visible);
                    press("up");
                }},
                {run: () => {
                    const current = pageFocus().current;
                    const button = current ? current.parent : null;
                    check("up reaches the back button", !!button && /Back to/.test(button.tooltip || ""), button ? button.tooltip : "none");
                    press("accept");
                }, wait: 800},
                {run: () => { check("accept on back closes the page and does not reopen it", !findPage().open && !home.detailOpen && home.page === "library", findPage().open + " " + home.detailOpen + " " + home.page); }},
                {run: () => {
                    check("page closes", !findPage().open);
                    const lib = home.libraryPage;
                    lib.selection = lib.library.findIndex(e => e.id === "steam:220200");
                    lib.revealSelection();
                }},
                {wait: 500, run: () => press("accept")},
                {wait: 1400, run: () => {}},
                {shot: "03-page-kerbal"},
                {run: () => {
                    const p = findPage();
                    const kerbalLogo = find(findPage(), x => x.lost !== undefined);
                    check("a bright logo stays as it is", !kerbalLogo.lost, kerbalLogo.luminance);
                    check("kerbal tabs", p.tabs.join() === "Overview,Captures,Performance,Manage", p.tabs.join());
                    check("kerbal stats", p.stats.map(s => s.l).join() === "Last played,Playtime,Size", p.stats.map(s => s.l).join());
                    check("about has facts", p.about.length >= 5, p.about.map(a => a.l).join());
                    press("nextTab");
                }},
                {run: () => { check("RB moves to the next tab", findPage().tab === "Captures", findPage().tab); }},
                {shot: "04-page-captures"},
                {run: () => { press("nextTab"); }},
                {shot: "05-page-performance"},
                {run: () => { press("nextTab"); }},
                {shot: "06-page-manage"},
                {run: () => { check("manage is the last tab", findPage().tab === "Manage"); press("back"); }, wait: 700},
                {run: () => {
                    check("back closes the page", !findPage().open);
                    check("one press of back stays in the library", home.page === "library", home.page);
                    check("the same title stays selected", home.libraryPage.selected.id === "steam:220200", home.libraryPage.selected.id);
                    home.openGame(entryId("group:minecraft"), null);
                }, wait: 1200},
                {shot: "07-page-minecraft"},
                {run: () => {
                    const p = findPage();
                    check("minecraft instances", p.instances.length === 4 && p.tab === "Instances", p.instances.length + " " + p.tab);
                    check("minecraft has screenshots", p.shots.length > 0, p.shots.length);
                    home.closeGame();
                }, wait: 600},
                {run: () => { home.openGame(entryId("steam:1118200"), null); }, wait: 1200},
                {run: () => { const p = findPage(); check("people playground achievements", !!p.ach && p.tabs.indexOf("Achievements") >= 0 && p.ach.got === 12, p.tabs.join()); check("forced Windows build runs with Proton", p.facts.runsWith === "Proton", p.facts.runsWith); check("queued update shows", !!p.update); p.tab = "Achievements"; }},
                {shot: "08-page-achievements"},
                {run: () => { home.closeGame(); }, wait: 600},
                {run: () => { home.openGame(entryId("steam:1091500"), null); }, wait: 1500},
                {shot: "09-page-cyberpunk"},
                {run: () => { const logo = find(findPage(), x => x.lost !== undefined); check("cyberpunk logo counts as dark", logo.lost, logo.luminance); }},
                {run: () => { home.closeGame(); }, wait: 600},
                {run: () => { home.openGame(entryId("shortcut:4174299987"), null); }, wait: 1200},
                {shot: "10-page-no-art"},
                {run: () => {
                    const p = findPage();
                    p.pressPlay(null);
                    check("play shows it is starting", p.starting);
                    p.running = true;
                }},
                {shot: "10b-page-running"},
                {run: () => {
                    const p = findPage();
                    check("a running game stops the starting state", !p.starting);
                    p.tab = "Performance";
                    const f = pageFlick();
                    f.contentY = 2000;
                }, wait: 300},
                {run: () => { home.closeGame(); }, wait: 600},
                {run: () => { home.openGame(entryId("steam:220200"), null); }, wait: 1000},
                {run: () => { fixture.height = 520; findPage().tab = "Manage"; }, wait: 300},
                {run: () => { pageFlick().contentY = 400; }, wait: 300},
                {shot: "10c-page-stuck-bar"},
                {run: () => {
                    const p = findPage(), f = pageFlick();
                    check("the bar sticks when scrolled", f.controllerTopInset > 0, f.controllerTopInset);
                    const row = find(p, x => x.danger === true && x.visible);
                    row.controllerActivate();
                    check("uninstall asks a second time", p.confirmUninstall && /again/.test(row.title), row.title);
                    p.confirmUninstall = false;
                    f.contentY = 0;
                    fixture.height = 1080;
                }},
                {run: () => { home.closeGame(); home.railPick("home"); }, wait: 1200},
                {shot: "11-home"},
                {run: () => { home.openGame(home.recent[0], null); check("home opens the same page", findPage().open && findPage().origin === "Home", findPage().origin); home.closeGame(); }, wait: 600},
                {run: () => { home.railPick("library"); }, wait: 500},
                {run: () => {
                    Opal.Hub.prefs = Object.assign({}, Opal.Hub.prefs, {light: true});
                    home.openGame(entryId("steam:220200"), null);
                }, wait: 1400},
                {shot: "12-page-light"},
                {run: () => { home.closeGame(); }, wait: 800},
                {shot: "13-library-light"},
                {run: () => {
                    Opal.Hub.prefs = Object.assign({}, Opal.Hub.prefs, {light: false});
                    const lib = home.libraryPage;
                    const steamLike = lib.games.filter(e => e.lastPlayed === 0 && e.kind === "game").length;
                    check("played games stay out of Unplayed", lib.tabs.indexOf("Unplayed") < 0 || lib.games.filter(e => lib.unplayed(e)).length < steamLike, lib.tabs.join());
                    Opal.Hub.prefs = Object.assign({}, Opal.Hub.prefs, {gamePins: ["prism:1.21", "steam:1671210"]});
                    home.railPick("pinned");
                }, wait: 300},
                {run: () => {
                    const lib = home.libraryPage;
                    check("pinned shows the minecraft group once", lib.library.filter(e => e.id === "group:minecraft").length === 1, lib.library.map(e => e.title).join());
                }},
                {shot: "14-pinned"},
                {run: () => { home.railPick("search"); }, wait: 400},
                {run: () => {
                    const lib = home.libraryPage;
                    lib.query = "ste";
                }, wait: 500},
                {shot: "15-search"},
                {run: () => {
                    const titles = home.libraryPage.library.map(e => e.title);
                    check("search finds tools", titles.indexOf("Steam") >= 0 || titles.some(x => /steam/i.test(x)), titles.join());
                    check("search finds games", titles.indexOf("StellarDrive") >= 0, titles.join());
                }}
            ];
            stepper.start();
        }
        Component.onCompleted: Qt.callLater(start)
    }
}
