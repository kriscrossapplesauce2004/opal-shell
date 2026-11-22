//! Network helper for Opal 3D.
//!
//!   opal3d-net host --socket PATH --name NAME [--relay-file FILE] [--port 47373] [--address HOST] [--identity FILE] [--link-file FILE] [--voice]
//!   opal3d-net join LINK --socket PATH --name NAME [--voice]
//!   opal3d-net sound --socket PATH    room sound, solo or in a game. It never opens a microphone
//!   opal3d-net play [--world FILE]    an MCP server, so an AI assistant can join as a player
//!
//! A host prints an invite link. Everything sent between players is encrypted with the key in that
//! link, so anyone holding the link can join and nobody else can read or forge a packet. A relay
//! only forwards cipher text, and the key part of a link is never sent to it.
//! The plugin inside the compositor only exchanges small checked records with this program.

mod play;
mod session;
mod sound;
mod transport;
mod voice;
mod wire;

use session::{run_client, run_host, Local, STOP};
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::sync::atomic::Ordering;
use transport::{guess_address, parse_link, ClientLink, HostLink, RelayConfig, ROOM};
use wire::{hex, random, unhex, Crypt, DEFAULT_PORT};

fn fail(message: &str) -> ! {
    eprintln!("opal3d-net: {message}");
    std::process::exit(2);
}

extern "C" fn on_signal(_: libc::c_int) {
    STOP.store(true, Ordering::Relaxed);
}

/// Stops cleanly, so other players hear goodbye and the host's room closes.
fn catch_signals() {
    unsafe {
        libc::signal(libc::SIGTERM, on_signal as *const () as libc::sighandler_t);
        libc::signal(libc::SIGINT, on_signal as *const () as libc::sighandler_t);
    }
}

/// Private text file with the relay's address and token: "host:port hex-token".
fn read_relay(path: &str) -> Option<RelayConfig> {
    let text = std::fs::read_to_string(path).ok()?;
    let (address, token) = text.trim().split_once(char::is_whitespace)?;
    Some(RelayConfig { address: address.to_string(), token: unhex::<32>(token.trim())? })
}

/// The room and key are kept, so one invite link keeps working each time this player hosts.
fn read_identity(path: Option<&str>) -> ([u8; ROOM], [u8; 32]) {
    if let Some(text) = path.and_then(|p| std::fs::read_to_string(p).ok()) {
        if let Some((room, key)) = text.trim().split_once(' ') {
            if let (Some(room), Some(key)) = (unhex::<ROOM>(room), unhex::<32>(key)) {
                return (room, key);
            }
        }
    }
    let (room, key) = (random(), random());
    if let Some(path) = path {
        write_private(path, &format!("{} {}\n", hex(&room), hex(&key)));
    }
    (room, key)
}

fn write_private(path: &str, text: &str) {
    use std::io::Write;
    let temp = format!("{path}.tmp");
    let written = std::fs::OpenOptions::new().create(true).write(true).truncate(true).mode(0o600).open(&temp).and_then(|mut f| f.write_all(text.as_bytes()));
    if written.is_ok() {
        let _ = std::fs::set_permissions(&temp, std::fs::Permissions::from_mode(0o600));
        let _ = std::fs::rename(&temp, path);
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let value = |flag: &str| args.iter().position(|a| a == flag).and_then(|i| args.get(i + 1)).cloned();
    if args.first().map(String::as_str) == Some("play") {
        play::run(value("--world"));
        return;
    }
    if args.first().map(String::as_str) == Some("sound") {
        catch_signals();
        sound::run(&value("--socket").unwrap_or_else(|| fail("--socket is required")));
        return;
    }
    let socket = value("--socket").unwrap_or_else(|| fail("--socket is required"));
    let name = value("--name").unwrap_or_else(|| "Player".into());
    let local = Local::bind(&socket).unwrap_or_else(|e| fail(&format!("cannot open {socket}: {e}")));
    catch_signals();
    // The microphone only ever opens when asked for by name, so a helper started any other way cannot use it.
    let voice = args.iter().any(|a| a == "--voice").then(voice::Voice::start);
    match args.first().map(String::as_str) {
        Some("host") => {
            let (room, key) = read_identity(value("--identity").as_deref());
            let relay = value("--relay-file").and_then(|p| read_relay(&p));
            let (link, text) = match &relay {
                Some(config) => {
                    let link = HostLink::relayed(config, room).unwrap_or_else(|e| fail(&format!("cannot reach the relay: {e}")));
                    (link, format!("opal3d://{}/{}#{}", config.address, hex(&room), hex(&key)))
                }
                None => {
                    let port = value("--port").and_then(|p| p.parse().ok()).unwrap_or(DEFAULT_PORT);
                    let link = HostLink::direct(port).unwrap_or_else(|e| fail(&format!("cannot use port {port}: {e}")));
                    let shown = value("--address").or_else(guess_address).unwrap_or_else(|| "127.0.0.1".into());
                    (link, format!("opal3d://{shown}:{port}#{}", hex(&key)))
                }
            };
            println!("{text}");
            use std::io::Write;
            let _ = std::io::stdout().flush();
            if let Some(path) = value("--link-file") {
                write_private(&path, &format!("{text}\n"));
            }
            run_host(local, &name, link, Crypt::new(&key), voice);
        }
        Some("join") => {
            let text = args.get(1).cloned().unwrap_or_else(|| fail("join needs a link"));
            let invite = parse_link(&text).unwrap_or_else(|e| fail(e));
            let link = ClientLink::new(&invite.address, invite.room).unwrap_or_else(|e| fail(&format!("cannot reach the host: {e}")));
            run_client(local, &name, link, Crypt::new(&invite.key), voice);
        }
        _ => fail("use: opal3d-net host | join LINK"),
    }
    let _ = std::fs::remove_file(&socket);
}
