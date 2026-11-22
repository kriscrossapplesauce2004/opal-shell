import QtQuick
import Quickshell

// Library cover: art at rest and nothing else. The grid keeps the selection, so this draws its own ring.
Item {
    id: cover
    property var entry: null
    property bool selected: false
    property bool running: false
    property bool pinned: false
    signal activated()
    signal hovered()
    readonly property bool hasArt: art.ready
    readonly property bool lit: selected && ControllerNav.usingController
    Item {
        id: card
        anchors.fill: parent
        scale: cover.lit ? 1.035 : mouse.pressed ? .985 : 1
        transform: Translate { y: mouse.containsMouse && !cover.lit && !mouse.pressed ? -4 : 0; Behavior on y { NumberAnimation { duration: Theme.motion(Theme.durMedium); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.emphasized } } }
        Behavior on scale { NumberAnimation { duration: Theme.motion(Theme.durMedium); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.emphasized } }
        Rectangle { anchors.fill: parent; radius: Theme.shapeLg; color: Theme.level(2); visible: art.ready }
        RoundedImage { id: art; anchors.fill: parent; radius: Theme.shapeLg; source: cover.entry ? cover.entry.cover || "" : ""; decodeSize: Qt.size(400, 600) }
        GeneratedArt { anchors.fill: parent; radius: Theme.shapeLg; visible: !art.ready; entry: cover.entry }
        // A group has no logo in its art, so its name sits over a fade.
        Rectangle {
            visible: art.ready && !!cover.entry && !!cover.entry.group
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: parent.height * .45; radius: Theme.shapeLg
            gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: Theme.alpha("#000000", .78) } }
        }
        Column {
            visible: art.ready && !!cover.entry && !!cover.entry.group
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Math.max(10, card.width * .08) }
            spacing: 2
            MText { width: parent.width; text: cover.entry ? cover.entry.title : ""; role: "headline"; color: "#ffffff"; font.pixelSize: Math.max(13, Math.min(27, card.width * .135)); font.weight: Font.Bold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 11 }
            MText { text: cover.entry && cover.entry.count ? cover.entry.count + " instances" : ""; role: "labelS"; color: Theme.alpha("#ffffff", .8) }
        }
        Rectangle { anchors.fill: parent; radius: Theme.shapeLg; color: "transparent"; border.width: 1; border.color: Theme.outline }
        Rectangle {
            visible: cover.running
            anchors { top: parent.top; left: parent.left; margins: 10 }
            width: runningLabel.implicitWidth + 20; height: 24; radius: 12; color: Theme.primary
            MText { id: runningLabel; anchors.centerIn: parent; text: "Running"; role: "labelS"; font.weight: Font.Bold; color: Theme.onPrimary }
        }
        Rectangle {
            visible: cover.pinned
            anchors { top: parent.top; right: parent.right; margins: 10 }
            width: 24; height: 24; radius: 12; color: Theme.alpha(Theme.base, .74)
            Glyph { anchors.centerIn: parent; name: "keep"; font.pixelSize: 15; font.variableAxes: ({"FILL": 1}); renderType: Text.NativeRendering }
        }
        Rectangle {
            visible: cover.lit
            anchors.fill: parent; anchors.margins: -5; radius: Theme.shapeLg + 5
            color: "transparent"; border.width: 3; border.color: Theme.primary
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        onContainsMouseChanged: if (containsMouse) cover.hovered()
        onClicked: cover.activated()
    }
    Accessible.role: Accessible.Button
    Accessible.name: entry ? entry.title : ""
}
