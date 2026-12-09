import QtQuick
import Quickshell
import "src" as Opal

// Picking an app that is already running: a desktop opens a new window, console mode and phones return to the open one.
ShellRoot {
    id: root
    property int executed: 0
    property int checksFailed: 0
    readonly property var app: ({id: "foot", name: "Foot", icon: "foot", execString: "foot", categories: [], execute: () => root.executed++})
    function check(name, ok) {
        if (ok) return;
        checksFailed++;
        console.error("ASSERTION_FAILED: " + name);
    }
    FloatingWindow {
        implicitWidth: 900; implicitHeight: 700; visible: true
        Opal.Launcher { id: launcher; anchors.fill: parent }
    }
    Timer {
        interval: 800; running: true
        onTriggered: {
            Opal.Hub.apps = [root.app];
            Opal.Hub.compositorActive = true;
            Opal.Hub.compositorWindows = [{title: "Foot", className: "foot", address: "0xa", workspace: 1, size: [800, 600]}];
            root.check("the fixture counts as running", Opal.Hub.windows.some(w => Opal.Hub.appForWindow(w) === root.app));
            launcher.open(root.app);
            launcher.open(root.app);
            root.check("desktop opens one new window per pick, got " + root.executed, root.executed === 2);
            root.executed = 0;
            launcher.consoleMode = true;
            launcher.open(root.app);
            root.check("console mode returns to the open window, got " + root.executed, root.executed === 0);
            console.log(root.checksFailed ? "LAUNCH_TEST_FAILED" : "LAUNCH_TEST_PASSED");
            console.log("OFFSCREEN_TESTS_COMPLETE");
        }
    }
}
