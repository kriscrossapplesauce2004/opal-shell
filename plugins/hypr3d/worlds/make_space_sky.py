#!/usr/bin/env python3
"""Computes the station's sky as a real-light HDR panorama: stars, the sun and Earth with atmosphere."""
import pathlib
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import assets  # noqa: E402

OUT = pathlib.Path(sys.argv[1])
W, H = 6144, 3072
ALT_EARTH_R = 6371.0
ALTITUDE = 420.0  # km, low enough that the horizon is near eye level through a window
ATM = 90.0

Image.MAX_IMAGE_PIXELS = None
earth_img = np.asarray(Image.open(assets.earth()).convert("RGB"), dtype=np.float32) / 255.0
earth_img = earth_img ** 2.2
EH, EW, _ = earth_img.shape

u = (np.arange(W) + 0.5) / W
v = (np.arange(H) + 0.5) / H
uu, vv = np.meshgrid(u, v, sparse=False)
# Same mapping as the sky shader: u = atan(x, -z) / 2pi + 0.5, v = 0.5 - asin(y) / pi.
lon = (uu - 0.5) * 2 * np.pi
lat = (0.5 - vv) * np.pi
dx = np.sin(lon) * np.cos(lat)
dy = np.sin(lat)
dz = -np.cos(lon) * np.cos(lat)
sky = np.zeros((H, W, 3), dtype=np.float32)

# Stars: random points with a few bright ones and a faint band of the galaxy.
rng = np.random.default_rng(7)
count = 42000
sx = rng.integers(0, W, count)
sy = np.clip((np.arccos(rng.uniform(-1, 1, count)) / np.pi * H).astype(int), 0, H - 1)
mag = rng.pareto(2.2, count) * 0.035 + 0.01
tint = np.stack([1 + rng.normal(0, 0.12, count), np.ones(count), 1 + rng.normal(0, 0.16, count)], axis=1)
sky[sy, sx] += (np.clip(mag, 0, 6.0)[:, None] * tint).astype(np.float32)
galactic = np.exp(-((dy * 0.8 + dx * 0.55) / 0.16) ** 2) * 0.0035
sky[..., 0] += (galactic * 0.9).astype(np.float32)
sky[..., 1] += (galactic * 0.95).astype(np.float32)
sky[..., 2] += (galactic * 1.25).astype(np.float32)

# The sun, in the same direction the world's sunlight uses.
sun = np.array([0.72, 0.34, -0.6])
sun /= np.linalg.norm(sun)
cos_sun = dx * sun[0] + dy * sun[1] + dz * sun[2]
disc = np.clip((cos_sun - 0.99985) / 0.00005, 0, 1) * 800.0
glow = np.exp((cos_sun - 1) * 900) * 2.0 + np.exp((cos_sun - 1) * 90) * 0.04
sky[..., 0] += (disc + glow).astype(np.float32)
sky[..., 1] += ((disc + glow) * 0.96).astype(np.float32)
sky[..., 2] += ((disc + glow) * 0.88).astype(np.float32)

# Earth: ray against sphere, with the viewer above the north pole side of the planet.
origin = np.array([0.0, ALT_EARTH_R + ALTITUDE, 0.0])
# The station leans over, so Earth rises into the office window (-z) and the hangar bay (-x).
lean_axis = np.array([-1.0, 0.0, -1.0]) / np.sqrt(2.0)
lean = np.radians(31.0)
along = dx * lean_axis[0] + dz * lean_axis[2]
shift = along * (np.cos(lean) - 1) + dy * np.sin(lean)
ex = dx + lean_axis[0] * shift
ey = dy * np.cos(lean) - along * np.sin(lean)
ez = dz + lean_axis[2] * shift
b = origin[1] * ey
c = origin[1] ** 2 - ALT_EARTH_R ** 2
disc_e = b * b - c
hit = (disc_e > 0) & (ey < 0)
t = -b[hit] - np.sqrt(disc_e[hit])
px = ex[hit] * t
py = origin[1] + ey[hit] * t
pz = ez[hit] * t
nx, ny, nz = px / ALT_EARTH_R, py / ALT_EARTH_R, pz / ALT_EARTH_R
# Tilt the globe so interesting land faces the viewer.
tilt = np.radians(52.0)
ry = ny * np.cos(tilt) - nz * np.sin(tilt)
rz = ny * np.sin(tilt) + nz * np.cos(tilt)
rx = nx
elat = np.arcsin(np.clip(ry, -1, 1))
elon = np.arctan2(rx, rz) + np.radians(205.0)


def bilinear(image, u, v):
    """Smooth lookup that wraps around in longitude."""
    h, w = image.shape[:2]
    x, y = u * w, np.clip(v * (h - 1), 0, h - 1.001)
    x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    fx, fy = x - x0, y - y0
    x0 %= w
    x1 = (x0 + 1) % w
    if image.ndim == 3:
        fx, fy = fx[..., None], fy[..., None]
    return (image[y0, x0] * (1 - fx) + image[y0, x1] * fx) * (1 - fy) + (image[y0 + 1, x0] * (1 - fx) + image[y0 + 1, x1] * fx) * fy


eu = (elon / (2 * np.pi)) % 1.0
ev = 0.5 - elat / np.pi
albedo = bilinear(earth_img, eu, ev)
# Light on the planet comes from high on the sunward side, so the view from the window is in daylight.
earth_sun = np.array([0.25, 0.86, -0.45])
earth_sun /= np.linalg.norm(earth_sun)
ndl = np.clip(nx * earth_sun[0] + ny * earth_sun[1] + nz * earth_sun[2], 0, 1)

# Clouds: filtered noise that wraps around the globe, thresholded into weather systems.
cw, ch = 4096, 2048
field = rng.normal(size=(ch, cw))
spectrum = np.fft.rfft2(field)
fy = np.fft.fftfreq(ch)[:, None] * ch
fx = np.fft.rfftfreq(cw)[None, :] * cw
radial = np.sqrt(fx * fx + (fy * 1.8) ** 2) + 1.0
cloud = np.fft.irfft2(spectrum * radial ** -1.25, s=(ch, cw))
cloud = (cloud - cloud.mean()) / cloud.std()
cover = np.clip((bilinear(cloud, eu, ev) - 0.35) / 0.9, 0, 1) ** 0.8
albedo = albedo * (1 - cover[:, None]) + np.array([0.82, 0.84, 0.88], dtype=np.float32) * cover[:, None]
color = albedo * ndl[:, None] * 3.4
# The atmosphere thickens towards the planet's edge and scatters blue.
view_dot = np.clip(-(ex[hit] * nx + ey[hit] * ny + ez[hit] * nz), 0, 1)
limb = (1.0 - view_dot) ** 3
haze = np.stack([0.20 * limb + 0.012, 0.42 * limb + 0.03, 0.95 * limb + 0.07], axis=1) * (ndl[:, None] ** 0.6) * 1.6
sky[hit] = (color + haze).astype(np.float32)

# The thin bright line of air above the horizon.
miss = ~hit
closest = np.full(dy.shape, 1e9, dtype=np.float64)
closest[miss] = np.sqrt(np.maximum(origin[1] ** 2 - (origin[1] * np.minimum(ey[miss], 0)) ** 2, 0))
height = closest - ALT_EARTH_R
air = np.exp(-np.clip(height, 0, None) / (ATM * 0.34)) * miss * (ey < 0.05)
sun_side = np.clip(ex * earth_sun[0] + ez * earth_sun[2] + 0.75, 0, 1)
sky[..., 0] += (air * sun_side * 0.40).astype(np.float32)
sky[..., 1] += (air * sun_side * 0.85).astype(np.float32)
sky[..., 2] += (air * sun_side * 1.90).astype(np.float32)

# Radiance RGBE, written without run-length coding.
OUT.parent.mkdir(parents=True, exist_ok=True)
peak = sky.max(axis=2)
exponent = np.ceil(np.log2(np.maximum(peak, 1e-9)))
scale = 256.0 / np.power(2.0, exponent)
rgbe = np.zeros((H, W, 4), dtype=np.uint8)
rgbe[..., :3] = np.clip(sky * scale[..., None], 0, 255).astype(np.uint8)
rgbe[..., 3] = np.where(peak > 1e-9, np.clip(exponent + 128, 0, 255), 0).astype(np.uint8)
with open(OUT, "wb") as f:
    f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
    f.write(f"-Y {H} +X {W}\n".encode())
    f.write(rgbe.tobytes())
Image.fromarray(np.clip(sky ** (1 / 2.2), 0, 1).__mul__(255).astype(np.uint8)).resize((1536, 768)).save(OUT.with_suffix(".preview.jpg"))
print(OUT)
