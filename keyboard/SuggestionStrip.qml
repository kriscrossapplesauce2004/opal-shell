pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

// Gboard-style top bar: tools launcher, 3 hairline suggestion slots (or undo/paste pill), quick cursor, and hide.
Item {
    id: strip
    required property var keyboard
    property var engine: null
    implicitHeight: 42
    readonly property var toolsButton: tools
    readonly property var chips: keyboard.suggestionChips
    readonly property bool hasUndo: !keyboard.privateInput && keyboard.undoOriginal !== ""
    readonly property bool hasSmartClip: !keyboard.privateInput && !hasUndo && !keyboard.terminalMode && keyboard.smartClipText !== "" && keyboard.suggestions.currentPrefix === ""
    RowLayout {
        anchors.fill: parent; anchors.leftMargin: 4; anchors.rightMargin: 4; spacing: 4
        Key { id: tools; keyboard: strip.keyboard; round: true; icon: true; label: "grid_view"; value: "__tools"; description: "Tools"; Layout.preferredWidth: 42; Layout.fillHeight: true; toggled: strip.keyboard.panel === "menu" }

        // One-tap Backspace undo pill shown right after an automatic typo replacement.
        Rectangle {
            id: undoPill
            objectName: "undoChip"
            visible: strip.hasUndo
            Layout.preferredHeight: 32
            Layout.preferredWidth: Math.min(136, undoRow.implicitWidth + 20)
            radius: 16
            color: strip.keyboard.tertiaryContainer
            Accessible.role: Accessible.Button
            Accessible.name: "Restore " + strip.keyboard.undoOriginal
            Accessible.onPressAction: strip.keyboard.revertAutocorrect()
            Row {
                id: undoRow
                anchors.centerIn: parent; spacing: 4
                Glyph { name: "undo"; font.pixelSize: 16; color: strip.keyboard.tertiaryContainerInk; anchors.verticalCenter: parent.verticalCenter }
                Text { text: strip.keyboard.undoOriginal; font.family: strip.keyboard.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold; color: strip.keyboard.tertiaryContainerInk; anchors.verticalCenter: parent.verticalCenter }
            }
            TapHandler { onTapped: strip.keyboard.revertAutocorrect() }
        }

        // Quiet Gboard clipboard pill shown when text was copied and no word is half-typed.
        Rectangle {
            id: clipPill
            objectName: "smartClipChip"
            visible: strip.hasSmartClip
            Layout.fillWidth: true
            Layout.preferredHeight: 34
            radius: 17
            color: strip.keyboard.primaryContainer
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 6; spacing: 6
                Glyph { name: "content_paste"; font.pixelSize: 16; color: strip.keyboard.primaryContainerInk }
                Text {
                    Layout.fillWidth: true
                    text: strip.keyboard.smartClipText
                    elide: Text.ElideRight; maximumLineCount: 1
                    font.family: strip.keyboard.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: strip.keyboard.primaryContainerInk
                    TapHandler { onTapped: strip.keyboard.pasteSmartClip() }
                }
                Rectangle {
                    Layout.preferredWidth: 24; Layout.preferredHeight: 24; radius: 12
                    color: "transparent"
                    Glyph { anchors.centerIn: parent; name: "close"; font.pixelSize: 15; color: strip.keyboard.primaryContainerInk }
                    TapHandler { onTapped: strip.keyboard.dismissSmartClip() }
                }
            }
        }

        Row {
            id: chipRow
            visible: !strip.hasSmartClip
            Layout.fillWidth: true; Layout.fillHeight: true
            spacing: 0
            readonly property real chipWidth: Math.max(48, width / Math.max(1, strip.chips.length))
            Repeater {
                model: strip.chips
                Item {
                    id: chip
                    required property var modelData
                    required property int index
                    readonly property bool primaryChip: strip.keyboard.terminalMode ? modelData.action === "__ctrlc" : strip.chips.length >= 3 ? index === 1 : index === 0
                    readonly property bool willAutoCorrect: primaryChip && !strip.keyboard.terminalMode && strip.keyboard.suggestions.autoCorrectReady
                    readonly property bool selected: strip.keyboard.suggestionFocus === index && strip.keyboard.controllerActive
                    objectName: "suggestion-" + index
                    width: chipRow.chipWidth; height: chipRow.height
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.label
                    Accessible.onPressAction: strip.keyboard.chipAction(modelData.action)

                    // Subtle 1 px vertical Gboard divider between suggestion slots.
                    Rectangle {
                        visible: chip.index > 0 && !chip.selected && !chip.willAutoCorrect
                        x: 0; anchors.verticalCenter: parent.verticalCenter
                        width: 1; height: 16
                        color: strip.keyboard.outlineColor
                    }
                    Rectangle {
                        anchors.fill: parent; anchors.margins: 4
                        radius: height / 2
                        color: chip.selected ? strip.keyboard.primary : (chip.willAutoCorrect || (strip.keyboard.terminalMode && chip.primaryChip)) ? strip.keyboard.secondaryContainer : chipTap.pressed ? strip.keyboard.alpha(strip.keyboard.foreground, 0.08) : "transparent"
                    }
                    Row {
                        anchors.centerIn: parent; spacing: 6
                        Rectangle {
                            visible: strip.keyboard.controllerActive && (chip.index === 0 || chip.index === strip.chips.length - 1) && strip.chips.length > 1
                            width: 32; height: 20; radius: 6; anchors.verticalCenter: parent.verticalCenter
                            color: strip.keyboard.keyColor
                            Text { anchors.centerIn: parent; text: chip.index === 0 ? "LB" : "RB"; font.pixelSize: 10; font.weight: Font.Bold; color: strip.keyboard.foreground }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, chip.width - 18)
                            text: chip.modelData.label
                            elide: Text.ElideRight
                            color: chip.selected ? strip.keyboard.primaryInk : chip.willAutoCorrect ? strip.keyboard.primary : chip.primaryChip ? strip.keyboard.foreground : strip.keyboard.secondaryText
                            font.family: strip.keyboard.fontFamily
                            font.pixelSize: strip.keyboard.controllerActive ? 17 : 15
                            font.weight: chip.primaryChip ? Font.DemiBold : Font.Normal
                        }
                    }
                    TapHandler { id: chipTap; onTapped: strip.keyboard.chipAction(chip.modelData.action) }
                }
            }
        }

        Key {
            visible: !strip.keyboard.privateInput && !strip.keyboard.shortLayout
            keyboard: strip.keyboard; round: true; toolbar: true; icon: true
            label: "open_with"; value: "__edit"; description: "Cursor and selection"
            toggled: strip.keyboard.panel === "edit"
            Layout.preferredWidth: visible ? 38 : 0; Layout.fillHeight: true
        }
        Key { keyboard: strip.keyboard; round: true; toolbar: true; icon: true; label: "keyboard_hide"; value: "__hide"; description: "Hide keyboard"; Layout.preferredWidth: 46; Layout.fillHeight: true }
    }
}
