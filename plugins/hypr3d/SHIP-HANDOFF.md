# Ship world handoff, 2026-11-25

The office tower is dropped. In the user's words: "Screw the hypr3d office idea. What if we built it into a spacecraft instead? Not just a space station, radical redesign of everything."

Read first, in the memory folder: `opal-hypr3d-ship`, `opal-hypr3d`, `opal-hypr3d-atrium`, `opal-decide-dont-ask`, `opal-foolproof`, `opal-alignment`, `opal-build-while-testing`, `opal-test-offscreen`, `opal-rig-x11-leak`. `HANDOFF.md` (station) still holds the rig, crash and install rules, and they all apply here. `OFFICE-HANDOFF.md` is history only, except its 0.57 port notes.

## What the user picked (2026-11-25)

| Question | Answer |
|---|---|
| Does it fly? | **Flies and lands on planets.** Real piloting, planets you land on and walk out onto. |
| Size | **Big explorer (~250 m) with a large hangar, and easy to expand later.** |
| What else is in scope | **Toys and systems; look and renderer; "elevators and other things, better rendering that doesn't require baking".** Not picked: controls/UI rework, multiplayer crew. |
| Look | **Clean bright future, with warm wood and sci-fi only in the comfy areas.** |

So: no Blender light bakes any more. Lighting is worked out live in the engine. Multiplayer is not the focus, but the existing net code must keep compiling and working.

## My calls (change them if the rig shows better)

### The ship

Working name **Halcyon**, world id `ship`. About 250 m long, 60 m beam, 35 m tall. Built from **modules on a 10 m bay grid**: each module is its own glTF, collision, lights and `module.json` with its hardpoints. Adding a module never touches the others (no bake to redo), which is what "easy to expand" means here. Spare hardpoints are left on both flanks and aft.

Decks, top to bottom:

| Deck | Contents | Feel |
|---|---|---|
| 1 Bridge | Wraparound canopy, the helm seat (take it to fly), nav table with the system map, observation lounge behind it | Clean bright; lounge is comfy |
| 2 Crew | Player's cabin (spawn: bed, desk with three real window screens), more cabins, galley and mess, lounge with library and fireplace, gym | Comfy: wood, fabric, brass, plants |
| 3 Work | Open workspace with desks and screens, science lab, zero-G lab, workshop with fabricator, medbay | Clean bright, colour accent per room |
| 4 Hangar (two decks tall, aft centre, ~70 x 40 x 16 m) | Shuttle you can fly out and back, planet rover, cargo racks, EVA suit room, airlock, rear ramp that lowers when landed, big space doors with a force field | Clean, industrial-bright |
| 5 Engineering | Reactor (PC-driven, from the station plan), power room with the routing panel, life support, engine room aft | Clean bright with hot glow |

Getting around: a **central core with two real elevator cars** (interiors, doors, a glass side that looks into the hangar as it passes), stairs beside them, and one long fore-aft corridor per deck. No tram. Ladders and a fireman's pole as small fun extras.

### Rendering without baking

- **Live global illumination**: the scene is voxelised into a clipmap around the player (3 levels of 128³, in ship space) when a module loads or changes. Direct light (sun cascades, shadowed spots, point lights) is injected into the voxels every frame. A cascaded probe grid (DDGI-style: octahedral irradiance plus depth per probe) is updated by compute shaders ray-marching the voxels, a slice per frame, reading the previous result for multiple bounces. The PBR shader samples the grid where it used to read the lightmap. GLES 3.2 has compute and 3D image stores; no ray-tracing hardware needed.
- **Reflections**: screen-space reflections with the existing room probes as fallback, recaptured live when lights or doors change, not cached from a bake.
- **Space**: a proper starfield, the sun with bloom and flare, planets and atmospheres seen through the canopy, engine glow.
- The lightmap path stays for the old station world.

### The universe and flight

- Positions in **doubles on the CPU**. The ship has a pose in the star system. The interior renders in ship space; everything outside renders relative to the camera in a separate far pass, then the near pass on top, so 250 m of ship and 6000 km planets share one frame without depth trouble.
- The player lives in **ship space** while aboard (artificial gravity, the ship can bank and nobody falls over). Outside (EVA, a planet surface) the player switches to the body's frame.
- **The helm**: sit, and the view becomes flight. Six degrees of freedom with flight assist, throttle, boost, and a cruise drive for crossing the system in a minute or two.
- **A small seeded star system**: one star, four planets (rocky, ocean, desert, ice), moons, an asteroid belt. Planets are small (radius ~10–60 km) so landing is quick and curvature shows.

### Planets

Cube-sphere quadtree terrain, heights generated on the GPU from noise, skirts between LOD levels; atmospheric scattering with transmittance and scattering tables worked out at start-up (seconds, not a bake); oceans; clouds later. Landing gear, terrain collision against the height field, the ramp lowers, walk out under the planet's gravity.

### Systems and toys

Power routing (reactor output split between engines, gravity, life support, lights, shields), artificial gravity that fails when its power is cut, airlocks that cycle, EVA suits with jets and mag boots, the hangar shuttle, doors, elevators, light switches, simple damage and repair.

## Build order

1. **Live lighting** on the existing station, used as a test bed because its baked lightmaps are a reference. Done when the station with lightmaps turned off looks as good as the baked one, and costs under ~3 ms at 1080p.
2. **Frames and flight**: double-precision universe, ship frame, far and near passes, starfield and sun, a placeholder hull and helm.
3. **Ship v1**: every module above, both elevators, the hangar, doors, the spawn cabin with screens. Blender scripts in `worlds/ship/`, exported with `skip_bake`.
4. **Planets**: one planet from orbit to the ground, then landing and walking out, then the whole system.
5. **Systems and toys**: power, gravity, airlocks and EVA, the shuttle, damage.

## Known issues carried over

- `tests/real_shell_test.sh` on 0.57: `FAIL floating in the lab: 1.6 (want 2.4)`. Gravity zones matter on the ship (gravity failure, zero-G lab, EVA), so check it in step 2.
- Nothing in `plugins/hypr3d/` is committed. Never `git add -A` in `~/lunaos/opal`: other sessions have unrelated work there.

## Status, end of 2026-11-25 session

Step 1 started. Written, **not yet tested**: `src/Render/LiveGI.{hpp,cpp}` (voxels, light injection, DDGI-style probe trace; units 11–18, GI block at binding 1), wired into `Pipeline.cpp` (`giIndirect` before the lightmap, `environment.live_light` field in `SWorldEnv::liveLight`, `H3D_LIVE_LIGHT=1` forces it, room probes wait for the GI to settle and skip the cache). Added to `CMakeLists.txt`.

Next: confirm the staged build really contains LiveGI (`nm -DC ~/.cache/opal/hypr3d-dev/hypr3d.so | grep LiveGI`), read `$XDG_RUNTIME_DIR/hypr3d-render.log` for shader errors, then run the station in the offscreen rig with `H3D_LIVE_LIGHT=1` and compare screenshots against the baked lightmaps. Still to add in Lua: parse `live_light` in `main.cpp` near `fog_falloff`. Ship modules must keep walls at least 0.3 m thick so 0.25 m voxels do not leak light.
