//! Voice: the microphone, Opus, a jitter buffer per speaker, and placing each voice in stereo around the listener.
//! Everything runs here and never in the compositor. The microphone is a child process, so a muted player's microphone
//! is really closed, and it is opened only by a game that was started with voice on.

use crate::wire::{Pose, MAX_PLAYERS, POSE};
use std::collections::BTreeMap;
use std::ffi::c_void;
use std::io::{Read, Write};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const RATE: i32 = 48_000;
const FRAME: usize = 960; // 20 ms
const TICK: Duration = Duration::from_millis(20);
pub const MAX_PACKET: usize = 500;
pub const FLAG_RADIO: u8 = 8;
pub const FLAG_MUTED: u8 = 2;
pub const FLAG_TALKING: u8 = 4;

#[link(name = "opus")]
extern "C" {
    fn opus_encoder_create(fs: i32, channels: i32, application: i32, error: *mut i32) -> *mut c_void;
    fn opus_encoder_destroy(st: *mut c_void);
    fn opus_encoder_ctl(st: *mut c_void, request: i32, ...) -> i32;
    fn opus_encode(st: *mut c_void, pcm: *const i16, frame: i32, data: *mut u8, max: i32) -> i32;
    fn opus_decoder_create(fs: i32, channels: i32, error: *mut i32) -> *mut c_void;
    fn opus_decoder_destroy(st: *mut c_void);
    fn opus_decode(st: *mut c_void, data: *const u8, len: i32, pcm: *mut i16, frame: i32, fec: i32) -> i32;
}

struct Encoder(*mut c_void);
unsafe impl Send for Encoder {}

impl Encoder {
    fn new() -> Option<Self> {
        let mut error = 0;
        let st = unsafe { opus_encoder_create(RATE, 1, 2048, &mut error) };
        if st.is_null() || error != 0 {
            return None;
        }
        unsafe {
            opus_encoder_ctl(st, 4002, 32_000i32); // bitrate
            opus_encoder_ctl(st, 4012, 1i32); // carry a little of the last frame, so one lost packet is not heard
            opus_encoder_ctl(st, 4014, 10i32);
        }
        Some(Encoder(st))
    }
    fn encode(&mut self, pcm: &[i16]) -> Option<Vec<u8>> {
        let mut out = vec![0u8; MAX_PACKET];
        let size = unsafe { opus_encode(self.0, pcm.as_ptr(), FRAME as i32, out.as_mut_ptr(), MAX_PACKET as i32) };
        (size > 0).then(|| {
            out.truncate(size as usize);
            out
        })
    }
}

impl Drop for Encoder {
    fn drop(&mut self) {
        unsafe { opus_encoder_destroy(self.0) };
    }
}

struct Decoder(*mut c_void);
unsafe impl Send for Decoder {}

impl Decoder {
    fn new() -> Option<Self> {
        let mut error = 0;
        let st = unsafe { opus_decoder_create(RATE, 1, &mut error) };
        (!st.is_null() && error == 0).then_some(Decoder(st))
    }
    /// No data means a packet went missing, and the decoder makes up something plausible.
    fn decode(&mut self, data: Option<&[u8]>, out: &mut [i16; FRAME]) -> bool {
        let (ptr, len) = data.map_or((std::ptr::null(), 0), |d| (d.as_ptr(), d.len() as i32));
        unsafe { opus_decode(self.0, ptr, len, out.as_mut_ptr(), FRAME as i32, 0) == FRAME as i32 }
    }
}

impl Drop for Decoder {
    fn drop(&mut self) {
        unsafe { opus_decoder_destroy(self.0) };
    }
}

/// Where one voice sits for the listener: left and right gain.
pub fn place_voice(listener: &Pose, speaker: &Pose, radio: bool) -> (f32, f32) {
    if radio {
        return (0.72, 0.72);
    }
    let f = |p: &Pose, i: usize| f32::from_le_bytes([p[i * 4], p[i * 4 + 1], p[i * 4 + 2], p[i * 4 + 3]]);
    let (dx, dy, dz) = (f(speaker, 0) - f(listener, 0), f(speaker, 1) - f(listener, 1), f(speaker, 2) - f(listener, 2));
    let distance = (dx * dx + dy * dy + dz * dz).sqrt();
    let yaw = f(listener, 3);
    let side = dx * yaw.cos() + dz * yaw.sin();
    let pan = (side / distance.max(0.75)).clamp(-1.0, 1.0);
    let angle = (pan + 1.0) * std::f32::consts::FRAC_PI_4;
    // Clear up close, faint across a big room, gone a long way off. A deck between them muffles it further.
    let mut gain = 1.0 / (1.0 + (distance / 4.0).powf(1.7));
    gain *= (1.0 - (distance - 25.0) / 15.0).clamp(0.0, 1.0);
    if dy.abs() > 4.0 {
        gain *= 0.4;
    }
    (angle.cos() * gain, angle.sin() * gain)
}

/// A telephone-band filter, so the radio sounds like a radio.
#[derive(Default)]
struct RadioFilter {
    low: f32,
    band: f32,
}

impl RadioFilter {
    fn run(&mut self, sample: f32) -> f32 {
        const F: f32 = 0.28; // about 2.2 kHz at this rate
        const Q: f32 = 0.9;
        self.low += F * self.band;
        let high = sample - self.low - Q * self.band;
        self.band += F * high;
        (self.band * 1.9).clamp(-0.6, 0.6)
    }
}

struct Speaker {
    decoder: Decoder,
    queue: BTreeMap<u32, (Vec<u8>, bool)>,
    next: Option<u32>,
    missing: u32,
    heard: Instant,
    filter: RadioFilter,
}

#[derive(Default)]
struct Scene {
    listener: Option<Pose>,
    speakers: [Option<Pose>; MAX_PLAYERS],
    gain: [Option<f32>; MAX_PLAYERS],
}

/// The game's side of voice.
pub struct Voice {
    scene: Arc<Mutex<Scene>>,
    muted: Arc<AtomicBool>,
    alone: Arc<AtomicBool>,
    radio: Arc<AtomicBool>,
    talking: Arc<AtomicU16>,
    stop: Arc<AtomicBool>,
    pub outgoing: Receiver<(u8, u32, Vec<u8>)>,
    incoming: Sender<(u8, u8, u32, Vec<u8>)>,
}

impl Voice {
    pub fn start() -> Self {
        let scene = Arc::new(Mutex::new(Scene::default()));
        let (muted, radio, talking, stop) = (Arc::new(AtomicBool::new(false)), Arc::new(AtomicBool::new(false)), Arc::new(AtomicU16::new(0)), Arc::new(AtomicBool::new(false)));
        let alone = Arc::new(AtomicBool::new(true));
        let (out_tx, outgoing) = channel();
        let (incoming, in_rx) = channel();
        {
            let (muted, alone, radio, stop) = (muted.clone(), alone.clone(), radio.clone(), stop.clone());
            std::thread::spawn(move || capture(out_tx, muted, alone, radio, stop));
        }
        {
            let (scene, talking, stop) = (scene.clone(), talking.clone(), stop.clone());
            std::thread::spawn(move || mix(in_rx, scene, talking, stop));
        }
        Voice { scene, muted, alone, radio, talking, stop, outgoing, incoming }
    }
    /// What the plugin says about this player: muted, or holding the radio.
    pub fn set_flags(&self, flags: u8) {
        self.muted.store(flags & FLAG_MUTED != 0, Ordering::Relaxed);
        self.radio.store(flags & FLAG_RADIO != 0, Ordering::Relaxed);
    }
    pub fn set_alone(&self, alone: bool) {
        self.alone.store(alone, Ordering::Relaxed);
    }
    pub fn heard(&self, from: u8, flags: u8, seq: u32, data: &[u8]) {
        if (from as usize) < MAX_PLAYERS && data.len() <= MAX_PACKET {
            let _ = self.incoming.send((from, flags, seq, data.to_vec()));
        }
    }
    pub fn set_listener(&self, pose: Option<Pose>) {
        self.scene.lock().unwrap().listener = pose;
    }
    /// Entries are slot, pose, flags, name, as on the local socket.
    pub fn set_people(&self, entries: &[u8], entry_size: usize) {
        let mut scene = self.scene.lock().unwrap();
        scene.speakers = [None; MAX_PLAYERS];
        for e in entries.chunks_exact(entry_size) {
            if (e[0] as usize) < MAX_PLAYERS {
                let mut pose = [0u8; POSE];
                pose.copy_from_slice(&e[1..1 + POSE]);
                scene.speakers[e[0] as usize] = Some(pose);
            }
        }
    }
    pub fn set_gain(&self, slot: u8, gain: f32) {
        if (slot as usize) < MAX_PLAYERS {
            self.scene.lock().unwrap().gain[slot as usize] = Some(gain.clamp(0.0, 2.0));
        }
    }
    /// Marks whoever can be heard right now in entries about to go to the plugin.
    pub fn mark_talking(&self, entries: &mut [u8], entry_size: usize) {
        let talking = self.talking.load(Ordering::Relaxed);
        for e in entries.chunks_exact_mut(entry_size) {
            if (e[0] as usize) < MAX_PLAYERS && talking & (1 << e[0]) != 0 {
                e[1 + POSE] |= FLAG_TALKING;
            }
        }
    }
}

impl Drop for Voice {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
    }
}

enum Mic {
    Closed,
    Open(Child),
    File(std::fs::File, Instant),
}

fn open_mic() -> Mic {
    // Tests read a file. They must never open a real microphone.
    if let Ok(path) = std::env::var("OPAL3D_AUDIO_IN") {
        return std::fs::File::open(path).map(|f| Mic::File(f, Instant::now())).unwrap_or(Mic::Closed);
    }
    Command::new("pw-record")
        .args(["--rate", "48000", "--channels", "1", "--format", "s16", "--latency", "20ms", "-P", "media.name=Opal 3D voice", "-"])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map(Mic::Open)
        .unwrap_or(Mic::Closed)
}

fn close_mic(mic: &mut Mic) {
    if let Mic::Open(child) = mic {
        let _ = child.kill();
        let _ = child.wait();
    }
    *mic = Mic::Closed;
}

/// The next 20 ms from the microphone. At the end of a test file there is silence.
fn read_mic(mic: &mut Mic, bytes: &mut [u8; FRAME * 2]) -> bool {
    match mic {
        Mic::Closed => false,
        Mic::Open(child) => child.stdout.as_mut().is_some_and(|out| out.read_exact(bytes).is_ok()),
        Mic::File(file, next) => {
            *next += TICK;
            if let Some(wait) = next.checked_duration_since(Instant::now()) {
                std::thread::sleep(wait);
            }
            let mut filled = 0;
            while filled < bytes.len() {
                match file.read(&mut bytes[filled..]) {
                    Ok(0) | Err(_) => break,
                    Ok(n) => filled += n,
                }
            }
            bytes[filled..].fill(0);
            true
        }
    }
}

fn capture(out: Sender<(u8, u32, Vec<u8>)>, muted: Arc<AtomicBool>, alone: Arc<AtomicBool>, radio: Arc<AtomicBool>, stop: Arc<AtomicBool>) {
    let Some(mut encoder) = Encoder::new() else { return };
    let mut mic = Mic::Closed;
    let mut bytes = [0u8; FRAME * 2];
    let mut pcm = [0i16; FRAME];
    let mut seq = 0u32;
    let mut open_until = Instant::now();
    while !stop.load(Ordering::Relaxed) {
        if muted.load(Ordering::Relaxed) || alone.load(Ordering::Relaxed) {
            close_mic(&mut mic);
            std::thread::sleep(Duration::from_millis(30));
            continue;
        }
        if matches!(mic, Mic::Closed) {
            mic = open_mic();
            if matches!(mic, Mic::Closed) {
                std::thread::sleep(Duration::from_secs(1));
                continue;
            }
        }
        if !read_mic(&mut mic, &mut bytes) {
            close_mic(&mut mic);
            std::thread::sleep(Duration::from_millis(500));
            continue;
        }
        for (i, sample) in pcm.iter_mut().enumerate() {
            *sample = i16::from_le_bytes([bytes[i * 2], bytes[i * 2 + 1]]);
        }
        // Silence is not sent. A short hold keeps the ends of words.
        let energy = pcm.iter().map(|s| (*s as f32).powi(2)).sum::<f32>() / FRAME as f32;
        if energy.sqrt() > 260.0 {
            open_until = Instant::now() + Duration::from_millis(350);
        }
        let holding_radio = radio.load(Ordering::Relaxed);
        if Instant::now() < open_until || holding_radio {
            if let Some(packet) = encoder.encode(&pcm) {
                seq = seq.wrapping_add(1);
                if out.send((if holding_radio { FLAG_RADIO } else { 0 }, seq, packet)).is_err() {
                    break;
                }
            }
        }
    }
    close_mic(&mut mic);
}

enum Output {
    None,
    Player(Child),
    File(std::fs::File),
}

fn open_output() -> Output {
    if let Ok(path) = std::env::var("OPAL3D_AUDIO_OUT") {
        return std::fs::File::create(path).map(Output::File).unwrap_or(Output::None);
    }
    Command::new("pw-play")
        .args(["--rate", "48000", "--channels", "2", "--format", "s16", "--latency", "40ms", "-P", "media.name=Opal 3D voices", "-"])
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map(Output::Player)
        .unwrap_or(Output::None)
}

fn mix(incoming: Receiver<(u8, u8, u32, Vec<u8>)>, scene: Arc<Mutex<Scene>>, talking: Arc<AtomicU16>, stop: Arc<AtomicBool>) {
    let mut speakers: [Option<Speaker>; MAX_PLAYERS] = std::array::from_fn(|_| None);
    let mut output = Output::None;
    let mut next = Instant::now();
    let mut pcm = [0i16; FRAME];
    while !stop.load(Ordering::Relaxed) {
        next += TICK;
        if let Some(wait) = next.checked_duration_since(Instant::now()) {
            std::thread::sleep(wait);
        } else if Instant::now().duration_since(next) > Duration::from_millis(200) {
            next = Instant::now();
        }
        while let Ok((from, flags, seq, data)) = incoming.try_recv() {
            let slot = &mut speakers[from as usize];
            if slot.is_none() {
                let Some(decoder) = Decoder::new() else { continue };
                *slot = Some(Speaker { decoder, queue: BTreeMap::new(), next: None, missing: 0, heard: Instant::now(), filter: RadioFilter::default() });
            }
            let s = slot.as_mut().unwrap();
            s.heard = Instant::now();
            // Older than what has been played, or an impossible jump from a broken sender: not kept.
            if s.next.map_or(true, |n| seq >= n && seq - n < 500) {
                s.queue.insert(seq, (data, flags & FLAG_RADIO != 0));
            }
        }
        let mut mixed = [0f32; FRAME * 2];
        let mut mask = 0u16;
        let view = scene.lock().unwrap();
        for (index, slot) in speakers.iter_mut().enumerate() {
            let Some(s) = slot else { continue };
            if s.heard.elapsed() > Duration::from_secs(3) {
                *slot = None;
                continue;
            }
            // A little in hand before starting, and catching up if it ever falls far behind.
            if s.next.is_none() {
                if s.queue.len() < 3 {
                    continue;
                }
                s.next = s.queue.keys().next().copied();
                s.missing = 0;
            }
            let mut wanted = s.next.unwrap();
            if s.queue.len() > 15 {
                wanted = *s.queue.keys().nth(s.queue.len() - 4).unwrap();
                s.queue.retain(|k, _| *k >= wanted);
            }
            let frame = s.queue.remove(&wanted);
            let radio = frame.as_ref().is_some_and(|f| f.1);
            let good = match &frame {
                Some((data, _)) => {
                    s.missing = 0;
                    s.decoder.decode(Some(data), &mut pcm)
                }
                None => {
                    s.missing += 1;
                    if s.missing > 5 {
                        s.next = None; // they stopped talking
                        continue;
                    }
                    s.decoder.decode(None, &mut pcm)
                }
            };
            s.next = Some(wanted.wrapping_add(1));
            if !good {
                continue;
            }
            mask |= 1 << index;
            let (Some(listener), Some(speaker)) = (view.listener.as_ref(), view.speakers[index].as_ref()) else { continue };
            let (left, right) = place_voice(listener, speaker, radio);
            let gain = view.gain[index].unwrap_or(1.0);
            for (i, sample) in pcm.iter().enumerate() {
                let mut v = *sample as f32 / 32768.0 * gain;
                if radio {
                    v = s.filter.run(v);
                }
                mixed[i * 2] += v * left;
                mixed[i * 2 + 1] += v * right;
            }
        }
        drop(view);
        talking.store(mask, Ordering::Relaxed);
        // Nothing plays, and no audio stream exists, until somebody first speaks.
        if mask != 0 && matches!(output, Output::None) {
            output = open_output();
        }
        let mut bytes = [0u8; FRAME * 4];
        for (i, value) in mixed.iter().enumerate() {
            let sample = (value.clamp(-1.0, 1.0) * 32767.0) as i16;
            bytes[i * 2..i * 2 + 2].copy_from_slice(&sample.to_le_bytes());
        }
        match &mut output {
            Output::Player(child) => {
                let failed = child.stdin.as_mut().map_or(true, |pipe| pipe.write_all(&bytes).is_err());
                if failed {
                    let _ = child.kill();
                    let _ = child.wait();
                    output = Output::None;
                }
            }
            Output::File(file) => {
                let _ = file.write_all(&bytes);
            }
            Output::None => {}
        }
    }
    if let Output::Player(mut child) = output {
        let _ = child.kill();
        let _ = child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pose(x: f32, y: f32, z: f32, yaw: f32) -> Pose {
        let mut out = [0u8; POSE];
        for (i, v) in [x, y, z, yaw, 0.0].iter().enumerate() {
            out[i * 4..i * 4 + 4].copy_from_slice(&v.to_le_bytes());
        }
        out
    }

    #[test]
    fn voices_come_from_where_people_stand() {
        // Facing yaw 0 looks along -z, so +x is on the right.
        let me = pose(0.0, 1.6, 0.0, 0.0);
        let (l, r) = place_voice(&me, &pose(3.0, 1.6, 0.0, 0.0), false);
        assert!(r > l * 3.0, "right {r} left {l}");
        let (l, r) = place_voice(&me, &pose(-3.0, 1.6, 0.0, 0.0), false);
        assert!(l > r * 3.0);
        let (l, r) = place_voice(&me, &pose(0.0, 1.6, -3.0, 0.0), false);
        assert!((l - r).abs() < 0.01);
        // Turning round swaps the ears.
        let behind = pose(0.0, 1.6, 0.0, std::f32::consts::PI);
        let (l, r) = place_voice(&behind, &pose(3.0, 1.6, 0.0, 0.0), false);
        assert!(l > r * 3.0);
        // Farther is quieter, far enough is silent, and the radio does not care.
        let near = place_voice(&me, &pose(2.0, 1.6, 0.0, 0.0), false);
        let far = place_voice(&me, &pose(15.0, 1.6, 0.0, 0.0), false);
        assert!(near.1 > far.1 * 4.0);
        assert_eq!(place_voice(&me, &pose(60.0, 1.6, 0.0, 0.0), false).1, 0.0);
        assert!(place_voice(&me, &pose(500.0, 1.6, 0.0, 0.0), true).0 > 0.5);
    }

    #[test]
    fn opus_round_trip_keeps_a_tone() {
        let mut encoder = Encoder::new().unwrap();
        let mut decoder = Decoder::new().unwrap();
        let mut energy = 0f32;
        let mut phase = 0f32;
        for round in 0..20 {
            let mut input = [0i16; FRAME];
            for s in input.iter_mut() {
                phase += 440.0 * std::f32::consts::TAU / 48_000.0;
                *s = (phase.sin() * 9000.0) as i16;
            }
            let packet = encoder.encode(&input).unwrap();
            assert!(packet.len() < MAX_PACKET);
            let mut out = [0i16; FRAME];
            assert!(decoder.decode(Some(&packet), &mut out));
            if round > 5 {
                energy += out.iter().map(|s| (*s as f32).powi(2)).sum::<f32>() / FRAME as f32;
            }
        }
        assert!((energy / 14.0).sqrt() > 3000.0);
    }
}
