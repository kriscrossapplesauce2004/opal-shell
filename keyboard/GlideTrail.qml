pragma ComponentBehavior: Bound
import QtQuick

// Scene-graph glide ribbon drawn from sampled touch points without Canvas rasterization.
Item {
    id: trail
    objectName: "glideTrail"
    required property var keyboard
    property var points: []
    visible: points.length >= 2 && !keyboard.privateInput
    z: 900
    Repeater {
        model: Math.max(0, trail.points.length - 1)
        Item {
            required property int index
            readonly property var a: trail.points[index]
            readonly property var b: trail.points[index + 1]
            readonly property real dx: b.x - a.x
            readonly property real dy: b.y - a.y
            readonly property real len: Math.hypot(dx, dy)
            readonly property real ratio: (index + 1) / Math.max(1, trail.points.length - 1)
            x: a.x
            y: a.y - thickness / 2
            width: Math.max(1, len + thickness * 0.45)
            height: thickness
            readonly property real thickness: 3 + ratio * 6
            transformOrigin: Item.Left
            rotation: Math.atan2(dy, dx) * 180 / Math.PI
            Rectangle {
                anchors.fill: parent
                radius: height / 2
                color: trail.keyboard.primary
                opacity: 0.14 + parent.ratio * 0.78
            }
        }
    }
    Rectangle {
        visible: trail.points.length >= 2
        readonly property var tip: trail.points.length > 0 ? trail.points[trail.points.length - 1] : Qt.point(0, 0)
        x: tip.x - 6
        y: tip.y - 6
        width: 12; height: 12; radius: 6
        color: trail.keyboard.primary
    }
}
