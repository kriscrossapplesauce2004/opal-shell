#!/usr/bin/env python3
"""The MCP player against a real host helper, with this script as the host's plugin. Usage: mcp_test.py NET_BINARY"""
import json, os, socket, struct, subprocess, sys, tempfile, time

NET = sys.argv[1]
ENTRY = 46
tmp = tempfile.mkdtemp(prefix="o3d-mcp-")
failed = []

def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failed.append(what)

open(f"{tmp}/world.lua", "w").write('''return {
  places = { { name = "Central hub", eye = {0, 1.62, 3.5}, yaw = 0 }, { name = "Bridge", eye = {19, 11.02, -22}, yaw = 0 } },
  pods = { { name = "Bridge", at = {1, 2, 3} }, { name = "Main deck", at = {1, 0, 3} } },
  lights = { hub_key = { type = "spot" } },
}
''')
me = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
me.bind(f"{tmp}/h.plugin")
me.setblocking(False)
host = subprocess.Popen([NET, "host", "--socket", f"{tmp}/h", "--name", "Ada", "--port", "47393", "--address", "127.0.0.1"], stdout=subprocess.PIPE, text=True)
link = host.stdout.readline().strip()
player = subprocess.Popen([NET, "play", "--world", f"{tmp}/world.lua"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
peers, events = {}, []

def pump(seconds, x=5.0):
    end = time.time() + seconds
    while time.time() < end:
        me.sendto(b"\x01" + struct.pack("<5f", x, 1.62, 3.5, 0, 0) + b"\0", f"{tmp}/h")
        while True:
            try:
                d = me.recv(2048)
            except BlockingIOError:
                break
            if d[0] == 0x11:
                peers.clear()
                for i in range(d[1]):
                    e = d[2 + i * ENTRY:2 + (i + 1) * ENTRY]
                    peers[e[22:].split(b"\0")[0].decode()] = struct.unpack("<5f", e[1:21]) + (e[21],)
            elif d[0] == 0x12:
                events.append(d[2:])
        time.sleep(0.02)

next_id = 0
def rpc(method, params=None):
    global next_id
    next_id += 1
    player.stdin.write(json.dumps({"jsonrpc": "2.0", "id": next_id, "method": method, "params": params or {}}) + "\n")
    player.stdin.flush()
    return json.loads(player.stdout.readline())

import threading
def call(tool, **args):
    out = {}
    t = threading.Thread(target=lambda: out.update(rpc("tools/call", {"name": tool, "arguments": args})))
    t.start()
    while t.is_alive():
        pump(0.05)
    return out["result"]

try:
    init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}})
    check("it says it has tools", "tools" in init["result"]["capabilities"])
    player.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    player.stdin.flush()
    names = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
    check("the tools are listed", {"join", "look", "go_to", "follow", "say"} <= set(names))
    check("looking before joining explains itself", call("look").get("isError") is True)
    check("a bad link is refused", call("join", link="https://example.com").get("isError") is True)
    joined = call("join", link=link)
    check("it joins", "Joined as Claude" in joined["content"][0]["text"])
    pump(1)
    check("the host sees Claude", "Claude" in peers)
    seen = json.loads(call("look")["content"][0]["text"])
    check("Claude sees the host", seen["people"][0]["name"] == "Ada")
    check("Claude knows the places", "Bridge" in seen["places"] and seen["decks"][1] == "Main deck")
    call("go_to", x=2.0, z=3.5)
    pump(1.2)
    check("go_to moves it", abs(peers["Claude"][0] - 2.0) < 0.2)
    check("it refuses a place that does not exist", call("go_to", place="Moon").get("isError") is True)
    call("say", text="Race you to the Bridge.\x07")
    call("light", name="hub_key", on=False)
    call("call_elevator", deck="main")
    call("hold_gun", on=True)
    pump(0.6)
    check("say arrives as an event, cleaned", any(e[0] == 6 and e[2:] == b"Race you to the Bridge." for e in events))
    check("the light arrives", any(e[0] == 2 and e[1] == 0 and e[2:] == b"hub_key" for e in events))
    check("the elevator call arrives", any(e == bytes([3, 1]) for e in events))
    check("the gun shows", peers["Claude"][5] & 1 == 1)
    check("an unknown light is refused", call("light", name="nope", on=True).get("isError") is True)
    call("follow", player="Ada")
    pump(2.5, x=9.0)
    gap = abs(peers["Claude"][0] - 9.0)
    check("it follows and keeps a gap", 0.8 < gap < 2.4)
    call("leave")
    pump(1)
    check("leaving removes it at once", "Claude" not in peers)
finally:
    player.kill()
    host.kill()
print("FAILED: " + ", ".join(failed) if failed else "all good")
sys.exit(1 if failed else 0)
