//! Everything both ends of a game must agree on: packet kinds, the cipher and duplicate rejection.

use chacha20poly1305::aead::{Aead, KeyInit};
use chacha20poly1305::{Key, XChaCha20Poly1305, XNonce};
use std::collections::VecDeque;
use std::time::{Duration, Instant};

pub const NONCE: usize = 24;
pub const NAME: usize = 24;
pub const POSE: usize = 20; // x, y, z, yaw, pitch as little-endian f32
pub const ENTRY: usize = 1 + POSE + 1 + NAME; // slot, pose, flags, name
pub const MAX_PLAYERS: usize = 16;
pub const EVENT_MAX: usize = 180;
pub const DEFAULT_PORT: u16 = 47373;
pub const TICK: Duration = Duration::from_millis(50);
pub const HELLO_EVERY: Duration = Duration::from_secs(1);
pub const TIMEOUT: Duration = Duration::from_secs(6);
pub const RESEND_AFTER: Duration = Duration::from_millis(200);
pub const MAX_UNACKED: usize = 512;

// Every packet's plain text starts with kind, sender id and packet counter.
pub const HEADER: usize = 1 + 4 + 4;
pub const KIND_HELLO: u8 = 1; // name
pub const KIND_STATE: u8 = 2; // pose, flags
pub const KIND_PEERS: u8 = 3; // entries
pub const KIND_BYE: u8 = 4;
pub const KIND_WELCOME: u8 = 5; // slot
pub const KIND_FULL: u8 = 6;
pub const KIND_EVENT: u8 = 7; // from slot, sequence, event bytes
pub const KIND_ACK: u8 = 8; // next sequence wanted
pub const KIND_VOICE: u8 = 9; // to the host: flags, sequence, opus. From it: from slot, then the same

pub type Pose = [u8; POSE];

pub fn random<const N: usize>() -> [u8; N] {
    let mut out = [0u8; N];
    getrandom::getrandom(&mut out).expect("no random numbers available");
    out
}

pub fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

pub fn unhex<const N: usize>(text: &str) -> Option<[u8; N]> {
    if text.len() != N * 2 || !text.is_ascii() {
        return None;
    }
    let mut out = [0u8; N];
    for (i, slot) in out.iter_mut().enumerate() {
        *slot = u8::from_str_radix(&text[i * 2..i * 2 + 2], 16).ok()?;
    }
    Some(out)
}

pub fn fixed_name(name: &str) -> [u8; NAME] {
    let mut out = [0u8; NAME];
    let mut used = 0;
    for ch in name.chars().filter(|c| !c.is_control()) {
        let mut buffer = [0u8; 4];
        let bytes = ch.encode_utf8(&mut buffer).as_bytes();
        if used + bytes.len() > NAME {
            break;
        }
        out[used..used + bytes.len()].copy_from_slice(bytes);
        used += bytes.len();
    }
    out
}

/// A name from the network reaches the plugin only as clean UTF-8 without control characters.
pub fn clean_name(raw: &[u8]) -> [u8; NAME] {
    let end = raw.iter().position(|b| *b == 0).unwrap_or(raw.len());
    fixed_name(&String::from_utf8_lossy(&raw[..end]))
}

/// Poses from the network are checked here, so the plugin never receives a broken number.
pub fn pose_ok(pose: &[u8]) -> bool {
    pose.len() == POSE
        && pose.chunks_exact(4).all(|c| {
            let value = f32::from_le_bytes([c[0], c[1], c[2], c[3]]);
            value.is_finite() && value.abs() < 100_000.0
        })
}

pub struct Crypt(XChaCha20Poly1305);

impl Crypt {
    pub fn new(key: &[u8; 32]) -> Self {
        Crypt(XChaCha20Poly1305::new(Key::from_slice(key)))
    }
    pub fn seal(&self, plain: &[u8]) -> Vec<u8> {
        let nonce: [u8; NONCE] = random();
        let mut out = nonce.to_vec();
        out.extend(self.0.encrypt(XNonce::from_slice(&nonce), plain).expect("encrypt"));
        out
    }
    pub fn open(&self, frame: &[u8]) -> Option<Vec<u8>> {
        if frame.len() <= NONCE {
            return None;
        }
        self.0.decrypt(XNonce::from_slice(&frame[..NONCE]), &frame[NONCE..]).ok()
    }
}

/// Rejects a packet counter that was already seen, while allowing packets that arrive slightly out of order.
#[derive(Default)]
pub struct ReplayWindow {
    top: u32,
    seen: u64,
}

impl ReplayWindow {
    pub fn accept(&mut self, counter: u32) -> bool {
        if counter == 0 {
            return false;
        }
        if counter > self.top {
            let shift = counter - self.top;
            self.seen = if shift >= 64 { 0 } else { self.seen << shift };
            self.seen |= 1;
            self.top = counter;
            return true;
        }
        let back = self.top - counter;
        if back >= 64 || self.seen & (1 << back) != 0 {
            return false;
        }
        self.seen |= 1 << back;
        true
    }
}

/// One direction of reliable, ordered delivery between two players: go-back-N with cumulative acks.
#[derive(Default)]
pub struct Reliable {
    next_send: u32,
    unacked: VecDeque<(u32, Vec<u8>, Option<Instant>)>,
    wanted: u32,
}

impl Reliable {
    /// Queues an event. False means the other side has stopped acknowledging and should be dropped.
    pub fn push(&mut self, body: Vec<u8>) -> bool {
        if self.unacked.len() >= MAX_UNACKED {
            return false;
        }
        self.unacked.push_back((self.next_send, body, None));
        self.next_send = self.next_send.wrapping_add(1);
        true
    }
    pub fn acked(&mut self, wanted: u32) {
        // An ack beyond what was sent is stale or forged, and must not clear anything.
        let Some(front) = self.unacked.front().map(|f| f.0) else { return };
        let count = wanted.wrapping_sub(front) as usize;
        if count <= self.unacked.len() {
            self.unacked.drain(..count);
        }
    }
    /// What is due for sending now, oldest first.
    pub fn due(&mut self, now: Instant, mut send: impl FnMut(u32, &[u8])) {
        for (seq, body, sent) in self.unacked.iter_mut() {
            if sent.map_or(true, |at| now.duration_since(at) >= RESEND_AFTER) {
                send(*seq, body);
                *sent = Some(now);
            }
        }
    }
    /// True when this event is the next one in order and should be delivered.
    pub fn receive(&mut self, seq: u32) -> bool {
        if seq == self.wanted {
            self.wanted = self.wanted.wrapping_add(1);
            return true;
        }
        false
    }
    pub fn wanted(&self) -> u32 {
        self.wanted
    }
    pub fn pending(&self) -> usize {
        self.unacked.len()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn replay_window_rejects_repeats_and_keeps_late_packets() {
        let mut w = ReplayWindow::default();
        assert!(!w.accept(0));
        assert!(w.accept(1));
        assert!(!w.accept(1));
        assert!(w.accept(5));
        assert!(w.accept(3));
        assert!(!w.accept(3));
        assert!(w.accept(200));
        assert!(!w.accept(5));
    }

    #[test]
    fn reliable_delivers_every_event_in_order_through_heavy_loss() {
        let (mut tx, mut rx) = (Reliable::default(), Reliable::default());
        for i in 0..200u8 {
            assert!(tx.push(vec![i]));
        }
        let mut got = Vec::new();
        let mut state = 7u32;
        let mut lossy = || {
            state = state.wrapping_mul(1664525).wrapping_add(1013904223);
            (state >> 24) % 100 < 40
        };
        let mut now = Instant::now();
        for _ in 0..4000 {
            now += RESEND_AFTER;
            let mut wire = Vec::new();
            tx.due(now, |seq, body| wire.push((seq, body.to_vec())));
            for (seq, body) in wire {
                if !lossy() && rx.receive(seq) {
                    got.push(body[0]);
                }
            }
            if !lossy() {
                tx.acked(rx.wanted());
            }
            if tx.pending() == 0 {
                break;
            }
        }
        assert_eq!(got, (0..200u8).collect::<Vec<_>>());
    }

    #[test]
    fn bad_input_is_refused() {
        assert!(!pose_ok(&[0u8; 19]));
        let mut nan = [0u8; POSE];
        nan[..4].copy_from_slice(&f32::NAN.to_le_bytes());
        assert!(!pose_ok(&nan));
        assert_eq!(&clean_name(b"a\x07b\0zzz")[..3], b"ab\0");
        assert!(unhex::<32>("zz").is_none());
        let crypt = Crypt::new(&[1; 32]);
        let mut sealed = crypt.seal(b"hello");
        assert_eq!(crypt.open(&sealed).unwrap(), b"hello");
        let last = sealed.len() - 1;
        sealed[last] ^= 1;
        assert!(crypt.open(&sealed).is_none());
    }
}
