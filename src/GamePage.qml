import QtQuick
import QtQuick.Layouts
import Quickshell

// Full game page: art, a Play bar that sticks to the top, and tabs of local facts. A cover grows into the art when the page opens. Controller first.
Item {
    id: page
    // {kind, id, title, source, cover, hero, header, logo, icon, lastPlayed, data, group, count}.
    property var entry: null
    property bool open: false
    // False while a game covers the home, so the page never takes the controller from a game.
    property bool shown: true
    property bool running: false
    property bool pinned: false
    property string origin: "Library"
    property string tab: ""
    property bool confirmUninstall: false
    property bool confirmQuit: false
    property bool starting: false
    property int shotIndex: -1
    signal play(var instance)
    signal pin()
    signal quit()
    signal uninstall()
    signal dismissed()

    readonly property real gx: Math.max(16, Math.min(72, width * .04))
    readonly property bool isGroup: !!entry && !!entry.group
    readonly property bool isApp: !!entry && entry.kind === "app"
    readonly property var facts: entry && GameState.detail.id === entry.id ? GameState.detail : ({})
    readonly property var instances: isGroup ? (GameState.widgets.instances || []) : []
    readonly property var shots: isGroup ? instances.reduce((all, i) => all.concat(i.shots || []), []).sort((a, b) => b.time - a.time).slice(0, 12) : (facts.shots || [])
    readonly property var ach: facts.achievements || null
    readonly property var update: entry ? (GameState.widgets.updates || []).find(u => u.id === entry.id) || null : null
    readonly property int totalShots: isGroup ? shots.length : ((GameState.widgets.captures || {}).perGame || {})[entry ? entry.id : ""] || shots.length
    readonly property int minutes: isGroup ? Math.round(instances.reduce((s, i) => s + i.seconds, 0) / 60) : facts.playtimeMinutes || 0
    readonly property var tabs: {
        if (!entry || isApp) return [];
        if (isGroup) return ["Instances"].concat(shots.length ? ["Captures"] : []).concat(["Performance", "Manage"]);
        return ["Overview"].concat(ach ? ["Achievements"] : []).concat(shots.length ? ["Captures"] : []).concat(["Performance"]).concat(facts.uninstallable ? ["Manage"] : []);
    }
    onTabsChanged: if (open && tabs.indexOf(tab) < 0) tab = tabs.length ? tabs[0] : ""
    readonly property var stats: {
        const list = [];
        const played = facts.lastPlayed || (entry ? entry.lastPlayed : 0);
        if (played) list.push({l: "Last played", v: ago(played)});
        if (minutes) list.push({l: "Playtime", v: minutesText(minutes)});
        if (ach) list.push({l: "Achievements", v: ach.got + " of " + ach.total, p: ach.got / ach.total});
        if (isGroup) list.push({l: "Instances", v: String(instances.length)});
        if (facts.sizeBytes) list.push({l: "Size", v: sizeText(facts.sizeBytes)});
        return list;
    }
    readonly property var about: {
        const list = [], f = facts;
        if (f.developer) list.push({l: "Developer", v: f.developer});
        if (f.publisher && f.publisher !== f.developer) list.push({l: "Publisher", v: f.publisher});
        if (f.released) list.push({l: "Released", v: Qt.formatDate(new Date(f.released * 1000), "d MMM yyyy")});
        if ((f.genres || []).length) list.push({l: "Genre", v: f.genres.join(", ")});
        if (f.controller) list.push({l: "Controller", v: f.controller});
        if (f.runsWith) list.push({l: "Runs with", v: f.runsWith});
        if (f.rating) list.push({l: "Steam reviews", v: f.rating + "% positive"});
        if (entry && entry.source === "Steam shortcut") list.push({l: "Added as", v: "Steam shortcut"});
        if (isApp) list.push({l: "Comes from", v: entry.source === "Tools" ? "Desktop tool" : "Desktop app"});
        return list;
    }

    function minutesText(m) { if (m < 60) return m + " min"; const h = Math.floor(m / 60); return h.toLocaleString(Qt.locale(), "f", 0) + " h" + (h < 10 && m % 60 ? " " + (m % 60) + " min" : ""); }
    function sizeText(b) { return b >= 1073741824 ? (b / 1073741824).toFixed(1) + " GB" : Math.max(1, Math.round(b / 1048576)) + " MB"; }
    function ago(stamp) {
        if (!stamp) return "";
        const days = Math.floor((Date.now() / 1000 - stamp) / 86400);
        return days < 1 ? "Today" : days === 1 ? "Yesterday" : days < 30 ? days + " days ago" : Qt.formatDate(new Date(stamp * 1000), "d MMM yyyy");
    }
    function pressPlay(instance) {
        if (running && !instance) { play(null); return; }
        if (starting) return;
        starting = true; startGuard.restart();
        play(instance || (isGroup ? instances[0] || null : null));
    }
    // A launcher can take a while; the button stops waiting after this time.
    Timer { id: startGuard; interval: 12000; onTriggered: page.starting = false }
    onRunningChanged: { starting = false; confirmQuit = false; }
    function shiftTab(delta) { if (!tabs.length) return; tab = tabs[(tabs.indexOf(tab) + delta + tabs.length) % tabs.length]; confirmUninstall = false; if (flick.contentY > hero.height) flick.contentY = hero.height; }

    // Opens the page. The rectangle is where the cover was, or null for a plain fade.
    function show(fromRect) {
        tab = tabs.length ? tabs[0] : "";
        confirmUninstall = false; confirmQuit = false; starting = false; shotIndex = -1;
        flick.contentY = 0;
        open = true;
        if (fromRect && !Theme.reduceMotion && heroArt.source != "") fly(fromRect, Qt.rect(0, 0, width, hero.height), false);
        if (ControllerNav.usingController) focusPlay.restart();
    }
    // Closes the page. The rectangle is where the cover is now, or null for a plain fade.
    function hide(toRect) {
        open = false;
        if (toRect && !Theme.reduceMotion && heroArt.source != "" && flick.contentY < 40) fly(Qt.rect(0, 0, width, hero.height), toRect, true);
    }
    function fly(from, to, back) {
        flyAnim.stop();
        flight.back = back;
        flight.fromX = from.x; flight.fromY = from.y; flight.fromW = from.width; flight.fromH = from.height;
        flight.toX = to.x; flight.toY = to.y; flight.toW = to.width; flight.toH = to.height;
        flight.t = 0; flight.visible = true;
        flyAnim.duration = Theme.motion(back ? 280 : 380);
        flyAnim.easing.bezierCurve = back ? Theme.emphasizedAccelerate : Theme.emphasizedDecelerate;
        flyAnim.restart();
    }
    Timer { id: focusPlay; interval: 0; onTriggered: pageFocus.focusOn(playButton) }

    visible: open || base.opacity > 0 || flight.visible

    Rectangle {
        id: base
        anchors.fill: parent; color: Theme.base
        opacity: page.open ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.motion(page.open ? 150 : 200) } }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: e => e.accepted = false }
    }

    Item {
        id: content
        anchors.fill: parent
        opacity: page.open ? 1 : 0
        Behavior on opacity { SequentialAnimation { PauseAnimation { duration: page.open ? Theme.motion(120) : 0 } NumberAnimation { duration: Theme.motion(page.open ? 240 : 120) } } }

        Flickable {
            id: flick
            anchors.fill: parent
            contentWidth: width; contentHeight: column.implicitHeight + 96
            boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.VerticalFlick; clip: true
            // ControllerFocus keeps focused rows clear of the sticky bar.
            readonly property real controllerTopInset: bar.stuck ? bar.height : 0
            Column {
                id: column
                width: flick.width
                // Art.
                Item {
                    id: hero
                    width: parent.width; height: Math.max(280, Math.min(640, page.height * .56))
                    clip: true
                    Image {
                        id: heroArt
                        anchors.fill: parent
                        source: page.entry ? page.entry.hero || page.entry.header || "" : ""
                        fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 1920
                        visible: !flight.visible
                    }
                    GeneratedArt { anchors.fill: parent; visible: heroArt.status !== Image.Ready; entry: page.entry; showTitle: false }
                    Rectangle {
                        anchors.fill: parent
                        gradient: Gradient {
                            GradientStop { position: 0; color: Theme.alpha("#000000", .42) }
                            GradientStop { position: .24; color: "transparent" }
                            GradientStop { position: .38; color: "transparent" }
                            GradientStop { position: .62; color: Theme.alpha(Theme.base, .4) }
                            GradientStop { position: .84; color: Theme.alpha(Theme.base, .88) }
                            GradientStop { position: .97; color: Theme.base }
                        }
                    }
                    MButton {
                        x: page.gx; y: 22; text: page.origin; icon: "back"; tooltip: "Back to " + page.origin
                        filled: true; accent: Theme.alpha("#000000", .45); fillInk: "#ffffff"
                        onClicked: page.dismissed()
                    }
                    Column {
                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: page.gx; rightMargin: page.gx; bottomMargin: 18 }
                        spacing: 10
                        Rectangle {
                            visible: page.running
                            width: liveLabel.implicitWidth + 24; height: 26; radius: 13; color: Theme.primary
                            MText { id: liveLabel; anchors.centerIn: parent; text: "Running"; role: "labelS"; font.weight: Font.Bold; color: Theme.onPrimary }
                        }
                        Item {
                            width: Math.min(460, parent.width * .7); height: logoArt.ready ? Math.max(84, Math.min(170, page.height * .17)) : titleText.implicitHeight
                            GameLogo { id: logoArt; overLight: Theme.light; anchors.fill: parent; source: page.entry ? page.entry.logo || "" : ""; visible: ready }
                            MText {
                                id: titleText
                                visible: !logoArt.ready; anchors.bottom: parent.bottom
                                width: page.width - page.gx * 2
                                text: page.entry ? page.entry.title : ""; role: "displayM"; wrapMode: Text.Wrap; maximumLineCount: 2
                            }
                        }
                    }
                }
                // The sticky bar draws over this space.
                Item { width: parent.width; height: bar.height }
                // Tabs.
                Row {
                    x: page.gx; visible: page.tabs.length > 0; spacing: 4
                    Repeater {
                        model: page.tabs
                        Rectangle {
                            required property string modelData
                            readonly property bool current: page.tab === modelData
                            width: tabText.implicitWidth + 32; height: 40; radius: 20
                            color: current ? Theme.secondaryContainer : tabMouse.containsMouse ? Theme.alpha(Theme.text, .08) : "transparent"
                            Behavior on color { ColorAnimation { duration: Theme.motion(Theme.durShort) } }
                            MText { id: tabText; anchors.centerIn: parent; text: parent.modelData; role: "label"; font.weight: parent.current ? Font.Bold : Font.Medium; color: parent.current ? Theme.onSecondaryContainer : Theme.subtext }
                            MouseArea { id: tabMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { page.tab = parent.modelData; page.confirmUninstall = false; } }
                            Accessible.role: Accessible.PageTab
                            Accessible.name: modelData
                        }
                    }
                }
                Item { width: 1; height: 22 }
                Column {
                    x: page.gx; width: parent.width - page.gx * 2; spacing: 28

                    // Overview, and the facts of a title that has no tabs.
                    RowLayout {
                        width: parent.width; spacing: Math.max(24, page.width * .04)
                        visible: page.tab === "Overview" || page.isApp
                        ColumnLayout {
                            id: overviewLeft
                            readonly property bool used: !!page.update || page.shots.length > 0 || !!page.ach
                            visible: used; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; spacing: 28
                            Rectangle {
                                visible: !!page.update
                                Layout.fillWidth: true; Layout.preferredHeight: 72; radius: Theme.shapeLg; color: Theme.tertiaryContainer
                                RowLayout {
                                    anchors { fill: parent; leftMargin: 18; rightMargin: 12 } spacing: 14
                                    Glyph { name: "download"; color: Theme.onTertiaryContainer }
                                    Column { Layout.fillWidth: true; spacing: 1
                                        MText { width: parent.width; text: "Update queued"; role: "titleS"; color: Theme.onTertiaryContainer }
                                        MText { width: parent.width; text: page.update ? (page.update.bytes ? page.sizeText(page.update.bytes) + " to download. " : "") + "Steam installs it before the game starts." : ""; role: "label"; color: Theme.alpha(Theme.onTertiaryContainer, .85); elide: Text.ElideRight } }
                                    MButton { text: "Update now"; compact: true; highlighted: true; onClicked: Hub.command({action: "steam-downloads"}) }
                                }
                            }
                            ColumnLayout {
                                visible: page.shots.length > 0; Layout.fillWidth: true; spacing: 12
                                RowLayout { Layout.fillWidth: true
                                    MText { Layout.fillWidth: true; text: "Latest captures"; role: "title" }
                                    MButton { text: "All " + page.totalShots; compact: true; ink: Theme.subtext; Layout.rightMargin: -14; onClicked: page.tab = "Captures" }
                                }
                                Row {
                                    id: latest
                                    Layout.fillWidth: true; spacing: 14
                                    Repeater { model: page.shots.slice(0, 3)
                                        ShotThumb { required property var modelData; required property int index; width: (latest.width - 28) / 3; shot: modelData; shotAt: index } }
                                }
                            }
                            ColumnLayout {
                                visible: !!page.ach; Layout.fillWidth: true; spacing: 6
                                RowLayout { Layout.fillWidth: true; Layout.bottomMargin: 6
                                    MText { Layout.fillWidth: true; text: "Recent achievements"; role: "title" }
                                    MButton { text: page.ach ? page.ach.got + " of " + page.ach.total : ""; compact: true; ink: Theme.subtext; Layout.rightMargin: -14; onClicked: page.tab = "Achievements" }
                                }
                                Repeater { model: page.ach ? page.ach.recent.slice(0, 3) : []
                                    AchRow { required property var modelData; Layout.fillWidth: true; data_: modelData } }
                            }
                        }
                        ColumnLayout {
                            Layout.alignment: Qt.AlignTop
                            Layout.preferredWidth: overviewLeft.used ? 300 : -1; Layout.fillWidth: !overviewLeft.used; spacing: 12
                            MText { text: "About"; role: "title"; visible: page.about.length > 0 }
                            Grid {
                                id: aboutGrid
                                Layout.fillWidth: true
                                columns: overviewLeft.used ? 1 : Math.max(1, Math.floor(width / 200)); rowSpacing: 16; columnSpacing: 0
                                Repeater { model: page.about
                                    Column {
                                        required property var modelData
                                        width: overviewLeft.used ? aboutGrid.width : aboutGrid.width / aboutGrid.columns; spacing: 2
                                        MText { width: parent.width; text: parent.modelData.l; role: "labelS"; color: Theme.muted }
                                        MText { width: parent.width; text: parent.modelData.v; role: "titleS"; font.weight: Font.Medium; wrapMode: Text.Wrap }
                                    } }
                            }
                        }
                    }

                    // Achievements.
                    Column {
                        visible: page.tab === "Achievements"; width: parent.width; spacing: 26
                        Column { width: Math.min(640, parent.width); spacing: 10
                            Row { spacing: 10
                                MText { text: page.ach ? page.ach.got + " of " + page.ach.total : ""; role: "headline"; font.features: {"tnum": 1} }
                                MText { text: "unlocked"; role: "label"; color: Theme.subtext; anchors.baseline: parent.children[0].baseline } }
                            Rectangle { width: parent.width; height: 10; radius: 5; color: Theme.level(3)
                                Rectangle { width: page.ach ? parent.width * page.ach.got / page.ach.total : 0; height: 10; radius: 5; color: Theme.primary } }
                        }
                        Grid {
                            id: achGrid
                            width: parent.width; columns: width > 760 ? 2 : 1; columnSpacing: 48; rowSpacing: 24
                            readonly property real cell: (width - (columns - 1) * columnSpacing) / columns
                            Column { width: achGrid.cell; spacing: 6
                                MText { text: "Recently unlocked"; role: "title"; bottomPadding: 6 }
                                Repeater { model: page.ach ? page.ach.recent : []
                                    AchRow { required property var modelData; width: parent.width; data_: modelData } } }
                            Column { width: achGrid.cell; spacing: 6; visible: !!page.ach && page.ach.locked.length > 0
                                MText { text: "Still locked"; role: "title"; bottomPadding: 6 }
                                Repeater { model: page.ach ? page.ach.locked : []
                                    AchRow { required property var modelData; width: parent.width; data_: modelData; locked: true } } }
                        }
                    }

                    // Captures.
                    Column {
                        visible: page.tab === "Captures"; width: parent.width; spacing: 12
                        MText { text: page.totalShots > page.shots.length ? "Your " + page.shots.length + " newest of " + page.totalShots + " captures" : page.shots.length + (page.shots.length === 1 ? " capture" : " captures"); role: "label"; color: Theme.subtext }
                        Grid {
                            id: shotGrid
                            width: parent.width; columns: Math.max(2, Math.floor(width / 300)); spacing: 14
                            Repeater { model: page.shots
                                ShotThumb { required property var modelData; required property int index; width: (shotGrid.width - (shotGrid.columns - 1) * 14) / shotGrid.columns; shot: modelData; shotAt: index } }
                        }
                    }

                    // Minecraft instances.
                    Column {
                        visible: page.tab === "Instances"; width: Math.min(1100, parent.width); spacing: 8
                        Repeater {
                            model: page.instances
                            Rectangle {
                                id: inst
                                required property var modelData
                                width: parent.width; height: 76; radius: Theme.shapeLg; color: Theme.level(2)
                                Rectangle { x: 12; y: 12; width: 52; height: 52; radius: Theme.shapeMd; color: Theme.tertiaryContainer
                                    Glyph { anchors.centerIn: parent; name: "deployed_code"; font.pixelSize: 26; color: Theme.onTertiaryContainer } }
                                Column {
                                    x: 80; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 80 - buttons.width - 28; spacing: 3
                                    MText { width: parent.width; text: inst.modelData.title; role: "title"; elide: Text.ElideRight }
                                    MText { width: parent.width; elide: Text.ElideRight; role: "label"; color: Theme.subtext
                                        text: [inst.modelData.version ? "Minecraft " + inst.modelData.version : "", inst.modelData.loader, inst.modelData.mods + " mods", inst.modelData.worlds ? inst.modelData.worlds + (inst.modelData.worlds === 1 ? " world" : " worlds") : "", page.minutesText(Math.round(inst.modelData.seconds / 60)), inst.modelData.lastPlayed ? "last " + page.ago(inst.modelData.lastPlayed).toLowerCase() : ""].filter(x => x).join(" · ") }
                                }
                                Row {
                                    id: buttons
                                    anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } spacing: 8
                                    MButton { icon: "folder_open"; tooltip: "Mods folder"; compact: true; highlighted: true; onClicked: Hub.command({action: "open-path", path: inst.modelData.modsPath}) }
                                    MButton { text: "Play"; icon: "play"; compact: true; highlighted: true; onClicked: page.pressPlay(inst.modelData) }
                                }
                            }
                        }
                    }

                    // Performance.
                    ProfileChoices {
                        visible: page.tab === "Performance"; width: Math.min(900, parent.width)
                        gameId: page.entry && !page.isApp ? page.entry.id : ""
                    }

                    // Manage.
                    Column {
                        visible: page.tab === "Manage"; width: Math.min(760, parent.width); spacing: 6
                        Column {
                            visible: !!page.facts.sizeBytes; width: parent.width; spacing: 8; bottomPadding: 16
                            readonly property var st: GameState.widgets.storage || ({})
                            MText { text: "Storage"; role: "titleS" }
                            StorageBar {
                                width: parent.width; barHeight: 10; total: parent.st.total || 1
                                parts: [{v: page.facts.sizeBytes || 0, c: Theme.primary}, {v: Math.max(0, (parent.st.total || 0) - (parent.st.free || 0) - (page.facts.sizeBytes || 0)), c: Theme.secondaryContainer}, {v: parent.st.free || 0, c: Theme.level(3)}]
                            }
                            MText { text: "This game uses " + page.sizeText(page.facts.sizeBytes || 0) + ". " + page.sizeText(parent.st.free || 0) + " free of " + page.sizeText(parent.st.total || 0) + "."; role: "label"; color: Theme.subtext }
                        }
                        QaRow { visible: page.isGroup; width: parent.width; icon: "open_in_new"; title: "Open Prism Launcher"; detail: "Manage instances, mods and accounts"
                            onActivated: { const a = Hub.searchApps("prism", "All apps").find(x => /prism/i.test(x.name)); if (a) Hub.launch(a); } }
                        QaRow { visible: !!page.facts.installPath; width: parent.width; icon: "folder_open"; title: "Browse local files"; detail: page.facts.sizeBytes ? page.sizeText(page.facts.sizeBytes) + " in your Steam library" : ""
                            onActivated: Hub.command({action: "open-path", path: page.facts.installPath}) }
                        QaRow { visible: !!page.facts.uninstallable; width: parent.width; icon: "verified"; title: "Verify game files"; detail: "Steam checks and repairs the install"
                            onActivated: Hub.command({action: "game-steam", id: page.entry.id, verb: "validate"}) }
                        QaRow { visible: !!page.facts.uninstallable; width: parent.width; icon: "settings"; title: "Steam properties"; detail: "Launch options, Proton version and betas"
                            onActivated: Hub.command({action: "game-steam", id: page.entry.id, verb: "gameproperties"}) }
                        QaRow {
                            visible: !!page.facts.uninstallable; width: parent.width; danger: true; icon: "delete"
                            title: page.confirmUninstall ? "Press " + ControllerNav.acceptLabel + " again to open Steam uninstall" : "Uninstall"; detail: "Steam asks for its own confirmation"
                            onActivated: { if (!page.confirmUninstall) { page.confirmUninstall = true; return; } page.confirmUninstall = false; page.uninstall(); }
                        }
                    }
                }
            }
        }

        // Play bar. It rides under the art and then sticks to the top.
        Rectangle {
            id: bar
            readonly property bool stuck: flick.contentY >= hero.height - 1
            y: Math.max(0, hero.height - flick.contentY)
            width: parent.width; height: barColumn.implicitHeight + 22
            color: Theme.base
            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: Theme.outline; visible: bar.stuck }
            Column {
                id: barColumn
                x: page.gx; y: 10; width: parent.width - page.gx * 2; spacing: 10
                RowLayout {
                    width: parent.width; spacing: Math.max(14, page.width * .022)
                    Row {
                        visible: bar.stuck; spacing: 12
                        MButton { icon: "back"; tooltip: "Back to " + page.origin; compact: true; highlighted: true; anchors.verticalCenter: parent.verticalCenter; onClicked: page.dismissed() }
                        RoundedImage { visible: ready; width: 32; height: 48; radius: 8; source: page.entry ? page.entry.cover || "" : ""; decodeSize: Qt.size(64, 96); anchors.verticalCenter: parent.verticalCenter }
                        MText { text: page.entry ? page.entry.title : ""; role: "titleS"; width: Math.min(implicitWidth, 220); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter }
                    }
                    Rectangle {
                        id: playButton
                        property bool controllerFocused: false
                        readonly property bool controllerFocusable: true
                        readonly property bool controllerLeaf: true
                        function controllerActivate() { page.pressPlay(null); }
                        Layout.preferredHeight: bar.stuck ? 48 : 64
                        Layout.preferredWidth: Math.max(bar.stuck ? 140 : 216, playRow.implicitWidth + 56)
                        radius: playMouse.pressed ? Theme.shapeMd : height / 2
                        color: playMouse.containsMouse ? Theme.mix(Theme.primary, Theme.text, .1) : Theme.primary
                        Behavior on radius { NumberAnimation { duration: Theme.motion(120) } }
                        Behavior on Layout.preferredHeight { NumberAnimation { duration: Theme.motion(Theme.durMedium); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.emphasized } }
                        Row {
                            id: playRow
                            anchors.centerIn: parent; spacing: 10
                            Glyph {
                                id: playGlyph
                                name: page.starting ? "progress_activity" : "play"; font.pixelSize: 28; renderType: Text.NativeRendering; font.variableAxes: ({"FILL": 1}); color: Theme.onPrimary; anchors.verticalCenter: parent.verticalCenter
                                RotationAnimator on rotation { running: page.starting; from: 0; to: 360; duration: 1000; loops: Animation.Infinite }
                                onTextChanged: rotation = 0
                            }
                            MText { text: page.starting ? "Starting" : page.running ? "Resume" : page.isApp ? "Open" : "Play"; role: "title"; font.pixelSize: bar.stuck ? 15 : 19; font.weight: Font.Bold; color: Theme.onPrimary; anchors.verticalCenter: parent.verticalCenter }
                            MText { visible: page.isGroup && !page.running && !page.starting && page.instances.length > 0; text: page.instances.length ? page.instances[0].title : ""; role: "label"; font.weight: Font.DemiBold; color: Theme.alpha(Theme.onPrimary, .75); width: Math.min(implicitWidth, 130); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter }
                        }
                        MouseArea { id: playMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.pressPlay(null) }
                        Accessible.role: Accessible.Button
                        Accessible.name: page.running ? "Resume" : "Play"
                    }
                    MButton {
                        visible: page.running; text: page.confirmQuit ? "Press again to quit" : "Quit"; icon: "close"; highlighted: true; ink: Theme.error
                        onClicked: { if (!page.confirmQuit) { page.confirmQuit = true; return; } page.confirmQuit = false; page.quit(); }
                    }
                    Row { id: statsInline; visible: !bar.stuck && page.width >= 860; spacing: Math.max(18, page.width * .024); Repeater { model: page.stats; StatBlock { required property var modelData; info: modelData } } }
                    Item { Layout.fillWidth: true }
                    MButton { visible: !page.isApp && !!page.entry; text: page.entry ? GameState.profileLabel(page.entry.id) : ""; icon: "tune"; compact: true; highlighted: true; tooltip: "Performance"; onClicked: page.tab = "Performance" }
                    MButton { icon: "pin"; tooltip: page.pinned ? "Unpin" : "Pin"; compact: true; tonal: page.pinned; highlighted: !page.pinned; onClicked: page.pin() }
                }
            }
        }

        // Status, in the same place as on the home page.
        Rectangle {
            anchors.right: parent.right; anchors.rightMargin: page.gx; y: 26 - flick.contentY
            visible: y > -height
            height: 40; width: statusRow.implicitWidth + 30; radius: 20; color: Theme.alpha(Theme.level(3), .9)
            Row { id: statusRow; anchors.centerIn: parent; spacing: 14
                Glyph { visible: ControllerNav.usingController; name: "stadia_controller"; font.pixelSize: 18; color: Theme.primary; anchors.verticalCenter: parent.verticalCenter }
                Glyph { visible: !!Hub.status.wifi; name: "wifi"; font.pixelSize: 18; color: Theme.subtext; anchors.verticalCenter: parent.verticalCenter }
                MText { text: Qt.formatDateTime(Hub.now, "HH:mm"); role: "title"; font.features: {"tnum": 1}; anchors.verticalCenter: parent.verticalCenter } }
        }

        // One capture at full size.
        Rectangle {
            id: viewer
            property bool controllerModal: page.shotIndex >= 0
            anchors.fill: parent; visible: page.shotIndex >= 0; color: Theme.alpha("#000000", .92)
            readonly property var shot: page.shotIndex >= 0 ? page.shots[page.shotIndex] : null
            MouseArea { anchors.fill: parent; onClicked: page.shotIndex = -1 }
            Image { anchors { fill: parent; margins: 48; bottomMargin: 96 } source: viewer.shot ? "file://" + viewer.shot.path : ""; fillMode: Image.PreserveAspectFit; asynchronous: true; sourceSize.width: 1920 }
            Row {
                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 28 } spacing: 10
                MButton { icon: "chevron_left"; tooltip: "Previous"; highlighted: true; onClicked: page.shotIndex = (page.shotIndex - 1 + page.shots.length) % page.shots.length }
                MText { text: viewer.shot ? (page.shotIndex + 1) + " of " + page.shots.length + " · " + Qt.formatDate(new Date(viewer.shot.time * 1000), "d MMM yyyy") : ""; role: "label"; color: "#ffffff"; anchors.verticalCenter: parent.verticalCenter }
                MButton { id: viewerNext; icon: "chevron_right"; tooltip: "Next"; highlighted: true; onClicked: page.shotIndex = (page.shotIndex + 1) % page.shots.length }
                MButton { text: "Copy"; icon: "copy"; highlighted: true; onClicked: if (viewer.shot) Hub.command({action: "capture-copy", path: viewer.shot.path}) }
                MButton { icon: "close"; tooltip: "Close"; highlighted: true; onClicked: page.shotIndex = -1 }
            }
        }
    }

    // The cover that grows into the art.
    Item {
        id: flight
        property bool back: false
        property real t: 0
        property real fromX: 0
        property real fromY: 0
        property real fromW: 0
        property real fromH: 0
        property real toX: 0
        property real toY: 0
        property real toW: 0
        property real toH: 0
        visible: false
        x: fromX + (toX - fromX) * t; y: fromY + (toY - fromY) * t
        width: fromW + (toW - fromW) * t; height: fromH + (toH - fromH) * t
        readonly property real corner: back ? Theme.shapeLg * t : Theme.shapeLg * (1 - t)
        RoundedImage { anchors.fill: parent; radius: flight.corner; source: page.entry ? page.entry.hero || page.entry.header || "" : ""; decodeSize: Qt.size(1920, 620) }
        RoundedImage {
            anchors.fill: parent; radius: flight.corner; source: page.entry ? page.entry.cover || "" : ""; decodeSize: Qt.size(400, 600)
            opacity: flight.back ? Math.max(0, flight.t * 2 - 1) : Math.max(0, 1 - flight.t * 2.2)
        }
        NumberAnimation on t { id: flyAnim; running: false; from: 0; to: 1; easing.type: Easing.BezierSpline; onFinished: flight.visible = false }
    }

    ControllerFocus {
        id: pageFocus
        anchors.fill: parent
        root: content; priority: 8; closeOnBack: false; tabHints: page.tabs.length > 0; hintRight: page.gx
        active: page.open && page.shown
        extraHints: [{b: ControllerNav.altLabel, t: "Pin"}, {b: "☰", t: "Quick Access"}]
        onBack: { if (page.shotIndex >= 0) page.shotIndex = -1; else page.dismissed(); }
        onTab: delta => { if (page.shotIndex < 0) page.shiftTab(delta); }
        onAction: name => { if (name === "pin") page.pin(); else if (name === "menu") GameState.openQuickAccess(false); }
        // Focus on the bar brings the art back into view.
        onCurrentChanged: { for (let p = current; p; p = p.parent) if (p === bar && flick.contentY > 0 && !bar.stuck) { flick.contentY = 0; break; } }
    }
    onShotIndexChanged: if (shotIndex >= 0 && ControllerNav.usingController) viewerFocus.restart()
    Timer { id: viewerFocus; interval: 0; onTriggered: pageFocus.focusOn(viewerNext) }

    component StatBlock: Column {
        property var info: ({})
        spacing: 3
        MText { text: parent.info.l || ""; role: "labelS"; color: Theme.muted }
        MText { text: parent.info.v || ""; role: "titleS"; font.features: {"tnum": 1} }
        Rectangle { visible: parent.info.p !== undefined; width: parent.width; height: 4; radius: 2; color: Theme.level(3)
            Rectangle { width: parent.width * (parent.parent.info.p || 0); height: 4; radius: 2; color: Theme.subtext } }
    }
    component ShotThumb: Item {
        id: thumb
        property var shot: null
        property int shotAt: 0
        height: width * 9 / 16
        RoundedImage { anchors.fill: parent; radius: Theme.shapeMd; source: thumb.shot ? "file://" + thumb.shot.path : ""; decodeSize: Qt.size(640, 360) }
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 44; radius: Theme.shapeMd
            gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: Theme.alpha("#000000", .75) } } }
        MText { x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 8; text: thumb.shot ? Qt.formatDate(new Date(thumb.shot.time * 1000), "d MMM yyyy") : ""; role: "label"; font.weight: Font.DemiBold; color: "#ffffff" }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.shotIndex = thumb.shotAt }
    }
    component AchRow: Rectangle {
        id: achRow
        property var data_: ({})
        property bool locked: false
        property bool controllerFocused: false
        readonly property bool controllerFocusable: true
        readonly property bool controllerLeaf: true
        function controllerActivate() {}
        implicitHeight: 64; height: 64; radius: 20; color: "transparent"
        Rectangle { x: 0; y: 10; width: 44; height: 44; radius: 22; color: achRow.locked ? Theme.level(2) : Theme.secondaryContainer
            Glyph { anchors.centerIn: parent; name: achRow.locked ? "lock" : "trophy"; font.variableAxes: achRow.locked ? ({}) : ({"FILL": 1}); renderType: Text.NativeRendering; color: achRow.locked ? Theme.muted : Theme.onSecondaryContainer } }
        Column { x: 58; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 58 - endText.width - 16; spacing: 1
            MText { width: parent.width; text: achRow.data_.name || ""; role: "titleS"; elide: Text.ElideRight }
            MText { width: parent.width; text: achRow.data_.desc || ""; role: "label"; color: Theme.subtext; elide: Text.ElideRight } }
        MText { id: endText; anchors { right: parent.right; verticalCenter: parent.verticalCenter } horizontalAlignment: Text.AlignRight; role: "label"; color: Theme.muted; font.features: {"tnum": 1}
            text: (achRow.data_.at ? Qt.formatDate(new Date(achRow.data_.at * 1000), "d MMM yyyy") + "\n" : "") + (achRow.data_.rarity ? achRow.data_.rarity + "% of players" : "") }
    }
}
