import QtQuick
import QtQuick.Effects
import QtQuick.Layouts

// One on-screen display. Levels get a slider and states get a sentence; both use one shape and one place.
Surface {
    id: osd
    property var card: OsdState.card
    // Test views keep a card open without a running OSD.
    property bool held: false
    readonly property bool hasLevel: card.level >= 0
    readonly property bool live: card === OsdState.card
    readonly property bool isVolume: live && Hub.osdKind === "volume"
    property real reveal: 0
    implicitWidth: hasLevel ? 344 : Math.min(344, Math.max(216, Math.max(titleLine.implicitWidth, detailLine.implicitWidth) + 88))
    implicitHeight: 64
    radius: height / 2
    kind: "bars"; level: 3; elevated: true; translucency: Math.max(.86, Hub.prefs.glass)
    border.width: Theme.edges && !Theme.solid("bars") ? 1 : 0; border.color: Theme.glassEdge
    Component.onCompleted: reveal = Qt.binding(() => Hub.osd !== "" || osd.held ? 1 : 0)
    Component.onDestruction: Hub.osdHovered = false
    HoverHandler { onHoveredChanged: Hub.osdHovered = hovered }
    WheelHandler {
        enabled: osd.isVolume
        onWheel: event => Hub.audioScroll(event.angleDelta.y > 0 ? 1 : -1, Hub.osdScreen)
    }
    opacity: reveal
    scale: .94 + .06 * reveal
    transform: Translate { y: (1 - osd.reveal) * 10 }
    Behavior on reveal { NumberAnimation { duration: Theme.motion(osd.reveal < .5 ? 240 : 180); easing.type: Easing.BezierSpline; easing.bezierCurve: osd.reveal < .5 ? Theme.emphasizedDecelerate : Theme.emphasizedAccelerate } }
    Behavior on implicitWidth { NumberAnimation { duration: Theme.motion(Theme.durMedium); easing.type: Easing.OutCubic } }
    // The value glides between key presses and follows the pointer exactly during a drag.
    property real shownLevel: Math.max(0, card.level)
    Behavior on shownLevel { enabled: !slider.pressed; NumberAnimation { duration: Theme.motion(Theme.durShort); easing.type: Easing.OutCubic } }

    // Volume has a real mute button. The other icons only say what the card is about.
    MButton {
        id: muteButton
        visible: osd.isVolume
        x: 10; anchors.verticalCenter: parent.verticalCenter
        icon: osd.card.icon
        filled: osd.card.on; morph: true; checked: osd.card.on
        implicitWidth: 44; implicitHeight: 44
        tooltip: osd.card.on ? "Unmute" : "Mute"
        onClicked: { Hub.command({action: "mute"}); Hub.showVolumeOsd(); }
    }
    Rectangle {
        id: badge
        visible: !muteButton.visible
        x: 10; anchors.verticalCenter: parent.verticalCenter
        width: 44; height: 44; radius: 22
        color: osd.card.on ? Theme.primary : "transparent"
        Behavior on color { ColorAnimation { duration: Theme.motion(Theme.durShort) } }
        Glyph { anchors.centerIn: parent; visible: !artFrame.visible; name: osd.card.icon; font.pixelSize: 22; color: osd.card.on ? Theme.onPrimary : Theme.text }
        Item {
            id: artFrame
            anchors.fill: parent
            visible: art.status === Image.Ready
            Image {
                id: art
                anchors.fill: parent
                source: osd.card.art || ""
                fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize: Qt.size(88, 88)
                layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software
                layer.effect: MultiEffect { maskEnabled: true; maskSource: artMask; maskThresholdMin: .5; maskSpreadAtMin: 1 }
            }
            Rectangle { id: artMask; anchors.fill: parent; radius: 12; visible: false; layer.enabled: true }
        }
    }

    // A level: the name and value above the slider that Quick Settings also uses.
    ColumnLayout {
        visible: osd.hasLevel
        anchors { fill: parent; leftMargin: 64; rightMargin: 22; topMargin: 10; bottomMargin: 9 }
        spacing: 0
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            MText { Layout.fillWidth: true; text: osd.card.title; role: "label"; font.pixelSize: 13 }
            MText { text: osd.card.detail; role: "label"; font.pixelSize: 13; font.features: {"tnum": 1}; color: Theme.subtext }
        }
        ExpressiveSlider {
            id: slider
            Layout.fillWidth: true; Layout.preferredHeight: 24; compact: true
            trackHeight: 12; showIcon: false; wheelEnabled: false
            activeColor: osd.card.on ? Theme.subtext : Theme.primary
            inactiveColor: Theme.secondaryContainer
            value: osd.shownLevel
            Accessible.name: osd.card.title
            onMoved: if (osd.live) OsdState.setLevel(Hub.osdKind, value)
        }
    }

    // A state: what it is, and how it is now.
    Column {
        id: stateText
        visible: !osd.hasLevel
        x: 64; width: Math.min(osd.width - x - 24, Math.max(titleLine.implicitWidth, detailLine.implicitWidth))
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1
        MText { id: titleLine; width: parent.width; text: osd.card.title; role: "label"; font.pixelSize: 14 }
        MText { id: detailLine; width: parent.width; visible: text !== ""; text: osd.card.detail; role: "label"; font.pixelSize: 12; font.weight: Font.Normal; color: Theme.subtext }
    }
}
