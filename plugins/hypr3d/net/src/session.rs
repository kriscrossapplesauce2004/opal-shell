//! The game session: who is here, where they are, and the reliable events between them.
//! The host's plugin decides what events mean. This program only moves them and checks their size.

use crate::transport::{ClientLink, HostLink, Peer};
use crate::voice::{Voice, MAX_PACKET};
use crate::wire::*;
use std::collections::HashMap;
use std::os::unix::net::UnixDatagram;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

// Records on the local socket. Plugin to helper:
pub const LOCAL_POSE: u8 = 0x01; // pose, flags
pub const LOCAL_EVENT: u8 = 0x02; // event bytes
pub const LOCAL_LEAVE: u8 = 0x03;
pub const LOCAL_NAME: u8 = 0x04; // name bytes
pub const LOCAL_GAIN: u8 = 0x05; // slot, level as percent
// Helper to plugin:
pub const LOCAL_PEERS: u8 = 0x11; // count, entries
pub const LOCAL_FROM: u8 = 0x12; // from slot, event bytes
pub const LOCAL_STATUS: u8 = 0x13; // state, reason, own slot, is host

pub const STATE_CONNECTING: u8 = 0;
pub const STATE_PLAYING: u8 = 1;
pub const STATE_ENDED: u8 = 2;
pub const REASON_NONE: u8 = 0;
pub const REASON_FULL: u8 = 1;
pub const REASON_HOST_GONE: u8 = 2;
pub const REASON_UNREACHABLE: u8 = 3;
pub const REASON_RELAY_DOWN: u8 = 4;

const STATUS_EVERY: Duration = Duration::from_secs(1);
const GIVE_UP: Duration = Duration::from_secs(12);

pub static STOP: AtomicBool = AtomicBool::new(false);

/// The local socket to the plugin. It answers whoever last spoke to it.
pub struct Local {
    socket: UnixDatagram,
    peer: Option<std::os::unix::net::SocketAddr>,
    pub pose: Option<(Pose, u8)>,
    pub leaving: bool,
    pub name: Option<[u8; NAME]>,
    pub gains: Vec<(u8, u8)>,
    started: Instant,
    heard: Option<Instant>,
}

impl Local {
    pub fn bind(path: &str) -> std::io::Result<Self> {
        let _ = std::fs::remove_file(path);
        let socket = UnixDatagram::bind(path)?;
        socket.set_nonblocking(true)?;
        Ok(Local { socket, peer: None, pose: None, leaving: false, name: None, gains: Vec::new(), started: Instant::now(), heard: None })
    }
    /// Takes in what the plugin sent. Its events are handed to `event`.
    pub fn read(&mut self, mut event: impl FnMut(&[u8])) {
        let mut buffer = [0u8; 1 + EVENT_MAX + 1];
        while let Ok((size, from)) = self.socket.recv_from(&mut buffer) {
            let good = match buffer.first() {
                Some(&LOCAL_POSE) if size == 2 + POSE && pose_ok(&buffer[1..1 + POSE]) => {
                    let mut pose = [0u8; POSE];
                    pose.copy_from_slice(&buffer[1..1 + POSE]);
                    self.pose = Some((pose, buffer[1 + POSE]));
                    true
                }
                Some(&LOCAL_EVENT) if size >= 2 && size <= 1 + EVENT_MAX => {
                    event(&buffer[1..size]);
                    true
                }
                Some(&LOCAL_NAME) if size >= 1 && size <= 1 + NAME => {
                    self.name = Some(clean_name(&buffer[1..size]));
                    true
                }
                Some(&LOCAL_GAIN) if size == 3 => {
                    self.gains.push((buffer[1], buffer[2]));
                    true
                }
                Some(&LOCAL_LEAVE) if size == 1 => {
                    self.leaving = true;
                    true
                }
                _ => false,
            };
            if good {
                self.peer = Some(from);
                self.heard = Some(Instant::now());
            }
        }
    }
    /// True when the plugin has gone: it never came, or it stopped sending its pose.
    fn abandoned(&self) -> bool {
        match self.heard {
            Some(at) => at.elapsed() > Duration::from_secs(10),
            None => self.started.elapsed() > Duration::from_secs(30),
        }
    }
    fn send(&self, record: &[u8]) {
        if let Some(path) = self.peer.as_ref().and_then(|p| p.as_pathname()) {
            let _ = self.socket.send_to(record, path);
        }
    }
    fn send_peers(&self, entries: &[u8]) {
        let mut out = vec![LOCAL_PEERS, (entries.len() / ENTRY) as u8];
        out.extend_from_slice(entries);
        self.send(&out);
    }
    fn send_event(&self, from: u8, event: &[u8]) {
        let mut out = vec![LOCAL_FROM, from];
        out.extend_from_slice(event);
        self.send(&out);
    }
    fn send_status(&self, state: u8, reason: u8, slot: u8, is_host: bool) {
        self.send(&[LOCAL_STATUS, state, reason, slot, is_host as u8]);
    }
}

/// Passes on what the plugin said about this player's microphone and whose voice to turn up or down.
fn tell_voice(voice: &Option<Voice>, local: &mut Local) {
    let Some(voice) = voice else { return };
    if let Some((pose, flags)) = &local.pose {
        voice.set_flags(*flags);
        voice.set_listener(Some(*pose));
    }
    for (slot, percent) in local.gains.drain(..) {
        voice.set_gain(slot, percent as f32 / 100.0);
    }
}

fn packet(kind: u8, id: u32, counter: &mut u32, body: &[&[u8]]) -> Vec<u8> {
    *counter += 1;
    let mut out = Vec::with_capacity(HEADER + body.iter().map(|b| b.len()).sum::<usize>());
    out.push(kind);
    out.extend_from_slice(&id.to_le_bytes());
    out.extend_from_slice(&counter.to_le_bytes());
    for part in body {
        out.extend_from_slice(part);
    }
    out
}

struct Player {
    slot: u8,
    peer: Peer,
    name: [u8; NAME],
    pose: Option<(Pose, u8)>,
    replay: ReplayWindow,
    seen: Instant,
    out: Reliable,
    inbound: Reliable,
    voice_window: Instant,
    voice_count: u32,
}

fn entry(out: &mut Vec<u8>, slot: u8, pose: &(Pose, u8), name: &[u8; NAME]) {
    out.push(slot);
    out.extend_from_slice(&pose.0);
    out.push(pose.1);
    out.extend_from_slice(name);
}

fn free_slot(players: &HashMap<u32, Player>) -> Option<u8> {
    (1..MAX_PLAYERS as u8).find(|slot| !players.values().any(|p| p.slot == *slot))
}

pub fn run_host(mut local: Local, name: &str, mut link: HostLink, crypt: Crypt, voice: Option<Voice>) {
    let mut own_name = fixed_name(name);
    let mut players: HashMap<u32, Player> = HashMap::new();
    let mut counter = 0u32;
    let mut buffer = vec![0u8; 1500];
    let mut last_tick = Instant::now();
    let mut last_status = Instant::now() - STATUS_EVERY;
    while !STOP.load(Ordering::Relaxed) && !local.leaving && !local.abandoned() {
        link.tick();
        if let Some((peer, frame)) = link.recv(&mut buffer) {
            if let Some(plain) = crypt.open(&frame) {
                handle_client(&plain, peer, &mut players, &link, &crypt, &mut counter, &local, &voice);
            }
        }
        local.read(|event| {
            for p in players.values_mut() {
                let mut body = vec![0u8];
                body.extend_from_slice(event);
                p.out.push(body);
            }
        });
        if let Some(name) = local.name.take() {
            own_name = name;
        }
        tell_voice(&voice, &mut local);
        // The host's own voice goes out to everyone. With nobody here the microphone stays shut.
        if let Some(v) = &voice {
            v.set_alone(players.is_empty());
            while let Ok((flags, seq, data)) = v.outgoing.try_recv() {
                for p in players.values() {
                    let plain = packet(KIND_VOICE, 0, &mut counter, &[&[0, flags], &seq.to_le_bytes(), &data]);
                    link.send(p.peer, &crypt.seal(&plain));
                }
            }
        }
        let now = Instant::now();
        for p in players.values_mut() {
            let mut sends = Vec::new();
            p.out.due(now, |seq, body| {
                sends.push(packet(KIND_EVENT, 0, &mut counter, &[&seq.to_le_bytes(), body]));
            });
            for plain in sends {
                link.send(p.peer, &crypt.seal(&plain));
            }
        }
        if last_status.elapsed() >= STATUS_EVERY {
            last_status = Instant::now();
            let (state, reason) = if link.healthy() { (STATE_PLAYING, REASON_NONE) } else { (STATE_CONNECTING, REASON_RELAY_DOWN) };
            local.send_status(state, reason, 0, true);
        }
        if last_tick.elapsed() < TICK {
            continue;
        }
        last_tick = Instant::now();
        players.retain(|_, p| p.seen.elapsed() < TIMEOUT && p.out.pending() < MAX_UNACKED);

        // Every player hears about everyone else. The host is slot 0.
        let mut all = Vec::with_capacity(MAX_PLAYERS * ENTRY);
        if let Some(pose) = &local.pose {
            entry(&mut all, 0, pose, &own_name);
        }
        for p in players.values() {
            if let Some(pose) = &p.pose {
                entry(&mut all, p.slot, pose, &p.name);
            }
        }
        for p in players.values() {
            let mut peers = Vec::with_capacity(all.len());
            for chunk in all.chunks_exact(ENTRY).filter(|c| c[0] != p.slot) {
                peers.extend_from_slice(chunk);
            }
            let plain = packet(KIND_PEERS, 0, &mut counter, &[&peers]);
            link.send(p.peer, &crypt.seal(&plain));
        }
        let mut others: Vec<u8> = all.chunks_exact(ENTRY).filter(|c| c[0] != 0).flatten().copied().collect();
        if let Some(v) = &voice {
            v.set_people(&others, ENTRY);
            v.mark_talking(&mut others, ENTRY);
        }
        local.send_peers(&others);
    }
    for p in players.values() {
        let plain = packet(KIND_BYE, 0, &mut counter, &[]);
        link.send(p.peer, &crypt.seal(&plain));
    }
}

#[allow(clippy::too_many_arguments)]
fn handle_client(plain: &[u8], from: Peer, players: &mut HashMap<u32, Player>, link: &HostLink, crypt: &Crypt, counter: &mut u32, local: &Local, voice: &Option<Voice>) {
    if plain.len() < HEADER {
        return;
    }
    let id = u32::from_le_bytes([plain[1], plain[2], plain[3], plain[4]]);
    let pkt = u32::from_le_bytes([plain[5], plain[6], plain[7], plain[8]]);
    let body = &plain[HEADER..];
    let kind = plain[0];
    if kind == KIND_HELLO && body.len() == NAME && !players.contains_key(&id) {
        let Some(slot) = free_slot(players) else {
            let reply = packet(KIND_FULL, 0, counter, &[]);
            link.send(from, &crypt.seal(&reply));
            return;
        };
        players.insert(id, Player { slot, peer: from, name: clean_name(body), pose: None, replay: ReplayWindow::default(), seen: Instant::now(), out: Reliable::default(), inbound: Reliable::default(), voice_window: Instant::now(), voice_count: 0 });
    }
    if kind == KIND_VOICE {
        relay_voice(id, pkt, body, from, players, link, crypt, counter, voice);
        return;
    }
    let Some(p) = players.get_mut(&id) else { return };
    if !p.replay.accept(pkt) {
        return;
    }
    p.peer = from;
    p.seen = Instant::now();
    match kind {
        KIND_HELLO => {
            // The hello repeats every second, so a new name arrives with the next one.
            if body.len() == NAME {
                p.name = clean_name(body);
            }
            let reply = packet(KIND_WELCOME, 0, counter, &[&[p.slot]]);
            link.send(from, &crypt.seal(&reply));
        }
        KIND_STATE if body.len() == POSE + 1 && pose_ok(&body[..POSE]) => {
            let mut pose = [0u8; POSE];
            pose.copy_from_slice(&body[..POSE]);
            p.pose = Some((pose, body[POSE]));
        }
        KIND_EVENT if body.len() > 5 && body.len() <= 5 + EVENT_MAX => {
            let seq = u32::from_le_bytes([body[0], body[1], body[2], body[3]]);
            if p.inbound.receive(seq) {
                local.send_event(p.slot, &body[5..]);
            }
            let reply = packet(KIND_ACK, 0, counter, &[&p.inbound.wanted().to_le_bytes()]);
            link.send(from, &crypt.seal(&reply));
        }
        KIND_ACK if body.len() == 4 => {
            p.out.acked(u32::from_le_bytes([body[0], body[1], body[2], body[3]]));
        }
        KIND_BYE => {
            players.remove(&id);
        }
        _ => {}
    }
}

/// The host passes voices on without opening them, to everyone but the speaker. Anyone sending far more than a voice would is ignored.
#[allow(clippy::too_many_arguments)]
fn relay_voice(id: u32, pkt: u32, body: &[u8], from: Peer, players: &mut HashMap<u32, Player>, link: &HostLink, crypt: &Crypt, counter: &mut u32, voice: &Option<Voice>) {
    if body.len() <= 5 || body.len() > 5 + MAX_PACKET {
        return;
    }
    let Some(p) = players.get_mut(&id) else { return };
    if !p.replay.accept(pkt) {
        return;
    }
    p.peer = from;
    p.seen = Instant::now();
    if p.voice_window.elapsed() >= Duration::from_secs(1) {
        p.voice_window = Instant::now();
        p.voice_count = 0;
    }
    p.voice_count += 1;
    if p.voice_count > 100 {
        return;
    }
    let slot = p.slot;
    let seq = u32::from_le_bytes([body[1], body[2], body[3], body[4]]);
    if let Some(v) = voice {
        v.heard(slot, body[0], seq, &body[5..]);
    }
    let targets: Vec<Peer> = players.values().filter(|o| o.slot != slot).map(|o| o.peer).collect();
    for target in targets {
        let plain = packet(KIND_VOICE, 0, counter, &[&[slot], body]);
        link.send(target, &crypt.seal(&plain));
    }
}

pub fn run_client(mut local: Local, name: &str, link: ClientLink, crypt: Crypt, voice: Option<Voice>) {
    let id = u32::from_le_bytes(random());
    let mut name = fixed_name(name);
    let mut counter = 0u32;
    let mut buffer = vec![0u8; 1500];
    let mut last_tick = Instant::now();
    let mut last_hello = Instant::now() - HELLO_EVERY;
    let mut last_status = Instant::now() - STATUS_EVERY;
    let mut heard = Instant::now();
    let mut slot: Option<u8> = None;
    let mut replay = ReplayWindow::default();
    let (mut out, mut inbound) = (Reliable::default(), Reliable::default());
    let mut ended: Option<u8> = None;
    let started = Instant::now();

    while !STOP.load(Ordering::Relaxed) && !local.leaving && !local.abandoned() {
        if let Some(frame) = link.recv(&mut buffer) {
            if let Some(plain) = crypt.open(&frame) {
                if plain.len() >= HEADER && replay.accept(u32::from_le_bytes([plain[5], plain[6], plain[7], plain[8]])) {
                    heard = Instant::now();
                    let body = &plain[HEADER..];
                    match plain[0] {
                        KIND_WELCOME if body.len() == 1 => slot = Some(body[0]),
                        KIND_FULL => ended = Some(REASON_FULL),
                        KIND_BYE => ended = Some(REASON_HOST_GONE),
                        KIND_ACK if body.len() == 4 => out.acked(u32::from_le_bytes([body[0], body[1], body[2], body[3]])),
                        KIND_PEERS if body.len() % ENTRY == 0 && body.len() / ENTRY < MAX_PLAYERS => {
                            let mut entries = Vec::with_capacity(body.len());
                            for c in body.chunks_exact(ENTRY) {
                                if pose_ok(&c[1..1 + POSE]) {
                                    entries.push(c[0]);
                                    entries.extend_from_slice(&c[1..2 + POSE]);
                                    entries.extend_from_slice(&clean_name(&c[2 + POSE..]));
                                }
                            }
                            if let Some(v) = &voice {
                                v.set_people(&entries, ENTRY);
                                v.mark_talking(&mut entries, ENTRY);
                            }
                            local.send_peers(&entries);
                        }
                        KIND_VOICE if body.len() > 6 && body.len() <= 6 + MAX_PACKET => {
                            if let Some(v) = &voice {
                                v.heard(body[0], body[1], u32::from_le_bytes([body[2], body[3], body[4], body[5]]), &body[6..]);
                            }
                        }
                        KIND_EVENT if body.len() > 5 && body.len() <= 5 + EVENT_MAX => {
                            let seq = u32::from_le_bytes([body[0], body[1], body[2], body[3]]);
                            if inbound.receive(seq) {
                                local.send_event(body[4], &body[5..]);
                            }
                            let reply = packet(KIND_ACK, id, &mut counter, &[&inbound.wanted().to_le_bytes()]);
                            link.send(&crypt.seal(&reply));
                        }
                        _ => {}
                    }
                }
            }
        }
        local.read(|event| {
            let mut body = vec![0u8];
            body.extend_from_slice(event);
            out.push(body);
        });
        if let Some(new_name) = local.name.take() {
            name = new_name;
        }
        tell_voice(&voice, &mut local);
        if let Some(v) = &voice {
            while let Ok((flags, seq, data)) = v.outgoing.try_recv() {
                if slot.is_some() {
                    let plain = packet(KIND_VOICE, id, &mut counter, &[&[flags], &seq.to_le_bytes(), &data]);
                    link.send(&crypt.seal(&plain));
                }
            }
        }
        let now = Instant::now();
        let mut sends = Vec::new();
        out.due(now, |seq, body| sends.push(packet(KIND_EVENT, id, &mut counter, &[&seq.to_le_bytes(), body])));
        for plain in sends {
            link.send(&crypt.seal(&plain));
        }
        if slot.is_some() && heard.elapsed() > TIMEOUT {
            ended = Some(REASON_HOST_GONE);
        }
        if slot.is_none() && started.elapsed() > GIVE_UP {
            ended = Some(REASON_UNREACHABLE);
        }
        if let Some(reason) = ended {
            // The plugin may be reading only once a frame, so it hears this more than once.
            for _ in 0..5 {
                local.send_status(STATE_ENDED, reason, 0, false);
                std::thread::sleep(Duration::from_millis(100));
            }
            return;
        }
        if last_status.elapsed() >= STATUS_EVERY {
            last_status = Instant::now();
            let state = if slot.is_some() { STATE_PLAYING } else { STATE_CONNECTING };
            local.send_status(state, REASON_NONE, slot.unwrap_or(0), false);
        }
        if last_hello.elapsed() >= HELLO_EVERY {
            last_hello = Instant::now();
            let plain = packet(KIND_HELLO, id, &mut counter, &[&name]);
            link.send(&crypt.seal(&plain));
        }
        if last_tick.elapsed() >= TICK {
            last_tick = Instant::now();
            if let Some((pose, flags)) = &local.pose {
                let plain = packet(KIND_STATE, id, &mut counter, &[pose, &[*flags]]);
                link.send(&crypt.seal(&plain));
            }
        }
    }
    let plain = packet(KIND_BYE, id, &mut counter, &[]);
    link.send(&crypt.seal(&plain));
}
