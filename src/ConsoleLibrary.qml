import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell

// Console library: covers only, with filters, sort and search. A cover opens the game page. Controller first. The console home holds the title, the rail and the status.
Item {
    id: c
    property string category:"All"
    property string query:""
    property bool searching:false
    property int selection:0
    // Sort order for lists other than Recent: az, recent or source.
    property string sortMode:"az"
    // The Minecraft group from the home, or null.
    property var group:null
    property var pins:[]
    // The title the page wash shows.
    property var spot:null
    signal leave()
    signal openEntry(var entry, Item coverItem)
    signal pinEntry(var entry)
    readonly property var sortModes:[{id:"az",name:"A to Z"},{id:"recent",name:"Recently played"},{id:"source",name:"By source"}]
    onQueryChanged:if(search.text!==query)search.text=query

    // Launchers and mod managers are tools, not games.
    readonly property var toolNames:/launcher|mod manager|^ckan$|^steam$|^l.ve$/i
    function gameEntry(g) {return {kind:"game",id:g.id,title:g.title,cover:g.cover||"",hero:g.hero||"",header:g.header||"",logo:g.logo||"",icon:g.icon||"",source:g.source,lastPlayed:g.lastPlayed||0,data:g};}
    function appEntry(a,source,direct) {const art=Hub.artFor(a);return {kind:"app",id:a.id,title:a.name,cover:art.cover||"",hero:art.hero||"",header:"",logo:"",icon:a.icon||"",source:source,lastPlayed:0,data:a,direct:!!direct};}
    readonly property var gameEntries:Hub.games.filter(g=>!(group&&g.source==="Minecraft")).map(gameEntry).concat(group ? [group] : [])
    readonly property var desktopEntries:{
        const titles=Hub.games.map(g=>g.title.toLowerCase());
        return Hub.searchApps("","Games").filter(a=>!/steam:\/\/|rungameid|steam_app_/.test((a.execString||"")+" "+a.id)&&titles.indexOf((a.name||"").toLowerCase())<0).map(a=>appEntry(a,toolNames.test(a.name||"") ? "Tools" : "Other"));
    }
    readonly property var allEntries:gameEntries.concat(desktopEntries)
    readonly property var games:allEntries.filter(e=>e.source!=="Tools")
    // Steam can lose the last-played date, so playtime counts as played too.
    function unplayed(e) {return e.kind==="game"&&e.lastPlayed===0&&!(GameState.widgets.playtime||{})[e.id];}
    function sourceTab(e) {return e.source==="Steam shortcut" ? "Steam" : e.source;}
    readonly property var sources:{
        const list=[];
        allEntries.forEach(e=>{const s=sourceTab(e);if(list.indexOf(s)<0&&s!=="Other"&&s!=="Tools"&&allEntries.filter(x=>sourceTab(x)===s).length>1)list.push(s);});
        return list.slice(0,4);
    }
    readonly property var tabs:["All","Recent"].concat(allEntries.some(e=>running(e)) ? ["Running"] : []).concat(games.some(e=>unplayed(e)) ? ["Unplayed"] : []).concat(sources).concat(allEntries.some(e=>e.source==="Other") ? ["Other"] : []).concat(allEntries.some(e=>e.source==="Tools") ? ["Tools"] : []).concat(["Apps"])
    function running(e) {
        if(e.group)return Hub.games.some(g=>g.source==="Minecraft"&&Hub.gameRunning(g));
        return e.kind==="game" ? Hub.gameRunning(e.data) : Hub.windows.some(w=>Hub.appForWindow(w)===e.data);
    }
    function sorted(list) {
        const copy=list.slice();
        if(sortMode==="recent")copy.sort((a,b)=>(b.lastPlayed-a.lastPlayed)||a.title.localeCompare(b.title));
        else if(sortMode==="source")copy.sort((a,b)=>a.source.localeCompare(b.source)||a.title.localeCompare(b.title));
        else copy.sort((a,b)=>a.title.localeCompare(b.title));
        return copy;
    }
    readonly property bool sortApplies:query.trim()===""&&category!=="Recent"&&category!=="Apps"
    readonly property string sortName:sortModes.find(m=>m.id===sortMode).name
    function cycleSort(delta) {const i=sortModes.findIndex(m=>m.id===sortMode);sortMode=sortModes[(i+delta+sortModes.length)%sortModes.length].id;selection=0;grid.positionViewAtBeginning();}
    function ago(stamp) {
        const days=Math.floor((Date.now()/1000-stamp)/86400);
        return days<1 ? "today" : days===1 ? "yesterday" : days<30 ? days+" days ago" : Qt.formatDate(new Date(stamp*1000),"d MMM yyyy");
    }
    function minutesText(m) {return m<60 ? m+" min" : Math.floor(m/60).toLocaleString(Qt.locale(),"f",0)+" h";}
    readonly property var library:{
        const q=query.trim().toLowerCase();
        if(q!=="")return allEntries.concat(Hub.searchApps(q,"All apps").map(a=>appEntry(a,"Apps",true))).filter((e,i,all)=>e.title.toLowerCase().includes(q)&&all.findIndex(o=>o.title===e.title)===i);
        if(category==="Recent"){const live=games.filter(e=>running(e));return live.concat(games.filter(e=>e.lastPlayed>0&&live.indexOf(e)<0).sort((a,b)=>b.lastPlayed-a.lastPlayed)).slice(0,24);}
        if(category==="All")return sorted(games);
        if(category==="Running")return sorted(allEntries.filter(e=>running(e)));
        if(category==="Unplayed")return sorted(games.filter(e=>unplayed(e)));
        if(category==="Pinned")return sorted(pins.concat(allEntries.filter(e=>e.kind==="app"&&Hub.pinned(e.data))));
        if(category==="Apps")return Hub.searchApps("","All apps").map(a=>appEntry(a,"Apps",true));
        return sorted(allEntries.filter(e=>sourceTab(e)===category));
    }
    readonly property var selected:library.length ? library[Math.min(selection,library.length-1)] : null
    readonly property int columns:Math.max(3,Math.min(8,Math.floor((width+20)/212)))
    readonly property real gap:Math.max(12,Math.min(22,width*.012))
    onLibraryChanged:{selection=Math.min(selection,Math.max(0,library.length-1));spotSync.restart();}
    onSelectedChanged:spotSync.restart()
    // Entries are rebuilt when data changes, so the wash compares ids. It waits a turn, because bindings read the list while it changes.
    Timer {
        id:spotSync;interval:0
        onTriggered:{
            if(ControllerNav.usingController&&c.selected)c.spot=c.selected;
            else if(!c.spot||!c.library.some(e=>e.id===c.spot.id))c.spot=c.library.length ? c.library[c.selection] : null;
        }
    }
    function isPinned(e) {return e.kind==="app" ? Hub.pinned(e.data) : pins.some(p=>p.id===e.id);}
    function activate(e,coverItem) {
        if(!e)return;
        // A plain app opens at once; it has nothing to show on a game page.
        if(e.direct){const open=Hub.windows.filter(w=>Hub.appForWindow(w)===e.data);if(open.length)Hub.focusWindow(open[0]);else Hub.launch(e.data);return;}
        openEntry(e,coverItem);
    }
    function coverFor(e) {
        const i=library.findIndex(x=>x.id===e.id);
        const item=i>=0 ? grid.itemAtIndex(i) : null;
        return item ? item.cover : null;
    }
    // After the game page closes, the same title stays selected.
    function selectEntry(e) {const i=library.findIndex(x=>x.id===e.id);if(i>=0){selection=i;revealSelection();}}
    function changeTab(delta) {
        const at=tabs.indexOf(category);
        category=tabs[((at<0 ? 0 : at)+delta+tabs.length)%tabs.length];query="";selection=0;grid.positionViewAtBeginning();
    }
    onTabsChanged:if(category!=="Pinned"&&tabs.indexOf(category)<0)category="All"
    // Smooth scroll: the grid glides to keep the selected row in view.
    function revealSelection() {
        const row=Math.floor(selection/columns);
        const top=row*grid.cellHeight;
        let target=grid.contentY;
        if(top<grid.contentY)target=top-8;
        else if(top+grid.cellHeight>grid.contentY+grid.height)target=top+grid.cellHeight-grid.height+8;
        target=Math.max(0,Math.min(Math.max(0,grid.contentHeight-grid.height),target));
        if(Math.abs(target-grid.contentY)<1)return;
        gridScroll.stop();gridScroll.from=grid.contentY;gridScroll.to=target;
        if(Theme.reduceMotion)grid.contentY=target;else gridScroll.restart();
    }
    NumberAnimation {id:gridScroll;target:grid;property:"contentY";duration:Theme.motion(Theme.durMedium);easing.type:Easing.BezierSpline;easing.bezierCurve:Theme.emphasized}
    function searchToggle() {searching=!searching;}
    // Typed keys go to the search field. Returns true when the key was used.
    function typeKey(e) {
        if(e.key===Qt.Key_Backspace){keyboard.eraseFromTarget();query=search.text;return true;}
        if(e.text&&e.text.charCodeAt(0)>=32&&!(e.modifiers&(Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier))){keyboard.insertIntoTarget(e.text);query=search.text;return true;}
        return false;
    }
    Component.onCompleted:if(!Hub.games.length)Hub.command({action:"game-library"})

    function navigate(key) {
        if(searching&&key!=="search"){keyboard.navigation(key);return;}
        if(key==="search"){searchToggle();return;}
        if(key==="menu"){GameState.openQuickAccess(false);return;}
        if(key==="pin"){if(selected&&!selected.direct)pinEntry(selected);return;}
        if(key==="pageDown"){if(sortApplies)cycleSort(1);return;}
        if(key==="back"){if(query){query="";return;}c.leave();return;}
        if(key==="accept"){activate(selected,coverFor(selected||{id:""}));return;}
        if(key==="previousTab"){changeTab(-1);return;}
        if(key==="nextTab"){changeTab(1);return;}
        const delta={left:-1,right:1,up:-columns,down:columns}[key];
        if(delta!==undefined){selection=Math.max(0,Math.min(library.length-1,selection+delta));revealSelection();}
    }

    ColumnLayout {
        anchors.fill:parent
        spacing:6
        // Filters: one quiet row, and only the open filter has a fill.
        RowLayout {
            visible:!c.searching&&c.category!=="Pinned"
            Layout.fillWidth:true;Layout.preferredHeight:44;spacing:4
            HorizontalScroller {Layout.fillWidth:true;Layout.preferredHeight:44;contentWidth:tabRow.width
                Row {id:tabRow;spacing:4
                    Repeater {model:c.tabs
                        Rectangle {
                            required property string modelData
                            readonly property bool current:c.category===modelData
                            width:tabText.implicitWidth+32;height:40;radius:20
                            color:current ? Theme.secondaryContainer : tabMouse.containsMouse ? Theme.alpha(Theme.text,.08) : "transparent"
                            MText {id:tabText;anchors.centerIn:parent;text:modelData;role:"label";font.weight:parent.current ? Font.Bold : Font.Medium;color:parent.current ? Theme.onSecondaryContainer : Theme.subtext}
                            MouseArea {id:tabMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:{c.category=modelData;c.query="";c.selection=0;grid.positionViewAtBeginning();}}
                        }
                    }
                }
            }
            Rectangle {
                visible:c.sortApplies;Layout.leftMargin:8;Layout.preferredHeight:40;Layout.preferredWidth:sortRow.implicitWidth+28;radius:20
                color:sortMouse.containsMouse ? Theme.alpha(Theme.text,.08) : "transparent"
                Row {id:sortRow;anchors.centerIn:parent;spacing:7
                    Glyph {name:"sort";font.pixelSize:18;color:Theme.subtext;anchors.verticalCenter:parent.verticalCenter}
                    MText {text:c.sortName;role:"label";color:Theme.subtext;anchors.verticalCenter:parent.verticalCenter}}
                MouseArea {id:sortMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:c.cycleSort(1)}
            }
        }
        RowLayout {
            visible:c.searching;Layout.fillWidth:true;spacing:8
            TextField {
                id:search
                Layout.fillWidth:true;Layout.preferredHeight:48;leftPadding:22;rightPadding:22
                onTextEdited:c.query=text
                color:Theme.text;placeholderTextColor:Theme.muted;font.family:Theme.font;font.pixelSize:18
                placeholderText:"Search games and apps"
                background:Rectangle {radius:24;color:Theme.level(3)}
                onAccepted:c.searching=false
                Keys.onEscapePressed:c.searching=false
            }
            MButton {icon:"close";tooltip:"Close search";onClicked:{c.searching=false;c.query="";}}
        }
        // Covers. The cells run past the page edges by half a gap, so covers line up with the title.
        Item {
            Layout.fillWidth:true;Layout.fillHeight:true
            GridView {
                id:grid
                x:-c.gap/2;y:0;width:parent.width+c.gap;height:parent.height
                topMargin:8;bottomMargin:12
                clip:true;model:c.library
                cellWidth:width/c.columns;cellHeight:(cellWidth-c.gap)*1.5+c.gap
                boundsBehavior:Flickable.StopAtBounds;currentIndex:c.selection;flickDeceleration:3000;maximumFlickVelocity:5000
                highlightFollowsCurrentItem:false
                onHeightChanged:Qt.callLater(()=>{if(c.selection<c.columns)grid.positionViewAtBeginning();else c.revealSelection();})
                delegate:Item {
                    required property var modelData;required property int index
                    readonly property alias cover:gameCover
                    width:grid.cellWidth;height:grid.cellHeight
                    GameCover {
                        id:gameCover
                        anchors.fill:parent;anchors.margins:c.gap/2
                        entry:modelData;selected:c.selection===index;running:c.running(modelData);pinned:c.isPinned(modelData)
                        onActivated:{c.selection=index;c.activate(modelData,gameCover);}
                        onHovered:spotTimer.pick(modelData)
                    }
                }
                Rectangle {
                    parent:grid;anchors {left:parent.left;right:parent.right;bottom:parent.bottom} height:28;z:5
                    gradient:Gradient {GradientStop {position:0;color:"transparent"} GradientStop {position:1;color:Theme.base}}
                }
                Column {
                    anchors.centerIn:parent;visible:c.library.length===0;spacing:10
                    Glyph {anchors.horizontalCenter:parent.horizontalCenter;name:c.category==="Pinned" ? "keep" : "sports_esports";font.pixelSize:44;color:Theme.muted}
                    MText {anchors.horizontalCenter:parent.horizontalCenter;role:"title"
                        text:c.query ? "Nothing matches" : c.category==="Pinned" ? "Open a game and pin it" : c.category==="Recent" ? "Nothing played yet" : "No games here"}
                }
            }
        }
        SearchKeyboard {id:keyboard;visible:c.searching&&ControllerNav.usingController;Layout.fillWidth:true;Layout.preferredHeight:Math.min(implicitHeight,c.height*.40);controllerMode:true
            inputTarget:search;contextLabel:"Search library";returnLabel:"Done"
            onInsert:c.query=search.text
            onErase:c.query=search.text
            onAccept:c.searching=false
            onDismiss:c.searching=false
        }
        // What is selected, and the buttons while a controller is in use.
        RowLayout {
            visible:!c.searching
            Layout.fillWidth:true;Layout.preferredHeight:44;Layout.rightMargin:0;Layout.bottomMargin:12;spacing:16
            MText {
                Layout.fillWidth:true;role:"label";color:Theme.subtext;elide:Text.ElideRight;textFormat:Text.PlainText
                text:{
                    const e=ControllerNav.usingController ? c.selected : c.spot;
                    if(!e||!ControllerNav.usingController&&!hoverSeen.value)return c.library.length+" "+(c.category==="Apps" ? "apps" : c.category==="Tools" ? "tools" : "titles");
                    const minutes=(GameState.widgets.playtime||{})[e.id]||0;
                    return [e.title,e.lastPlayed ? "Played "+c.ago(e.lastPlayed) : "",minutes ? c.minutesText(minutes) : ""].filter(x=>x).join(" · ");
                }
            }
            ControllerHints {
                visible:ControllerNav.usingController
                items:{
                    const list=[{b:ControllerNav.acceptLabel,t:"Open"},{b:ControllerNav.altLabel,t:"Pin"},{b:ControllerNav.searchLabel,t:"Search"},{b:"LB RB",t:"Filter"}];
                    if(c.sortApplies)list.push({b:"RT",t:"Sort"});
                    list.push({b:"☰",t:"Quick Access"});
                    return list;
                }
            }
        }
    }
    QtObject {id:hoverSeen;property bool value:false}
    // A short wait, so the wash does not flicker while the pointer crosses covers.
    Timer {id:spotTimer;interval:160;property var next:null;function pick(e){next=e;hoverSeen.value=true;restart();}onTriggered:c.spot=next}
}
