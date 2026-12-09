import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Services.SystemTray

// Desktop bar: three islands of shell glass. Apps on the left, system beside live info, and live info growing out of the clock.
// Colour means open, pressed or needs you. Nothing is filled just for being there.
Item {
    id:shelf
    property var output:null
    property var panel:null
    property real panelHeight:56
    property alias strip:tasks
    property alias leftIsland:appsIsland
    property alias rightIsland:rightGroup
    signal engaged()
    signal released()
    signal contextRequested(var item, real x, real y)
    readonly property bool dense:width<1366
    readonly property bool startOpen:Hub.page==="launcher"&&Hub.targetScreen===output
    readonly property bool controlsOpen:Hub.page==="controls"&&Hub.targetScreen===output
    // Volume changes show in the bar, in place of the separate popup.
    readonly property bool osdHere:Hub.osd!==""&&Hub.osdKind==="volume"&&(!Hub.osdScreen||Hub.osdScreen===output)
    function show(page) {Hub.targetScreen=output;Hub.toggle(page);}
    implicitHeight:56

    component Island:Surface {
        height:48;radius:height/2
        kind:"bars";level:3;translucency:Math.max(.86,Hub.prefs.glass)
        border.width:Theme.edges&&!Theme.solid("bars") ? 1 : 0;border.color:Theme.glassEdge
        Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
    }
    // Plain mark with a state layer. It only fills while active.
    component BarButton:Item {
        id:button
        property string glyph:""
        property color ink:Theme.text
        property int glyphSize:20
        property bool active:false
        property string label:""
        signal clicked()
        signal rightClicked(real x, real y)
        width:34;height:40
        Rectangle {
            anchors.centerIn:parent;width:Math.min(parent.width,40);height:width;radius:width/2
            color:button.active ? Theme.primary : Theme.stateLayer
            opacity:button.active ? 1 : press.pressed ? .12 : press.containsMouse ? .08 : 0
            Behavior on opacity {NumberAnimation {duration:Theme.motion(Theme.durShort)}}
        }
        Glyph {anchors.centerIn:parent;name:button.glyph;font.pixelSize:button.glyphSize;color:button.active ? Theme.onPrimary : button.ink}
        MouseArea {
            id:press;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor
            acceptedButtons:Qt.LeftButton|Qt.RightButton
            onClicked:e=>{if(e.button===Qt.RightButton)button.rightClicked(e.x,e.y);else button.clicked();}
        }
        Accessible.role:Accessible.Button;Accessible.name:label;Accessible.onPressAction:clicked()
    }

    // ---- Apps ----
    Island {
        id:appsIsland
        x:8;anchors.verticalCenter:parent.verticalCenter
        width:appsRow.implicitWidth+8
        Row {
            id:appsRow;x:4;anchors.verticalCenter:parent.verticalCenter;height:40
            BarButton {
                id:startButton;width:40;glyph:"apps";glyphSize:22;active:shelf.startOpen;label:"Start"
                onClicked:{Hub.targetScreen=shelf.output;Hub.openStart(false);}
                onRightClicked:(x,y)=>shelf.contextRequested(startButton,x,y)
            }
            BarButton {
                id:searchButton;visible:shelf.width>=760;width:36;glyph:"search";ink:Theme.subtext;label:"Search apps, windows and actions"
                onClicked:{Hub.targetScreen=shelf.output;Hub.openSearch();}
            }
            Item {width:2;height:1}
            TaskStrip {
                id:tasks
                frontLabel:true;labels:true;islandStyle:true;output:shelf.output;panelHeight:shelf.panelHeight
                width:naturalWidth;height:40
                // Only whole apps show. The rest move behind the count.
                availableWidth:Math.max(40,shelf.width-16-rightGroup.width-12-8-40-(searchButton.visible ? 36 : 0)-6)
                onEngaged:shelf.engaged()
                onReleased:shelf.released()
            }
            BarButton {
                id:moreApps
                readonly property var hiddenGroups:tasks.hiddenGroups
                visible:hiddenGroups.length>0;width:34;label:hiddenGroups.length+" more apps"
                MText {anchors.centerIn:parent;text:"+"+moreApps.hiddenGroups.length;role:"label";color:Theme.subtext}
                onClicked:{
                    if(!shelf.panel)return;
                    shelf.panel.openContextAt(moreApps,moreApps.width/2,0,moreApps.hiddenGroups.map(g=>({text:g.name,icon:"desktop",run:()=>Hub.activateGroup(g)})),true,"More apps","apps");
                }
            }
            Item {width:2;height:1}
        }
    }

    Row {
        id:rightGroup
        x:shelf.width-width-8;anchors.verticalCenter:parent.verticalCenter
        height:48;spacing:6

        // ---- System ----
        Island {
            id:systemIsland
            anchors.verticalCenter:parent.verticalCenter
            width:systemRow.implicitWidth+8
            Row {
                id:systemRow;x:4;anchors.verticalCenter:parent.verticalCenter;height:40
                WorkspaceShelfPill {quiet:true;framed:false;output:shelf.output;panelHeight:shelf.panelHeight;height:40}
                // Submap chip: shows the active key mode, such as resize, until it resets.
                Item {
                    id:submap
                    readonly property string name:String(Hub.status.submap||"")
                    // Opal's own submaps (opal-switch) are plumbing, not a mode the user entered.
                    visible:name!==""&&name!=="reset"&&!name.startsWith("opal-")
                    width:submapRow.implicitWidth+16;height:40
                    Row {
                        id:submapRow;anchors.centerIn:parent;spacing:6
                        Glyph {name:"keyboard";font.pixelSize:16;color:Theme.tertiary;anchors.verticalCenter:parent.verticalCenter}
                        MText {text:submap.name;role:"label";color:Theme.tertiary;anchors.verticalCenter:parent.verticalCenter}
                    }
                    Accessible.role:Accessible.StaticText;Accessible.name:"Key mode "+name
                }
                Item {width:4;height:1}
                // Tray: single colour until it needs you or the pointer is on it. Quiet extras sit behind the arrow.
                KeyedListModel {id:trayModel;key:"id"}
                Repeater {
                    model:trayModel
                    Item {
                        id:trayItem
                        required property var modelData
                        readonly property var item:modelData.data.value
                        width:30;height:40
                        Image {
                            anchors.centerIn:parent;width:18;height:18;source:trayItem.item.icon
                            layer.enabled:trayItem.item.status!==Status.NeedsAttention&&!trayHover.hovered
                            layer.effect:MultiEffect {saturation:-1}
                        }
                        HoverHandler {id:trayHover}
                        MouseArea {
                            anchors.fill:parent;acceptedButtons:Qt.LeftButton|Qt.RightButton
                            onClicked:event=>{
                                if(event.button===Qt.RightButton&&trayItem.item.hasMenu&&shelf.panel){
                                    const point=mapToItem(null,width/2,0);
                                    trayItem.item.display(shelf.panel,point.x,point.y);
                                } else trayItem.item.activate();
                            }
                        }
                        Accessible.role:Accessible.Button;Accessible.name:trayItem.item.title||trayItem.item.id
                    }
                }
                BarButton {
                    id:tray
                    readonly property var all:(SystemTray.items.values||[]).filter(i=>i.status!==Status.Passive).sort((a,b)=>(b.status===Status.NeedsAttention)-(a.status===Status.NeedsAttention))
                    readonly property int room:shelf.width<1100 ? 0 : all.length<=3 ? 3 : 2
                    readonly property var shown:all.slice(0,room)
                    onShownChanged:trayModel.sync(shown)
                    Component.onCompleted:trayModel.sync(shown)
                    readonly property var extra:all.slice(room)
                    visible:extra.length>0;width:24;glyph:"keyboard_arrow_up";glyphSize:18;ink:Theme.subtext;label:extra.length+" more tray icons"
                    onClicked:{
                        if(!shelf.panel)return;
                        const point=tray.mapToItem(null,tray.width/2,0);
                        shelf.panel.openContextAt(tray,tray.width/2,0,tray.extra.map(i=>({text:i.title||i.id,icon:"apps",run:()=>{if(i.onlyMenu&&i.hasMenu)i.display(shelf.panel,point.x,point.y);else i.activate();}})),true,"Tray","apps");
                    }
                }
                Item {width:4;height:1}
                // Volume: a click opens sound, and scrolling or hovering slides the level out in place.
                Item {
                    id:volume
                    readonly property bool open:shelf.osdHere||volumeHover.hovered
                    readonly property int level:Hub.status.muted ? 0 : Math.max(0,Math.min(100,Hub.status.volume))
                    width:open ? volumeRow.implicitWidth+8 : 34;height:40;clip:true
                    Behavior on width {NumberAnimation {duration:Theme.motion(Theme.durMedium);easing.type:Easing.OutCubic}}
                    Rectangle {anchors.fill:parent;radius:20;color:Theme.stateLayer;opacity:volume.open ? .08 : 0;Behavior on opacity {NumberAnimation {duration:Theme.motion(Theme.durShort)}}}
                    HoverHandler {id:volumeHover}
                    WheelHandler {
                        acceptedDevices:PointerDevice.Mouse|PointerDevice.TouchPad
                        onWheel:e=>{const d=e.angleDelta.y||e.pixelDelta.y;if(d)Hub.audioScroll(d>0 ? 1 : -1,shelf.output);}
                    }
                    Row {
                        id:volumeRow;height:40
                        BarButton {
                            glyph:Hub.status.muted ? "mute" : Hub.status.volume<34 ? "volume_down" : "volume"
                            label:"Sound"
                            onClicked:Hub.openAudio(shelf.output)
                        }
                        Item {
                            width:96;height:40
                            Rectangle {
                                anchors.verticalCenter:parent.verticalCenter;width:parent.width;height:4;radius:2;color:Theme.alpha(Theme.text,.22)
                                Rectangle {width:parent.width*volume.level/100;height:parent.height;radius:2;color:Theme.text}
                            }
                            MouseArea {
                                anchors.fill:parent;cursorShape:Qt.PointingHandCursor;preventStealing:true
                                function pick(x) {Hub.volume(x/width*100);}
                                onPressed:e=>pick(e.x)
                                onPositionChanged:e=>{if(pressed)pick(e.x);}
                            }
                            Accessible.role:Accessible.Slider;Accessible.name:"Volume"
                        }
                        Item {width:8;height:1}
                        MText {anchors.verticalCenter:parent.verticalCenter;width:24;text:Hub.status.muted ? "Off" : Hub.status.volume;role:"label";font.features:{"tnum":1}}
                    }
                }
                BarButton {
                    glyph:Hub.status.wifi ? "wifi" : "wifiOff"
                    label:"Network · "+(Hub.status.wifi ? Hub.status.network : "Offline")
                    onClicked:{Hub.targetScreen=shelf.output;Hub.settings("network");}
                }
                BarButton {
                    visible:Hub.status.battery>=0
                    glyph:Hub.status.charging ? "charging" : Hub.status.battery<=20 ? "battery_alert" : "battery"
                    ink:Hub.status.battery<=15&&!Hub.status.charging ? Theme.error : Theme.text
                    label:"Battery "+Hub.status.battery+" percent"
                    onClicked:shelf.show("controls")
                }
                BarButton {visible:Hub.dnd;glyph:"quiet";label:"Do not disturb is on";onClicked:shelf.show("controls")}
                BarButton {glyph:"tune";ink:Theme.subtext;active:shelf.controlsOpen;label:"Quick settings";onClicked:shelf.show("controls")}
            }
        }

        // ---- Live, growing out of the clock ----
        Island {
            id:liveIsland
            anchors.verticalCenter:parent.verticalCenter
            width:liveRow.implicitWidth+8
            Row {
                id:liveRow
                x:4;anchors.verticalCenter:parent.verticalCenter;height:40
                readonly property bool on:!Activities.off
                readonly property var media:on ? Activities.list.find(a=>a.kind==="media")||null : null
                readonly property var others:on ? Activities.list.filter(a=>a.kind!=="media") : []
                readonly property int otherRoom:Activities.calm||shelf.dense ? 2 : 3
                readonly property var shownOthers:others.length>otherRoom ? others.slice(0,otherRoom-1) : others
                readonly property int hiddenOthers:others.length-shownOthers.length
                readonly property var hint:on&&Activities.list.length===0&&Activities.freshChips.length ? Activities.freshChips[0] : null
                readonly property int liveCount:(media?1:0)+others.length+(on&&Notifier.inbox.length>0 ? 1 : 0)
                readonly property bool cardHere:Activities.cardOpen&&Activities.cardScreen===shelf.output
                function pick(a) {
                    if(cardHere&&Activities.focusId===a.id){Activities.cardOpen=false;return;}
                    Activities.focusId=a.id;
                    if(!cardHere)Activities.toggleCard(shelf.output);
                }

                // Media: art and title open the card; pause and skip work right here. Hover adds the artist.
                Row {
                    id:mediaRow
                    visible:liveRow.media!==null;height:40
                    readonly property bool opened:liveRow.cardHere&&!!liveRow.media&&Activities.focused===liveRow.media
                    Item {
                        id:mediaOpen
                        width:mediaInfo.implicitWidth+10;height:40
                        Rectangle {anchors.fill:parent;radius:20;color:mediaRow.opened ? Theme.primaryContainer : Theme.stateLayer;opacity:mediaRow.opened ? 1 : mediaPress.pressed ? .12 : mediaPress.containsMouse ? .08 : 0}
                        Row {
                            id:mediaInfo;x:4;height:40;spacing:8
                            Item {
                                anchors.verticalCenter:parent.verticalCenter;width:32;height:32
                                Rectangle {anchors.fill:parent;radius:12;color:Theme.alpha(Theme.glassRaised,.6);visible:!liveRow.media||!liveRow.media.art
                                    Glyph {anchors.centerIn:parent;name:"music";font.pixelSize:18}}
                                RoundedImage {anchors.fill:parent;radius:12;visible:!!liveRow.media&&!!liveRow.media.art;source:liveRow.media&&liveRow.media.art ? liveRow.media.art : "";decodeSize:Qt.size(64,64)}
                            }
                            MText {
                                visible:!shelf.dense;anchors.verticalCenter:parent.verticalCenter
                                readonly property string artist:mediaPress.containsMouse&&Hub.status.artist ? " · "+Hub.status.artist : ""
                                text:(liveRow.media ? liveRow.media.title : "")+artist
                                width:Math.min(implicitWidth,mediaPress.containsMouse ? 280 : 180)
                                role:"label";font.weight:Font.DemiBold
                                color:mediaRow.opened ? Theme.onContainer : Theme.text
                            }
                        }
                        MouseArea {id:mediaPress;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:liveRow.pick(liveRow.media)}
                        Accessible.role:Accessible.Button
                        Accessible.name:liveRow.media ? liveRow.media.title+", "+liveRow.media.subtitle : ""
                    }
                    BarButton {
                        width:32;glyphSize:22
                        glyph:Hub.status.playing ? "pause" : "play";label:Hub.status.playing ? "Pause" : "Play"
                        onClicked:Hub.media("play-pause")
                    }
                    BarButton {visible:!shelf.dense;width:32;glyphSize:22;glyph:"skip";label:"Next";onClicked:Hub.media("next")}
                    Item {width:4;height:1}
                }
                // Other activities: a mark and a short value. Only the kinds that need you get colour.
                KeyedListModel {id:othersModel;key:"id"}
                onShownOthersChanged:othersModel.sync(shownOthers)
                Component.onCompleted:othersModel.sync(shownOthers)
                Repeater {
                    model:othersModel
                    Item {
                        id:liveItem
                        required property var modelData
                        readonly property var a:modelData.data.value
                        readonly property real progress:a.progress===undefined ? -1 : a.progress
                        readonly property string tone:ActivityStyle.tone(a.kind||"neutral")
                        readonly property bool opened:liveRow.cardHere&&Activities.focused===a
                        readonly property color mark:opened ? Theme.onContainer : tone==="rec"||tone==="agent" ? ActivityStyle.accent(a.kind) : Theme.subtext
                        width:liveItemRow.implicitWidth+16;height:40
                        Rectangle {anchors.fill:parent;radius:20;color:liveItem.opened ? Theme.primaryContainer : Theme.stateLayer;opacity:liveItem.opened ? 1 : liveTap.pressed ? .12 : liveHover.hovered ? .08 : 0}
                        Row {
                            id:liveItemRow;anchors.centerIn:parent;spacing:6
                            Rectangle {visible:liveItem.a.kind==="recording";width:9;height:9;radius:5;color:Theme.error;anchors.verticalCenter:parent.verticalCenter}
                            Glyph {visible:liveItem.a.kind!=="recording";name:liveItem.a.icon||"spark";font.pixelSize:18;color:liveItem.mark;anchors.verticalCenter:parent.verticalCenter}
                            MText {
                                visible:text!=="";text:liveItem.a.short||"";role:"label";font.features:{"tnum":1}
                                width:Math.min(implicitWidth,120);anchors.verticalCenter:parent.verticalCenter
                                color:liveItem.opened ? Theme.onContainer : Theme.text
                            }
                        }
                        Rectangle {
                            visible:liveItem.progress>=0
                            anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom;anchors.bottomMargin:3
                            width:parent.width-20;height:3;radius:1.5;color:Theme.alpha(Theme.text,.22)
                            Rectangle {width:parent.width*Math.max(0,Math.min(1,liveItem.progress));height:parent.height;radius:1.5;color:Theme.text}
                        }
                        HoverHandler {id:liveHover;cursorShape:Qt.PointingHandCursor}
                        TapHandler {id:liveTap;onTapped:liveRow.pick(liveItem.a)}
                        Accessible.role:Accessible.Button
                        Accessible.name:(a.title||"Activity")+(a.subtitle ? ", "+a.subtitle : "")
                        Accessible.onPressAction:liveRow.pick(a)
                    }
                }
                BarButton {
                    visible:liveRow.hiddenOthers>0;width:34;label:liveRow.hiddenOthers+" more activities"
                    MText {anchors.centerIn:parent;text:"+"+liveRow.hiddenOthers;role:"label";color:Theme.subtext}
                    onClicked:liveRow.pick(liveRow.others[liveRow.shownOthers.length])
                }
                ActivityChip {
                    visible:liveRow.hint!==null;anchors.verticalCenter:parent.verticalCenter;height:32
                    a:liveRow.hint ? {kind:"neutral",icon:liveRow.hint.icon,short:liveRow.hint.label,title:liveRow.hint.label} : ({})
                    onClicked:Activities.runChip(liveRow.hint)
                }
                NotificationPill {quiet:true;framed:false;output:shelf.output;height:40;visible:liveRow.on&&Notifier.inbox.length>0}

                // Next event: coloured ink while it is coming up, and a fill once it has started.
                Item {
                    id:eventItem
                    readonly property var ev:HomeData.attention
                    readonly property bool started:ev!==null&&Hub.now.getTime()>=ev.start
                    readonly property int mins:ev ? Math.max(1,Math.ceil((ev.start-Hub.now.getTime())/60000)) : 0
                    readonly property bool canJoin:started&&!!ev&&!!ev.join
                    readonly property color ink:started ? Theme.onTertiaryContainer : Theme.tertiary
                    visible:ev!==null&&liveRow.on&&shelf.width>=900&&(!Activities.calm||started)
                    width:eventRow.implicitWidth+24;height:40
                    Rectangle {anchors.fill:parent;radius:20;color:Theme.tertiaryContainer;opacity:eventItem.started ? 1 : 0}
                    Rectangle {anchors.fill:parent;radius:20;color:eventItem.started ? Theme.onTertiaryContainer : Theme.stateLayer;opacity:eventTap.pressed ? .12 : eventHover.hovered ? .08 : 0}
                    Row {
                        id:eventRow;anchors.centerIn:parent;spacing:6
                        Glyph {name:eventItem.canJoin ? "videocam" : "event";font.pixelSize:18;color:eventItem.ink;anchors.verticalCenter:parent.verticalCenter}
                        MText {
                            anchors.verticalCenter:parent.verticalCenter;role:"label";font.weight:Font.DemiBold;color:eventItem.ink
                            width:Math.min(implicitWidth,shelf.dense ? 120 : 200)
                            text:eventItem.ev ? eventItem.ev.title+(eventItem.started ? (eventItem.canJoin ? " · Join" : " now") : " "+eventItem.mins+" min") : ""
                        }
                    }
                    HoverHandler {id:eventHover;cursorShape:Qt.PointingHandCursor}
                    TapHandler {id:eventTap;onTapped:{if(eventItem.canJoin)Qt.openUrlExternally(eventItem.ev.join);else shelf.show("clock");}}
                    Accessible.role:Accessible.Button
                    Accessible.name:eventItem.ev ? eventItem.ev.title+(eventItem.started ? ", now" : ", in "+eventItem.mins+" minutes") : ""
                }

                // Clock: plain ink, and a fill only while its panel is open.
                Item {
                    id:clock
                    readonly property bool open:Hub.page==="clock"&&Hub.targetScreen===shelf.output
                    readonly property color ink:open ? Theme.onPrimary : Theme.text
                    readonly property bool withDate:Hub.prefs.taskbarClockDate!==false&&!shelf.dense&&liveRow.liveCount<2&&!eventItem.visible
                    width:clockRow.implicitWidth+24;height:40
                    Rectangle {anchors.fill:parent;radius:20;color:clock.open ? Theme.primary : Theme.stateLayer;opacity:clock.open ? 1 : clockPress.pressed ? .12 : clockPress.containsMouse ? .08 : 0
                        Behavior on opacity {NumberAnimation {duration:Theme.motion(Theme.durShort)}}}
                    Row {
                        id:clockRow;anchors.centerIn:parent;spacing:8
                        MText {visible:clock.withDate;anchors.verticalCenter:parent.verticalCenter;text:Qt.formatDateTime(Hub.now,"ddd d");role:"label";color:clock.open ? clock.ink : Theme.subtext}
                        MText {
                            anchors.verticalCenter:parent.verticalCenter
                            text:Qt.formatDateTime(Hub.now,"HH:mm");color:clock.ink
                            font.pixelSize:20;font.weight:Font.Bold;font.variableAxes:({"wdth":100,"ROND":0});font.features:{"tnum":1}
                        }
                    }
                    MouseArea {id:clockPress;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:shelf.show("clock")}
                    Accessible.role:Accessible.Button
                    Accessible.name:Qt.formatDateTime(Hub.now,"dddd, d MMMM HH:mm")+". Show clock and calendar"
                }
            }
        }
    }
}
