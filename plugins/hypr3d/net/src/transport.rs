//! How packets get between players: straight to the host's address, or through a relay that only ever sees cipher text.

use crate::wire::Crypt;
use std::net::{SocketAddr, ToSocketAddrs, UdpSocket};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const ROOM: usize = 16;
const REGISTER: u8 = 0xA1;
const TO_HOST: u8 = 0xA2;
const TO_CLIENT: u8 = 0xA3;
const REGISTERED: u8 = 0xB1;
const FROM_CLIENT: u8 = 0xB2;
const FROM_HOST: u8 = 0xB3;
const REGISTER_EVERY: Duration = Duration::from_secs(5);

/// Who a host packet came from: an address when direct, a connection number when relayed.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Peer {
    Addr(SocketAddr),
    Conn(u32),
}

pub struct RelayConfig {
    pub address: String,
    pub token: [u8; 32],
}

/// The host's end.
pub enum HostLink {
    Direct(UdpSocket),
    Relay { udp: UdpSocket, room: [u8; ROOM], crypt: Crypt, started: Instant, last_register: Option<Instant>, confirmed: Option<Instant> },
}

impl HostLink {
    pub fn direct(port: u16) -> std::io::Result<Self> {
        let udp = UdpSocket::bind(("0.0.0.0", port))?;
        udp.set_read_timeout(Some(Duration::from_millis(2)))?;
        Ok(HostLink::Direct(udp))
    }

    pub fn relayed(config: &RelayConfig, room: [u8; ROOM]) -> std::io::Result<Self> {
        let relay = config.address.to_socket_addrs()?.next().ok_or(std::io::ErrorKind::NotFound)?;
        let udp = UdpSocket::bind(("0.0.0.0", 0))?;
        udp.connect(relay)?;
        udp.set_read_timeout(Some(Duration::from_millis(2)))?;
        Ok(HostLink::Relay { udp, room, crypt: Crypt::new(&config.token), started: Instant::now(), last_register: None, confirmed: None })
    }

    /// False when the relay has stopped answering.
    pub fn healthy(&self) -> bool {
        match self {
            HostLink::Direct(_) => true,
            HostLink::Relay { started, confirmed, .. } => match confirmed {
                Some(at) => at.elapsed() < REGISTER_EVERY * 3,
                None => started.elapsed() < Duration::from_secs(4),
            },
        }
    }

    /// Keeps the room open on the relay.
    pub fn tick(&mut self) {
        if let HostLink::Relay { udp, room, crypt, last_register, .. } = self {
            if last_register.map_or(true, |at| at.elapsed() >= REGISTER_EVERY) {
                let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0);
                let mut plain = now.to_le_bytes().to_vec();
                plain.extend_from_slice(room);
                let mut frame = vec![REGISTER];
                frame.extend_from_slice(room);
                frame.extend(crypt.seal(&plain));
                let _ = udp.send(&frame);
                *last_register = Some(Instant::now());
            }
        }
    }

    pub fn recv(&mut self, buffer: &mut [u8]) -> Option<(Peer, Vec<u8>)> {
        match self {
            HostLink::Direct(udp) => {
                let (size, from) = udp.recv_from(buffer).ok()?;
                Some((Peer::Addr(from), buffer[..size].to_vec()))
            }
            HostLink::Relay { udp, room, confirmed, .. } => {
                let size = udp.recv(buffer).ok()?;
                let frame = &buffer[..size];
                match frame.first()? {
                    &REGISTERED if size == 1 + ROOM && frame[1..] == room[..] => {
                        *confirmed = Some(Instant::now());
                        None
                    }
                    &FROM_CLIENT if size > 5 => {
                        let conn = u32::from_le_bytes(frame[1..5].try_into().ok()?);
                        Some((Peer::Conn(conn), frame[5..].to_vec()))
                    }
                    _ => None,
                }
            }
        }
    }

    pub fn send(&self, peer: Peer, sealed: &[u8]) {
        match (self, peer) {
            (HostLink::Direct(udp), Peer::Addr(addr)) => {
                let _ = udp.send_to(sealed, addr);
            }
            (HostLink::Relay { udp, room, .. }, Peer::Conn(conn)) => {
                let mut frame = Vec::with_capacity(1 + ROOM + 4 + sealed.len());
                frame.push(TO_CLIENT);
                frame.extend_from_slice(room);
                frame.extend_from_slice(&conn.to_le_bytes());
                frame.extend_from_slice(sealed);
                let _ = udp.send(&frame);
            }
            _ => {}
        }
    }
}

/// A player's end.
pub struct ClientLink {
    udp: UdpSocket,
    room: Option<[u8; ROOM]>,
}

impl ClientLink {
    pub fn new(address: &str, room: Option<[u8; ROOM]>) -> std::io::Result<Self> {
        let target = address.to_socket_addrs()?.next().ok_or(std::io::ErrorKind::NotFound)?;
        let udp = UdpSocket::bind(("0.0.0.0", 0))?;
        udp.connect(target)?;
        udp.set_read_timeout(Some(Duration::from_millis(2)))?;
        Ok(ClientLink { udp, room })
    }
    pub fn send(&self, sealed: &[u8]) {
        match &self.room {
            None => {
                let _ = self.udp.send(sealed);
            }
            Some(room) => {
                let mut frame = Vec::with_capacity(1 + ROOM + sealed.len());
                frame.push(TO_HOST);
                frame.extend_from_slice(room);
                frame.extend_from_slice(sealed);
                let _ = self.udp.send(&frame);
            }
        }
    }
    pub fn recv(&self, buffer: &mut [u8]) -> Option<Vec<u8>> {
        let size = self.udp.recv(buffer).ok()?;
        if self.room.is_none() {
            return Some(buffer[..size].to_vec());
        }
        (size > 1 && buffer[0] == FROM_HOST).then(|| buffer[1..size].to_vec())
    }
}

/// A link names a relay room when it has a path: opal3d://host:port/room#key
pub struct Invite {
    pub address: String,
    pub room: Option<[u8; ROOM]>,
    pub key: [u8; 32],
}

pub fn parse_link(link: &str) -> Result<Invite, &'static str> {
    let rest = link.trim().strip_prefix("opal3d://").ok_or("this is not an Opal 3D link")?;
    let (place, token) = rest.split_once('#').ok_or("this link has no key")?;
    let key = crate::wire::unhex::<32>(token).ok_or("this link has a broken key")?;
    let (address, room) = match place.split_once('/') {
        None => (place, None),
        Some((address, room)) => (address, Some(crate::wire::unhex::<ROOM>(room).ok_or("this link has a broken room")?)),
    };
    if address.is_empty() {
        return Err("this link has no address");
    }
    Ok(Invite { address: address.to_string(), room, key })
}

/// The address other machines on this network would reach. No packet is sent.
pub fn guess_address() -> Option<String> {
    let probe = UdpSocket::bind(("0.0.0.0", 0)).ok()?;
    probe.connect(("192.0.2.1", 9)).ok()?;
    Some(probe.local_addr().ok()?.ip().to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn links_parse_or_explain() {
        let key = "ab".repeat(32);
        let room = "cd".repeat(16);
        let direct = parse_link(&format!("opal3d://1.2.3.4:5#{key}")).unwrap();
        assert!(direct.room.is_none());
        let relayed = parse_link(&format!("opal3d://relay.example:5/{room}#{key}")).unwrap();
        assert_eq!(relayed.room.unwrap()[0], 0xcd);
        assert!(parse_link("https://x").is_err());
        assert!(parse_link("opal3d://x:1#short").is_err());
        assert!(parse_link(&format!("opal3d://x:1/zz#{key}")).is_err());
    }
}
