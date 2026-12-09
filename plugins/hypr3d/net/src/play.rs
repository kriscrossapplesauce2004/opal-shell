//! `opal3d-net play`: an MCP server over stdin and stdout that lets an AI assistant join a game as a player.
//! It runs an ordinary `opal3d-net join` and speaks to it over the local socket, exactly as the plugin does, so the
//! host sees just another player. It has no body and no eyes: it knows the world from the map file and what others report.

use crate::wire::{ENTRY, NAME, POSE};
use serde_json::{json, Value};
use std::collections::{BTreeSet, VecDeque};
use std::io::{BufRead, Write};
use std::os::unix::net::UnixDatagram;
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const WALK_SPEED: f32 = 3.2;
const EYE: f32 = 1.62;
const FOLLOW_GAP: f32 = 1.8;
const REC_POSE: u8 = 0x01;
const REC_EVENT: u8 = 0x02;
const REC_LEAVE: u8 = 0x03;
const REC_NAME: u8 = 0x04;
const REC_PEERS: u8 = 0x11;
const REC_FROM: u8 = 0x12;
const REC_STATUS: u8 = 0x13;
const EV_PORTAL: u8 = 1;
const EV_LIGHT: u8 = 2;
const EV_POD_REQ: u8 = 3;
const EV_POD_STATE: u8 = 4;
const EV_GRAVITY: u8 = 5;
const EV_SAY: u8 = 6;
const EV_PROP: u8 = 7;
const FLAG_GUN: u8 = 1;
const FLAG_TALK: u8 = 2;
const FLAG_MUTE: u8 = 4;
const FLAG_RADIO: u8 = 8;

#[derive(Clone, Copy, Default, Debug, PartialEq)]
struct V3 {
    x: f32,
    y: f32,
    z: f32,
}

impl V3 {
    fn dist(self, o: V3) -> f32 {
        ((self.x - o.x).powi(2) + (self.y - o.y).powi(2) + (self.z - o.z).powi(2)).sqrt()
    }
    fn toward(self, o: V3, step: f32) -> V3 {
        let d = self.dist(o);
        if d <= step || d < 1e-4 {
            return o;
        }
        let t = step / d;
        V3 { x: self.x + (o.x - self.x) * t, y: self.y + (o.y - self.y) * t, z: self.z + (o.z - self.z) * t }
    }
    fn round(self) -> [f32; 3] {
        [(self.x * 100.0).round() / 100.0, (self.y * 100.0).round() / 100.0, (self.z * 100.0).round() / 100.0]
    }
}

#[derive(Clone)]
struct Peer {
    slot: u8,
    name: String,
    at: V3,
    yaw: f32,
    pitch: f32,
    flags: u8,
}

#[derive(Clone)]
struct Place {
    name: String,
    eye: V3,
    yaw: f32,
    min: Option<V3>,
    max: Option<V3>,
}

#[derive(Clone)]
struct PodStop {
    name: String,
    at: V3,
    yaw: f32,
}

#[derive(Clone)]
struct Prop {
    id: String,
    kind: String,
    at: V3,
    rot: [f32; 4],
    vel: V3,
}

#[derive(Clone)]
struct GravityZone {
    name: String,
    levels: Vec<f32>,
    level: usize,
}

#[derive(Clone)]
struct Seat {
    name: String,
    eye: V3,
    yaw: f32,
}

#[derive(Clone)]
struct Hotspot {
    name: String,
    at: V3,
    prompt: String,
}

#[derive(Clone)]
struct Screen {
    name: String,
    at: V3,
    role: String,
}

#[derive(Clone, Copy, Default)]
struct Portal {
    on: bool,
    at: V3,
    n: V3,
    up: V3,
}

#[derive(Clone)]
struct ChatMsg {
    from: u8,
    name: String,
    text: String,
    age_s: f32,
}

#[derive(Clone, Copy)]
struct PodLive {
    stop: usize,
    dest: usize,
    state: u8,
    y: f32,
    t: f32,
    from_y: f32,
}

#[derive(Default, Clone)]
struct World {
    places: Vec<Place>,
    pods: Vec<PodStop>,
    decks: Vec<String>,
    lights: Vec<String>,
    light_pos: Vec<(String, V3)>,
    props: Vec<Prop>,
    gravity: Vec<GravityZone>,
    seats: Vec<Seat>,
    hotspots: Vec<Hotspot>,
    screens: Vec<Screen>,
}

#[derive(Clone)]
enum EmoteKind {
    Nod,
    Shake,
    Wave,
    Jump,
    Spin,
    Dance,
    Bow,
}

#[derive(Clone)]
enum RidePhase {
    Approach(V3),
    WaitCall(usize, f32),
    Board(V3, usize),
    Riding(usize, f32),
    Exit(V3),
}

#[derive(Clone)]
enum Goal {
    Idle,
    Walk(V3),
    Follow(String, Vec<V3>),
    Orbit(String, f32, f32),
    RidePod(RidePhase),
    Emote(EmoteKind, f32, f32, V3, f32, f32),
    Tour(Vec<V3>, usize, f32),
}

struct Game {
    slot: u8,
    name: String,
    at: V3,
    yaw: f32,
    pitch: f32,
    gun: bool,
    goal: Goal,
    peers: Vec<Peer>,
    state: u8,
    reason: u8,
    outbox: Vec<Vec<u8>>,
    leave: bool,
    chat: VecDeque<ChatMsg>,
    last_said: [String; 16],
    portals: [[Portal; 2]; 16],
    lights_off: BTreeSet<String>,
    pod: PodLive,
    props: Vec<Prop>,
    held_prop: Option<usize>,
    gravity: Vec<GravityZone>,
    pods: Vec<PodStop>,
}

// Reads a world.lua: a Lua table of plain values. Anything else in the file is an error, because it is never run.
struct LuaTable<'a> {
    text: &'a [u8],
    at: usize,
}

impl LuaTable<'_> {
    fn space(&mut self) {
        loop {
            while self.at < self.text.len() && self.text[self.at].is_ascii_whitespace() {
                self.at += 1;
            }
            if self.text[self.at..].starts_with(b"--") {
                while self.at < self.text.len() && self.text[self.at] != b'\n' {
                    self.at += 1;
                }
            } else {
                return;
            }
        }
    }
    fn word(&mut self) -> String {
        let start = self.at;
        while self.at < self.text.len() && (self.text[self.at].is_ascii_alphanumeric() || matches!(self.text[self.at], b'_' | b'.' | b'-' | b'+')) {
            self.at += 1;
        }
        String::from_utf8_lossy(&self.text[start..self.at]).into_owned()
    }
    fn string(&mut self) -> Option<String> {
        let quote = self.text[self.at];
        self.at += 1;
        let mut out = Vec::new();
        while self.at < self.text.len() && self.text[self.at] != quote {
            if self.text[self.at] == b'\\' {
                self.at += 1;
            }
            out.push(*self.text.get(self.at)?);
            self.at += 1;
        }
        self.at += 1;
        Some(String::from_utf8_lossy(&out).into_owned())
    }
    fn value(&mut self) -> Option<Value> {
        self.space();
        match *self.text.get(self.at)? {
            b'{' => self.table(),
            b'"' | b'\'' => self.string().map(Value::String),
            _ => match self.word().as_str() {
                "true" => Some(Value::Bool(true)),
                "false" => Some(Value::Bool(false)),
                "nil" => Some(Value::Null),
                number => number.parse::<f64>().ok().map(|n| json!(n)),
            },
        }
    }
    fn table(&mut self) -> Option<Value> {
        self.at += 1;
        let mut list = Vec::new();
        let mut map = serde_json::Map::new();
        loop {
            self.space();
            match *self.text.get(self.at)? {
                b'}' => {
                    self.at += 1;
                    break;
                }
                b',' | b';' => self.at += 1,
                b'[' => {
                    self.at += 1;
                    self.space();
                    let key = self.value()?;
                    self.space();
                    self.at += 1;
                    self.space();
                    self.at += 1;
                    let value = self.value()?;
                    map.insert(key.as_str().map(String::from).unwrap_or_else(|| key.to_string()), value);
                }
                _ => {
                    let saved = self.at;
                    let word = self.word();
                    self.space();
                    if !word.is_empty() && self.text.get(self.at) == Some(&b'=') {
                        self.at += 1;
                        let value = self.value()?;
                        map.insert(word, value);
                    } else {
                        self.at = saved;
                        list.push(self.value()?);
                    }
                }
            }
        }
        Some(if map.is_empty() { Value::Array(list) } else { Value::Object(map) })
    }
}

fn parse_lua(text: &str) -> Option<Value> {
    let start = text.find('{')?;
    LuaTable { text: text.as_bytes(), at: start }.value()
}

fn v3(value: &Value) -> Option<V3> {
    let a = value.as_array()?;
    Some(V3 { x: a.first()?.as_f64()? as f32, y: a.get(1)?.as_f64()? as f32, z: a.get(2)?.as_f64()? as f32 })
}

fn load_world(path: &str) -> World {
    let mut world = World::default();
    let Some(root) = std::fs::read_to_string(path).ok().and_then(|t| parse_lua(&t)) else { return world };
    for place in root["places"].as_array().into_iter().flatten() {
        if let (Some(name), Some(eye)) = (place["name"].as_str(), v3(&place["eye"])) {
            let yaw = place["yaw"].as_f64().unwrap_or(0.0) as f32;
            let min = v3(&place["min"]);
            let max = v3(&place["max"]);
            world.places.push(Place { name: name.to_string(), eye, yaw: yaw.to_radians(), min, max });
        }
    }
    for pod in root["pods"].as_array().into_iter().flatten() {
        if let Some(name) = pod["name"].as_str() {
            let at = v3(&pod["at"]).unwrap_or(V3 { x: 25.5, y: 0.0, z: -20.4 });
            let yaw = (pod["yaw"].as_f64().unwrap_or(0.0) as f32).to_radians();
            world.pods.push(PodStop { name: name.to_string(), at, yaw });
            world.decks.push(name.to_string());
        }
    }
    if let Some(lights) = root["lights"].as_object() {
        let mut names: Vec<String> = lights.keys().cloned().collect();
        names.sort();
        for k in &names {
            if let Some(pos) = v3(&lights[k]["position"]) {
                world.light_pos.push((k.clone(), pos));
            }
        }
        world.lights = names;
    }
    if let Some(props) = root["props"].as_object() {
        let mut list = Vec::new();
        for (kind, entries) in props {
            for (idx, entry) in entries.as_array().into_iter().flatten().enumerate() {
                if let Some(at) = v3(&entry["at"]) {
                    list.push(Prop { id: format!("p_{kind}_{}", idx + 1), kind: kind.clone(), at, rot: [0.0, 0.0, 0.0, 1.0], vel: V3::default() });
                }
            }
        }
        // Sort lexicographically by scene object name to match Netplay.inl g_netProps ordering.
        list.sort_by(|a, b| a.id.cmp(&b.id));
        world.props = list;
    }
    if let Some(gz) = root["gravity_zones"].as_object() {
        let mut names: Vec<String> = gz.keys().cloned().collect();
        names.sort();
        for name in names {
            let entry = &gz[&name];
            let levels: Vec<f32> = entry["levels"].as_array().into_iter().flatten().filter_map(|v| v.as_f64().map(|n| n as f32)).collect();
            let start = entry["start"].as_u64().unwrap_or(1).saturating_sub(1) as usize;
            if !levels.is_empty() {
                world.gravity.push(GravityZone { name, level: start.min(levels.len() - 1), levels });
            }
        }
    }
    if let Some(seats) = root["seats"].as_object() {
        let mut names: Vec<String> = seats.keys().cloned().collect();
        names.sort();
        for name in names {
            if let Some(eye) = v3(&seats[&name]["eye"]) {
                let yaw = (seats[&name]["yaw"].as_f64().unwrap_or(0.0) as f32).to_radians();
                world.seats.push(Seat { name, eye, yaw });
            }
        }
    }
    if let Some(hotspots) = root["hotspots"].as_object() {
        let mut names: Vec<String> = hotspots.keys().cloned().collect();
        names.sort();
        for name in names {
            if let Some(at) = v3(&hotspots[&name]["center"]) {
                let prompt = hotspots[&name]["prompt"].as_str().unwrap_or("").to_string();
                world.hotspots.push(Hotspot { name, at, prompt });
            }
        }
    }
    if let Some(screens) = root["screens"].as_object() {
        let mut names: Vec<String> = screens.keys().cloned().collect();
        names.sort();
        for name in names {
            if let Some(at) = v3(&screens[&name]["position"]) {
                let role = screens[&name]["role"].as_str().unwrap_or("window").to_string();
                world.screens.push(Screen { name, at, role });
            }
        }
    }
    world
}

fn default_world() -> String {
    let home = std::env::var("HOME").unwrap_or_default();
    let dir = std::env::var("OPAL_3D_WORLDS").unwrap_or_else(|_| format!("{home}/.local/share/opal/hypr3d/worlds/"));
    let next = format!("{dir}station.next/world.lua");
    if std::path::Path::new(&next).exists() {
        next
    } else {
        format!("{dir}station/world.lua")
    }
}

fn place_at(world: &World, at: V3) -> String {
    for p in &world.places {
        if let (Some(mn), Some(mx)) = (p.min, p.max) {
            if at.x >= mn.x && at.x <= mx.x && at.y >= mn.y && at.y <= mx.y && at.z >= mn.z && at.z <= mx.z {
                return p.name.clone();
            }
        }
    }
    world
        .places
        .iter()
        .min_by(|a, b| a.eye.dist(at).total_cmp(&b.eye.dist(at)))
        .map(|p| p.name.clone())
        .unwrap_or_else(|| "somewhere".into())
}

fn yaw_to(from: V3, to: V3) -> Option<f32> {
    let (dx, dz) = (to.x - from.x, to.z - from.z);
    (dx * dx + dz * dz > 0.0004).then(|| dx.atan2(-dz))
}

fn pitch_to(from: V3, to: V3) -> f32 {
    let (dx, dy, dz) = (to.x - from.x, to.y - from.y, to.z - from.z);
    let horiz = (dx * dx + dz * dz).sqrt();
    if horiz < 1e-4 && dy.abs() < 1e-4 {
        0.0
    } else {
        dy.atan2(horiz).clamp(-1.4, 1.4)
    }
}

fn relative_bearing(at: V3, yaw: f32, target: V3) -> &'static str {
    let Some(target_yaw) = yaw_to(at, target) else { return "here" };
    let mut diff = (target_yaw - yaw).rem_euclid(std::f32::consts::TAU);
    if diff > std::f32::consts::PI {
        diff -= std::f32::consts::TAU;
    }
    let deg = diff.to_degrees();
    if deg.abs() <= 35.0 {
        "ahead"
    } else if deg.abs() >= 145.0 {
        "behind"
    } else if deg > 0.0 {
        "right"
    } else {
        "left"
    }
}

fn f32_le(bytes: &[u8], off: usize) -> f32 {
    bytes.get(off..off + 4).and_then(|s| s.try_into().ok()).map(f32::from_le_bytes).unwrap_or(0.0)
}

fn push_f32(out: &mut Vec<u8>, v: f32) {
    out.extend_from_slice(&v.to_le_bytes());
}

fn prop_packet(order: usize, p: &Prop) -> Vec<u8> {
    let mut rec = vec![REC_EVENT, EV_PROP, (order & 0xff) as u8, ((order >> 8) & 0xff) as u8];
    for f in [p.at.x, p.at.y, p.at.z, p.rot[0], p.rot[1], p.rot[2], p.rot[3], p.vel.x, p.vel.y, p.vel.z] {
        push_f32(&mut rec, f);
    }
    rec
}

// Keeps the player moving and tells the helper where they are, twenty times a second.
fn tick(game: &Arc<Mutex<Game>>, socket: UnixDatagram, helper: String) {
    let mut buffer = [0u8; 2048];
    let mut last = Instant::now();
    loop {
        std::thread::sleep(Duration::from_millis(50));
        let dt = last.elapsed().as_secs_f32().min(0.25);
        last = Instant::now();
        let mut g = game.lock().unwrap();
        while let Ok(size) = socket.recv(&mut buffer) {
            read_record(&mut g, &buffer[..size]);
        }
        if g.leave {
            let _ = socket.send_to(&[REC_LEAVE], &helper);
            return;
        }
        if g.state == 2 {
            return;
        }
        step(&mut g, dt);
        let mut pose = vec![REC_POSE];
        for value in [g.at.x, g.at.y, g.at.z, g.yaw, g.pitch] {
            pose.extend_from_slice(&value.to_le_bytes());
        }
        pose.push(if g.gun { FLAG_GUN } else { 0 });
        let _ = socket.send_to(&pose, &helper);
        for record in std::mem::take(&mut g.outbox) {
            let _ = socket.send_to(&record, &helper);
        }
    }
}

fn read_record(g: &mut Game, data: &[u8]) {
    match data.first() {
        Some(&REC_STATUS) if data.len() == 5 => {
            g.state = data[1];
            g.reason = data[2];
            if data[3] < 16 {
                g.slot = data[3];
            }
        }
        Some(&REC_PEERS) if data.len() >= 2 && data.len() == 2 + data[1] as usize * ENTRY => {
            g.peers = data[2..]
                .chunks_exact(ENTRY)
                .map(|e| {
                    let f = |i: usize| f32::from_le_bytes([e[1 + i * 4], e[2 + i * 4], e[3 + i * 4], e[4 + i * 4]]);
                    let raw = &e[2 + POSE..2 + POSE + NAME];
                    let end = raw.iter().position(|b| *b == 0).unwrap_or(NAME);
                    Peer {
                        slot: e[0],
                        name: String::from_utf8_lossy(&raw[..end]).into_owned(),
                        at: V3 { x: f(0), y: f(1), z: f(2) },
                        yaw: f(3),
                        pitch: f(4),
                        flags: e[1 + POSE],
                    }
                })
                .collect();
        }
        Some(&REC_FROM) if data.len() >= 3 => {
            let from = data[1];
            let ev = &data[2..];
            match ev.first().copied() {
                Some(EV_PORTAL) if ev.len() == 40 => {
                    let owner = (ev[1] as usize).min(15);
                    let which = (ev[2] as usize) & 1;
                    let on = ev[3] != 0;
                    let at = V3 { x: f32_le(ev, 4), y: f32_le(ev, 8), z: f32_le(ev, 12) };
                    let n = V3 { x: f32_le(ev, 16), y: f32_le(ev, 20), z: f32_le(ev, 24) };
                    let up = V3 { x: f32_le(ev, 28), y: f32_le(ev, 32), z: f32_le(ev, 36) };
                    g.portals[owner][which] = Portal { on, at, n, up };
                }
                Some(EV_LIGHT) if ev.len() > 2 => {
                    let on = ev[1] != 0;
                    let name = String::from_utf8_lossy(&ev[2..]).into_owned();
                    if on {
                        g.lights_off.remove(&name);
                    } else {
                        g.lights_off.insert(name);
                    }
                }
                Some(EV_POD_REQ) if ev.len() == 2 => {
                    let want = ev[1] as usize;
                    if want < g.pods.len() {
                        g.pod.dest = want;
                        if g.pod.stop != want {
                            g.pod.state = 2;
                        }
                    }
                }
                Some(EV_POD_STATE) if ev.len() == 16 => {
                    g.pod.stop = ev[1] as usize;
                    g.pod.dest = ev[2] as usize;
                    g.pod.state = ev[3];
                    g.pod.y = f32_le(ev, 4);
                    g.pod.t = f32_le(ev, 8);
                    g.pod.from_y = f32_le(ev, 12);
                }
                Some(EV_GRAVITY) if ev.len() == 3 => {
                    let idx = ev[1] as usize;
                    let lvl = ev[2] as usize;
                    if let Some(gz) = g.gravity.get_mut(idx) {
                        if lvl < gz.levels.len() {
                            gz.level = lvl;
                        }
                    }
                }
                Some(EV_SAY) if ev.len() > 2 => {
                    let text: String = String::from_utf8_lossy(&ev[2..]).chars().filter(|c| !c.is_control()).take(180).collect();
                    if !text.is_empty() {
                        let speaker = g
                            .peers
                            .iter()
                            .find(|p| p.slot == from)
                            .map(|p| p.name.clone())
                            .unwrap_or_else(|| format!("Player {from}"));
                        if (from as usize) < g.last_said.len() {
                            g.last_said[from as usize] = text.clone();
                        }
                        if g.chat.len() >= 40 {
                            g.chat.pop_front();
                        }
                        g.chat.push_back(ChatMsg { from, name: speaker, text, age_s: 0.0 });
                    }
                }
                Some(EV_PROP) if ev.len() == 44 => {
                    let order = (ev[2] as usize) | ((ev[3] as usize) << 8);
                    if g.held_prop != Some(order) {
                        if let Some(p) = g.props.get_mut(order) {
                            p.at = V3 { x: f32_le(ev, 4), y: f32_le(ev, 8), z: f32_le(ev, 12) };
                            p.rot = [f32_le(ev, 16), f32_le(ev, 20), f32_le(ev, 24), f32_le(ev, 28)];
                            p.vel = V3 { x: f32_le(ev, 32), y: f32_le(ev, 36), z: f32_le(ev, 40) };
                        }
                    }
                }
                _ => {}
            }
        }
        _ => {}
    }
}

fn step(g: &mut Game, dt: f32) {
    for msg in &mut g.chat {
        msg.age_s += dt;
    }
    let stride = WALK_SPEED * dt;
    let peers = g.peers.clone();
    let prev_at = g.at;
    let mut next_goal: Option<Goal> = None;
    match &mut g.goal {
        Goal::Idle => {}
        Goal::Walk(to) => {
            let to = *to;
            if let Some(yaw) = yaw_to(g.at, to) {
                g.yaw = yaw;
            }
            g.at = g.at.toward(to, stride);
            if g.at == to {
                next_goal = Some(Goal::Idle);
            }
        }
        Goal::Follow(name, trail) => {
            let Some(them) = peers.iter().find(|p| p.name.eq_ignore_ascii_case(name)) else { return };
            // Walking where they walked keeps to the corridors. If they warp or take a portal, so does the follower.
            if them.at.dist(g.at) > 25.0 {
                trail.clear();
                g.at = V3 { x: them.at.x + 1.2, y: them.at.y, z: them.at.z };
                return;
            }
            if trail.last().map_or(true, |t| t.dist(them.at) > 0.4) {
                trail.push(them.at);
            }
            while trail.len() > 1 && trail[0].dist(g.at) < 0.5 {
                trail.remove(0);
            }
            if g.at.dist(them.at) > FOLLOW_GAP {
                if let Some(next) = trail.first().copied() {
                    if let Some(yaw) = yaw_to(g.at, next) {
                        g.yaw = yaw;
                    }
                    g.at = g.at.toward(next, stride);
                }
            } else if let Some(yaw) = yaw_to(g.at, them.at) {
                g.yaw = yaw;
                g.pitch = pitch_to(g.at, them.at);
            }
        }
        Goal::Orbit(name, radius, angle) => {
            if let Some(them) = peers.iter().find(|p| p.name.eq_ignore_ascii_case(name)) {
                *angle = (*angle + dt * 1.35).rem_euclid(std::f32::consts::TAU);
                let target = V3 { x: them.at.x + radius.cos() * *radius * 0.0 + angle.cos() * *radius, y: them.at.y, z: them.at.z + angle.sin() * *radius };
                g.at = g.at.toward(target, stride * 1.5);
                if let Some(yaw) = yaw_to(g.at, them.at) {
                    g.yaw = yaw;
                }
            }
        }
        Goal::RidePod(phase) => {
            let pod_stop = g.pod.stop;
            let pod_state = g.pod.state;
            let pod_y = g.pod.y;
            let dest_stop = match *phase {
                RidePhase::Approach(_) => 0,
                RidePhase::WaitCall(d, _) | RidePhase::Board(_, d) | RidePhase::Riding(d, _) => d,
                RidePhase::Exit(_) => 0,
            };
            let dest_y = g.pods.get(dest_stop).map(|p| p.at.y).unwrap_or(0.0);
            match phase {
                RidePhase::Approach(wait_pos) => {
                    let w = *wait_pos;
                    if let Some(yaw) = yaw_to(g.at, w) {
                        g.yaw = yaw;
                    }
                    g.at = g.at.toward(w, stride);
                    if g.at.dist(w) < 0.05 {
                        next_goal = Some(Goal::Idle);
                    }
                }
                RidePhase::WaitCall(target_idx, elapsed) => {
                    *elapsed += dt;
                    let cur_deck = g.pods.iter().enumerate().min_by(|a, b| (a.1.at.y + EYE - g.at.y).abs().total_cmp(&(b.1.at.y + EYE - g.at.y).abs())).map(|(i, _)| i).unwrap_or(0);
                    let wait_pos = V3 { x: 25.5, y: g.pods.get(cur_deck).map(|p| p.at.y).unwrap_or(0.0) + EYE, z: -17.4 };
                    g.at = g.at.toward(wait_pos, stride);
                    let cabin_here = (pod_stop == cur_deck && pod_state <= 1) || *elapsed > 6.0;
                    if cabin_here && g.at.dist(wait_pos) < 0.25 {
                        let board_pos = V3 { x: 25.5, y: wait_pos.y, z: -20.4 };
                        *phase = RidePhase::Board(board_pos, *target_idx);
                    }
                }
                RidePhase::Board(board_pos, target_idx) => {
                    let b = *board_pos;
                    if let Some(yaw) = yaw_to(g.at, b) {
                        g.yaw = yaw;
                    }
                    g.at = g.at.toward(b, stride);
                    if g.at.dist(b) < 0.1 {
                        g.yaw = 0.0;
                        g.outbox.push(vec![REC_EVENT, EV_POD_REQ, *target_idx as u8]);
                        *phase = RidePhase::Riding(*target_idx, 0.0);
                    }
                }
                RidePhase::Riding(target_idx, elapsed) => {
                    *elapsed += dt;
                    let target_eye = dest_y + EYE;
                    if pod_state == 2 {
                        g.at.y = pod_y + EYE;
                    } else {
                        let wy = target_eye;
                        g.at = g.at.toward(V3 { x: 25.5, y: wy, z: -20.4 }, stride * 1.4);
                    }
                    if (pod_stop == *target_idx && pod_state <= 1 && (g.at.y - target_eye).abs() < 0.25) || (g.at.y - target_eye).abs() < 0.08 {
                        g.at.y = target_eye;
                        *phase = RidePhase::Exit(V3 { x: 25.5, y: target_eye, z: -16.8 });
                    }
                }
                RidePhase::Exit(exit_pos) => {
                    let e = *exit_pos;
                    if let Some(yaw) = yaw_to(g.at, e) {
                        g.yaw = yaw;
                    }
                    g.at = g.at.toward(e, stride);
                    if g.at.dist(e) < 0.08 {
                        next_goal = Some(Goal::Idle);
                    }
                }
            }
        }
        Goal::Emote(kind, t, dur, base_at, base_yaw, base_pitch) => {
            *t += dt;
            let phase = (*t / (*dur).max(0.1)).min(1.0);
            let s = ( *t * 9.0 ).sin();
            match kind {
                EmoteKind::Nod => g.pitch = *base_pitch + s * 0.45,
                EmoteKind::Shake => g.yaw = *base_yaw + s * 0.45,
                EmoteKind::Wave => {
                    g.yaw = *base_yaw + s * 0.25;
                    g.pitch = *base_pitch + ( *t * 18.0 ).sin() * 0.18;
                }
                EmoteKind::Jump => {
                    let arc = (phase * std::f32::consts::PI * 2.0).sin().abs();
                    g.at.y = base_at.y + arc * 0.85;
                }
                EmoteKind::Spin => {
                    g.yaw = *base_yaw + phase * std::f32::consts::TAU * 2.0;
                }
                EmoteKind::Dance => {
                    g.yaw = *base_yaw + s * 0.6;
                    g.pitch = (*t * 14.0).sin() * 0.25;
                    g.at.x = base_at.x + (*t * 6.0).cos() * 0.35;
                    g.at.z = base_at.z + (*t * 6.0).sin() * 0.35;
                    g.at.y = base_at.y + (*t * 12.0).sin().abs() * 0.35;
                }
                EmoteKind::Bow => {
                    let dip = (phase * std::f32::consts::PI).sin();
                    g.pitch = *base_pitch - dip * 0.75;
                    g.at.y = base_at.y - dip * 0.25;
                }
            }
            if *t >= *dur {
                g.at = *base_at;
                g.yaw = *base_yaw;
                g.pitch = *base_pitch;
                next_goal = Some(Goal::Idle);
            }
        }
        Goal::Tour(points, idx, pause) => {
            if let Some(target) = points.get(*idx).copied() {
                if g.at.dist(target) > 0.1 {
                    if let Some(yaw) = yaw_to(g.at, target) {
                        g.yaw = yaw;
                    }
                    g.at = g.at.toward(target, stride);
                } else {
                    *pause += dt;
                    g.yaw += dt * 0.8;
                    if *pause >= 2.2 {
                        *pause = 0.0;
                        *idx += 1;
                    }
                }
            } else {
                next_goal = Some(Goal::Idle);
            }
        }
    }
    if let Some(goal) = next_goal {
        g.goal = goal;
    }
    // Check if the player walked into an active portal pair.
    if prev_at.dist(g.at) > 0.01 {
        'portal: for pair in &g.portals {
            if pair[0].on && pair[1].on {
                for which in 0..2 {
                    let enter = pair[which];
                    let exit = pair[1 - which];
                    if prev_at.dist(enter.at) >= 0.95 && g.at.dist(enter.at) < 0.95 {
                        g.at = V3 { x: exit.at.x + exit.n.x * 1.25, y: exit.at.y, z: exit.at.z + exit.n.z * 1.25 };
                        if exit.n.x.abs() + exit.n.z.abs() > 0.01 {
                            g.yaw = exit.n.x.atan2(-exit.n.z);
                        }
                        break 'portal;
                    }
                }
            }
        }
    }
    // Carry held physics prop in front of the player and broadcast its pose.
    if let Some(order) = g.held_prop {
        let front = V3 { x: g.at.x + g.yaw.sin() * 1.35, y: g.at.y - 0.35 + g.pitch.sin() * 0.6, z: g.at.z - g.yaw.cos() * 1.35 };
        if let Some(prop) = g.props.get_mut(order) {
            prop.at = front;
            prop.vel = V3::default();
            let pkt = prop_packet(order, prop);
            g.outbox.push(pkt);
        }
    }
}

struct Session {
    game: Arc<Mutex<Game>>,
    child: Child,
    socket: String,
}

impl Drop for Session {
    fn drop(&mut self) {
        self.game.lock().unwrap().leave = true;
        std::thread::sleep(Duration::from_millis(120));
        let _ = self.child.kill();
        let _ = self.child.wait();
        let _ = std::fs::remove_file(&self.socket);
        let _ = std::fs::remove_file(format!("{}.plugin", self.socket));
    }
}

fn discover_local_link() -> Option<String> {
    let run = std::env::var("XDG_RUNTIME_DIR").unwrap_or_else(|_| "/tmp".into());
    let mut best: Option<(std::time::SystemTime, String)> = None;
    for entry in std::fs::read_dir(&run).ok()?.flatten() {
        let name = entry.file_name();
        let name = name.to_string_lossy();
        if name.starts_with("hypr3d-") && name.ends_with(".link") {
            if let Ok(text) = std::fs::read_to_string(entry.path()) {
                let trimmed = text.trim().to_string();
                if trimmed.starts_with("opal3d://") {
                    let mtime = entry.metadata().and_then(|m| m.modified()).unwrap_or(std::time::UNIX_EPOCH);
                    if best.as_ref().map_or(true, |(t, _)| mtime >= *t) {
                        best = Some((mtime, trimmed));
                    }
                }
            }
        }
    }
    best.map(|(_, link)| link)
}

fn tools() -> Value {
    let text = |name: &str, description: &str, props: Value, required: Value| json!({"name": name, "description": description, "inputSchema": {"type": "object", "properties": props, "required": required}});
    json!([
        text("join", "Join an Opal 3D game as a player, from an opal3d:// invite link (or pass 'local'/'auto' to join a game hosted on this machine).", json!({"link": {"type": "string", "description": "opal3d:// invite link, or 'local' to auto-detect a local session."}, "name": {"type": "string", "description": "Name shown above your head. Default Claude."}}), json!([])),
        text("leave", "Leave the game.", json!({}), json!([])),
        text("look", "See who is here, where everyone is, what they recently said, where you are, nearby props, portals, elevator status, gravity, and the places, decks and lights you can use.", json!({}), json!([])),
        text("inspect_room", "Inspect a room in detail: its bounds, people inside, lights and their on/off states, physics props, seats, interactive hotspots, and desktop screens.", json!({"room": {"type": "string", "description": "Room/place name (default: the room you are currently in)."}}), json!([])),
        text("read_chat", "Read recent speech messages said by players in the game.", json!({"limit": {"type": "integer", "description": "Maximum messages to return (default 20)."}}), json!([])),
        text("go_to", "Walk to a place by name, or to x, y, z. You walk in a straight line and pass through walls, because you have no body.", json!({"place": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}}), json!([])),
        text("teleport", "Instantly warp to a named place, a deck, next to a player, or to exact x, y, z coordinates.", json!({"place": {"type": "string"}, "player": {"type": "string"}, "deck": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}}), json!([])),
        text("ride_elevator", "Walk to the Atrium elevator, call it, board the glass pod, ride it to the target deck, and step out.", json!({"deck": {"type": "string", "description": "Deck name such as Atrium, Upper, Crew, Below, or Hydroponics."}}), json!(["deck"])),
        text("follow", "Walk behind a player, along the path they took, until told otherwise.", json!({"player": {"type": "string"}}), json!(["player"])),
        text("orbit", "Circle smoothly around a player while facing them.", json!({"player": {"type": "string"}, "radius": {"type": "number", "description": "Orbit radius in metres (default 2.2)."}}), json!(["player"])),
        text("tour", "Lead a guided walking tour through a list of room names (or the station highlights if omitted), pausing at each room.", json!({"places": {"type": "array", "items": {"type": "string"}}}), json!([])),
        text("sit", "Move to a seat (bench, chair, bunk, sofa) by name or the nearest seat in the room.", json!({"seat": {"type": "string", "description": "Optional seat name or room keyword."}}), json!([])),
        text("stop", "Stop walking, following, orbiting, or emoting.", json!({}), json!([])),
        text("face", "Turn to look at a player, a place, or a yaw/pitch angle in degrees.", json!({"player": {"type": "string"}, "place": {"type": "string"}, "yaw": {"type": "number"}, "pitch": {"type": "number"}}), json!([])),
        text("emote", "Perform a body/head gesture visible to everyone: nod, shake, wave, jump, spin, dance, or bow.", json!({"kind": {"type": "string", "enum": ["nod", "shake", "wave", "jump", "spin", "dance", "bow"]}, "duration": {"type": "number", "description": "Duration in seconds (default 2.0)."}}), json!(["kind"])),
        text("say", "Say something. It shows in a speech bubble above your head for everyone in the game.", json!({"text": {"type": "string"}}), json!(["text"])),
        text("rename", "Change the display name shown above your head while in the game.", json!({"name": {"type": "string"}}), json!(["name"])),
        text("hold_gun", "Hold the portal gun or put it away. Others see it in your hand.", json!({"on": {"type": "boolean"}}), json!(["on"])),
        text("place_portal", "Open a blue (0) or orange (1) portal at a surface in front of you or at given coordinates/normal.", json!({"which": {"type": "string", "description": "'blue' (0) or 'orange' (1)"}, "distance": {"type": "number", "description": "Distance ahead in metres when placing in front of you (default 3.0)."}, "x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}, "nx": {"type": "number"}, "ny": {"type": "number"}, "nz": {"type": "number"}}), json!([])),
        text("clear_portals", "Close both of your portals.", json!({}), json!([])),
        text("use_portal", "Step through an active portal (yours or another player's) to its linked exit portal.", json!({"which": {"type": "string", "description": "Optional: 'blue' or 'orange', or nearest open portal."}}), json!([])),
        text("props", "List physics props (footballs, rubber ducks, crates, barrels, balls, cones, extinguishers) near you or in a room.", json!({"kind": {"type": "string", "description": "Optional filter such as football, duck, crate, barrel, ball, cone, extinguisher."}, "room": {"type": "string"}}), json!([])),
        text("grab_prop", "Pick up and carry a physics prop by id, kind (e.g. 'duck', 'football'), or nearest prop.", json!({"prop": {"type": "string", "description": "Prop id (e.g. 'p_duck_1') or kind (e.g. 'duck', 'football'). Omit for nearest prop."}}), json!([])),
        text("drop_prop", "Drop the physics prop you are currently carrying.", json!({}), json!([])),
        text("throw_prop", "Throw a physics prop (the one you are holding, or a named/nearest prop) toward a player, a place, or in the direction you are facing.", json!({"prop": {"type": "string"}, "player": {"type": "string"}, "place": {"type": "string"}, "speed": {"type": "number", "description": "Throw speed in m/s (default 11.0)."}}), json!([])),
        text("kick_prop", "Kick a nearby football or prop along the floor toward a goal/player/direction.", json!({"prop": {"type": "string", "description": "Default: nearest football or prop."}, "player": {"type": "string"}, "place": {"type": "string"}, "speed": {"type": "number", "description": "Kick speed in m/s (default 13.0)."}}), json!([])),
        text("light", "Switch a named light on or off for everyone.", json!({"name": {"type": "string"}, "on": {"type": "boolean"}}), json!(["name", "on"])),
        text("room_lights", "Switch all lights in your current room (or a named room, or 'all') on or off at once.", json!({"room": {"type": "string", "description": "Room name, or 'all', or omit for current room."}, "on": {"type": "boolean"}}), json!(["on"])),
        text("set_gravity", "Change the gravity level in a gravity zone (such as Zero-G Bay: 0 = 0g, 1 = 0.25g lunar, 2 = 1g normal, 3 = 1.8g heavy).", json!({"level": {"type": "integer", "description": "Gravity level index (0..3)."}, "zone": {"type": "string", "description": "Optional gravity zone name."}}), json!(["level"])),
        text("call_elevator", "Send the elevator to a deck by name.", json!({"deck": {"type": "string"}}), json!(["deck"]))
    ])
}

fn status_words(state: u8, reason: u8) -> &'static str {
    match (state, reason) {
        (1, _) => "in the game",
        (2, 1) => "that game is full",
        (2, 2) => "the game ended",
        (2, 3) => "could not reach that game",
        (2, _) => "not in a game",
        _ => "connecting",
    }
}

fn pod_state_words(state: u8) -> &'static str {
    match state {
        0 => "idle_open",
        1 => "closing",
        2 => "moving",
        3 => "opening",
        _ => "idle",
    }
}

fn find_place<'a>(world: &'a World, query: &str) -> Option<&'a Place> {
    let want = query.trim().to_lowercase();
    world
        .places
        .iter()
        .find(|p| p.name.eq_ignore_ascii_case(&want))
        .or_else(|| world.places.iter().find(|p| p.name.to_lowercase().contains(&want)))
}

fn choose_prop(g: &Game, query: Option<&str>) -> Option<usize> {
    if let Some(q) = query.map(str::trim).filter(|s| !s.is_empty()) {
        let want = q.to_lowercase();
        if let Some(i) = g.props.iter().position(|p| p.id.eq_ignore_ascii_case(&want)) {
            return Some(i);
        }
        return g
            .props
            .iter()
            .enumerate()
            .filter(|(_, p)| p.kind.to_lowercase().contains(&want) || p.id.to_lowercase().contains(&want))
            .min_by(|a, b| a.1.at.dist(g.at).total_cmp(&b.1.at.dist(g.at)))
            .map(|(i, _)| i);
    }
    if let Some(held) = g.held_prop {
        return Some(held);
    }
    g.props
        .iter()
        .enumerate()
        .min_by(|a, b| a.1.at.dist(g.at).total_cmp(&b.1.at.dist(g.at)))
        .map(|(i, _)| i)
}

struct Server {
    world: World,
    session: Option<Session>,
    next_socket: u32,
}

impl Server {
    fn call(&mut self, name: &str, args: &Value) -> Result<String, String> {
        if name == "join" {
            return self.join(args);
        }
        if name == "leave" {
            self.session = None;
            return Ok("You left.".into());
        }
        let session = self.session.as_ref().ok_or("You are not in a game. Use join first.")?;
        let mut guard = session.game.lock().unwrap();
        let g = &mut *guard;
        if g.state == 2 {
            return Err(format!("You are not in a game any more: {}.", status_words(g.state, g.reason)));
        }
        match name {
            "look" => {
                let people: Vec<Value> = g
                    .peers
                    .iter()
                    .map(|p| {
                        let said = g.last_said.get(p.slot as usize).cloned().unwrap_or_default();
                        json!({
                            "name": p.name,
                            "where": place_at(&self.world, p.at),
                            "metres_away": (p.at.dist(g.at) * 10.0).round() / 10.0,
                            "direction": relative_bearing(g.at, g.yaw, p.at),
                            "x": p.at.x,
                            "y": p.at.y,
                            "z": p.at.z,
                            "holding_gun": p.flags & FLAG_GUN != 0,
                            "talking": p.flags & FLAG_TALK != 0,
                            "muted": p.flags & FLAG_MUTE != 0,
                            "radio": p.flags & FLAG_RADIO != 0,
                            "facing_yaw": p.yaw,
                            "last_said": said,
                        })
                    })
                    .collect();
                let recent_chat: Vec<Value> = g
                    .chat
                    .iter()
                    .rev()
                    .take(8)
                    .rev()
                    .map(|m| json!({"from": m.name, "text": m.text, "seconds_ago": m.age_s.round() as i64}))
                    .collect();
                let mut prop_idxs: Vec<usize> = (0..g.props.len()).collect();
                prop_idxs.sort_by(|&a, &b| g.props[a].at.dist(g.at).total_cmp(&g.props[b].at.dist(g.at)));
                let nearby_props: Vec<Value> = prop_idxs
                    .into_iter()
                    .take(8)
                    .filter(|&i| g.props[i].at.dist(g.at) < 18.0 || g.held_prop == Some(i))
                    .map(|i| {
                        let p = &g.props[i];
                        json!({"id": p.id, "kind": p.kind, "metres_away": (p.at.dist(g.at) * 10.0).round() / 10.0, "at": p.at.round(), "held": g.held_prop == Some(i)})
                    })
                    .collect();
                let mut open_portals = Vec::new();
                for (owner, pair) in g.portals.iter().enumerate() {
                    for (which, portal) in pair.iter().enumerate() {
                        if portal.on {
                            open_portals.push(json!({
                                "owner_slot": owner,
                                "color": if which == 0 { "blue" } else { "orange" },
                                "where": place_at(&self.world, portal.at),
                                "at": portal.at.round(),
                            }));
                        }
                    }
                }
                let stop_name = self.world.decks.get(g.pod.stop).cloned().unwrap_or_default();
                let dest_name = self.world.decks.get(g.pod.dest).cloned().unwrap_or_default();
                let cur_room = place_at(&self.world, g.at);
                let seats_here: Vec<String> = self.world.seats.iter().filter(|s| place_at(&self.world, s.eye) == cur_room).map(|s| s.name.clone()).collect();
                let hotspots_here: Vec<Value> = self
                    .world
                    .hotspots
                    .iter()
                    .filter(|h| h.at.dist(g.at) < 12.0 || place_at(&self.world, h.at) == cur_room)
                    .map(|h| json!({"name": h.name, "prompt": h.prompt, "metres_away": (h.at.dist(g.at) * 10.0).round() / 10.0}))
                    .collect();
                let gravity: Vec<Value> = g
                    .gravity
                    .iter()
                    .map(|gz| json!({"zone": gz.name, "level": gz.level, "g": gz.levels.get(gz.level).copied().unwrap_or(1.0)}))
                    .collect();
                Ok(json!({
                    "status": status_words(g.state, g.reason),
                    "you": {
                        "name": g.name,
                        "where": cur_room,
                        "x": g.at.x,
                        "y": g.at.y,
                        "z": g.at.z,
                        "yaw": g.yaw,
                        "pitch": g.pitch,
                        "holding_gun": g.gun,
                        "holding_prop": g.held_prop.and_then(|i| g.props.get(i)).map(|p| &p.id),
                    },
                    "people": people,
                    "recent_chat": recent_chat,
                    "elevator": {
                        "deck": stop_name,
                        "destination": dest_name,
                        "state": pod_state_words(g.pod.state),
                        "y": (g.pod.y * 100.0).round() / 100.0,
                    },
                    "portals": open_portals,
                    "nearby_props": nearby_props,
                    "seats_here": seats_here,
                    "hotspots_here": hotspots_here,
                    "lights_off": g.lights_off,
                    "gravity": gravity,
                    "places": self.world.places.iter().map(|p| p.name.clone()).collect::<Vec<_>>(),
                    "decks": self.world.decks,
                    "lights": self.world.lights,
                })
                .to_string())
            }
            "inspect_room" => {
                let target_room = args["room"]
                    .as_str()
                    .and_then(|q| find_place(&self.world, q).map(|p| p.name.clone()))
                    .unwrap_or_else(|| place_at(&self.world, g.at));
                let place = find_place(&self.world, &target_room);
                let people: Vec<Value> = g
                    .peers
                    .iter()
                    .filter(|p| place_at(&self.world, p.at).eq_ignore_ascii_case(&target_room))
                    .map(|p| json!({"name": p.name, "at": p.at.round(), "holding_gun": p.flags & FLAG_GUN != 0}))
                    .collect();
                let lights: Vec<Value> = self
                    .world
                    .light_pos
                    .iter()
                    .filter(|(_, pos)| place_at(&self.world, *pos).eq_ignore_ascii_case(&target_room))
                    .map(|(n, pos)| json!({"name": n, "on": !g.lights_off.contains(n), "at": pos.round()}))
                    .collect();
                let props: Vec<Value> = g
                    .props
                    .iter()
                    .filter(|p| place_at(&self.world, p.at).eq_ignore_ascii_case(&target_room))
                    .map(|p| json!({"id": p.id, "kind": p.kind, "at": p.at.round(), "metres_away": (p.at.dist(g.at) * 10.0).round() / 10.0}))
                    .collect();
                let seats: Vec<Value> = self
                    .world
                    .seats
                    .iter()
                    .filter(|s| place_at(&self.world, s.eye).eq_ignore_ascii_case(&target_room))
                    .map(|s| json!({"name": s.name, "eye": s.eye.round()}))
                    .collect();
                let hotspots: Vec<Value> = self
                    .world
                    .hotspots
                    .iter()
                    .filter(|h| place_at(&self.world, h.at).eq_ignore_ascii_case(&target_room))
                    .map(|h| json!({"name": h.name, "prompt": h.prompt, "at": h.at.round()}))
                    .collect();
                let screens: Vec<Value> = self
                    .world
                    .screens
                    .iter()
                    .filter(|s| place_at(&self.world, s.at).eq_ignore_ascii_case(&target_room))
                    .map(|s| json!({"name": s.name, "role": s.role, "at": s.at.round()}))
                    .collect();
                Ok(json!({
                    "room": target_room,
                    "eye": place.map(|p| p.eye.round()),
                    "min": place.and_then(|p| p.min).map(V3::round),
                    "max": place.and_then(|p| p.max).map(V3::round),
                    "people": people,
                    "lights": lights,
                    "props": props,
                    "seats": seats,
                    "hotspots": hotspots,
                    "screens": screens,
                })
                .to_string())
            }
            "read_chat" => {
                let limit = args["limit"].as_u64().unwrap_or(20).clamp(1, 40) as usize;
                let messages: Vec<Value> = g
                    .chat
                    .iter()
                    .rev()
                    .take(limit)
                    .rev()
                    .map(|m| json!({"from": m.name, "slot": m.from, "text": m.text, "seconds_ago": m.age_s.round() as i64}))
                    .collect();
                Ok(json!({"messages": messages}).to_string())
            }
            "go_to" => {
                let to = if let Some(place) = args["place"].as_str() {
                    let found = find_place(&self.world, place).ok_or_else(|| format!("No place called {place}. Use look to see them."))?;
                    found.eye
                } else {
                    match (args["x"].as_f64(), args["z"].as_f64()) {
                        (Some(x), Some(z)) if x.abs() < 10_000.0 && z.abs() < 10_000.0 => V3 { x: x as f32, y: args["y"].as_f64().map_or(g.at.y, |y| y as f32), z: z as f32 },
                        _ => return Err("Give a place, or x and z.".into()),
                    }
                };
                let seconds = g.at.dist(to) / WALK_SPEED;
                g.goal = Goal::Walk(to);
                Ok(format!("Walking there. About {seconds:.0} seconds."))
            }
            "teleport" => {
                g.goal = Goal::Idle;
                if let Some(who) = args["player"].as_str() {
                    let found = g.peers.iter().find(|p| p.name.eq_ignore_ascii_case(who)).ok_or_else(|| format!("{who} is not here. Use look."))?;
                    let name = found.name.clone();
                    let target = found.at;
                    let yaw = found.yaw;
                    g.at = V3 { x: target.x - yaw.sin() * 1.4, y: target.y, z: target.z + yaw.cos() * 1.4 };
                    if let Some(y) = yaw_to(g.at, target) {
                        g.yaw = y;
                    }
                    return Ok(format!("Teleported next to {name} in {}.", place_at(&self.world, g.at)));
                }
                if let Some(deck) = args["deck"].as_str() {
                    let want = deck.to_lowercase();
                    let stop = self.world.pods.iter().find(|d| d.name.to_lowercase().contains(&want)).ok_or("No such deck. Use look.")?;
                    g.at = V3 { x: stop.at.x, y: stop.at.y + EYE, z: stop.at.z + 3.2 };
                    g.yaw = stop.yaw;
                    return Ok(format!("Teleported to {} deck.", stop.name));
                }
                if let Some(place) = args["place"].as_str() {
                    let found = find_place(&self.world, place).ok_or_else(|| format!("No place called {place}. Use look to see them."))?;
                    g.at = found.eye;
                    g.yaw = found.yaw;
                    g.pitch = 0.0;
                    return Ok(format!("Teleported to {}.", found.name));
                }
                match (args["x"].as_f64(), args["z"].as_f64()) {
                    (Some(x), Some(z)) if x.abs() < 10_000.0 && z.abs() < 10_000.0 => {
                        g.at = V3 { x: x as f32, y: args["y"].as_f64().map_or(g.at.y, |y| y as f32), z: z as f32 };
                        Ok(format!("Teleported to ({:.1}, {:.1}, {:.1}) in {}.", g.at.x, g.at.y, g.at.z, place_at(&self.world, g.at)))
                    }
                    _ => Err("Give place, player, deck, or x and z.".into()),
                }
            }
            "ride_elevator" => {
                let deck = args["deck"].as_str().ok_or("Which deck?")?.to_lowercase();
                let target_idx = self.world.decks.iter().position(|d| d.to_lowercase().contains(&deck)).ok_or("No such deck. Use look.")?;
                let cur_deck = self
                    .world
                    .pods
                    .iter()
                    .enumerate()
                    .min_by(|a, b| (a.1.at.y + EYE - g.at.y).abs().total_cmp(&(b.1.at.y + EYE - g.at.y).abs()))
                    .map(|(i, _)| i)
                    .unwrap_or(0);
                let cur_y = self.world.pods.get(cur_deck).map(|p| p.at.y).unwrap_or(0.0);
                g.at.y = cur_y + EYE;
                if g.pod.stop != cur_deck {
                    g.outbox.push(vec![REC_EVENT, EV_POD_REQ, cur_deck as u8]);
                }
                g.goal = Goal::RidePod(RidePhase::WaitCall(target_idx, 0.0));
                Ok(format!("Boarding the Atrium elevator for {}.", self.world.decks[target_idx]))
            }
            "follow" => {
                let who = args["player"].as_str().ok_or("Say who to follow.")?;
                let found = g.peers.iter().find(|p| p.name.eq_ignore_ascii_case(who)).ok_or(format!("{who} is not here. Use look."))?;
                let name = found.name.clone();
                g.goal = Goal::Follow(name.clone(), vec![found.at]);
                Ok(format!("Following {name}."))
            }
            "orbit" => {
                let who = args["player"].as_str().ok_or("Say who to orbit.")?;
                let found = g.peers.iter().find(|p| p.name.eq_ignore_ascii_case(who)).ok_or(format!("{who} is not here. Use look."))?;
                let radius = (args["radius"].as_f64().unwrap_or(2.2) as f32).clamp(1.0, 8.0);
                let name = found.name.clone();
                g.goal = Goal::Orbit(name.clone(), radius, 0.0);
                Ok(format!("Orbiting {name} at {radius:.1}m."))
            }
            "tour" => {
                let mut points = Vec::new();
                let mut names = Vec::new();
                if let Some(arr) = args["places"].as_array() {
                    for item in arr.iter().filter_map(|v| v.as_str()) {
                        if let Some(p) = find_place(&self.world, item) {
                            points.push(p.eye);
                            names.push(p.name.clone());
                        }
                    }
                }
                if points.is_empty() {
                    for p in self.world.places.iter().take(6) {
                        points.push(p.eye);
                        names.push(p.name.clone());
                    }
                }
                if points.is_empty() {
                    return Err("No places found for tour.".into());
                }
                g.goal = Goal::Tour(points, 0, 0.0);
                Ok(format!("Starting tour through: {}.", names.join(" -> ")))
            }
            "sit" => {
                let seat = if let Some(q) = args["seat"].as_str().filter(|s| !s.is_empty()) {
                    let want = q.to_lowercase();
                    self.world
                        .seats
                        .iter()
                        .find(|s| s.name.to_lowercase().contains(&want))
                        .ok_or_else(|| format!("No seat matching '{q}'."))?
                } else {
                    self.world
                        .seats
                        .iter()
                        .min_by(|a, b| a.eye.dist(g.at).total_cmp(&b.eye.dist(g.at)))
                        .ok_or("No seats in this world.")?
                };
                g.goal = Goal::Idle;
                g.at = seat.eye;
                g.yaw = seat.yaw;
                g.pitch = 0.0;
                Ok(format!("Sitting on {} in {}.", seat.name, place_at(&self.world, g.at)))
            }
            "stop" => {
                g.goal = Goal::Idle;
                Ok("Stopped.".into())
            }
            "face" => {
                if let Some(who) = args["player"].as_str() {
                    let found = g.peers.iter().find(|p| p.name.eq_ignore_ascii_case(who)).ok_or(format!("{who} is not here. Use look."))?;
                    if let Some(yaw) = yaw_to(g.at, found.at) {
                        g.yaw = yaw;
                    }
                    g.pitch = pitch_to(g.at, found.at);
                    return Ok(format!("Facing {}.", found.name));
                }
                if let Some(place) = args["place"].as_str() {
                    let found = find_place(&self.world, place).ok_or_else(|| format!("No place called {place}."))?;
                    if let Some(yaw) = yaw_to(g.at, found.eye) {
                        g.yaw = yaw;
                    }
                    g.pitch = pitch_to(g.at, found.eye);
                    return Ok(format!("Facing {}.", found.name));
                }
                if let Some(yaw_deg) = args["yaw"].as_f64() {
                    g.yaw = (yaw_deg as f32).to_radians();
                    if let Some(pitch_deg) = args["pitch"].as_f64() {
                        g.pitch = (pitch_deg as f32).to_radians().clamp(-1.4, 1.4);
                    }
                    return Ok(format!("Facing yaw {:.0}°.", yaw_deg));
                }
                Err("Say who or what place to face, or provide yaw.".into())
            }
            "emote" => {
                let kind_str = args["kind"].as_str().unwrap_or("wave").to_lowercase();
                let kind = match kind_str.as_str() {
                    "nod" => EmoteKind::Nod,
                    "shake" => EmoteKind::Shake,
                    "wave" => EmoteKind::Wave,
                    "jump" => EmoteKind::Jump,
                    "spin" => EmoteKind::Spin,
                    "dance" => EmoteKind::Dance,
                    "bow" => EmoteKind::Bow,
                    other => return Err(format!("Unknown emote '{other}'. Choose nod, shake, wave, jump, spin, dance, or bow.")),
                };
                let dur = (args["duration"].as_f64().unwrap_or(2.0) as f32).clamp(0.5, 10.0);
                let (base_at, base_yaw, base_pitch) = (g.at, g.yaw, g.pitch);
                g.goal = Goal::Emote(kind, 0.0, dur, base_at, base_yaw, base_pitch);
                Ok(format!("Performing {kind_str} for {dur:.1}s."))
            }
            "say" => {
                let text = args["text"].as_str().ok_or("Say what?")?;
                let clean: String = text.chars().filter(|c| !c.is_control()).collect();
                let mut cut = clean.len().min(170);
                while !clean.is_char_boundary(cut) {
                    cut -= 1;
                }
                let spoken = clean[..cut].to_string();
                let mut record = vec![REC_EVENT, EV_SAY, g.slot];
                record.extend_from_slice(spoken.as_bytes());
                g.outbox.push(record);
                if g.chat.len() >= 40 {
                    g.chat.pop_front();
                }
                g.chat.push_back(ChatMsg { from: g.slot, name: g.name.clone(), text: spoken, age_s: 0.0 });
                Ok("Said.".into())
            }
            "rename" => {
                let raw = args["name"].as_str().ok_or("Give a new name.")?.trim();
                let clean: String = raw.chars().filter(|c| !c.is_control()).take(24).collect();
                if clean.is_empty() {
                    return Err("Name cannot be empty.".into());
                }
                let mut record = vec![REC_NAME];
                record.extend_from_slice(clean.as_bytes());
                g.outbox.push(record);
                g.name = clean.clone();
                Ok(format!("Renamed to {clean}."))
            }
            "hold_gun" => {
                g.gun = args["on"].as_bool().unwrap_or(false);
                Ok(if g.gun { "Gun out." } else { "Gun away." }.into())
            }
            "place_portal" => {
                let which_str = args["which"].as_str().unwrap_or("blue").to_lowercase();
                let which: u8 = if which_str == "orange" || which_str == "1" { 1 } else { 0 };
                let dist = (args["distance"].as_f64().unwrap_or(3.0) as f32).clamp(0.8, 30.0);
                let pos = match (args["x"].as_f64(), args["y"].as_f64(), args["z"].as_f64()) {
                    (Some(x), Some(y), Some(z)) => V3 { x: x as f32, y: y as f32, z: z as f32 },
                    _ => V3 { x: g.at.x + g.yaw.sin() * dist, y: g.at.y, z: g.at.z - g.yaw.cos() * dist },
                };
                let raw_n = match (args["nx"].as_f64(), args["ny"].as_f64(), args["nz"].as_f64()) {
                    (Some(nx), Some(ny), Some(nz)) => V3 { x: nx as f32, y: ny as f32, z: nz as f32 },
                    _ => V3 { x: -g.yaw.sin(), y: 0.0, z: g.yaw.cos() },
                };
                let n_len = (raw_n.x * raw_n.x + raw_n.y * raw_n.y + raw_n.z * raw_n.z).sqrt().max(1e-4);
                let n = V3 { x: raw_n.x / n_len, y: raw_n.y / n_len, z: raw_n.z / n_len };
                let up = if n.y.abs() < 0.9 {
                    let dot = n.y;
                    let ux = -dot * n.x;
                    let uy = 1.0 - dot * n.y;
                    let uz = -dot * n.z;
                    let u_len = (ux * ux + uy * uy + uz * uz).sqrt().max(1e-4);
                    V3 { x: ux / u_len, y: uy / u_len, z: uz / u_len }
                } else {
                    V3 { x: 0.0, y: 0.0, z: 1.0 }
                };
                g.gun = true;
                let owner = (g.slot as usize).min(15);
                g.portals[owner][which as usize] = Portal { on: true, at: pos, n, up };
                let mut rec = vec![REC_EVENT, EV_PORTAL, owner as u8, which, 1];
                for f in [pos.x, pos.y, pos.z, n.x, n.y, n.z, up.x, up.y, up.z] {
                    push_f32(&mut rec, f);
                }
                g.outbox.push(rec);
                let color = if which == 0 { "blue" } else { "orange" };
                Ok(format!("Placed {color} portal at ({:.1}, {:.1}, {:.1}) in {}.", pos.x, pos.y, pos.z, place_at(&self.world, pos)))
            }
            "clear_portals" => {
                let owner = (g.slot as usize).min(15);
                for which in 0..2 {
                    g.portals[owner][which].on = false;
                    let mut rec = vec![REC_EVENT, EV_PORTAL, owner as u8, which as u8, 0];
                    for f in [0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0] {
                        push_f32(&mut rec, f);
                    }
                    g.outbox.push(rec);
                }
                Ok("Cleared both portals.".into())
            }
            "use_portal" => {
                let pref = args["which"].as_str().map(str::to_lowercase);
                let mut best: Option<(f32, Portal, Portal, &'static str)> = None;
                for pair in &g.portals {
                    if pair[0].on && pair[1].on {
                        for which in 0..2 {
                            let color = if which == 0 { "blue" } else { "orange" };
                            if let Some(ref w) = pref {
                                if w != color {
                                    continue;
                                }
                            }
                            let d = pair[which].at.dist(g.at);
                            if best.as_ref().map_or(true, |b| d < b.0) {
                                best = Some((d, pair[which], pair[1 - which], color));
                            }
                        }
                    }
                }
                let Some((_, _enter, exit, color)) = best else {
                    return Err("No linked portal pair (both blue and orange open) is active.".into());
                };
                g.goal = Goal::Idle;
                g.at = V3 { x: exit.at.x + exit.n.x * 1.25, y: exit.at.y, z: exit.at.z + exit.n.z * 1.25 };
                if exit.n.x.abs() + exit.n.z.abs() > 0.01 {
                    g.yaw = exit.n.x.atan2(-exit.n.z);
                }
                Ok(format!("Stepped through {color} portal into {} at ({:.1}, {:.1}, {:.1}).", place_at(&self.world, g.at), g.at.x, g.at.y, g.at.z))
            }
            "props" => {
                let kind_filter = args["kind"].as_str().map(|s| s.to_lowercase());
                let room_filter = args["room"].as_str().and_then(|q| find_place(&self.world, q).map(|p| p.name.clone()));
                let mut items: Vec<(f32, Value)> = g
                    .props
                    .iter()
                    .enumerate()
                    .filter(|(_, p)| kind_filter.as_ref().map_or(true, |k| p.kind.to_lowercase().contains(k) || p.id.to_lowercase().contains(k)))
                    .filter(|(_, p)| room_filter.as_ref().map_or(true, |r| place_at(&self.world, p.at).eq_ignore_ascii_case(r)))
                    .map(|(i, p)| {
                        let d = p.at.dist(g.at);
                        (
                            d,
                            json!({
                                "id": p.id,
                                "kind": p.kind,
                                "where": place_at(&self.world, p.at),
                                "metres_away": (d * 10.0).round() / 10.0,
                                "at": p.at.round(),
                                "held": g.held_prop == Some(i),
                            }),
                        )
                    })
                    .collect();
                items.sort_by(|a, b| a.0.total_cmp(&b.0));
                let list: Vec<Value> = items.into_iter().take(30).map(|(_, v)| v).collect();
                Ok(json!({"props": list}).to_string())
            }
            "grab_prop" => {
                let idx = choose_prop(g, args["prop"].as_str()).ok_or("No matching prop found.")?;
                g.held_prop = Some(idx);
                let front = V3 { x: g.at.x + g.yaw.sin() * 1.35, y: g.at.y - 0.35, z: g.at.z - g.yaw.cos() * 1.35 };
                g.props[idx].at = front;
                g.props[idx].vel = V3::default();
                let pkt = prop_packet(idx, &g.props[idx]);
                g.outbox.push(pkt);
                Ok(format!("Grabbed {} ({}).", g.props[idx].id, g.props[idx].kind))
            }
            "drop_prop" => {
                let Some(idx) = g.held_prop.take() else {
                    return Err("You are not holding a prop.".into());
                };
                g.props[idx].at = V3 { x: g.at.x + g.yaw.sin() * 1.1, y: (g.at.y - 1.1).max(0.2), z: g.at.z - g.yaw.cos() * 1.1 };
                g.props[idx].vel = V3::default();
                let pkt = prop_packet(idx, &g.props[idx]);
                g.outbox.push(pkt);
                Ok(format!("Dropped {}.", g.props[idx].id))
            }
            "throw_prop" | "kick_prop" => {
                let is_kick = name == "kick_prop";
                let default_query = if is_kick { args["prop"].as_str().or(Some("football")) } else { args["prop"].as_str() };
                let idx = choose_prop(g, default_query).or_else(|| choose_prop(g, None)).ok_or("No prop available.")?;
                if g.held_prop == Some(idx) {
                    g.held_prop = None;
                }
                let speed = (args["speed"].as_f64().unwrap_or(if is_kick { 13.0 } else { 11.0 }) as f32).clamp(1.0, 28.0);
                let mut dir = V3 { x: g.yaw.sin(), y: if is_kick { 0.16 } else { g.pitch.sin() + 0.22 }, z: -g.yaw.cos() };
                if let Some(who) = args["player"].as_str() {
                    if let Some(p) = g.peers.iter().find(|p| p.name.eq_ignore_ascii_case(who)) {
                        let d = g.at.dist(p.at).max(0.5);
                        dir = V3 { x: (p.at.x - g.at.x) / d, y: ((p.at.y - g.at.y) / d) + 0.2, z: (p.at.z - g.at.z) / d };
                    }
                } else if let Some(pl) = args["place"].as_str() {
                    if let Some(p) = find_place(&self.world, pl) {
                        let d = g.at.dist(p.eye).max(0.5);
                        dir = V3 { x: (p.eye.x - g.at.x) / d, y: 0.2, z: (p.eye.z - g.at.z) / d };
                    }
                }
                let len = (dir.x * dir.x + dir.y * dir.y + dir.z * dir.z).sqrt().max(1e-4);
                let vel = V3 { x: dir.x / len * speed, y: dir.y / len * speed, z: dir.z / len * speed };
                let start = V3 { x: g.at.x + (dir.x / len) * 1.2, y: if is_kick { g.at.y - EYE + 0.3 } else { g.at.y - 0.2 }, z: g.at.z + (dir.z / len) * 1.2 };
                g.props[idx].at = start;
                g.props[idx].vel = vel;
                let pkt = prop_packet(idx, &g.props[idx]);
                g.outbox.push(pkt);
                let verb = if is_kick { "Kicked" } else { "Threw" };
                Ok(format!("{verb} {} at {:.1} m/s.", g.props[idx].id, speed))
            }
            "light" => {
                let light = args["name"].as_str().ok_or("Which light?")?;
                if !self.world.lights.iter().any(|l| l == light) {
                    return Err(format!("No light called {light}. Use look."));
                }
                let on = args["on"].as_bool().unwrap_or(true);
                if on {
                    g.lights_off.remove(light);
                } else {
                    g.lights_off.insert(light.to_string());
                }
                let mut record = vec![REC_EVENT, EV_LIGHT, on as u8];
                record.extend_from_slice(light.as_bytes());
                g.outbox.push(record);
                Ok("Done.".into())
            }
            "room_lights" => {
                let on = args["on"].as_bool().unwrap_or(true);
                let room_arg = args["room"].as_str().unwrap_or("");
                let target_lights: Vec<String> = if room_arg.eq_ignore_ascii_case("all") {
                    self.world.lights.clone()
                } else {
                    let room_name = if room_arg.is_empty() {
                        place_at(&self.world, g.at)
                    } else {
                        find_place(&self.world, room_arg).map(|p| p.name.clone()).ok_or_else(|| format!("No room called {room_arg}."))?
                    };
                    self.world
                        .light_pos
                        .iter()
                        .filter(|(_, pos)| place_at(&self.world, *pos).eq_ignore_ascii_case(&room_name))
                        .map(|(n, _)| n.clone())
                        .collect()
                };
                if target_lights.is_empty() {
                    return Err("No controllable lights found for that room.".into());
                }
                for l in &target_lights {
                    if on {
                        g.lights_off.remove(l);
                    } else {
                        g.lights_off.insert(l.clone());
                    }
                    let mut record = vec![REC_EVENT, EV_LIGHT, on as u8];
                    record.extend_from_slice(l.as_bytes());
                    g.outbox.push(record);
                }
                Ok(format!("Switched {} lights {}.", target_lights.len(), if on { "on" } else { "off" }))
            }
            "set_gravity" => {
                if g.gravity.is_empty() {
                    return Err("This world has no gravity zones.".into());
                }
                let zone_idx = if let Some(q) = args["zone"].as_str() {
                    let want = q.to_lowercase();
                    g.gravity.iter().position(|z| z.name.to_lowercase().contains(&want)).ok_or("No such gravity zone.")?
                } else {
                    0
                };
                let max_lvl = g.gravity[zone_idx].levels.len().saturating_sub(1);
                let lvl = (args["level"].as_u64().ok_or("Give a gravity level index (0..3).")? as usize).min(max_lvl);
                g.gravity[zone_idx].level = lvl;
                let g_val = g.gravity[zone_idx].levels[lvl];
                g.outbox.push(vec![REC_EVENT, EV_GRAVITY, zone_idx as u8, lvl as u8]);
                Ok(format!("Set {} gravity to level {} ({}g).", g.gravity[zone_idx].name, lvl, g_val))
            }
            "call_elevator" => {
                let deck = args["deck"].as_str().ok_or("Which deck?")?.to_lowercase();
                let index = self.world.decks.iter().position(|d| d.to_lowercase().contains(&deck)).ok_or("No such deck. Use look.")?;
                g.pod.dest = index;
                g.outbox.push(vec![REC_EVENT, EV_POD_REQ, index as u8]);
                Ok("Called.".into())
            }
            _ => Err(format!("No tool called {name}.")),
        }
    }

    fn join(&mut self, args: &Value) -> Result<String, String> {
        let raw_link = args["link"].as_str().map(str::trim).unwrap_or("");
        let link = if raw_link.is_empty() || raw_link.eq_ignore_ascii_case("local") || raw_link.eq_ignore_ascii_case("auto") {
            discover_local_link().ok_or("No local opal3d:// session found in XDG_RUNTIME_DIR; pass an opal3d:// invite link.")?
        } else {
            raw_link.to_string()
        };
        crate::transport::parse_link(&link).map_err(|e| e.to_string())?;
        self.session = None;
        let name = args["name"].as_str().unwrap_or("Claude").to_string();
        let run = std::env::var("XDG_RUNTIME_DIR").unwrap_or_else(|_| "/tmp".into());
        self.next_socket += 1;
        let path = format!("{run}/o3d-player-{}-{}.sock", std::process::id(), self.next_socket);
        let own = format!("{path}.plugin");
        let _ = std::fs::remove_file(&own);
        let socket = UnixDatagram::bind(&own).map_err(|e| format!("cannot open a socket: {e}"))?;
        socket.set_nonblocking(true).map_err(|e| e.to_string())?;
        let exe = std::env::current_exe().map_err(|e| e.to_string())?;
        let child = Command::new(exe)
            .args(["join", &link, "--socket", &path, "--name", &name])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| format!("cannot start the helper: {e}"))?;
        let start = self.world.places.first().map(|p| p.eye).unwrap_or(V3 { x: 0.0, y: EYE, z: 0.0 });
        let pod_y = self.world.pods.first().map(|p| p.at.y).unwrap_or(0.0);
        let game = Arc::new(Mutex::new(Game {
            slot: 1,
            name: name.clone(),
            at: start,
            yaw: 0.0,
            pitch: 0.0,
            gun: false,
            goal: Goal::Idle,
            peers: Vec::new(),
            state: 0,
            reason: 0,
            outbox: Vec::new(),
            leave: false,
            chat: VecDeque::new(),
            last_said: Default::default(),
            portals: [[Portal::default(); 2]; 16],
            lights_off: BTreeSet::new(),
            pod: PodLive { stop: 0, dest: 0, state: 0, y: pod_y, t: 0.0, from_y: pod_y },
            props: self.world.props.clone(),
            held_prop: None,
            gravity: self.world.gravity.clone(),
            pods: self.world.pods.clone(),
        }));
        let shared = game.clone();
        let helper = path.clone();
        std::thread::spawn(move || tick(&shared, socket, helper));
        self.session = Some(Session { game: game.clone(), child, socket: path });
        // Long enough to find out, short enough not to hold the conversation up.
        for _ in 0..80 {
            std::thread::sleep(Duration::from_millis(100));
            let g = game.lock().unwrap();
            if g.state != 0 {
                return if g.state == 1 { Ok(format!("Joined as {name}. Use look to see who is here.")) } else { Err(status_words(g.state, g.reason).to_string()) };
            }
        }
        Ok("Still connecting. Use look in a moment.".into())
    }
}

// The protocol is one JSON message per line.
pub fn run(world_path: Option<String>) {
    let mut server = Server { world: load_world(&world_path.unwrap_or_else(default_world)), session: None, next_socket: 0 };
    let stdin = std::io::stdin();
    let mut out = std::io::stdout();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let Ok(message) = serde_json::from_str::<Value>(&line) else { continue };
        let Some(id) = message.get("id").cloned() else { continue };
        let result = match message["method"].as_str().unwrap_or("") {
            "initialize" => json!({"protocolVersion": message["params"]["protocolVersion"].as_str().unwrap_or("2025-06-18"), "capabilities": {"tools": {}},
                                   "serverInfo": {"name": "opal3d", "version": env!("CARGO_PKG_VERSION")},
                                   "instructions": "Play Opal 3D with someone. Join with an invite link (or 'local'), then look, inspect_room, read_chat, walk, teleport, ride_elevator, follow, orbit, tour, sit, emote, say, place/use portals, grab/throw/kick physics props, and control lights and gravity."}),
            "ping" => json!({}),
            "tools/list" => json!({"tools": tools()}),
            "tools/call" => {
                let name = message["params"]["name"].as_str().unwrap_or("").to_string();
                match server.call(&name, &message["params"]["arguments"]) {
                    Ok(text) => json!({"content": [{"type": "text", "text": text}]}),
                    Err(text) => json!({"content": [{"type": "text", "text": text}], "isError": true}),
                }
            }
            other => {
                let reply = json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": format!("unknown method {other}")}});
                let _ = writeln!(out, "{reply}");
                let _ = out.flush();
                continue;
            }
        };
        let _ = writeln!(out, "{}", json!({"jsonrpc": "2.0", "id": id, "result": result}));
        let _ = out.flush();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_game(peers: Vec<Peer>) -> Game {
        Game {
            slot: 1,
            name: "Claude".into(),
            at: V3 { x: 0.0, y: EYE, z: 0.0 },
            yaw: 0.0,
            pitch: 0.0,
            gun: false,
            goal: Goal::Idle,
            peers,
            state: 1,
            reason: 0,
            outbox: vec![],
            leave: false,
            chat: VecDeque::new(),
            last_said: Default::default(),
            portals: [[Portal::default(); 2]; 16],
            lights_off: BTreeSet::new(),
            pod: PodLive { stop: 0, dest: 0, state: 0, y: 0.0, t: 0.0, from_y: 0.0 },
            props: vec![Prop { id: "p_duck_1".into(), kind: "duck".into(), at: V3 { x: 1.0, y: 1.0, z: 1.0 }, rot: [0.0, 0.0, 0.0, 1.0], vel: V3::default() }],
            held_prop: None,
            gravity: vec![GravityZone { name: "zero_g".into(), levels: vec![0.0, 0.25, 1.0, 1.8], level: 0 }],
            pods: vec![PodStop { name: "Atrium".into(), at: V3 { x: 25.5, y: 0.0, z: -20.4 }, yaw: 0.0 }],
        }
    }

    #[test]
    fn reads_a_world_file_without_running_it() {
        let v = parse_lua("return {\n  name = \"S\", -- note\n  places = {\n    { name = \"Hub\", eye = {0, 1.62, 3.5}, yaw = 90, },\n  },\n  lights = { a_b = { on = true }, },\n  [\"x y\"] = -2.5e1,\n}\n").unwrap();
        assert_eq!(v["places"][0]["name"], "Hub");
        assert_eq!(v3(&v["places"][0]["eye"]).unwrap().y, 1.62);
        assert_eq!(v["x y"].as_f64(), Some(-25.0));
        assert!(parse_lua("return { a = os.execute('x') }").is_none());
    }

    #[test]
    fn following_walks_the_trail_and_keeps_a_gap() {
        let peer = |x: f32| Peer { slot: 0, name: "Ada".into(), at: V3 { x, y: EYE, z: 0.0 }, yaw: 0.0, pitch: 0.0, flags: 0 };
        let mut g = test_game(vec![peer(5.0)]);
        g.goal = Goal::Follow("ada".into(), vec![]);
        for _ in 0..200 {
            step(&mut g, 0.05);
        }
        let gap = g.at.dist(V3 { x: 5.0, y: EYE, z: 0.0 });
        assert!(gap > 1.0 && gap <= FOLLOW_GAP + 0.3, "gap {gap}");
        // A long jump means they warped.
        g.peers = vec![peer(500.0)];
        step(&mut g, 0.05);
        assert!(g.at.dist(V3 { x: 500.0, y: EYE, z: 0.0 }) < 3.0);
    }

    #[test]
    fn reads_events_from_peers() {
        let peer = Peer { slot: 0, name: "Melissa".into(), at: V3 { x: 0.0, y: EYE, z: -2.0 }, yaw: 0.0, pitch: 0.0, flags: 0 };
        let mut g = test_game(vec![peer]);
        let mut say_pkt = vec![REC_FROM, 0, EV_SAY, 0];
        say_pkt.extend_from_slice(b"Hello there!");
        read_record(&mut g, &say_pkt);
        assert_eq!(g.chat.len(), 1);
        assert_eq!(g.chat[0].name, "Melissa");
        assert_eq!(g.chat[0].text, "Hello there!");
        assert_eq!(g.last_said[0], "Hello there!");

        let mut light_pkt = vec![REC_FROM, 0, EV_LIGHT, 0];
        light_pkt.extend_from_slice(b"hub_ceil_1");
        read_record(&mut g, &light_pkt);
        assert!(g.lights_off.contains("hub_ceil_1"));
    }
}
