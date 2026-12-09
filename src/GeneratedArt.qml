import QtQuick
import Quickshell

// Art for a title without any: a scalloped badge with its icon, and the title below. One layout, so covers line up.
Rectangle {
    id: art
    property var entry: null
    // Show the title. The game page sets it to false and shows the title itself.
    property bool showTitle: true
    readonly property int tint: entry ? Math.abs(entry.title.split("").reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 7)) % 3 : 0
    readonly property color ink: [Theme.onContainer, Theme.onSecondaryContainer, Theme.onTertiaryContainer][tint]
    readonly property string iconSource: entry && entry.icon ? (entry.icon.startsWith("file:") ? entry.icon : Quickshell.iconPath(entry.icon, true)) : ""
    color: [Theme.primaryContainer, Theme.secondaryContainer, Theme.tertiaryContainer][tint]
    Item {
        id: badge
        width: Math.min(art.width * .62, art.height * .62); height: width
        anchors.horizontalCenter: art.showTitle ? parent.horizontalCenter : undefined
        anchors.right: art.showTitle ? undefined : parent.right
        anchors.rightMargin: art.showTitle ? 0 : Math.min(72, art.width * .04)
        y: art.showTitle ? art.height * .32 - height / 2 : (art.height - height) / 2
        Flower { anchors.fill: parent; lobes: 8; depth: .12; fill: Theme.alpha(art.ink, .14) }
        Glyph { anchors.centerIn: parent; visible: icon.status !== Image.Ready; name: art.entry && art.entry.group ? "deployed_code" : "sports_esports"; font.pixelSize: badge.width * .36; font.variableAxes: ({"FILL": 1}); renderType: Text.NativeRendering; color: Theme.alpha(art.ink, .62) }
        Image { id: icon; anchors.centerIn: parent; width: badge.width * .56; height: width; source: art.iconSource; sourceSize: Qt.size(192, 192); asynchronous: true; fillMode: Image.PreserveAspectFit }
    }
    MText {
        visible: art.showTitle
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Math.max(10, art.width * .08) }
        height: art.height * .4
        text: art.entry ? art.entry.title : ""
        role: "headline"; color: art.ink; wrapMode: Text.WordWrap; maximumLineCount: 3; verticalAlignment: Text.AlignBottom
        font.pixelSize: Math.max(13, Math.min(27, art.width * .135)); font.weight: Font.Bold; lineHeight: 1.04
        // A long word shrinks and never breaks.
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 11
    }
}
