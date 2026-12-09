import QtQuick
import Quickshell
import Quickshell.Wayland

Scope {
    id:shadeScope
    readonly property bool opened:Hub.page==="controls"||Hub.page==="notifications"||Hub.page==="clock"
    property bool presentCard:false
    // Quick settings is built once after startup and kept, so each shade open is a show. Hidden, the window takes no focus.
    property bool warmed:false
    Timer {interval:2500;running:Hub.preferencesLoaded&&Hub.prefs.onboarded===true;onTriggered:shadeScope.warmed=true}
    property int openedWorkspace:0
    property string openedMonitor:""
    Connections {
        target:Hub
        function onStatusChanged() {
            if(shadeScope.opened&&Hub.status.hypr&&
               (Hub.status.workspace!==shadeScope.openedWorkspace||
                (Hub.status.activeMonitor||"")!==shadeScope.openedMonitor))
                Hub.close();
        }
    }
    function showCard() {
        openedWorkspace=Hub.status.workspace;
        openedMonitor=Hub.status.activeMonitor||"";
        presentCard=true;
        if(Hub.shadeDrag)shadeCard.reveal=Hub.shadeDrag.progress;
        Qt.callLater(()=>{
            if(opened){
                if(!Hub.shadeDrag)shadeCard.open();
                const it=shadeContent.item;
                if(it&&typeof it.reopen==="function")it.reopen();
            }
        });
    }
    function hideCard() {
        if(presentCard&&!Hub.shadeDrag)shadeCard.close();
    }
    Connections {
        target:Hub
        function onShadeDragChanged() {
            if(Hub.shadeDrag){
                shadeCard.stopAnimations();
                if(!shadeScope.presentCard){
                    shadeScope.openedWorkspace=Hub.status.workspace;
                    shadeScope.openedMonitor=Hub.status.activeMonitor||"";
                    shadeScope.presentCard=true;
                }
                shadeCard.reveal=Hub.shadeDrag.progress;
            } else {
                const speed=Hub.shadeSettleSpeed;
                if(shadeScope.opened){
                    const dist=Math.max(0,1-shadeCard.reveal);
                    shadeCard.enterMs=speed>200 ? Math.round(Math.max(140,Math.min(380,dist*shadeCard.height/speed*1000))) : 380;
                    shadeCard.open();
                } else if(shadeScope.presentCard){
                    const dist=Math.max(0,shadeCard.reveal);
                    shadeCard.exitMs=speed>200 ? Math.round(Math.max(110,Math.min(240,dist*shadeCard.height/speed*1000))) : 200;
                    shadeCard.close();
                }
            }
        }
    }
    onOpenedChanged:{if(opened)showCard();else hideCard();}
    Component.onCompleted:if(opened)showCard()
    // Each output needs its own input surface. Otherwise a shade opened on one
    // monitor stays up when the user clicks somewhere else on another monitor.
    Variants {
        model:Quickshell.screens
        delegate:PanelWindow {
            required property var modelData
            screen:modelData
            readonly property string layoutMode:Hub.layoutFor(modelData.width,modelData.height,modelData.name)
            readonly property int barHeight:layoutMode==="phone" ? PhoneState.statusFor(modelData) : 0
            visible:shadeScope.presentCard&&modelData!==shade.screen
            anchors {top:true;bottom:true;left:true;right:true}
            exclusionMode:ExclusionMode.Ignore
            // Overlay layer: a fullscreen app covers the Top layer, so a card there opens unseen.
            WlrLayershell.layer:WlrLayer.Overlay
            WlrLayershell.namespace:"opal-shade-dismiss"
            WlrLayershell.keyboardFocus:WlrKeyboardFocus.None
            color:"transparent"
            // Do not own pointer input over the status bar.
            mask:Region {
                Region {x:0;y:0;width:modelData.width;height:modelData.height}
                Region {intersection:Intersection.Subtract;x:0;y:0;width:modelData.width;height:barHeight}
                // The shelf stays clickable under this click-away surface.
                Region {intersection:Intersection.Subtract;x:0;y:modelData.height-64;width:modelData.width;height:layoutMode==="desktop" ? 64 : 0}
            }
            MouseArea {anchors.fill:parent;acceptedButtons:Qt.AllButtons;onPressed:Hub.close()}
        }
    }
    PanelWindow {
        id:shade
        screen:Hub.targetScreen||Quickshell.screens[0]
        readonly property string layoutMode:Hub.layoutFor(screen ? screen.width : 1920,screen ? screen.height : 1080,screen ? screen.name : "")
        readonly property bool phone:layoutMode==="phone"&&(screen ? screen.width<680 : true)
        readonly property int barHeight:layoutMode==="phone" ? PhoneState.statusFor(screen) : 0
        // A tablet drops the card from the top right under the status bar, like an Android tablet; it never runs under the dock.
        readonly property bool tablet:layoutMode==="phone"&&!phone
        visible:shadeScope.presentCard
        anchors {top:true;bottom:true;left:true;right:true}
        exclusionMode:ExclusionMode.Ignore
        // Overlay layer: a fullscreen app covers the Top layer, so a card there opens unseen.
        WlrLayershell.layer:WlrLayer.Overlay
        // The shade rule enables blur with ignore_alpha, so only painted
        // card pixels blur; the transparent click-away area stays clear.
        WlrLayershell.namespace:"opal-shade"
        WlrLayershell.keyboardFocus:shadeScope.opened&&!Hub.shadeDrag ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
        color:"transparent"
        readonly property bool dragOpening:!!Hub.shadeDrag&&Hub.shadeDrag.active&&!Hub.shadeDrag.dismissing
        // Keep input transparent during an opening pull-down so the bar or home keeps its drag grab.
        mask:Region {
            Region {x:0;y:0;width:shade.dragOpening ? 0 : shade.width;height:shade.dragOpening ? 0 : shade.height}
            Region {intersection:Intersection.Subtract;x:0;y:0;width:shade.width;height:shade.barHeight}
            // The shelf stays clickable; the desktop card sits 72 px above the bottom edge.
            Region {intersection:Intersection.Subtract;x:0;y:shade.height-64;width:shade.width;height:shade.layoutMode==="desktop" ? 64 : 0}
        }
        // One input surface owns both the card and its outside-click area.
        // Do not mask this window to the card: that sends outside clicks to
        // applications without ever notifying us.
        Item {
            anchors.fill:parent
            focus:true
            Keys.priority:Keys.AfterItem
            // The shade owns keyboard focus, so printable input aimed at the
            // app below would otherwise leave a forgotten shade on screen.
            // Let controls consume their own input first, and only dismiss
            // unhandled typing when the pointer has left the card.
            Keys.onPressed:event=>{
                const plainText=event.text!==""&&!(event.modifiers&(Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier));
                if(plainText&&!cardHover.hovered){Hub.close();event.accepted=true;}
            }
            MouseArea {anchors.fill:parent;acceptedButtons:Qt.AllButtons;onPressed:Hub.close()}
            Surface {
            id:shadeCard
            readonly property real fit:shadeContent.item&&shadeContent.item.fitHeight>0 ? shadeContent.item.fitHeight : 460
            // On a desktop the notification pill and the clock pill open their own cards; phones and tablets keep one merged shade.
            readonly property string card:shade.layoutMode==="phone" ? "controls" : Hub.page==="notifications" ? "notifications" : Hub.page==="clock" ? "clock" : "controls"
            property bool pageSwitching:false
            onCardChanged:{pageSwitching=true;Qt.callLater(()=>pageSwitching=false);}
            width:shade.phone ? shade.width : Math.min(shade.tablet ? 420 : card==="notifications" ? 420 : card==="clock" ? 400 : 412,shade.width-36)
            height:shade.phone ? shade.height : shade.tablet ? Math.min(fit,shade.height-shade.barHeight-PhoneState.tabletNavHeight-16) : Math.min(fit,shade.height-92)
            Behavior on height {enabled:shadeCard.reveal>0.99&&!shade.phone&&shadeContent.status===Loader.Ready&&!shadeCard.pageSwitching;NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
            x:shade.phone ? 0 : shade.width-width-(shade.tablet ? 12 : 18)
            y:shade.phone ? 0 : shade.tablet ? shade.barHeight+6 : shade.height-height-72
            radius:shade.phone ? 0 : 32;kind:"shade";translucency:shade.phone ? Hub.prefs.glass : Math.min(.55,Hub.prefs.glass)
            HoverHandler {id:cardHover}
            // Blank space inside the card must not reach the dismiss area.
            MouseArea {anchors.fill:parent;acceptedButtons:Qt.AllButtons}
            property bool dismissDragging:false
            DragHandler {
                id:dismissDrag
                enabled:shadeScope.opened&&!(Hub.shadeDrag&&!Hub.shadeDrag.dismissing)
                target:null;xAxis.enabled:false;yAxis.enabled:true;dragThreshold:14
                grabPermissions:PointerHandler.TakeOverForbidden
                property real startSceneY:0
                readonly property real span:shade.phone||shade.tablet ? Math.max(220,shade.height*.45) : Math.max(180,Math.min(280,shadeCard.height*.55))
                function dragProgress() {
                    const dy=shade.phone||shade.tablet ? Math.max(0,startSceneY-centroid.scenePosition.y) : Math.max(0,centroid.scenePosition.y-startSceneY);
                    return Math.max(0,Math.min(1,1-dy/span));
                }
                onActiveChanged:{
                    if(active){
                        startSceneY=centroid.scenePosition.y;
                        shadeCard.dismissDragging=true;
                        Hub.beginShadeDrag(Hub.page,shade.screen,1,true);
                    } else if(shadeCard.dismissDragging){
                        shadeCard.dismissDragging=false;
                        const p=dragProgress();
                        const vy=centroid.velocity.y;
                        const keepOpen=shade.phone||shade.tablet ? (vy>250 ? true : (p>0.72&&vy>=-500)) : (vy<-250 ? true : (p>0.72&&vy<=500));
                        Hub.endShadeDrag(keepOpen,vy);
                    }
                }
                onTranslationChanged:if(active&&shadeCard.dismissDragging)Hub.moveShadeDrag(dragProgress())
            }
            property real reveal:0
            property int enterMs:380
            property int exitMs:200
            function stopAnimations() {
                enter.stop();
                exit.stop();
            }
            function open() {
                exit.stop();
                enter.from=reveal;
                enter.restart();
            }
            function close() {
                enter.stop();
                exit.from=reveal;
                exit.restart();
            }
            opacity:shade.phone ? Math.min(1,reveal*1.6) : shade.tablet ? Math.min(1,reveal*1.5) : reveal
            scale:shade.phone ? 1 : (shade.tablet ? .96+.04*reveal : .95+.05*reveal);transformOrigin:shade.phone ? Item.Top : shade.tablet ? Item.TopRight : Item.BottomRight
            transform:Translate {y:(shade.phone ? -Math.min(160,shade.height*.22) : shade.tablet ? -Math.min(120,shadeCard.height*.28) : (shadeCard.dismissDragging||Hub.shadeSettleSpeed>0 ? Math.min(shadeCard.height+72,180) : 32))*(1-shadeCard.reveal)}
            NumberAnimation {id:enter;target:shadeCard;property:"reveal";to:1;duration:Theme.motion(shadeCard.enterMs);easing.type:Easing.BezierSpline;easing.bezierCurve:Theme.emphasizedDecelerate;onFinished:{shadeCard.enterMs=380;Hub.shadeSettleSpeed=0;}}
            // A closed shade forgets its detail page, so the next open starts at the main sheet.
            NumberAnimation {id:exit;target:shadeCard;property:"reveal";to:0;duration:Theme.motion(shadeCard.exitMs);easing.type:Easing.BezierSpline;easing.bezierCurve:Theme.emphasizedAccelerate;onFinished:if(!shadeScope.opened){shadeScope.presentCard=false;Hub.controlDetail="";shadeCard.exitMs=200;Hub.shadeSettleSpeed=0;}}
            Loader {id:shadeContent;asynchronous:true;anchors.fill:parent;anchors.topMargin:shade.phone ? 48 : 0;anchors.bottomMargin:shade.phone ? PhoneState.navHeight : 0;active:shadeScope.presentCard||shadeScope.warmed;sourceComponent:shadeCard.card==="notifications" ? notificationCard : shadeCard.card==="clock" ? clockCard : controlsCard}
            Component {id:controlsCard;QuickSettings {}}
            Component {id:notificationCard;NotificationSheet {}}
            Component {id:clockCard;ClockCard {}}
            PhoneNavigation {visible:shade.phone;anchors.bottom:parent.bottom;width:parent.width;height:implicitHeight;output:shade.screen}
            Rectangle {visible:Hub.toast!=="";anchors.left:parent.left;anchors.right:parent.right;anchors.bottom:parent.bottom;anchors.margins:12;height:70;radius:22;color:Theme.surfaceHigh;z:5
                MText {anchors.fill:parent;anchors.margins:12;text:Hub.toast;font.pixelSize:12;wrapMode:Text.Wrap;maximumLineCount:3;verticalAlignment:Text.AlignVCenter}
                MouseArea {anchors.fill:parent;onClicked:Hub.toast=""}
            }
            Shortcut {sequence:"Escape";onActivated:Hub.close()}
            }
        }
    }
}
