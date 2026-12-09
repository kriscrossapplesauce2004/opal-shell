import QtQuick

// The one app drawer for phones and tablets. The home has no drawer of its own; a home swipe or the nav pill drives this launcher with the finger.
// Phone: a full-width sheet rises from the bottom. Tablet over the home: the drawer floats on a blurred wallpaper. Tablet over an app: a bottom sheet, and the app stays in view behind a dim.
Item {
    id: launcher
    property var screenObj: null
    property bool tablet: PhoneState.isTablet(screenObj)
    // 0 is closed, 1 is open. The overlay drives it unless a finger drag takes over.
    property real arrival: 1
    property real dragProgress: 1
    property bool dragging: false
    property bool closingByDrag: false
    property int settleMs: 240
    readonly property real effectiveArrival: dragging || settle.running || closingByDrag ? dragProgress : arrival
    function handleDragMoved(p, vy) {
        settle.stop();
        closingByDrag = false;
        dragging = true;
        dragProgress = p;
    }
    function settleTo(keepOpen, vy) {
        dragging = false;
        const dist = keepOpen ? (1 - dragProgress) : dragProgress;
        const speed = Math.abs(vy || 0);
        settleMs = speed > 200 ? Math.round(Math.max(140, Math.min(340, dist * Math.max(400, height) / speed * 1000))) : (keepOpen ? 300 : 240);
        closingByDrag = !keepOpen;
        settle.to = keepOpen ? 1 : 0;
        settle.restart();
        if (keepOpen && Hub.drawerSearch) { Hub.drawerSearch = false; Qt.callLater(focusSearch); }
    }
    function handleDragReleased(p, vy) {
        dragProgress = p;
        settleTo(vy < -450 ? true : (vy > 450 ? false : p > .68), vy);
    }
    NumberAnimation {
        id: settle; target: launcher; property: "dragProgress"; duration: Theme.motion(launcher.settleMs)
        easing.type: Easing.BezierSpline; easing.bezierCurve: to > .5 ? Theme.emphasizedDecelerate : Theme.emphasizedAccelerate
        onFinished: if (to === 0) { Hub.query = ""; Hub.close(); }
    }
    // A swipe that starts on the home moves this launcher with the finger, and its release settles it.
    Connections {
        target: Hub
        function onDrawerDragChanged() { if (Hub.drawerDrag >= 0 && Hub.page === "launcher") launcher.handleDragMoved(Hub.drawerDrag, 0); }
        function onDrawerReleased(open, velocityY) { if (launcher.dragging) launcher.settleTo(open, velocityY); }
    }
    // Set once at open, so the form does not change while the launcher is up.
    property bool overApp: false
    // While an app is carried out, the launcher fades away so the home shows through, and the icon follows the finger.
    property var carried: null
    property point carryAt: Qt.point(0, 0)
    readonly property real show: carried ? 0 : 1
    function lift(app, x, y) { carried = app; carryAt = Qt.point(x, y); PhoneState.homeDrag = {app: app.id, x: x, y: y}; }
    function move(x, y) { if (!carried) return; carryAt = Qt.point(x, y); PhoneState.homeDrag = {app: carried.id, x: x, y: y}; }
    function drop(x, y) {
        if (!carried) return;
        const id = carried.id;
        carried = null; PhoneState.homeDrag = null;
        if (x >= 0) { PhoneState.homeDrop(id, launcher.overApp ? -1 : x, launcher.overApp ? -1 : y); Hub.close(); }
    }
    readonly property var drawer: !tablet ? phoneDrawer : overApp ? sheetDrawer : fullDrawer
    function focusSearch() { drawer.focusSearch(); }
    // The launcher stays loaded between opens. Each open picks its form again and starts at the top of the list.
    function prepare() {
        overApp = Hub.windows.some(w => Number(w.workspace) === Number(Hub.status.workspace) && (!screenObj || !w.monitor || w.monitor === screenObj.name));
        carried = null; PhoneState.homeDrag = null;
        settle.stop(); closingByDrag = false;
        if (Hub.drawerDrag >= 0) { dragging = true; dragProgress = Hub.drawerDrag; }
        else { dragging = false; dragProgress = 1; }
        drawer.reset();
        if (Hub.page === "search") Hub.drawerSearch = true;
        if (Hub.drawerSearch && !dragging) { Hub.drawerSearch = false; Qt.callLater(focusSearch); }
    }
    Component.onCompleted: prepare()

    // Phone over the home: a light dim, so the real home stays in view under the rising sheet.
    Rectangle { anchors.fill: parent; visible: !launcher.tablet && !PhoneState.appInFront; color: "#000000"; opacity: .28 * launcher.effectiveArrival * launcher.fade }
    // Over the home on a tablet, and on a phone over an app: the blurred wallpaper with a calm tint, so labels read on any wallpaper.
    Item {
        anchors.fill: parent; visible: launcher.tablet ? !launcher.overApp : PhoneState.appInFront; opacity: launcher.effectiveArrival * launcher.fade
        PhoneBackdrop { anchors.fill: parent; soft: 1 }
        Rectangle { anchors.fill: parent; color: Theme.alpha(Theme.base, Theme.light ? .45 : .4) }
    }
    // Tablet over an app: only a dim, so the app stays in view.
    Rectangle { anchors.fill: parent; visible: launcher.tablet && launcher.overApp; color: Theme.alpha("#000000", .42 * launcher.effectiveArrival); opacity: launcher.fade }
    property real fade: show
    Behavior on fade { NumberAnimation { duration: Theme.motion(Theme.durMedium); easing.type: Easing.OutCubic } }
    // A tap on empty space closes the launcher.
    MouseArea { anchors.fill: parent; onClicked: Hub.close() }

    // Phone: the sheet rises from the bottom edge and tracks the finger exactly.
    Item {
        id: phoneStage
        visible: !launcher.tablet
        anchors.fill: parent; anchors.topMargin: PhoneState.statusFor(launcher.screenObj); anchors.bottomMargin: PhoneState.navHeight
        clip: true
        PhoneDrawer {
            id: phoneDrawer
            width: parent.width; height: parent.height
            y: parent.height * (1 - launcher.effectiveArrival)
            opacity: launcher.fade
            MouseArea { anchors.fill: parent; z: -1 }
            onCloseRequested: launcher.settleTo(false, 0)
            onDragMoved: (p, vy) => launcher.handleDragMoved(p, vy)
            onDragReleased: (p, vy) => launcher.handleDragReleased(p, vy)
            onAppLifted: (app, x, y) => launcher.lift(app, x, y)
            onAppDragged: (x, y) => launcher.move(x, y)
            onAppDropped: (x, y) => launcher.drop(x, y)
        }
    }

    Item {
        id: stage
        visible: launcher.tablet && !launcher.overApp
        anchors.fill: parent; anchors.topMargin: PhoneState.statusFor(launcher.screenObj) + 8; anchors.bottomMargin: PhoneState.tabletNavHeight + 8
        opacity: Math.min(1, launcher.effectiveArrival * 1.4) * launcher.fade
        transform: Translate { y: (1 - launcher.effectiveArrival) * 64 + (1 - launcher.fade) * 40 }
        PhoneDrawer {
            id: fullDrawer
            floating: true
            width: Math.min(parent.width - 64, 1400); height: parent.height
            anchors.horizontalCenter: parent.horizontalCenter
            onCloseRequested: launcher.settleTo(false, 0)
            onDragMoved: (p, vy) => launcher.handleDragMoved(p, vy)
            onDragReleased: (p, vy) => launcher.handleDragReleased(p, vy)
            onAppLifted: (app, x, y) => launcher.lift(app, x, y)
            onAppDragged: (x, y) => launcher.move(x, y)
            onAppDropped: (x, y) => launcher.drop(x, y)
        }
    }

    // Tablet over an app: the sheet slides up from the bottom edge; the dock floats over its lower part.
    Item {
        visible: launcher.tablet && launcher.overApp
        width: Math.min(parent.width - 48, 1440); height: parent.height - 72
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height - height * launcher.effectiveArrival * (.25 + .75 * launcher.fade)
        opacity: launcher.fade
        // The sheet catches taps, so only the dim closes the launcher.
        MouseArea { anchors.fill: parent }
        PhoneDrawer {
            id: sheetDrawer
            anchors.fill: parent
            dense: true
            bottomInset: PhoneState.tabletNavHeight
            opacity: Math.min(1, launcher.effectiveArrival * 1.3)
            onCloseRequested: launcher.settleTo(false, 0)
            onDragMoved: (p, vy) => launcher.handleDragMoved(p, vy)
            onDragReleased: (p, vy) => launcher.handleDragReleased(p, vy)
            onAppLifted: (app, x, y) => launcher.lift(app, x, y)
            onAppDragged: (x, y) => launcher.move(x, y)
            onAppDropped: (x, y) => launcher.drop(x, y)
        }
    }

    // The carried icon, a little larger than in the grid, with a soft shadow disc.
    Item {
        visible: launcher.carried !== null
        x: launcher.carryAt.x - 40; y: launcher.carryAt.y - 52; width: 80; height: 80; z: 10
        Rectangle { anchors.centerIn: parent; width: 84; height: 84; radius: 42; color: Theme.alpha("#000000", .22) }
        AppIcon { anchors.centerIn: parent; width: 68; height: 68; app: launcher.carried }
    }
    // The bars stay still in every form; only the launcher content moves.
    PhoneStatus { anchors.top: parent.top; width: parent.width; height: PhoneState.statusFor(launcher.screenObj); output: launcher.screenObj }
    TabletBar {
        // The same place as the bar in the navigation window, so the two never jump when the launcher opens.
        visible: launcher.tablet
        y: parent.height - PhoneState.tabletNavHeight; width: parent.width; height: 88
        screenObj: launcher.screenObj; keys: !!Hub.prefs.phoneButtons
        onBack: Hub.close(); onHome: { if (launcher.screenObj) Hub.targetScreen = launcher.screenObj; PhoneState.goHome(); }
        onRecents: PhoneState.showRecents(launcher.screenObj, null)
    }
    PhoneNavigation { visible: !launcher.tablet; anchors.bottom: parent.bottom; width: parent.width; height: implicitHeight; output: launcher.screenObj }
}
