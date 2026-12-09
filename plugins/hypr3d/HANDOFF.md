# Hypr3D handoff, 2026-11-06 23:15

Hypr3D is Opal's walkable 3D room plugin for Hyprland 0.56. The station has just been rebuilt around an atrium and a real elevator. The user now wants **multiplayer and better UI first**, with **voice instead of text chat** and **general spatial audio**. None of those three is started.

Read first: the `opal-hypr3d-atrium`, `opal-hypr3d`, `opal-delegate-small-stuff`, `opal-decide-dont-ask`, `opal-foolproof`, `opal-bar-design-rules` and `opal-alignment` memory notes.

## Do these in order

1. Finish the world that is baking now (section below). It is one install away from being in the user's hands.
2. Multiplayer that two Hyprland machines can really play, with the people panel as the first UI work.
3. Voice and spatial audio.
4. Getting through home routers.
5. The standalone Windows and Linux app.

Robots, rideables, gravity tools and the portal gun were chosen in the grilling, but they wait until after this. No robot code exists.

## Finish the world

**A CPU bake was started at 23:06** as user service `opal-bake`, with a 9 GB memory cap. It covers every module, from a frozen copy of the world code in `~/.cache/opal/hypr3d-work/bake-src`, and writes into `~/.cache/opal/hypr3d-dev-worlds/station`. The log is `~/.cache/opal/hypr3d-work/logs/bake.log`. Expect about two hours; that is an estimate, and the world is bigger than anything timed so far.

```bash
systemctl --user is-active opal-bake    # the unit is removed when it ends, so also check the log
grep -E '^baked|world written|Traceback' ~/.cache/opal/hypr3d-work/logs/bake.log
```

It runs under the user manager, outside the login session, and lingering is on for this user, so it should survive a logout; check it after one, because that has not been tested. A reboot kills it. It can be resumed with `--only` naming the modules that have no `baked` line. Each module's light and geometry are written together, so a partial run stays consistent. If it died, restart from `bake-src` or from `worlds/`.

Do not start a second Blender or any rig while it runs (see "The crash").

Once `world written` appears:

```bash
cd ~/lunaos/opal/plugins/hypr3d
W=~/.cache/opal/hypr3d-dev-worlds/station
python3 worlds/shrink_textures.py $W      # small textures only. Light stays valid. Measured 384 -> 210 MB on three modules.
rm -f $W/probes.cache                     # open the world once in a rig until it reappears, 48 probes now
```

Then, in a rig on the baked world, check all of this, because none of it has been tested together:
- The ride with a real click on the panel, and calling the car from a landing. Both worked on the no-light world, before doors and beds were merged. The panel is at pitch about -14 from `{25.5, 1.62, -19.6}`, yaw 0.
- Doors slide as the player walks up. Seen closed, and open near the player, in screenshots only.
- Close-up shots of the beds in a cabin and the player's room, which were never seen because quarters had not loaded yet. Bunks were seen and look good.
- First-entry load time, and `tests/real_shell_test.sh`, which **must pass before any install**.
- `tests/expansion_test.sh` is written around the capsule and needs rewriting for the elevator.

Then `bash build.sh`, copy the world to `~/.local/share/opal/hypr3d/worlds/station` with a backup, and ask for a re-login. `activate.sh` hot-swaps, but Hyprland crashed around unloads earlier, so prefer the login.

## What the user can already see, and what they cannot

Live since the 22:55 login:
- The installed plugin is the 20:59 build, with the watch face fixed but the old station.
- The Start menu's `launchNew` fix (installed `StartMenu.qml`).
- Opal's Super+Esc bind removed from both `hyprland.lua` copies.

Everything else below is built but not installed. **Nothing is committed.** `plugins/hypr3d/` is entirely untracked and `src/hyprland.lua` is modified. Other sessions have unrelated uncommitted work on `main`, so never `git add -A`, and never copy `src/` over the installed shell.

Built this session, in the tree, compiling at 23:12:
- `worlds/decks.py`: atrium, Reactor -30, Engineering -13, Main 0, Crew 8.5, Bridge 16, and the car.
- `worlds/furnish.py`, `worlds/furnish_big.py`: 543 placements, with a shared decimated model cache.
- `worlds/doors.py`, plus `updateDoors` and `luaDoors`.
- `bed()` in `worlds/expansion.py` and `soft_box` in `worlds/worldkit.py`.
- The elevator in `updatePod` in `src/Game/Interact.inl`.
- Collision trees on background threads, in `main.cpp`.
- 48 probes.
- Docked fullscreen, through `fs:screen:<addr>` and `fs:off:<addr>` in `on_use`. It has to use the Lua dispatcher `hl.dsp.window.fullscreen_state`, because `setFullscreenMode` cannot hold client-only fullscreen.
- A row of Opal tiles in `openArc`, routed through `shell:<ipc>`.

Unverified:
- The real YouTube button in a browser. A GTK client asking for fullscreen worked.
- The tile label fit-to-width in `CHud::makeTile`.
- Super+Esc on a docked window in client fullscreen. The agent that added it warns the `isFullscreen` branch above may catch it first; if the rig shows that, call `clearDockedClientFullscreen` in that branch too.
- Undocking while fullscreen.
- The Search, Clipboard, Screenshot, Workspaces, Appearance and Power tiles, which were never clicked.
- Whether a real game or browser gets a monitor-sized box after the brief internal fullscreen.

## The crash

The whole machine went down at about 22:51. The journal simply stops at 22:51:06 with no shutdown, out-of-memory kill or GPU error, so **the cause is unknown**. At the time a bake, a stuck test rig (a tour had hit its timeout with no cleanup trap), background agents and desktop apps were all running.

Rules since then: one Blender at a time, with a memory cap; no rigs during a bake; every rig script traps EXIT, INT and TERM and stops the rig; working files in `~/.cache/opal/hypr3d-work`, because the scratchpad is on tmpfs and a crash wipes it.

Other segfaults on record are not Hypr3D's: Hyprland dying on exit inside Aquamarine (`CDRMBackend::flushAsyncCommitEvents`, at 20:46 and 22:55), and Claude Code itself at 21:26. `ydotoold.service` also fails every 3 s, on a path under `/home/johnlol`, 15000+ times so far. It is harmless to this work and out of scope, but worth telling the user.

## Multiplayer

### What exists

`net/src/main.rs` (334 lines, the `opal3d-net` helper) and `src/Net/NetClient.*`. The compositor never touches the network: the plugin swaps fixed-size records with the helper over a local datagram socket. `hypr3d.net(path)` connects to a helper, and `hypr3d.players()` lists players.

- Host and join, with the link `opal3d://host:port#<64 hex key>`. XChaCha20-Poly1305 with the key in the link; a random nonce per packet; per-client sequence numbers reject replays of poses.
- The host relays poses at 20 Hz to up to 15 others. Names are 24 bytes and cleaned. Poses are range-checked in both the helper and the plugin.
- `tests/two_players_test.sh` runs two rigs and an intruder with the wrong key.

### What is missing

- **Nothing starts the helper.** Only the test does. `build.sh` does not build or install it, and the loader does not launch it.
- No way to invite or join in the room, and no player name setting.
- Only poses are shared. Each machine runs its own elevator, doors, lights, gravity and props.
- Figures are a placeholder (`GLScene::drawAvatars`), with no name tags.
- Works only where the host's address and port can be reached. `guess_address` gives the LAN address, and there is no router help.
- No way to tell the player a connection failed. The helper exits with a message on stderr.

### Standing decisions from the user

- Friends on Windows and Linux join through a standalone app; Hyprland users can use the plugin. The host runs the station on their PC, friends join by invite link, and it saves when the host leaves.
- Friends' view of real windows is a choice of options: hidden until shared, shared with hand-over, or everything visible.
- **Voice replaces text chat** ("chat should be voice chat", 2026-11-06, replacing the earlier "with text chat"). Proximity voice plus a wrist radio that reaches anyone, from the second grilling.
- **More general spatial audio**, not only voice.

### Calls I made, which the user can veto

- Plugin to plugin first, because the standalone app needs its own renderer and is a much larger job.
- The host is the authority on shared state. Do not start the bigger split of game logic out of the compositor just for this: keep game logic in the plugin and add a small event channel. That split is only needed for the standalone app, so revisit it there.

### Build plan

1. **Helper lifecycle.** `build.sh` builds and installs `opal3d-net` beside the plugin. The Lua loader starts it, as its own process, on `view:open`, and stops it on `view:closed` and on Leave, the same way `opal3d-status.sh` runs. Never block the compositor on it, and never parse anything from the network in the plugin beyond checked fixed records.
2. **Event channel.** Add a reliable ordered kind to the protocol: sequence, ack, resend, with a small payload and a size limit. Extend the local socket with event records, keeping them fixed-size and validated. Everything off the network stays untrusted: anyone with the link can send anything, so check every field, and never let an event run a command or touch a window.
3. **Shared state, host decides.**
   - Elevator: clients send a request, and the host broadcasts `{stop, dest, state, t}`. Auto-call must consider all players. The rider hold stays local. Start from `podSend` and `updatePod`.
   - Doors: `updateDoors` only checks the local camera; open when any player is near. No network state needed.
   - Lights: `luaLight`, as events, with a snapshot for joiners.
   - Gravity zones: `luaGravity`.
   - Loose props: host simulates, others follow. This is the hard one, so do it last.
   - Joiners get a full snapshot.
   - Late or lost host: say so plainly and return to solo.
4. **Figures.** A real figure with a walk, a name tag drawn as a card, and a talking indicator. `drawArm`'s limb builder in `GLScene.cpp` is a start.
5. **Saving when the host leaves.** Not designed yet.
6. **Windows.** Hidden by default. Sharing means streaming a window's pixels to others, which is a separate piece of work and a privacy-sensitive one. Default to nothing leaving the machine.

Check `hypr3d.players()` and the rig test keep working at each step. Two rigs cost more than one, so not during a bake.

### Routers

There is no help yet, so this only works on a LAN or with a forwarded port. The likely first step is UPnP or NAT-PMP plus a STUN lookup in the helper, for the public address in the link. **Ask the user before depending on any third-party relay or STUN server**, because it is an outward-facing dependency; some networks will need one anyway. None of this has been researched or tested.

## Voice and spatial audio

The plugin has **no audio at all** today. `pipewire` 1.6.10 and `opus` 1.6.1 are installed on this machine, with headers. Nothing below is built or tested; the crates named are suggestions to check.

**Keep all of it out of the compositor.** Real-time audio in a Hyprland plugin risks stalling or crashing the desktop. It belongs in the helper. My recommendation is one helper process that always runs while the room is open, so sound works solo, with networking off until someone invites: this matches the earlier "solo is a locally hosted game" plan.

The plugin sends the helper a listener pose and sound events over the local socket. The helper does the rest.

**Voice:**
- Capture through PipeWire, encode with Opus at 20 ms, and encrypt with the same key.
- The host relays without mixing. Each listener runs a jitter buffer per speaker, decodes and spatialises.
- Proximity voice falls off with distance. Room-based occlusion from `world.places` is cheap and good enough at first.
- The wrist radio ignores distance, with a radio filter so it reads as a radio.
- The user has not been asked: open mic or push-to-talk. My call would be push-to-talk off by default with an obvious mute, but make it a setting. Nothing may open the microphone until the player joins a game, and the state must always be visible.
- Sending voice is outward-facing, and a test must never open the real microphone or play to real speakers. Use null PipeWire sinks and sources in tests, and take the same care as the "never click volume" rule.
- Do not use LXST for this. It is CC BY-NC-ND (see `opal-messages`).

**General spatial audio:**
- Emitters in the world, as `world["sounds"]`: reactor hum, machinery, the beam, elevator motor and arrival chime, door slides, room tones by place, footsteps, thrown props landing, and other players' footsteps.
- Stereo panning plus distance is the first target; proper HRTF can come later.
- Assets: Poly Haven has none. They must be CC0, fetched at build time and never at runtime, matching the assets rule; check each licence.
- **Windows as sound sources:** a window's audio coming from where it stands in the room, so a docked YouTube video sounds like it is on that wall, is the most striking use. It would mean finding the PipeWire stream by the window's process and panning it from the helper. Browsers often share one process across windows, so this will not always map cleanly, and it changes the routing of the user's real audio, so it must be restored exactly when the room closes. It is unresearched, so try it on a null sink first.

## UI

"Better UI" was said without details, so look at it and propose. Per `opal-design-full-html`, design rounds are one working HTML artifact with real fonts, started without asking. Per `opal-decide-dont-ask`, do not end rounds with question lists.

Needed for multiplayer, all plain words and hard to get stuck in (`opal-foolproof`):
- A people panel in the Tab panels: who is here, talking now, mute, and a volume per person.
- Invite: starts hosting and copies the link. Join: reads a link from the clipboard, and registers `opal3d://` as a link handler.
- Your name, and your mic and mute state, always visible.
- A plain message when a connection fails. A radio indicator on the watch.

Known weak spots:
- The Tab grid has five rows and is getting crowded; it needs a rethink more than another row. `openArc` in `Interact.inl`.
- The watch's arm is a fat tube with a loose ring for a strap and a blob for a hand. The user raised rotation, which is fixed, and has not complained about its look.
- Rooms pop in on first entry: over 40 s in the rig before shrinking textures. Modules decode and upload independently (`CMapModel::poll`, one texture per frame per model) with no loading state. At least needs a message, and possibly nearest-first loading. Worst frames were still around 1.5 to 2 s in the rig, with the cause not traced after the collision trees moved off the frame thread; it may be probe capture without a cache.
- The bar pops off instantly instead of animating (shell work).

## Other open world issues

- The hub has a tall directory pillar that was moved once; check it. Some rooms are still sparse: the workshop and the middle of the machine hall.
- The turbine and generators are bevelled boxes. Worth real shapes later.
- The rider cannot walk around the car while it moves.
- Falling down the shaft lands in the Reactor with no harm. That is allowed.

## Commands

`rtk` from CLAUDE.md is not installed in this shell, so use plain commands.

```bash
cd ~/lunaos/opal/plugins/hypr3d

# Compile. Always with the lock, since parallel agents share this folder.
cd ~/.cache/opal/hypr3d-build/build && flock ~/.cache/opal/hypr3d-build/.lock make -j4 2>&1 | grep -E 'error|Built target hypr3d'

# A world without light, about 5 min, from a frozen copy with a memory cap
~/.cache/opal/hypr3d-work/scripts/export.sh

# Offscreen tour and sheets. Read tour.sh for how a private stage and world are set.
~/.cache/opal/hypr3d-work/scripts/tour.sh
python3 ~/.cache/opal/hypr3d-work/scripts/sheet.py DIR '*.png' OUT.png 3

# Network helper
cd net && cargo build --release
```

Camera conventions: `teleport({x,y,z}, yaw, pitch)`, where yaw t looks along (sin t, -cos t). A model at yaw y faces (sin y, cos y). Both got chairs backwards this session, so check. Give the world about 45 s to load before judging a room in a rig.

## Tests and rig rules

All offscreen in `tests/` through `rig.sh`. Set `H3D_RIG_STATE`, `H3D_STAGE` and `OPAL_3D_WORLDS` to private paths, and never point a rig at the live world, because a stale probe cache gets rewritten in place.

| Test | Covers |
|---|---|
| `real_shell_test.sh OUT` | Real config, shell and a reload. Required before any install. |
| `perf_test.sh OUT` | Worst frame per action. |
| `focus_ping_test.sh OUT` | Focus, Super+F, watch messages. |
| `games_test.sh`, `popups_*.sh`, `fullscreen_test.sh`, `monitor_open_test.sh` | Games, menus, crash safety with the real shell. |
| `two_players_test.sh OUT` | Two rigs and an intruder. |
| `~/.cache/opal/hypr3d-work/scripts/fs-*.sh` | Docked fullscreen, from Super+F and from a client. Not in the repo. |

- Never open visible windows on the user's screen, and check `hyprctl clients` for strays afterwards.
- Never click volume or music in a rig. Same for anything that would use the real mic or speakers.
- `pkill -f` with a pattern in your own command kills your own shell, and `pgrep -f` counts it.
- To reach the user in the station: `./ping.sh "message"`.

## Working with this user

Small requests go to Haiku agents at low or medium effort, with a precise brief, and the main job keeps moving. **Never stop running work to handle a side request.** Freeze any code a long job reads, so agents can edit meanwhile. Agents must use the build lock, and no Blender or rig while a bake runs.

Make the remaining calls and report them. Keep updates short. Say plainly what is unverified and which bugs were yours. Never claim a cause you have not proven: this session wrongly claimed one cause for a kitty bug that later "fixed itself", and it was not what fixed it.
