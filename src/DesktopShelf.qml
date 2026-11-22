import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.SystemTray

// Desktop bar. One set of parts, four containers: islands, dock, split and edge.
Item {
    id:shelf
    property var output:null
    property var panel:null
    property real panelHeight:64
    // In split style the shelf is drawn twice: "bottom" holds apps, "top" holds status.
    property string part:"bottom"
    property alias strip:tasks
    property alias leftIsland:leftFrame
    property alias rightIsland:rightGroup
    signal engaged()
    signal released()
    signal contextRequested(var item, real x, real y)
    readonly property string style:["islands","dock","split","edge"].indexOf(Hub.prefs.barStyle)>=0 ? Hub.prefs.barStyle : "islands"
    readonly property bool showApps:style!=="split"||part==="bottom"
    readonly property bool showStatus:style!=="split"||part==="top"
    readonly property bool framedParts:style==="islands"||style==="split"&&part==="top"
    readonly property color ink:Theme.text
    readonly property real rightWidth:rightGroup.width
    readonly property real islandHeight:style==="edge" ? 40 : 44
    readonly property bool startOpen:Hub.page==="launcher"&&Hub.targetScreen===output
    // In-bar OSD feedback replaces the separate popup. Workspaces have their own pill.
    readonly property bool osdHere:Hub.osd!==""&&(!Hub.osdScreen||Hub.osdScreen===output)
    function show(page) {Hub.targetScreen=output;Hub.toggle(page);}
    function apps() {Hub.targetScreen=output;Hub.openStart(false);}
    implicitHeight:64


    // Container backgrounds. Islands frame the app group only; dock and edge frame everything.
    Rectangle {
        id:leftFrame
        visible:shelf.showApps
        readonly property bool whole:shelf.style==="dock"||shelf.style==="edge"
        x:shelf.style==="edge" ? 0 : whole ? leftGroup.x-6 : leftGroup.x-4
        width:shelf.style==="edge" ? shelf.width : whole ? (shelf.showStatus ? rightGroup.x+rightGroup.width-leftGroup.x+12 : leftGroup.width+12) : leftGroup.width+8
        height:shelf.style==="edge" ? shelf.height : shelf.islandHeight+(whole ? 12 : 8)
        y:shelf.style==="edge" ? 0 : (shelf.height-height)/2
        radius:shelf.style==="edge" ? 0 : height/2
        color:shelf.style==="edge" ? Theme.level(2) : Theme.level(3)
        Behavior on x {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
        Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
        Rectangle {visible:shelf.style==="edge";width:parent.width;height:1;color:Theme.outline}
    }

    RowLayout {
        id:leftGroup
        visible:shelf.showApps
        readonly property real dockTotal:implicitWidth+(shelf.showStatus ? rightGroup.width+24 : 0)
        x:shelf.style==="dock"||shelf.style==="split" ? Math.max(18,(shelf.width-dockTotal)/2)
         : Hub.prefs.taskbarCenter ? Math.max(18,(shelf.width-width)/2-rightGroup.width/2) : (shelf.style==="edge" ? 12 : 22)
        anchors.verticalCenter:parent.verticalCenter
        height:shelf.islandHeight;spacing:6
        width:Math.min(implicitWidth,Math.max(44,shelf.width-(shelf.showStatus ? rightGroup.width : 0)-64))
        Behavior on x {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
        // Start: a filled circle whose mark turns into a rounded square while Start is open.
        Rectangle {
            id:appsButton
            Layout.preferredWidth:shelf.islandHeight;Layout.preferredHeight:shelf.islandHeight
            radius:shelf.startOpen ? Theme.shapeMd : height/2
            color:shelf.startOpen ? Theme.primary : Theme.primaryContainer
            Behavior on radius {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
            Behavior on color {ColorAnimation {duration:Theme.motion(Theme.durShort)}}
            Rectangle {anchors.fill:parent;radius:parent.radius;color:Theme.onContainer;opacity:startMouse.pressed ? .14 : startMouse.containsMouse ? .08 : 0}
            Glyph {anchors.centerIn:parent;name:"apps";font.pixelSize:22;color:shelf.startOpen ? Theme.onPrimary : Theme.onContainer}
            MouseArea {
                id:startMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor
                acceptedButtons:Qt.LeftButton|Qt.RightButton
                onClicked:e=>{if(e.button===Qt.RightButton)shelf.contextRequested(appsButton,e.x,e.y);else shelf.apps();}
            }
            Accessible.role:Accessible.Button;Accessible.name:"Start"
        }
        // Search: a quiet field inside the app group.
        Rectangle {
            id:search
            visible:shelf.width>=760
            Layout.preferredWidth:shelf.width>=1280 ? 180 : 132;Layout.preferredHeight:shelf.islandHeight
            radius:height/2
            color:Theme.level(shelf.style==="edge" ? 3 : 1)
            Rectangle {anchors.fill:parent;radius:parent.radius;color:Theme.stateLayer;opacity:searchMouse.pressed ? .12 : searchMouse.containsMouse ? .06 : 0}
            Row {
                anchors.verticalCenter:parent.verticalCenter;x:14;spacing:8
                Glyph {name:"search";font.pixelSize:19;color:Theme.subtext;anchors.verticalCenter:parent.verticalCenter}
                MText {text:"Search";role:"label";color:Theme.subtext;anchors.verticalCenter:parent.verticalCenter}
            }
            MouseArea {id:searchMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:{Hub.targetScreen=shelf.output;Hub.openSearch();}}
            Accessible.role:Accessible.Button;Accessible.name:"Search apps, windows and actions"
        }
        TaskStrip {
            id:tasks
            Layout.preferredWidth:Math.min(720,naturalWidth)
            Layout.minimumWidth:0;Layout.fillHeight:true
            // Adaptive: titles collapse to icons when the strip gets crowded.
            labels:!!Hub.prefs.taskbarLabels&&groups.length<=6;islandStyle:true;output:shelf.output;panelHeight:shelf.panelHeight
            onEngaged:shelf.engaged()
            onReleased:shelf.released()
        }
    }

    Row {
        id:rightGroup
        visible:shelf.showStatus
        x:shelf.style==="dock" ? (shelf.showApps ? leftGroup.x+leftGroup.width+18 : shelf.width-width-18)
         : shelf.width-width-(shelf.style==="edge" ? 12 : 22)
        anchors.verticalCenter:parent.verticalCenter
        spacing:shelf.framedParts ? 8 : 4;height:shelf.islandHeight

        // Workspaces: their own contextual pill. A switch shows the new workspace's apps here; a click pops the workspace card up.
        WorkspaceShelfPill {output:shelf.output;panelHeight:shelf.panelHeight;framed:shelf.framedParts;height:parent.height}
        // Submap chip: shows the active key mode, such as resize, until it resets.
        Rectangle {
            id:submapChip
            readonly property string name:String(Hub.status.submap||"")
            // Opal's own submaps (opal-switch) are plumbing, not a mode the user entered.
            visible:name!==""&&name!=="reset"&&!name.startsWith("opal-")
            implicitWidth:submapRow.implicitWidth+20;implicitHeight:parent.height
            width:implicitWidth;height:implicitHeight;radius:height/2;color:Theme.tertiaryContainer
            Row {
                id:submapRow;anchors.centerIn:parent;spacing:6
                Glyph {name:"keyboard";font.pixelSize:16;color:Theme.onTertiaryContainer;anchors.verticalCenter:parent.verticalCenter}
                MText {text:submapChip.name;role:"label";color:Theme.onTertiaryContainer;anchors.verticalCenter:parent.verticalCenter}
            }
            Accessible.role:Accessible.StaticText;Accessible.name:"Key mode "+name
        }
        // ChromeOS-style fold: one button tucks every contextual pill into a small chip and brings them back.
        readonly property bool contextual:!Activities.off&&shelf.width>=900
        readonly property int liveCount:Activities.list.length+(Notifier.inbox.length>0 ? 1 : 0)+(HomeData.attention!==null ? 1 : 0)
        Rectangle {
            id:fold
            visible:rightGroup.contextual&&(Activities.collapsed||rightGroup.liveCount>0)
            height:parent.height;radius:height/2
            width:Activities.collapsed ? foldRow.implicitWidth+20 : height
            color:shelf.framedParts ? Theme.level(3) : "transparent"
            Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
            Rectangle {anchors.fill:parent;radius:parent.radius;color:Theme.stateLayer;opacity:foldTap.pressed ? .12 : foldHover.hovered ? .06 : 0}
            Row {
                id:foldRow;anchors.centerIn:parent;spacing:6
                Glyph {name:Activities.collapsed ? "chevron_left" : "chevron_right";font.pixelSize:20;color:Theme.subtext;anchors.verticalCenter:parent.verticalCenter}
                // Folded: one dot per live thing, so nothing goes unnoticed.
                Row {visible:Activities.collapsed&&rightGroup.liveCount>0;spacing:4;anchors.verticalCenter:parent.verticalCenter
                    Repeater {model:Math.min(4,rightGroup.liveCount);Rectangle {required property int index;width:6;height:6;radius:3;color:index===0 ? Theme.primary : Theme.alpha(Theme.text,.5)}}}
            }
            HoverHandler {id:foldHover;cursorShape:Qt.PointingHandCursor}
            TapHandler {id:foldTap;onTapped:Activities.toggleCollapsed()}
            Accessible.role:Accessible.Button
            Accessible.name:Activities.collapsed ? "Show activities and notifications" : "Fold activities and notifications"
        }
        // Live activities: one segmented pill. A segment pops its card up above the Shelf; hover labels every segment.
        Item {
            id:activity
            readonly property var hint:Activities.freshChips.length ? Activities.freshChips[0] : null
            readonly property bool open:Activities.cardOpen&&Activities.cardScreen===shelf.output
            visible:rightGroup.contextual&&!Activities.collapsed&&(Activities.list.length>0||hint!==null)
            height:parent.height;width:Activities.list.length ? segments.width : hintChip.width
            ActivitySegments {
                id:segments
                visible:Activities.list.length>0
                size:parent.height;fill:shelf.framedParts ? Theme.level(3) : Theme.alpha(Theme.text,.06)
                labels:activityHover.hovered&&!Activities.calm
                selectedId:activity.open ? (Activities.focused ? Activities.focused.id : "") : ""
                onPicked:a=>{if(activity.open&&Activities.focusId===a.id){Activities.cardOpen=false;return;}Activities.focusId=a.id;if(!activity.open)Activities.toggleCard(shelf.output);}
            }
            HoverHandler {id:activityHover}
            ActivityChip {id:hintChip;visible:activity.hint!==null&&Activities.list.length===0;anchors.verticalCenter:parent.verticalCenter;height:parent.height-8
                a:activity.hint ? {kind:"neutral",icon:activity.hint.icon,short:activity.hint.label,title:activity.hint.label} : ({})
                onClicked:Activities.runChip(activity.hint)}
        }
        // Notifications: a new one grows the pill for a moment; a click pops the notification card up.
        NotificationPill {output:shelf.output;framed:shelf.framedParts;height:parent.height;visible:rightGroup.contextual&&!Activities.collapsed&&Notifier.inbox.length>0}

        // Status: tray, battery, sound and network in one pill. OSD changes show here.
        Rectangle {
            id:status
            height:parent.height;radius:height/2
            color:shelf.framedParts ? Theme.level(3) : "transparent"
            width:(shelf.osdHere ? osdRow.implicitWidth : statusRow.implicitWidth)+(shelf.framedParts ? 16 : 6)
            clip:true
            Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
            Rectangle {anchors.fill:parent;radius:parent.radius;color:Theme.stateLayer;opacity:statusMouse.pressed ? .12 : statusMouse.containsMouse ? .06 : 0}
            MouseArea {id:statusMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:shelf.show("controls")
                onWheel:e=>{const d=e.angleDelta.y||e.pixelDelta.y;if(d)Hub.audioScroll(d>0 ? 1 : -1,shelf.output);}
            }
            Row {
                id:statusRow;anchors.verticalCenter:parent.verticalCenter;x:shelf.framedParts ? 10 : 3;spacing:10
                opacity:shelf.osdHere ? 0 : 1;visible:opacity>0
                Behavior on opacity {NumberAnimation {duration:Theme.motion(Theme.durShort)}}
                Repeater {
                    id:tray;model:shelf.width>=1100 ? SystemTray.items : null
                    Item {
                        required property var modelData
                        width:20;height:30;anchors.verticalCenter:parent.verticalCenter
                        Image {anchors.centerIn:parent;width:18;height:18;source:modelData.icon}
                        MouseArea {
                            anchors.fill:parent;acceptedButtons:Qt.LeftButton|Qt.RightButton
                            onClicked:event=>{
                                if(event.button===Qt.RightButton&&modelData.hasMenu&&shelf.panel){
                                    const point=mapToItem(null,width/2,0);
                                    modelData.display(shelf.panel,point.x,point.y);
                                } else modelData.activate();
                            }
                        }
                    }
                }
                Rectangle {visible:tray.count>0;width:1;height:18;color:Theme.outline;anchors.verticalCenter:parent.verticalCenter}
                Glyph {visible:Hub.status.battery>=0;anchors.verticalCenter:parent.verticalCenter;font.pixelSize:19
                    name:Hub.status.charging ? "charging" : Hub.status.battery<=20 ? "battery_alert" : "battery"
                    color:Hub.status.battery<=15&&!Hub.status.charging ? Theme.error : shelf.ink}
                Glyph {anchors.verticalCenter:parent.verticalCenter;font.pixelSize:19;color:shelf.ink;name:Hub.status.muted ? "mute" : Hub.status.volume<34 ? "volume_down" : "volume"}
                Glyph {anchors.verticalCenter:parent.verticalCenter;font.pixelSize:19;color:shelf.ink;name:Hub.status.wifi ? "wifi" : "wifiOff"}
                Glyph {visible:Hub.dnd;anchors.verticalCenter:parent.verticalCenter;font.pixelSize:19;color:shelf.ink;name:"quiet"}
            }
            // OSD feedback: the card that the popup shows elsewhere replaces the status icons for a moment.
            Row {
                id:osdRow;anchors.verticalCenter:parent.verticalCenter;x:shelf.framedParts ? 10 : 3;spacing:10
                opacity:shelf.osdHere ? 1 : 0;visible:opacity>0
                readonly property var card:OsdState.card
                readonly property bool hasLevel:card.level>=0
                Behavior on opacity {NumberAnimation {duration:Theme.motion(Theme.durShort)}}
                Glyph {anchors.verticalCenter:parent.verticalCenter;font.pixelSize:20;color:osdRow.card.on ? Theme.primary : shelf.ink;name:osdRow.card.icon}
                Rectangle {
                    visible:osdRow.hasLevel
                    width:120;height:8;radius:4;anchors.verticalCenter:parent.verticalCenter;color:Theme.secondaryContainer
                    Rectangle {width:parent.width*Math.max(0,Math.min(100,osdRow.card.level))/100;height:parent.height;radius:4;color:osdRow.card.on ? Theme.subtext : Theme.primary
                        Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durShort);easing.type:Easing.OutCubic}}}
                }
                MText {visible:!osdRow.hasLevel;anchors.verticalCenter:parent.verticalCenter;width:Math.min(190,implicitWidth);text:osdRow.card.title;role:"label";color:shelf.ink}
                MText {visible:text!=="";anchors.verticalCenter:parent.verticalCenter;width:Math.min(110,Math.max(osdRow.hasLevel ? 38 : 0,implicitWidth));text:osdRow.card.detail;role:"label";font.features:{"tnum":1};color:osdRow.hasLevel ? shelf.ink : Theme.subtext}
            }
            Accessible.role:Accessible.Button
            Accessible.name:"Quick settings · "+(Hub.status.wifi ? Hub.status.network : "Offline")
        }

        // Clock: the solid anchor of the bar. An event segment joins it only while the next event needs attention.
        Row {
            id:clockGroup
            readonly property var ev:HomeData.attention
            readonly property bool started:ev!==null&&Hub.now.getTime()>=ev.start
            readonly property bool showEvent:ev!==null&&rightGroup.contextual&&!Activities.collapsed&&(!Activities.calm||started)
            readonly property bool open:Hub.page==="clock"&&Hub.targetScreen===shelf.output
            height:parent.height;spacing:3
            Rectangle {
                id:clock
                readonly property bool withDate:Hub.prefs.taskbarClockDate!==false&&shelf.width>=900&&!clockGroup.showEvent
                height:parent.height
                topLeftRadius:height/2;bottomLeftRadius:height/2
                topRightRadius:clockGroup.showEvent ? 6 : height/2;bottomRightRadius:topRightRadius
                color:clockGroup.open ? Theme.primary : Theme.primaryContainer
                readonly property color ink:clockGroup.open ? Theme.onPrimary : Theme.onContainer
                width:(withDate ? dateRow.implicitWidth : timeOnly.implicitWidth)+32
                Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
                Behavior on color {ColorAnimation {duration:Theme.motion(Theme.durShort)}}
                Rectangle {anchors.fill:parent;topLeftRadius:parent.topLeftRadius;bottomLeftRadius:parent.bottomLeftRadius;topRightRadius:parent.topRightRadius;bottomRightRadius:parent.bottomRightRadius
                    color:clock.ink;opacity:clockMouse.pressed ? .12 : clockMouse.containsMouse ? .08 : 0}
                MText {id:timeOnly;anchors.centerIn:parent;visible:!clock.withDate;text:Qt.formatDateTime(Hub.now,"HH:mm");role:"titleS";font.features:{"tnum":1};color:clock.ink}
                Row {
                    id:dateRow;visible:clock.withDate;anchors.centerIn:parent;spacing:8
                    MText {anchors.verticalCenter:parent.verticalCenter;text:Qt.formatDateTime(Hub.now,"ddd d");role:"label";font.pixelSize:Theme.type.label.size+2;color:Theme.alpha(clock.ink,.75)}
                    MText {anchors.verticalCenter:parent.verticalCenter;text:Qt.formatDateTime(Hub.now,"HH:mm");role:"titleS";font.features:{"tnum":1};color:clock.ink}
                }
                MouseArea {id:clockMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:shelf.show("clock")}
                Accessible.role:Accessible.Button
                Accessible.name:Qt.formatDateTime(Hub.now,"dddd, d MMMM HH:mm")+". Show clock and calendar"
            }
            Rectangle {
                id:eventSeg
                visible:clockGroup.showEvent
                readonly property int mins:clockGroup.ev ? Math.max(1,Math.ceil((clockGroup.ev.start-Hub.now.getTime())/60000)) : 0
                height:parent.height;width:evRow.implicitWidth+26
                topLeftRadius:6;bottomLeftRadius:6;topRightRadius:height/2;bottomRightRadius:height/2
                color:Theme.tertiaryContainer
                Rectangle {anchors.fill:parent;topLeftRadius:6;bottomLeftRadius:6;topRightRadius:parent.topRightRadius;bottomRightRadius:parent.bottomRightRadius
                    color:Theme.onTertiaryContainer;opacity:evTap.pressed ? .12 : evHover.hovered ? .08 : 0}
                Row {
                    id:evRow;anchors.centerIn:parent;spacing:8
                    Glyph {name:clockGroup.started&&clockGroup.ev&&clockGroup.ev.join ? "videocam" : "event";font.pixelSize:18;color:Theme.onTertiaryContainer;anchors.verticalCenter:parent.verticalCenter}
                    MText {
                        anchors.verticalCenter:parent.verticalCenter;role:"label";font.weight:Font.DemiBold;color:Theme.onTertiaryContainer
                        width:Math.min(implicitWidth,220);elide:Text.ElideRight
                        text:clockGroup.ev ? (Activities.calm ? (clockGroup.started ? "Now" : eventSeg.mins+" min") : clockGroup.ev.title+(clockGroup.started ? " now" : " in "+eventSeg.mins+" min")) : ""
                    }
                    Rectangle {
                        visible:clockGroup.started&&!!clockGroup.ev&&!!clockGroup.ev.join&&!Activities.calm
                        width:joinText.implicitWidth+20;height:28;radius:14;color:Theme.tertiary;anchors.verticalCenter:parent.verticalCenter
                        MText {id:joinText;anchors.centerIn:parent;text:"Join";role:"label";color:Theme.base}
                    }
                }
                HoverHandler {id:evHover;cursorShape:Qt.PointingHandCursor}
                TapHandler {id:evTap;onTapped:{if(clockGroup.started&&clockGroup.ev.join)Qt.openUrlExternally(clockGroup.ev.join);else shelf.show("clock");}}
                Accessible.role:Accessible.Button
                Accessible.name:clockGroup.ev ? clockGroup.ev.title+(clockGroup.started ? ", now" : ", in "+eventSeg.mins+" minutes") : ""
            }
        }
    }
}
