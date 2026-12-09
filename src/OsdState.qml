pragma Singleton
import QtQuick
import Quickshell

// The one source for every on-screen display: it notices what changed and describes it in plain words.
Scope {
    id: o
    // The card for the OSD that shows now.
    readonly property var card: describe(Hub.osdKind, Hub.status, Hub.dnd)
    // A media key was pressed before this time, so a track change is an answer to the person.
    property real mediaUntil: 0
    property var seen: ({})
    property bool seenDnd: false

    // First match wins when one status update changes many things.
    readonly property var watched: [
        {field: "audioOutput", kind: "volume"}, {field: "muted", kind: "volume"}, {field: "volume", kind: "volume"},
        {field: "micMuted", kind: "mic"}, {field: "capsLock", kind: "caps"}, {field: "numLock", kind: "num"},
        {field: "keyboardLayout", kind: "layout"}, {field: "profile", kind: "profile"},
        {field: "wifi", kind: "wifi"}, {field: "bluetooth", kind: "bluetooth"}, {field: "charging", kind: "charging"}
    ]

    function changed(before, now, field) {
        const was = before[field], is = now[field];
        return was !== undefined && is !== undefined && was !== "" && is !== "" && was !== is;
    }
    function check() {
        const before = seen, now = Hub.status;
        seen = now;
        if (!Hub.statusReady || !Hub.preferencesLoaded) return;
        if (Date.now() < mediaUntil && (changed(before, now, "track") || changed(before, now, "playing"))) { flash("media"); return; }
        for (const item of watched) {
            if (!changed(before, now, item.field)) continue;
            if (item.kind === "charging" && now.battery < 0) continue;
            flash(item.kind);
            return;
        }
    }
    // An open panel already shows these states, so a second report is noise. Levels still answer the keys.
    function flash(kind) {
        const level = kind === "volume" || kind === "brightness" || kind === "keyboardLight";
        if (!level && (Hub.page !== "" || Hub.audioOpen)) return;
        Hub.osdScreen = Hub.chooseScreen();
        Hub.showOsd(kind);
    }
    // A hardware key was pressed. The answer shows even when the value cannot move, such as volume at 100%.
    function key(kind) {
        if (["volume", "brightness", "keyboardLight"].indexOf(kind) >= 0) flash(kind);
    }
    function mediaKey(action) {
        Hub.media(action);
        if (Hub.status.track) mediaUntil = Date.now() + 3000;
        else flash("media");
    }
    // A slider moved. The shown value changes now, so the handle does not wait for the hardware.
    function setLevel(kind, value) {
        const rounded = Math.round(value);
        if (kind === "volume") { Hub.volume(rounded); return; }
        Hub.command({action: kind, value: rounded});
        Hub.status = Object.assign({}, Hub.status, {[kind]: rounded});
        Hub.showOsd(kind);
    }
    function missing(icon, title) { return {icon: icon, title: title, detail: "Not available", level: -1, on: false}; }
    function onOff(on) { return on ? "On" : "Off"; }
    function levelIcon(value, low, middle, high) { return value < 34 ? low : value < 67 ? middle : high; }
    // Returns what one OSD shows: icon, title, detail, the level when it has one, and if it is on.
    function describe(kind, s, dnd) {
        switch (kind) {
        case "brightness":
            if (!(s.brightness >= 0)) return missing("brightness_medium", "Brightness");
            return {icon: levelIcon(s.brightness, "brightness_low", "brightness_medium", "brightness_high"), title: "Brightness", detail: s.brightness + "%", level: s.brightness, on: false};
        case "keyboardLight":
            if (!(s.keyboardLight >= 0)) return missing("keyboard", "Keyboard light");
            return {icon: "keyboard", title: "Keyboard light", detail: s.keyboardLight + "%", level: s.keyboardLight, on: false};
        case "mic": return {icon: s.micMuted ? "mic_off" : "mic", title: "Microphone", detail: s.micMuted ? "Muted" : "On", level: -1, on: !!s.micMuted};
        case "caps": return {icon: "keyboard_capslock", title: "Caps Lock", detail: onOff(s.capsLock), level: -1, on: !!s.capsLock};
        case "num": return {icon: "dialpad", title: "Num Lock", detail: onOff(s.numLock), level: -1, on: !!s.numLock};
        case "layout": return {icon: "keyboard", title: s.keyboardLayout || "Keyboard", detail: "Keyboard", level: -1, on: false};
        case "profile": {
            const saver = s.profile === "power-saver", max = s.profile === "performance";
            return {icon: saver ? "eco" : max ? "bolt" : "balance", title: saver ? "Saver" : max ? "Performance" : "Balanced", detail: "Power mode", level: -1, on: false};
        }
        case "wifi": return {icon: s.wifi ? "wifi" : "wifiOff", title: "Wi-Fi", detail: onOff(s.wifi), level: -1, on: !!s.wifi};
        case "bluetooth": return {icon: s.bluetooth ? "bluetooth" : "bluetooth_disabled", title: "Bluetooth", detail: onOff(s.bluetooth), level: -1, on: !!s.bluetooth};
        case "dnd": return {icon: "quiet", title: "Do not disturb", detail: onOff(dnd), level: -1, on: !!dnd};
        case "charging": return {icon: s.charging ? "charging" : "battery", title: s.charging ? "Charging" : "On battery", detail: s.battery + "%", level: -1, on: !!s.charging};
        case "media":
            if (!s.track) return {icon: "music", title: "Nothing playing", detail: "", level: -1, on: false};
            return {icon: s.playing ? "play" : "pause", title: s.track, detail: s.playing ? (s.artist || "Playing") : "Paused", art: s.art || "", level: -1, on: !!s.playing};
        default: return {icon: s.muted ? "mute" : levelIcon(s.volume, "volume_mute", "volume_down", "volume"), title: s.audioOutput || "Volume", detail: s.muted ? "Muted" : s.volume + "%", level: s.volume, on: !!s.muted};
        }
    }
    Connections {
        target: Hub
        function onStatusChanged() { o.check(); }
        function onDndChanged() {
            if (Hub.dnd !== o.seenDnd && Hub.statusReady && Hub.preferencesLoaded) o.flash("dnd");
            o.seenDnd = Hub.dnd;
        }
    }
    Component.onCompleted: { seen = Hub.status; seenDnd = Hub.dnd; }
}
