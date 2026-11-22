//! Relay for Opal 3D: `opal3d-relay --port 47373 --token-file FILE`
//!
//! A host proves it holds the token and opens a room. A player who knows the 128-bit room number can
//! then send to that host. Packets are forwarded unread: their key is in the invite link, which never
//! comes here. Nothing is ever sent to an address that has not earned it, and each packet in produces
//! at most one packet of no greater size out (plus a few framing bytes), so this cannot be used to
//! amplify traffic at someone else.

use chacha20poly1305::aead::{Aead, KeyInit};
use chacha20poly1305::{Key, XChaCha20Poly1305, XNonce};
use std::collections::HashMap;
use std::net::{SocketAddr, UdpSocket};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const ROOM: usize = 16;
const NONCE: usize = 24;
const REGISTER: u8 = 0xA1;
const TO_HOST: u8 = 0xA2;
const TO_CLIENT: u8 = 0xA3;
const REGISTERED: u8 = 0xB1;
const FROM_CLIENT: u8 = 0xB2;
const FROM_HOST: u8 = 0xB3;
const MAX_ROOMS: usize = 32;
const MAX_CONNS: usize = 32;
const ROOM_IDLE: Duration = Duration::from_secs(20);
const CONN_IDLE: Duration = Duration::from_secs(30);
const CLOCK_SLACK_MS: u64 = 120_000;
const ROOM_BYTES_PER_SECOND: u64 = 3_000_000;

struct Conn {
    addr: SocketAddr,
    seen: Instant,
}

struct RoomState {
    host: SocketAddr,
    stamp: u64,
    refreshed: Instant,
    conns: HashMap<u32, Conn>,
    next_conn: u32,
    window: Instant,
    bytes: u64,
}

impl RoomState {
    /// Counts traffic against the room's share. False means this packet is over it.
    fn spend(&mut self, size: usize, now: Instant) -> bool {
        if now.duration_since(self.window) >= Duration::from_secs(1) {
            self.window = now;
            self.bytes = 0;
        }
        self.bytes += size as u64;
        self.bytes <= ROOM_BYTES_PER_SECOND
    }
}

struct Relay {
    cipher: XChaCha20Poly1305,
    rooms: HashMap<[u8; ROOM], RoomState>,
}

/// What to send in answer to a packet, if anything.
type Reply = Option<(SocketAddr, Vec<u8>)>;

fn millis_now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0)
}

impl Relay {
    fn new(token: &[u8; 32]) -> Self {
        Relay { cipher: XChaCha20Poly1305::new(Key::from_slice(token)), rooms: HashMap::new() }
    }

    fn handle(&mut self, frame: &[u8], from: SocketAddr, now: Instant, wall_ms: u64) -> Reply {
        let kind = *frame.first()?;
        if frame.len() < 1 + ROOM {
            return None;
        }
        let room: [u8; ROOM] = frame[1..1 + ROOM].try_into().ok()?;
        let rest = &frame[1 + ROOM..];
        match kind {
            REGISTER => self.register(room, rest, from, now, wall_ms),
            TO_HOST => {
                let state = self.rooms.get_mut(&room)?;
                if !state.spend(frame.len(), now) {
                    return None;
                }
                let conn = match state.conns.iter().find(|(_, c)| c.addr == from).map(|(id, _)| *id) {
                    Some(id) => id,
                    None => {
                        if state.conns.len() >= MAX_CONNS {
                            return None;
                        }
                        state.next_conn = state.next_conn.wrapping_add(1);
                        state.conns.insert(state.next_conn, Conn { addr: from, seen: now });
                        state.next_conn
                    }
                };
                state.conns.get_mut(&conn)?.seen = now;
                let mut out = Vec::with_capacity(5 + rest.len());
                out.push(FROM_CLIENT);
                out.extend_from_slice(&conn.to_le_bytes());
                out.extend_from_slice(rest);
                Some((state.host, out))
            }
            TO_CLIENT if rest.len() > 4 => {
                let state = self.rooms.get_mut(&room)?;
                // Only the host that proved itself may speak for its room.
                if state.host != from || !state.spend(frame.len(), now) {
                    return None;
                }
                let conn = u32::from_le_bytes(rest[..4].try_into().ok()?);
                let target = state.conns.get(&conn)?.addr;
                let mut out = Vec::with_capacity(rest.len() - 3);
                out.push(FROM_HOST);
                out.extend_from_slice(&rest[4..]);
                Some((target, out))
            }
            _ => None,
        }
    }

    fn register(&mut self, room: [u8; ROOM], sealed: &[u8], from: SocketAddr, now: Instant, wall_ms: u64) -> Reply {
        if sealed.len() <= NONCE {
            return None;
        }
        let plain = self.cipher.decrypt(XNonce::from_slice(&sealed[..NONCE]), &sealed[NONCE..]).ok()?;
        if plain.len() != 8 + ROOM || plain[8..] != room {
            return None;
        }
        let stamp = u64::from_le_bytes(plain[..8].try_into().ok()?);
        if stamp.abs_diff(wall_ms) > CLOCK_SLACK_MS {
            return None;
        }
        match self.rooms.get_mut(&room) {
            Some(state) => {
                // A replayed registration must not be able to steal the room.
                if stamp <= state.stamp {
                    return None;
                }
                state.stamp = stamp;
                state.host = from;
                state.refreshed = now;
            }
            None => {
                if self.rooms.len() >= MAX_ROOMS {
                    return None;
                }
                self.rooms.insert(room, RoomState { host: from, stamp, refreshed: now, conns: HashMap::new(), next_conn: 0, window: now, bytes: 0 });
            }
        }
        let mut out = vec![REGISTERED];
        out.extend_from_slice(&room);
        Some((from, out))
    }

    fn expire(&mut self, now: Instant) {
        self.rooms.retain(|_, r| now.duration_since(r.refreshed) < ROOM_IDLE);
        for room in self.rooms.values_mut() {
            room.conns.retain(|_, c| now.duration_since(c.seen) < CONN_IDLE);
        }
    }
}

fn unhex32(text: &str) -> Option<[u8; 32]> {
    let text = text.trim();
    if text.len() != 64 || !text.is_ascii() {
        return None;
    }
    let mut out = [0u8; 32];
    for (i, slot) in out.iter_mut().enumerate() {
        *slot = u8::from_str_radix(&text[i * 2..i * 2 + 2], 16).ok()?;
    }
    Some(out)
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let value = |flag: &str| args.iter().position(|a| a == flag).and_then(|i| args.get(i + 1)).cloned();
    let port: u16 = value("--port").and_then(|p| p.parse().ok()).unwrap_or(47373);
    let path = value("--token-file").expect("--token-file is required");
    let token = unhex32(&std::fs::read_to_string(&path).expect("cannot read the token file")).expect("the token must be 64 hex digits");
    let udp = UdpSocket::bind(("0.0.0.0", port)).expect("cannot use the port");
    udp.set_read_timeout(Some(Duration::from_secs(1))).expect("timeout");
    let mut relay = Relay::new(&token);
    let mut buffer = [0u8; 1500];
    let mut last_expire = Instant::now();
    eprintln!("opal3d-relay: listening on udp {port}");
    loop {
        if let Ok((size, from)) = udp.recv_from(&mut buffer) {
            if let Some((to, out)) = relay.handle(&buffer[..size], from, Instant::now(), millis_now()) {
                let _ = udp.send_to(&out, to);
            }
        }
        if last_expire.elapsed() >= Duration::from_secs(5) {
            last_expire = Instant::now();
            relay.expire(last_expire);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const WALL: u64 = 1_800_000_000_000;

    fn register_frame(token: &[u8; 32], room: [u8; ROOM], stamp: u64, nonce_byte: u8) -> Vec<u8> {
        let cipher = XChaCha20Poly1305::new(Key::from_slice(token));
        let nonce = [nonce_byte; NONCE];
        let mut plain = stamp.to_le_bytes().to_vec();
        plain.extend_from_slice(&room);
        let mut frame = vec![REGISTER];
        frame.extend_from_slice(&room);
        frame.extend_from_slice(&nonce);
        frame.extend(cipher.encrypt(XNonce::from_slice(&nonce), plain.as_slice()).unwrap());
        frame
    }

    fn addr(n: u16) -> SocketAddr {
        SocketAddr::from(([10, 0, 0, 1], n))
    }

    fn to_host(room: [u8; ROOM], data: &[u8]) -> Vec<u8> {
        let mut f = vec![TO_HOST];
        f.extend_from_slice(&room);
        f.extend_from_slice(data);
        f
    }

    fn to_client(room: [u8; ROOM], conn: u32, data: &[u8]) -> Vec<u8> {
        let mut f = vec![TO_CLIENT];
        f.extend_from_slice(&room);
        f.extend_from_slice(&conn.to_le_bytes());
        f.extend_from_slice(data);
        f
    }

    #[test]
    fn forwards_both_ways_between_host_and_player() {
        let token = [7u8; 32];
        let room = [1u8; ROOM];
        let now = Instant::now();
        let mut relay = Relay::new(&token);
        let (to, out) = relay.handle(&register_frame(&token, room, WALL, 1), addr(1), now, WALL).unwrap();
        assert_eq!((to, out[0]), (addr(1), REGISTERED));
        let (to, out) = relay.handle(&to_host(room, b"hi"), addr(2), now, WALL).unwrap();
        assert_eq!(to, addr(1));
        assert_eq!(out[0], FROM_CLIENT);
        let conn = u32::from_le_bytes(out[1..5].try_into().unwrap());
        assert_eq!(&out[5..], b"hi");
        let (to, out) = relay.handle(&to_client(room, conn, b"yo"), addr(1), now, WALL).unwrap();
        assert_eq!(to, addr(2));
        assert_eq!(&out[..], &[FROM_HOST, b'y', b'o']);
    }

    #[test]
    fn strangers_get_nothing() {
        let token = [7u8; 32];
        let room = [1u8; ROOM];
        let now = Instant::now();
        let mut relay = Relay::new(&token);
        // Wrong token, unknown room, stale clock, garbage.
        assert!(relay.handle(&register_frame(&[8u8; 32], room, WALL, 1), addr(9), now, WALL).is_none());
        assert!(relay.handle(&to_host(room, b"hi"), addr(9), now, WALL).is_none());
        assert!(relay.handle(&register_frame(&token, room, WALL - CLOCK_SLACK_MS - 1, 1), addr(9), now, WALL).is_none());
        assert!(relay.handle(&[0xFF; 40], addr(9), now, WALL).is_none());
        assert!(relay.handle(&[], addr(9), now, WALL).is_none());
    }

    #[test]
    fn a_player_cannot_speak_for_the_host_or_replay_its_way_in() {
        let token = [7u8; 32];
        let room = [1u8; ROOM];
        let now = Instant::now();
        let mut relay = Relay::new(&token);
        let first = register_frame(&token, room, WALL, 1);
        relay.handle(&first, addr(1), now, WALL).unwrap();
        relay.handle(&to_host(room, b"hi"), addr(2), now, WALL).unwrap();
        assert!(relay.handle(&to_client(room, 1, b"forged"), addr(2), now, WALL).is_none());
        // An old registration replayed from elsewhere does not move the room.
        assert!(relay.handle(&first, addr(9), now, WALL).is_none());
        assert_eq!(relay.rooms[&room].host, addr(1));
        // A fresh one from the host's new address does.
        relay.handle(&register_frame(&token, room, WALL + 1, 2), addr(3), now, WALL).unwrap();
        assert_eq!(relay.rooms[&room].host, addr(3));
    }

    #[test]
    fn output_never_exceeds_input_and_rooms_are_limited() {
        let token = [7u8; 32];
        let now = Instant::now();
        let mut relay = Relay::new(&token);
        for i in 0..MAX_ROOMS {
            let mut room = [0u8; ROOM];
            room[0] = i as u8;
            assert!(relay.handle(&register_frame(&token, room, WALL, 1), addr(1), now, WALL).is_some());
        }
        assert!(relay.handle(&register_frame(&token, [99u8; ROOM], WALL, 1), addr(1), now, WALL).is_none());
        let room = [0u8; ROOM];
        let frame = to_host(room, &[1u8; 100]);
        let (_, out) = relay.handle(&frame, addr(2), now, WALL).unwrap();
        assert!(out.len() <= frame.len());
        // A flood is cut at the room's share.
        let big = to_host(room, &[1u8; 1400]);
        let mut passed = 0u64;
        for _ in 0..4000 {
            if relay.handle(&big, addr(2), now, WALL).is_some() {
                passed += big.len() as u64;
            }
        }
        assert!(passed <= ROOM_BYTES_PER_SECOND);
        // Quiet rooms close.
        relay.expire(now + ROOM_IDLE + Duration::from_secs(1));
        assert!(relay.rooms.is_empty());
    }
}
