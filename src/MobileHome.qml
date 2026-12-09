import QtQuick
import QtQuick.Layouts
// Phone and tablet home stage. The home has no drawer of its own: a swipe up sends the finger position to the touch launcher in the overlay.
Item {
    id:mobile
    property bool embedded:false
    property var screenObj:null
    readonly property bool recents:Hub.mobileTab==="recent"&&!embedded
    function openDrawer(search) {Hub.openDrawer(screenObj,search);}

    // The overlay copy shows recents over an app, so it paints the wallpaper itself.
    PhoneBackdrop {
        anchors.fill:parent
        visible:!mobile.embedded&&PhoneState.appInFront
        soft:0
    }
    Loader {
        id:homeLayer
        asynchronous:true
        anchors.fill:parent
        active:mobile.embedded
        visible:active
        sourceComponent:PhoneHome {}
    }
    Connections {
        target:homeLayer.item
        function onDragProgress(value) {Hub.dragDrawer(value,mobile.screenObj);}
        function onDragFinished(open, velocityY) {Hub.releaseDrawer(open,velocityY);}
        function onOpenDrawer(search) {mobile.openDrawer(search);}
    }
    // Recents slide up from below and settle with a small scale.
    PhoneRecents {
        anchors.fill:parent
        visible:opacity>0
        opacity:mobile.recents ? 1 : 0
        scale:mobile.recents ? 1 : .92
        Behavior on opacity {NumberAnimation {duration:Theme.motion(260)}}
        Behavior on scale {NumberAnimation {duration:Theme.motion(360);easing.type:Easing.BezierSpline;easing.bezierCurve:Theme.emphasizedDecelerate}}
    }
}
