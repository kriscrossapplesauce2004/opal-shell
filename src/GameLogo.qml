import QtQuick
import QtQuick.Effects
import Quickshell

// A game's logo over art. A logo that would disappear over its background draws in one solid colour.
Item {
    id: logo
    property url source
    property int horizontalAlignment: Image.AlignLeft
    // True when the logo sits on a light background, such as the fade of the light theme.
    property bool overLight: false
    readonly property bool ready: image.status === Image.Ready
    readonly property bool lost: luminance >= 0 && (overLight ? luminance > .55 : luminance < .3)
    Image {
        id: image
        anchors.fill: parent
        source: logo.source; fillMode: Image.PreserveAspectFit; sourceSize.width: 920
        horizontalAlignment: logo.horizontalAlignment; verticalAlignment: Image.AlignBottom
        asynchronous: true; smooth: true; mipmap: true
        visible: !effect.visible
    }
    MultiEffect {
        id: effect
        anchors.fill: parent; source: image
        visible: logo.lost && logo.ready && GraphicsInfo.api !== GraphicsInfo.Software
        brightness: logo.overLight ? -1 : 1; saturation: -1
    }
    // Reads the logo's main colours away from the UI thread.
    ColorQuantizer {
        id: palette
        source: logo.source; depth: 2; rescaleSize: 48
    }
    readonly property real luminance: {
        const list = palette.colors;
        if (!list || !list.length) return -1;
        let sum = 0;
        for (let i = 0; i < list.length; i++) sum += .2126 * list[i].r + .7152 * list[i].g + .0722 * list[i].b;
        return sum / list.length;
    }
}
