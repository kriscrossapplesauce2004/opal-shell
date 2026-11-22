#!/usr/bin/env python3
"""Real helpers and a real relay on localhost, with this script standing in for the plugin. No compositor.
Usage: e2e.py NET_BINARY RELAY_BINARY"""
import os, socket, struct, subprocess, sys, tempfile, time

NET, RELAY = sys.argv[1], sys.argv[2]
ENTRY = 1 + 20 + 1 + 24
tmp = tempfile.mkdtemp(prefix="o3d-e2e-")
procs, failed = [], []

def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)

class Fake:
    """What the plugin does on the local socket."""
    def __init__(self, name):
        self.path = f"{tmp}/{name}.sock"
        self.me = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.me.bind(self.path + ".plugin")
        self.me.setblocking(False)
        self.peers, self.events, self.status = {}, [], None
    def pose(self, *v, flags=0):
        self._send(b"\x01" + struct.pack("<5f", *v) + bytes([flags]))
    def event(self, data):
        self._send(b"\x02" + data)
    def _send(self, data):
        try:
            self.me.sendto(data, self.path)
        except OSError:
            pass
    def pump(self):
        while True:
            try:
                d = self.me.recv(2048)
            except BlockingIOError:
                return
            if d[0] == 0x11:
                self.peers = {}
                for i in range(d[1]):
                    e = d[2 + i * ENTRY:2 + (i + 1) * ENTRY]
                    self.peers[e[22:].split(b"\0")[0].decode()] = struct.unpack("<5f", e[1:21])
            elif d[0] == 0x12:
                self.events.append((d[1], d[2:]))
            elif d[0] == 0x13:
                self.status = tuple(d[1:])

def start(*cmd, **kw):
    p = subprocess.Popen(cmd, **kw)
    procs.append(p)
    return p

def run(players, seconds):
    end = time.time() + seconds
    while time.time() < end:
        for i, f in enumerate(players):
            f.pose(float(i), 1.62, 2.0, 0.5, 0.0)
            f.pump()
        time.sleep(0.02)

def scenario(title, host_args, port):
    print(f"--- {title}")
    a, b = Fake(title + "a"), Fake(title + "b")
    ident = f"{tmp}/{title}.ident"
    host = start(NET, "host", "--socket", a.path, "--name", "Ada", "--identity", ident, *host_args, stdout=subprocess.PIPE, text=True)
    link = host.stdout.readline().strip()
    check("link has a key after #", "#" in link and len(link.split("#")[1]) == 64)
    join = start(NET, "join", link, "--socket", b.path, "--name", "Bo")
    evil = start(NET, "join", link.split("#")[0] + "#" + "ab" * 32, "--socket", f"{tmp}/{title}c.sock", "--name", "Intruder")
    run([a, b], 3)
    check("host sees the player", "Bo" in a.peers)
    check("player sees the host", "Ada" in b.peers and abs(b.peers["Ada"][1] - 1.62) < 0.01)
    check("wrong key is not seen", "Intruder" not in a.peers and "Intruder" not in b.peers)
    check("host status says playing", a.status == (1, 0, 0, 1))
    check("player status says playing in slot 1", b.status == (1, 0, 1, 0))
    for i in range(50):
        b.event(bytes([9, i]))
        a.event(bytes([8, i]))
    run([a, b], 1.5)
    check("every event reaches the host in order", [e for f, e in a.events if e[0] == 9] == [bytes([9, i]) for i in range(50)] and all(f == 1 for f, _ in a.events))
    check("every event reaches the player in order", [e for f, e in b.events if e[0] == 8] == [bytes([8, i]) for i in range(50)])
    b._send(b"\x02" + b"x" * 181)
    b._send(b"\x01short")
    a.events.clear()
    run([a, b], 0.3)
    check("an oversized event goes nowhere", not a.events)
    join.terminate()
    run([a], 1)
    check("a player who quits is gone at once", "Bo" not in a.peers)
    evil.terminate()
    # The same identity gives the same link, and the player can come back.
    host.terminate(); host.wait()
    host = start(NET, "host", "--socket", a.path, "--name", "Ada", "--identity", ident, *host_args, stdout=subprocess.PIPE, text=True)
    check("the link survives hosting again", host.stdout.readline().strip() == link)
    join = start(NET, "join", link, "--socket", b.path, "--name", "Bo")
    run([a, b], 2.5)
    check("a player can rejoin", "Bo" in a.peers)
    host.terminate()
    b.status = None
    run([b], 1)
    check("the player is told the host left", b.status == (2, 2, 0, 0))
    join.wait(timeout=5)
    # Nobody home: a plain failure rather than a hang.
    c = Fake(title + "d")
    gone = start(NET, "join", link, "--socket", c.path, "--name", "Late")
    run([c], 14)
    check("no host means a plain failure", c.status == (2, 3, 0, 0))
    gone.wait(timeout=5)

try:
    scenario("direct", ["--port", "47391", "--address", "127.0.0.1"], 47391)

    token = "cd" * 32
    open(f"{tmp}/token", "w").write(token)
    start(RELAY, "--port", "47392", "--token-file", f"{tmp}/token", stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    open(f"{tmp}/relay", "w").write(f"127.0.0.1:47392 {token}\n")
    scenario("relay", ["--relay-file", f"{tmp}/relay"], 47392)

    print("--- relay with the wrong token")
    open(f"{tmp}/badrelay", "w").write(f"127.0.0.1:47392 {'ef' * 32}\n")
    bad = Fake("bad")
    start(NET, "host", "--socket", bad.path, "--name", "X", "--relay-file", f"{tmp}/badrelay", stdout=subprocess.DEVNULL)
    run([bad], 6)
    check("a refused host is told the relay is down", bad.status == (0, 4, 0, 1))
finally:
    for p in procs:
        p.kill()

print("FAILED: " + ", ".join(failed) if failed else "all good")
sys.exit(1 if failed else 0)
