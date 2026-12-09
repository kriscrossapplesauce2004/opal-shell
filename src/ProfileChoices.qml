import QtQuick

// A game's performance profile: the preset, and the frame limit and power profile for Custom. The game page and the home sheet share it.
Column {
    id: choices
    property string gameId: ""
    readonly property var own: gameId ? GameState.ownProfile(gameId) : null
    readonly property var profile: gameId ? GameState.profileFor(gameId) : ({})
    spacing: 16
    ChoiceGroup {
        width: parent.width; icon: "speed"; title: "Profile"; detail: choices.own ? "Only for this game" : "Uses the next-game setting"
        options: [{id: "next", name: "Next-game setting"}, {id: "saver", name: "Saver · 40", icon: "eco"}, {id: "balanced", name: "Balanced · 60", icon: "balance"}, {id: "max", name: "Max", icon: "rocket_launch"}, {id: "custom", name: "Custom", icon: "tune"}]
        current: choices.own ? choices.own.preset : "next"
        onPicked: id => {
            if (id === "next") GameState.setOwnProfile(choices.gameId, null);
            else if (id === "custom") GameState.setOwnProfile(choices.gameId, Object.assign({preset: "custom", power: "balanced", fpsLimit: 60}, choices.own && choices.own.preset === "custom" ? choices.own : {}));
            else GameState.setOwnProfile(choices.gameId, {preset: id});
        }
    }
    ChoiceGroup {
        visible: !!choices.own && choices.own.preset === "custom"; width: parent.width; icon: "speed"; title: "Frame limit"; detail: Compositor.gamescope ? "gamescope" : "MangoHud"
        options: [0, 30, 40, 45, 60, 72, 90, 120, 144].map(v => ({id: v, name: v ? String(v) : "Off"}))
        current: choices.own ? choices.own.fpsLimit || 0 : 0
        onPicked: id => GameState.setOwnProfile(choices.gameId, Object.assign({}, GameState.ownProfile(choices.gameId), {fpsLimit: id}))
    }
    ChoiceGroup {
        visible: !!choices.own && choices.own.preset === "custom"; width: parent.width; icon: "bolt"; title: "Power profile"; detail: "powerprofilesctl"
        options: [{id: "power-saver", name: "Saver", icon: "eco"}, {id: "balanced", name: "Balanced", icon: "balance"}, {id: "performance", name: "Performance", icon: "rocket_launch"}]
        current: choices.own ? choices.own.power || "balanced" : "balanced"
        onPicked: id => GameState.setOwnProfile(choices.gameId, Object.assign({}, GameState.ownProfile(choices.gameId), {power: id}))
    }
    MText { width: parent.width; wrapMode: Text.Wrap; text: "Applied when the game starts and undone when it quits. Now: " + (choices.profile.name || "") + " · " + (choices.profile.fpsLimit ? choices.profile.fpsLimit + " FPS" : "no frame limit"); role: "label"; color: Theme.subtext }
}
