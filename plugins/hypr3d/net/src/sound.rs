//! Room sound: `opal3d-net sound --socket PATH`. It plays what the plugin asks for, placed around the listener, solo or in
//! a game, and never opens a microphone. Every sound is generated here, so there are no files to fetch or license.

use crate::session::STOP;
use crate::voice::place_voice;
use crate::wire::{Pose, POSE};
use std::io::Write;
use std::os::unix::net::UnixDatagram;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

const RATE: f32 = 48_000.0;
const FRAME: usize = 960;
const MAX_PLAYING: usize = 32;
const QUIET_AFTER: Duration = Duration::from_secs(10);
const REC_LISTENER: u8 = 0x21; // pose
const REC_PLAY: u8 = 0x22; // sound, x, y, z, gain
const REC_LOOP: u8 = 0x23; // slot, sound, x, y, z, gain (zero gain stops it)
const REC_QUIT: u8 = 0x24;
const REC_VOLUME: u8 = 0x25; // master gain

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[repr(u8)]
pub enum Id {
    Footstep,
    Door,
    Chime,
    Motor,
    Hum,
    PortalOpen,
    PortalEnter,
    GunFire,
    Thud,
    Air,
    PortalHum,
    Refuse,
}

const ALL: [Id; 12] = [Id::Footstep, Id::Door, Id::Chime, Id::Motor, Id::Hum, Id::PortalOpen, Id::PortalEnter, Id::GunFire, Id::Thud, Id::Air, Id::PortalHum, Id::Refuse];

struct Noise(u32);

impl Noise {
    fn next(&mut self) -> f32 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.0 >> 8) as f32 / 8_388_608.0 - 1.0
    }
}

fn low_pass(samples: &mut [f32], f: f32) {
    let mut z = 0.0;
    for s in samples.iter_mut() {
        z += f * (*s - z);
        *s = z;
    }
}

fn seconds(s: f32) -> usize {
    (s * RATE) as usize
}

fn sine(t: f32, hz: f32) -> f32 {
    (t * hz * std::f32::consts::TAU).sin()
}

/// Makes each sound once. A loop's frequencies repeat exactly at its length, so it has no seam.
pub fn make(id: Id) -> Vec<f32> {
    let mut noise = Noise(0x5eed ^ id as u32);
    match id {
        Id::Footstep => {
            let mut out: Vec<f32> = (0..seconds(0.13)).map(|i| {
                let t = i as f32 / RATE;
                (sine(t, 72.0 - t * 160.0) * 0.9 + noise.next() * 0.28 * (-t * 70.0).exp()) * (-t * 34.0).exp()
            }).collect();
            low_pass(&mut out, 0.32);
            out
        }
        Id::Door => {
            let length = seconds(0.55);
            let mut out: Vec<f32> = (0..length).map(|i| {
                let p = i as f32 / length as f32;
                noise.next() * (p * std::f32::consts::PI).sin().powf(0.6) * 0.5
            }).collect();
            low_pass(&mut out, 0.09);
            out
        }
        Id::Chime => (0..seconds(1.0)).map(|i| {
            let t = i as f32 / RATE;
            let first = sine(t, 880.0) * (-t * 5.5).exp();
            let second = if t > 0.16 { sine(t - 0.16, 1174.7) * (-(t - 0.16) * 4.5).exp() } else { 0.0 };
            (first + second) * 0.32 * (t * 400.0).min(1.0)
        }).collect(),
        Id::Motor => (0..seconds(2.0)).map(|i| {
            let t = i as f32 / RATE;
            (sine(t, 50.0) * 0.5 + sine(t, 100.0) * 0.28 + sine(t, 151.0) * 0.1) * (0.85 + 0.15 * sine(t, 3.0))
        }).collect(),
        Id::Hum => (0..seconds(4.0)).map(|i| {
            let t = i as f32 / RATE;
            (sine(t, 41.0) * 0.55 + sine(t, 82.0) * 0.3 + sine(t, 123.25) * 0.16 + sine(t, 246.5) * 0.05) * (0.8 + 0.2 * sine(t, 0.5))
        }).collect(),
        Id::PortalOpen => {
            let length = seconds(0.42);
            let mut phase = 0.0f32;
            (0..length).map(|i| {
                let p = i as f32 / length as f32;
                phase += (180.0 + 760.0 * p * p) / RATE;
                let body = (phase * std::f32::consts::TAU).sin() * 0.42 + noise.next() * 0.1;
                body * (p * 22.0).min(1.0) * (1.0 - p).powf(1.3)
            }).collect()
        }
        Id::PortalEnter => {
            let length = seconds(0.5);
            let mut out: Vec<f32> = (0..length).map(|i| {
                let p = i as f32 / length as f32;
                noise.next() * (p * std::f32::consts::PI).sin().powi(2) * 0.8
            }).collect();
            low_pass(&mut out, 0.16);
            out
        }
        Id::GunFire => {
            let mut phase = 0.0f32;
            (0..seconds(0.2)).map(|i| {
                let t = i as f32 / RATE;
                phase += (620.0 * (-t * 13.0).exp() + 90.0) / RATE;
                (phase * std::f32::consts::TAU).sin() * 0.5 * (-t * 19.0).exp() * (t * 900.0).min(1.0)
            }).collect()
        }
        Id::Thud => {
            let mut out: Vec<f32> = (0..seconds(0.24)).map(|i| {
                let t = i as f32 / RATE;
                (sine(t, 95.0 - t * 150.0) * 0.9 + noise.next() * 0.35 * (-t * 60.0).exp()) * (-t * 22.0).exp()
            }).collect();
            low_pass(&mut out, 0.4);
            out
        }
        Id::Air => {
            // Air moving through a big station, crossfaded on itself so it never seems to restart.
            let length = seconds(6.0);
            let mut out: Vec<f32> = (0..length + seconds(1.0)).map(|_| noise.next() * 0.5).collect();
            low_pass(&mut out, 0.035);
            let fade = seconds(1.0);
            for i in 0..fade {
                let k = i as f32 / fade as f32;
                out[i] = out[i] * k + out[length + i] * (1.0 - k);
            }
            out.truncate(length);
            out
        }
        Id::PortalHum => (0..seconds(2.0)).map(|i| {
            let t = i as f32 / RATE;
            (sine(t, 110.0) * 0.3 + sine(t, 165.0) * 0.2 + sine(t, 330.0) * 0.06) * (0.7 + 0.3 * sine(t, 1.5))
        }).collect(),
        Id::Refuse => (0..seconds(0.16)).map(|i| {
            let t = i as f32 / RATE;
            (sine(t, 140.0) + sine(t, 147.0)) * 0.24 * (-t * 14.0).exp() * (t * 800.0).min(1.0)
        }).collect(),
    }
}

struct Playing {
    sound: usize,
    at: usize,
    pose: Pose,
    gain: f32,
    // Where it was last frame, so moving a sound or the listener never clicks.
    left: f32,
    right: f32,
}

struct Looping {
    slot: u8,
    voice: Playing,
    wanted: f32,
}

fn at_pose(x: f32, y: f32, z: f32) -> Pose {
    let mut out = [0u8; POSE];
    for (i, v) in [x, y, z, 0.0, 0.0].iter().enumerate() {
        out[i * 4..i * 4 + 4].copy_from_slice(&v.to_le_bytes());
    }
    out
}

fn add(mixed: &mut [f32; FRAME * 2], samples: &[f32], voice: &mut Playing, repeat: bool, listener: &Pose, master: f32) -> bool {
    let (l, r) = place_voice(listener, &voice.pose, false);
    let (l, r) = (l * voice.gain * master, r * voice.gain * master);
    for i in 0..FRAME {
        if voice.at >= samples.len() {
            if !repeat {
                voice.left = l;
                voice.right = r;
                return false;
            }
            voice.at = 0;
        }
        let k = i as f32 / FRAME as f32;
        let s = samples[voice.at];
        mixed[i * 2] += s * (voice.left + (l - voice.left) * k);
        mixed[i * 2 + 1] += s * (voice.right + (r - voice.right) * k);
        voice.at += 1;
    }
    voice.left = l;
    voice.right = r;
    true
}

enum Output {
    None,
    Player(Child),
    File(std::fs::File),
}

fn open_output() -> Output {
    // Tests write to a file. They must never reach real speakers.
    if let Ok(path) = std::env::var("OPAL3D_AUDIO_OUT") {
        return std::fs::File::create(path).map(Output::File).unwrap_or(Output::None);
    }
    Command::new("pw-play")
        .args(["--rate", "48000", "--channels", "2", "--format", "s16", "--latency", "40ms", "-P", "media.name=Opal 3D room", "-"])
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map(Output::Player)
        .unwrap_or(Output::None)
}

pub fn run(socket_path: &str) {
    let _ = std::fs::remove_file(socket_path);
    let Ok(socket) = UnixDatagram::bind(socket_path) else {
        eprintln!("opal3d-net: cannot open {socket_path}");
        std::process::exit(2);
    };
    socket.set_nonblocking(true).expect("nonblocking");
    let sounds: Vec<Vec<f32>> = ALL.iter().map(|id| make(*id)).collect();
    let mut listener = at_pose(0.0, 0.0, 0.0);
    let mut playing: Vec<Playing> = Vec::new();
    let mut loops: Vec<Looping> = Vec::new();
    let mut master = 1.0f32;
    let mut output = Output::None;
    let mut heard = Instant::now();
    let mut next = Instant::now();
    let mut buffer = [0u8; 64];
    let f = |b: &[u8], at: usize| f32::from_le_bytes([b[at], b[at + 1], b[at + 2], b[at + 3]]);
    let ok = |v: f32| v.is_finite() && v.abs() < 100_000.0;
    while !STOP.load(Ordering::Relaxed) && heard.elapsed() < QUIET_AFTER {
        next += Duration::from_millis(20);
        if let Some(wait) = next.checked_duration_since(Instant::now()) {
            std::thread::sleep(wait);
        } else if Instant::now().duration_since(next) > Duration::from_millis(200) {
            next = Instant::now();
        }
        while let Ok(size) = socket.recv(&mut buffer) {
            let b = &buffer[..size];
            match b.first() {
                Some(&REC_LISTENER) if size == 1 + POSE && (0..5).all(|i| ok(f(b, 1 + i * 4))) => {
                    listener.copy_from_slice(&b[1..1 + POSE]);
                    heard = Instant::now();
                }
                Some(&REC_PLAY) if size == 18 && (b[1] as usize) < sounds.len() && (0..4).all(|i| ok(f(b, 2 + i * 4))) => {
                    if playing.len() < MAX_PLAYING {
                        let pose = at_pose(f(b, 2), f(b, 6), f(b, 10));
                        let (l, r) = place_voice(&listener, &pose, false);
                        let gain = f(b, 14).clamp(0.0, 2.0);
                        playing.push(Playing { sound: b[1] as usize, at: 0, pose, gain, left: l * gain * master, right: r * gain * master });
                    }
                }
                Some(&REC_LOOP) if size == 19 && (b[2] as usize) < sounds.len() && (0..4).all(|i| ok(f(b, 3 + i * 4))) => {
                    let (slot, sound, pose, gain) = (b[1], b[2] as usize, at_pose(f(b, 3), f(b, 7), f(b, 11)), f(b, 15).clamp(0.0, 2.0));
                    if let Some(found) = loops.iter_mut().find(|l| l.slot == slot) {
                        found.voice.sound = sound;
                        found.voice.pose = pose;
                        found.wanted = gain;
                    } else if loops.len() < MAX_PLAYING && gain > 0.0 {
                        loops.push(Looping { slot, voice: Playing { sound, at: 0, pose, gain: 0.0, left: 0.0, right: 0.0 }, wanted: gain });
                    }
                }
                Some(&REC_VOLUME) if size == 5 && ok(f(b, 1)) => master = f(b, 1).clamp(0.0, 2.0),
                Some(&REC_QUIT) if size == 1 => {
                    STOP.store(true, Ordering::Relaxed);
                }
                _ => {}
            }
        }
        let mut mixed = [0f32; FRAME * 2];
        playing.retain_mut(|p| add(&mut mixed, &sounds[p.sound], p, false, &listener, master));
        for l in loops.iter_mut() {
            // Loops ease in and out, so nothing starts or stops with a click.
            l.voice.gain += (l.wanted - l.voice.gain) * 0.1;
            add(&mut mixed, &sounds[l.voice.sound], &mut l.voice, true, &listener, master);
        }
        loops.retain(|l| l.wanted > 0.0 || l.voice.gain > 0.002);
        // No stream exists until there is something to hear.
        if matches!(output, Output::None) {
            if playing.is_empty() && loops.is_empty() {
                continue;
            }
            output = open_output();
        }
        let mut bytes = [0u8; FRAME * 4];
        for (i, value) in mixed.iter().enumerate() {
            // A soft limit keeps many sounds at once from crackling.
            let sample = (value.tanh() * 32000.0) as i16;
            bytes[i * 2..i * 2 + 2].copy_from_slice(&sample.to_le_bytes());
        }
        match &mut output {
            Output::Player(child) => {
                if child.stdin.as_mut().map_or(true, |pipe| pipe.write_all(&bytes).is_err()) {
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
    let _ = std::fs::remove_file(socket_path);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_sound_is_audible_and_in_range() {
        for id in ALL {
            let samples = make(id);
            assert!(!samples.is_empty(), "{id:?}");
            let peak = samples.iter().fold(0f32, |a, b| a.max(b.abs()));
            assert!(peak > 0.03 && peak <= 1.3, "{id:?} peak {peak}");
            assert!(samples.iter().all(|s| s.is_finite()));
        }
    }

    #[test]
    fn loops_have_no_click_at_the_seam() {
        for id in [Id::Motor, Id::Hum, Id::Air, Id::PortalHum] {
            let s = make(id);
            let peak = s.iter().fold(0f32, |a, b| a.max(b.abs()));
            let jump = (s[0] - s[s.len() - 1]).abs();
            assert!(jump < peak * 0.1, "{id:?} jump {jump} of {peak}");
        }
    }
}
