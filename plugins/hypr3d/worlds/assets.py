#!/usr/bin/env python3
"""Downloads the public-domain assets the worlds use. Runs only while building, never in the desktop."""
import json
import pathlib
import sys
import urllib.request

CACHE = pathlib.Path.home() / ".cache/opal/hypr3d-assets"
API = "https://api.polyhaven.com/files/"
AGENT = {"User-Agent": "opal-hypr3d-world-build"}
NASA_EARTH = "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-base/january/world.200401.3x5400x2700.jpg"


def fetch(url, dest):
    dest = pathlib.Path(dest)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    temp = dest.with_suffix(dest.suffix + ".tmp")
    temp.write_bytes(data)
    temp.replace(dest)
    return dest


def info(asset):
    path = CACHE / "info" / f"{asset}.json"
    fetch(API + asset, path)
    return json.loads(path.read_text())


def texture(asset, res="2k"):
    """Returns a dict with the local diffuse, normal and arm (AO, rough, metal) image paths."""
    files = info(asset)
    out = {}
    for key, name in (("Diffuse", "diff"), ("nor_gl", "nor"), ("arm", "arm")):
        if key in files and res in files[key]:
            entry = files[key][res].get("jpg") or files[key][res].get("png")
            suffix = pathlib.Path(entry["url"]).suffix
            out[name] = str(fetch(entry["url"], CACHE / "textures" / asset / f"{name}_{res}{suffix}"))
    return out


def model(asset, res="1k"):
    """Returns the local glTF path of a model, with its buffers and textures beside it."""
    files = info(asset)
    entry = files["gltf"][res]["gltf"]
    root = CACHE / "models" / asset / res
    gltf = fetch(entry["url"], root / f"{asset}.gltf")
    for rel, part in entry.get("include", {}).items():
        fetch(part["url"], root / rel)
    return str(gltf)


def hdri(asset, res="2k"):
    files = info(asset)
    return str(fetch(files["hdri"][res]["hdr"]["url"], CACHE / "hdri" / f"{asset}_{res}.hdr"))


def earth():
    return str(fetch(NASA_EARTH, CACHE / "earth" / "blue_marble.jpg"))


if __name__ == "__main__":
    print(earth())
    print(texture(sys.argv[1]) if len(sys.argv) > 1 else "")
