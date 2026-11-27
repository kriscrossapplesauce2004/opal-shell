pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

// Live Gboard resize overlay drawn over the visible keys: drag top edge for height, bottom edge for lift.
Item {
    id: panel
    objectName: "resizeOverlay"
    required property var keyboard
    Accessible.role: Accessible.Pane
    Accessible.name: "Resize keyboard"

    Rectangle {
        anchors.fill: parent
        radius: 16
        color: panel.keyboard.alpha(panel.keyboard.primary, 0.10)
        border.width: 2
        border.color: panel.keyboard.primary
    }

    // Top edge drag handle adjusts key height scale live.
    Item {
        id: topHandle
        objectName: "resizeTopHandle"
        width: 156; height: 28
        anchors.top: parent.top; anchors.topMargin: -6
        anchors.horizontalCenter: parent.horizontalCenter
        Accessible.role: Accessible.Slider
        Accessible.name: "Drag to resize keyboard height"
        Rectangle {
            anchors.centerIn: parent
            width: 52; height: 6; radius: 3
            color: panel.keyboard.primary
        }
        DragHandler {
            target: null
            property real startScale: 1
            onActiveChanged: if (active) startScale = panel.keyboard.heightScale
            onActiveTranslationChanged: if (active) panel.keyboard.setHeightScale(startScale - activeTranslation.y / 210)
        }
    }

    // Side drag handle adjusts keyboard width scale on wide or one-handed decks.
    Item {
        id: sideHandle
        objectName: "resizeSideHandle"
        width: 24; height: 96
        anchors.right: parent.right; anchors.rightMargin: -4
        anchors.verticalCenter: parent.verticalCenter
        Accessible.role: Accessible.Slider
        Accessible.name: "Drag to adjust keyboard width"
        Rectangle {
            anchors.centerIn: parent
            width: 5; height: 42; radius: 2.5
            color: panel.keyboard.primary
        }
        DragHandler {
            target: null
            property real startWidthScale: 1
            onActiveChanged: if (active) startWidthScale = panel.keyboard.widthScale
            onActiveTranslationChanged: if (active) panel.keyboard.setWidthScale(startWidthScale + activeTranslation.x / Math.max(240, panel.width * 0.5))
        }
    }

    // Center floating pill: readout, height slider, reset, and Done.
    Rectangle {
        width: Math.min(parent.width - 20, 356)
        height: 112
        radius: 24
        anchors.centerIn: parent
        color: panel.keyboard.deckSurfaceColor
        border.width: 1
        border.color: panel.keyboard.outlineColor

        ColumnLayout {
            anchors.fill: parent; anchors.margins: 10; spacing: 6
            RowLayout {
                Layout.fillWidth: true; spacing: 6
                Text {
                    Layout.fillWidth: true
                    text: "Size " + Math.round(panel.keyboard.heightScale * 100) + "%" + (panel.keyboard.bottomOffset > 0 ? " · +" + Math.round(panel.keyboard.bottomOffset) + " px lift" : "")
                    font.family: panel.keyboard.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: panel.keyboard.foreground
                    elide: Text.ElideRight
                }
                Key {
                    keyboard: panel.keyboard
                    label: "Reset"; value: "__resize-reset"; description: "Reset keyboard size"
                    special: true; pill: true
                    Layout.preferredWidth: 68; Layout.preferredHeight: 34
                }
                Key {
                    keyboard: panel.keyboard
                    glyph: "check"; label: "Done"; value: "__keys"; description: "Finish resizing"
                    accent: true; pill: true
                    Layout.preferredWidth: 82; Layout.preferredHeight: 34
                }
            }
            Item {
                id: slider
                objectName: "resizeSlider"
                Layout.fillWidth: true; Layout.preferredHeight: 36
                Accessible.role: Accessible.Slider
                Accessible.name: "Key height"
                readonly property real position: Math.max(0, Math.min(1, (panel.keyboard.heightScale - 0.70) / 0.65))
                function setFrom(x) {
                    panel.keyboard.setHeightScale(0.70 + Math.max(0, Math.min(1, (x - 16) / Math.max(1, width - 32))) * 0.65);
                }
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 12; radius: 6; color: panel.keyboard.specialColor }
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 16 + slider.position * Math.max(0, parent.width - 32); height: 12; radius: 6; color: panel.keyboard.primary }
                Rectangle { anchors.verticalCenter: parent.verticalCenter; x: slider.position * Math.max(0, parent.width - 32); width: 32; height: 32; radius: 16; color: panel.keyboard.primary; border.width: 3; border.color: panel.keyboard.deckSurfaceColor }
                MultiPointTouchArea {
                    anchors.fill: parent; minimumTouchPoints: 1; maximumTouchPoints: 1; mouseEnabled: true
                    onPressed: points => slider.setFrom(points[0].x)
                    onUpdated: points => slider.setFrom(points[0].x)
                }
            }
        }
    }

    // Bottom edge drag handle lifts or lowers the keyboard off the bottom bezel.
    Item {
        id: bottomHandle
        objectName: "resizeBottomHandle"
        width: 156; height: 28
        anchors.bottom: parent.bottom; anchors.bottomMargin: -4
        anchors.horizontalCenter: parent.horizontalCenter
        Accessible.role: Accessible.Slider
        Accessible.name: "Drag to lift keyboard from bottom edge"
        Rectangle {
            anchors.centerIn: parent
            width: 52; height: 6; radius: 3
            color: panel.keyboard.primary
        }
        DragHandler {
            target: null
            property real startOffset: 0
            onActiveChanged: if (active) startOffset = panel.keyboard.bottomOffset
            onActiveTranslationChanged: if (active) panel.keyboard.setBottomOffset(startOffset - activeTranslation.y)
        }
    }
}
