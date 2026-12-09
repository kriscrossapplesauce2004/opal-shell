#!/usr/bin/env python3
"""Voice between two real helpers, using sound files in place of the microphone and speakers. Nothing real is opened.
Usage: voice_test.py NET_BINARY"""
import array, math, os, socket, struct, subprocess, sys, tempfile, time

NET = sys.argv[1]
tmp = tempfile.mkdtemp(prefix="o3d-voice-")
failed, procs = [], []

def check(what, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + what + (f"  ({detail})" if detail else ""))
    if not ok:
        failed.append(what)

# A long steady tone stands in for someone talking.
tone = array.array("h", (int(9000 * math.sin(2 * math.pi * 440 * i / 48000)) for i in range(48000 * 60)))
tone.tofile(open(f"{tmp}/tone.raw", "wb"))
open(f"{tmp}/silence.raw", "wb").write(bytes(48000 * 2 * 60))

class Fake:
    def __init__(self, n):
        self.path = f"{tmp}/{n}"
        self.me = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.me.bind(self.path + ".plugin")
        self.me.setblocking(False)
        self.flags_seen = {}
    def pose(self, x, z, yaw=0.0, flags=0):
        try:
            self.me.sendto(b"\x01" + struct.pack("<5f", x, 1.62, z, yaw, 0) + bytes([flags]), self.path)
        except OSError:
            pass
        while True:
            try:
                d = self.me.recv(2048)
            except BlockingIOError:
                return
            if d[0] == 0x11:
                for i in range(d[1]):
                    self.flags_seen[d[2 + i * 46]] = d[2 + i * 46 + 21]

ada, bo = Fake("a"), Fake("b")
env_a = dict(os.environ, OPAL3D_AUDIO_IN=f"{tmp}/tone.raw", OPAL3D_AUDIO_OUT=f"{tmp}/a-out.raw")
env_b = dict(os.environ, OPAL3D_AUDIO_IN=f"{tmp}/silence.raw", OPAL3D_AUDIO_OUT=f"{tmp}/b-out.raw")
host = subprocess.Popen([NET, "host", "--socket", ada.path, "--name", "Ada", "--port", "47394", "--address", "127.0.0.1", "--voice"], stdout=subprocess.PIPE, text=True, env=env_a)
procs.append(host)
link = host.stdout.readline().strip()
join = subprocess.Popen([NET, "join", link, "--socket", bo.path, "--name", "Bo", "--voice"], env=env_b)
procs.append(join)

def hold(seconds, a, b):
    end = time.time() + seconds
    while time.time() < end:
        ada.pose(*a)
        bo.pose(*b)
        time.sleep(0.02)

def heard(seconds):
    """Left and right loudness of the last stretch of what Bo's speakers got."""
    data = open(f"{tmp}/b-out.raw", "rb").read()
    want = int(seconds * 48000) * 4
    tail = array.array("h")
    tail.frombytes(data[-want - (len(data) % 4 or 0):][:want] if len(data) >= want else data[: len(data) // 4 * 4])
    left, right = tail[0::2], tail[1::2]
    rms = lambda s: math.sqrt(sum(v * v for v in s) / max(len(s), 1))
    return rms(left), rms(right)

try:
    hold(2, (0, 0), (0, 0))
    # Bo faces yaw 0, along -z, so +x is on their right.
    hold(1.5, (4, 0), (0, 0))
    l, r = heard(0.8)
    check("a voice on the right is in the right ear", r > 500 and r > l * 2, f"L {l:.0f} R {r:.0f}")
    hold(1.5, (-4, 0), (0, 0))
    l, r = heard(0.8)
    check("a voice on the left is in the left ear", l > 500 and l > r * 2, f"L {l:.0f} R {r:.0f}")
    near = sum(heard(0.8))
    hold(1.5, (-18, 0), (0, 0))
    far = sum(heard(0.8))
    check("farther is quieter", near > far * 3, f"near {near:.0f} far {far:.0f}")
    hold(1.5, (-300, 0), (0, 0))
    check("very far is silent", sum(heard(0.8)) < 30)
    hold(1.5, (-300, 0, 0, 8), (0, 0))
    l, r = heard(0.8)
    check("the radio reaches anyone, in both ears", l > 150 and abs(l - r) < l * 0.2, f"L {l:.0f} R {r:.0f}")
    hold(0.5, (4, 0), (0, 0))
    bo.pose(0, 0)
    check("the listener's plugin is told who is talking", bo.flags_seen.get(0, 0) & 4 == 4)
    # Muted means the mic is shut, and the talking mark and the sound both stop.
    hold(2, (4, 0, 0, 2), (0, 0))
    check("muted is silent", sum(heard(0.5)) < 30)
    hold(0.5, (4, 0, 0, 2), (0, 0))
    check("muted is not marked as talking", bo.flags_seen.get(0, 0) & 4 == 0)
    # Turning one person down, from the listener's side.
    hold(1.5, (4, 0), (0, 0))
    full = sum(heard(0.6))
    bo.me.sendto(bytes([0x05, 0, 25]), bo.path)
    hold(1.0, (4, 0), (0, 0))
    down = sum(heard(0.6))
    check("a volume per person works", full > down * 2.5, f"full {full:.0f} down {down:.0f}")
finally:
    for p in procs:
        p.kill()
print("FAILED: " + ", ".join(failed) if failed else "all good")
sys.exit(1 if failed else 0)
