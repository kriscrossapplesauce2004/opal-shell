import QtQuick
import Quickshell

// A console home cover. Portrait at rest; focused, it grows into a wide card with the game's header art. A group (Minecraft) shows its size.
Item {
    id: cover
    // {id, title, source, cover, hero, header, logo, icon, group?, count?}
    property var entry: null
    property bool running: false
    property string kicker: ""
    property real portraitWidth: 117
    property real wideWidth: 372
    // Set by ControllerFocus on the focused delegate.
    property bool controllerFocused: false
    // Only the controller grows a cover; growing under a hovering pointer would move the row under it.
    readonly property bool wide: controllerFocused && wideArt !== ""
    signal activated()
    signal alternate()
    function controllerActivate() { activated(); }
    function controllerAlternate() { alternate(); }
    readonly property string portraitArt: entry ? entry.cover || "" : ""
    readonly property string wideArt: entry ? entry.header || entry.hero || "" : ""
    implicitWidth: wide ? wideWidth : portraitWidth
    width: implicitWidth
    Behavior on width { NumberAnimation { duration: Theme.motion(Theme.durMedium); easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.emphasized } }

    Rectangle { anchors.fill: parent; radius: Theme.shapeLg; color: Theme.level(3) }
    RoundedImage {
        id: portraitImage
        anchors.fill: parent; radius: Theme.shapeLg
        source: cover.portraitArt; decodeSize: Qt.size(300, 450)
        opacity: cover.wide && wideImage.ready ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: Theme.motion(Theme.durShort) } }
    }
    RoundedImage {
        id: wideImage
        anchors.fill: parent; radius: Theme.shapeLg
        source: cover.wide ? cover.wideArt : ""; decodeSize: Qt.size(920, 430)
        opacity: cover.wide ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.motion(Theme.durShort) } }
    }
    Rectangle {
        anchors.fill: parent; radius: Theme.shapeLg; visible: cover.wide
        gradient: Gradient { GradientStop { position: .3; color: "transparent" } GradientStop { position: 1; color: Theme.alpha("#000000", .8) } }
    }
    Column {
        visible: cover.wide
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 }
        spacing: 2
        MText { visible: cover.kicker !== ""; text: cover.kicker.toUpperCase(); role: "labelS"; font.letterSpacing: 1.4; font.weight: Font.Bold; color: Theme.primary }
        MText { width: parent.width; text: cover.entry ? cover.entry.title : ""; role: "title"; font.pixelSize: 20; color: "#ffffff" }
    }
    // Art for a title without any.
    GeneratedArt { anchors.fill: parent; radius: Theme.shapeLg; visible: !portraitImage.ready && !(cover.wide && wideImage.ready); entry: cover.entry }
    // A group has no logo in its art, so its name sits over a fade.
    Rectangle {
        visible: !cover.wide && portraitImage.ready && !!cover.entry && !!cover.entry.group
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: parent.height * .5; radius: Theme.shapeLg
        gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: Theme.alpha("#000000", .78) } }
        Column {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 10 }
            spacing: 2
            MText { width: parent.width; text: cover.entry ? cover.entry.title : ""; role: "title"; font.weight: Font.Bold; color: "#ffffff"; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 10 }
            MText { text: cover.entry && cover.entry.count ? cover.entry.count + " instances" : ""; role: "labelS"; color: Theme.alpha("#ffffff", .8) }
        }
    }
    Rectangle {
        visible: cover.running
        anchors { top: parent.top; left: parent.left; margins: 10 }
        width: runningLabel.implicitWidth + 20; height: 24; radius: 12; color: Theme.primary
        MText { id: runningLabel; anchors.centerIn: parent; text: "Running"; role: "labelS"; font.weight: Font.Bold; color: Theme.onPrimary }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: e => { if (e && e.button === Qt.RightButton) cover.alternate(); else cover.activated(); }
    }
    Accessible.role: Accessible.Button
    Accessible.name: entry ? entry.title : ""
}
