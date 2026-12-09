#!/usr/bin/env python3
"""Room sound written to a file, placed around a listener. Nothing reaches real speakers. Usage: sound_test.py NET_BINARY"""
import array, math, os, socket, struct, subprocess, sys, tempfile, time

NET = sys.argv[1]
tmp = tempfile.mkdtemp(prefix="o3d-sound-")
failed = []

def check(what, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + what + (f"  ({detail})" if detail else ""))
    if not ok:
        failed.append(what)

out = f"{tmp}/out.raw"
env = dict(os.environ, OPAL3D_AUDIO_OUT=out)
env.pop("OPAL3D_AUDIO_IN", None)
sock = f"{tmp}/s"
proc = subprocess.Popen([NET, "sound", "--socket", sock], env=env)
me = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
time.sleep(0.3)
send = lambda b: me.sendto(b, sock)
listener = lambda: send(b"\x21" + struct.pack("<5f", 0, 1.62, 0, 0, 0))
play = lambda i, x, z, g=1.0: send(bytes([0x22, i]) + struct.pack("<4f", x, 1.62, z, g))
loop = lambda slot, i, x, z, g: send(bytes([0x23, slot, i]) + struct.pack("<4f", x, 1.62, z, g))

def since(mark):
    data = open(out, "rb").read() if os.path.exists(out) else b""
    a = array.array("h")
    d = data[mark:]
    a.frombytes(d[: len(d) // 4 * 4])
    left, right = a[0::2], a[1::2]
    rms = lambda s: math.sqrt(sum(v * v for v in s) / max(len(s), 1))
    return rms(left), rms(right), len(data)

def wait(seconds):
    end = time.time() + seconds
    while time.time() < end:
        listener()
        time.sleep(0.05)

try:
    wait(0.3)
    check("no stream exists until there is a sound", not os.path.exists(out))
    play(7, 3, 0)
    wait(0.5)
    l, r, mark = since(0)
    check("the gun on the right is in the right ear", r > 50 and r > l * 3, f"L {l:.0f} R {r:.0f}")
    play(5, -3, 0)
    wait(0.6)
    l, r, mark2 = since(mark)
    check("a portal on the left is in the left ear", l > 50 and l > r * 3, f"L {l:.0f} R {r:.0f}")
    loop(1, 4, 2, -2, 0.9)
    wait(1.0)
    wait(0.5)
    l, r, mark3 = since(mark2)
    check("a loop plays", l + r > 200, f"L {l:.0f} R {r:.0f}")
    loop(1, 4, 2, -2, 0.0)
    wait(1.6)
    _, _, mark4 = since(0)
    wait(0.4)
    l, r, _ = since(mark4)
    check("a loop fades out when told", l + r < 30, f"L {l:.0f} R {r:.0f}")
    send(b"\x22\xff" + b"\0" * 16)
    send(b"\x22\x00" + struct.pack("<4f", float("nan"), 0, 0, 1))
    send(b"garbage")
    wait(0.2)
    check("broken records are ignored", proc.poll() is None)
    # The room closing stops it, and so does nobody sending anything for a while.
    send(b"\x24")
    time.sleep(0.5)
    check("it quits when told", proc.poll() is not None)
    proc2 = subprocess.Popen([NET, "sound", "--socket", sock + "2"], env=env)
    time.sleep(11)
    check("it quits when the room is gone", proc2.poll() is not None)
finally:
    proc.kill()
print("FAILED: " + ", ".join(failed) if failed else "all good")
sys.exit(1 if failed else 0)
