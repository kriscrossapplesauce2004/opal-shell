"""Blender toolkit for Opal 3D worlds. All positions are game coordinates: x right, y up, -z forward."""
import json
import math
import pathlib
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import assets  # noqa: E402

materials = {}
imported = {}


def G(x, y, z):
    """Game position to Blender position."""
    return (x, -z, y)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    materials.clear()
    imported.clear()


def collection(name):
    col = bpy.data.collections.get(name)
    if not col:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _image(path, colorspace):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def plain(name, color, metal=0.0, rough=0.6, emit=None, strength=0.0, glass=0.0, ior=1.45):
    """A material from numbers."""
    if name in materials:
        return materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["IOR"].default_value = ior
    b.inputs["Transmission Weight"].default_value = glass
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    materials[name] = m
    return m


def textured(name, asset, tint=None, rough=1.0, metal=None, res="2k", normal=1.0):
    """A material from a Poly Haven texture set."""
    if name in materials:
        return materials[name]
    t = assets.texture(asset, res)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _image(t["diff"], "sRGB")
    if tint:
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        mix.inputs[2].default_value = (*tint, 1)
        nt.links.new(tex.outputs[0], mix.inputs[1])
        nt.links.new(mix.outputs[0], b.inputs["Base Color"])
    else:
        nt.links.new(tex.outputs[0], b.inputs["Base Color"])
    if "arm" in t:
        arm = nt.nodes.new("ShaderNodeTexImage")
        arm.image = _image(t["arm"], "Non-Color")
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(arm.outputs[0], sep.inputs[0])
        nt.links.new(sep.outputs[1], b.inputs["Roughness"])
        nt.links.new(sep.outputs[2], b.inputs["Metallic"])
    if metal is not None and "arm" not in t:
        b.inputs["Metallic"].default_value = metal
    if "nor" in t and normal > 0:
        nor = nt.nodes.new("ShaderNodeTexImage")
        nor.image = _image(t["nor"], "Non-Color")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal
        nt.links.new(nor.outputs[0], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    materials[name] = m
    return m


def _link(obj, col):
    for c in obj.users_collection:
        c.objects.unlink(obj)
    col.objects.link(obj)


def _uv_box(mesh, tile):
    """World-scale box mapping, so textures keep their real size on any wall."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for loop in f.loops:
            co = loop.vert.co
            if ax == 0:
                loop[uv].uv = (co.y / tile, co.z / tile)
            elif ax == 1:
                loop[uv].uv = (co.x / tile, co.z / tile)
            else:
                loop[uv].uv = (co.x / tile, co.y / tile)
    bm.to_mesh(mesh)
    bm.free()


def box(col, name, center, size, mat, tile=2.0, bevel=0.0, yaw=0.0):
    """A box. size is width (x), height (y) and depth (z) in game terms."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(size[0], size[2], size[1]), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, profile=0.5, affect="EDGES")
    if yaw:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(yaw), 3, "Z"))
    bmesh.ops.translate(bm, vec=G(*center), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    _uv_box(mesh, tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def soft_box(col, name, center, size, mat, radius, segments=3, tile=2.0, yaw=0.0):
    """A box with rounded edges and smooth faces, for cushions and bedding. size is width (x), height (y) and depth (z), as box()."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(size[0], size[2], size[1]), verts=bm.verts)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=radius, segments=segments, profile=0.5, affect="EDGES", clamp_overlap=True)
    for f in bm.faces:
        f.smooth = True
    if yaw:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(yaw), 3, "Z"))
    bmesh.ops.translate(bm, vec=G(*center), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    _uv_box(mesh, tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def cylinder(col, name, center, radius, height, mat, segments=32, tile=2.0, radius2=None, smooth=True):
    """An upright cylinder or cone section, centred on `center`."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius2 if radius2 is not None else radius, depth=height)
    bmesh.ops.translate(bm, vec=G(*center), verts=bm.verts)
    if smooth:
        for f in bm.faces:
            f.smooth = len(f.verts) == 4
    bm.to_mesh(mesh)
    bm.free()
    _uv_box(mesh, tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def ring_wall(col, name, center, radius, y0, y1, thickness, mat, segments=64, a0=0.0, a1=360.0, tile=2.0, smooth=True):
    """A curved wall section around `center`. Angle 0 is +x; angles grow towards -z."""
    verts, faces = [], []
    steps = max(int(segments * abs(a1 - a0) / 360.0), 1)
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        ca, sa = math.cos(a), math.sin(a)
        for r in (radius, radius + thickness):
            for y in (y0, y1):
                verts.append(G(center[0] + ca * r, y, center[2] - sa * r))
    for i in range(steps):
        a = i * 4
        b = a + 4
        faces += [(a, b, b + 1, a + 1), (a + 2, a + 3, b + 3, b + 2), (a + 1, b + 1, b + 3, a + 3), (a, a + 2, b + 2, b)]
    faces += [(0, 1, 3, 2), (steps * 4, steps * 4 + 2, steps * 4 + 3, steps * 4 + 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [i < len(faces) - 2 for i in range(len(faces))])
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    uvl = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            co = verts[mesh.loops[li].vertex_index]
            angle = math.atan2(co[1] - (-center[2]), co[0] - center[0])
            uvl.data[li].uv = (angle * radius / tile, co[2] / tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def disc_floor(col, name, center, radius, y, mat, segments=64, tile=2.0, thickness=0.2):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=thickness)
    bmesh.ops.translate(bm, vec=G(center[0], y - thickness * 0.5, center[2]), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    _uv_box(mesh, tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def dome(col, name, center, radius, y, mat, segments=48, rings=12, thickness=0.0, tile=4.0):
    """A hemisphere shell opening downwards."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings * 2, radius=radius)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -1e-4], context="VERTS")
    bmesh.ops.translate(bm, vec=G(center[0], y, center[2]), verts=bm.verts)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    _uv_box(mesh, tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def place_model(col, asset, position, yaw=0.0, scale=1.0, res="1k", name=None):
    """Imports a Poly Haven model once per call and places it. Returns the created mesh objects."""
    path = assets.model(asset, res)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    parent_transform = Matrix.Translation(G(*position)) @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Scale(scale, 4)
    meshes = []
    for o in new:
        o.matrix_world = parent_transform @ o.matrix_world
    bpy.context.view_layer.update()
    keep_world = {o: o.matrix_world.copy() for o in new}
    for o in new:
        o.parent = None
        o.matrix_world = keep_world[o]
        if o.type == "MESH":
            o.name = f"{name or asset}_{len(meshes)}"
            _link(o, col)
            meshes.append(o)
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    return meshes


def _select_only(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def lightmap_uvs(col, margin=0.004):
    """Adds the second UV set and lays every surface of this module out in one shared atlas."""
    objs = [o for o in col.objects if o.type == "MESH" and "noshadow" not in o.name and len(o.data.polygons) > 0]
    for o in objs:
        o.data = o.data.copy() if o.data.users > 1 else o.data
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
        if "lm" not in o.data.uv_layers:
            # A model can already hold the most UV sets a mesh may have, and only its first is ever used.
            while len(o.data.uv_layers) > 1:
                o.data.uv_layers.remove(o.data.uv_layers[-1])
            o.data.uv_layers.new(name="lm")
        o.data.uv_layers["lm"].active = True
        o.data.uv_layers[0].active_render = True
    _select_only(objs)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=margin, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(margin=margin, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in objs:
        o.data.uv_layers[0].active = True
    return objs


def to_lua(value, indent=0):
    pad = "  " * indent
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int,)):
        return str(value)
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (list, tuple)):
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
            return "{" + ", ".join(to_lua(float(v)) for v in value) + "}"
        return "{\n" + "".join(f"{pad}  {to_lua(v, indent + 1)},\n" for v in value) + pad + "}"
    if isinstance(value, dict):
        out = "{\n"
        for k, v in value.items():
            key = k if k.isidentifier() else f"[{json.dumps(k)}]"
            out += f"{pad}  {key} = {to_lua(v, indent + 1)},\n"
        return out + pad + "}"
    raise TypeError(type(value))


def _emission_nodes(mat):
    b = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    return b.inputs["Emission Strength"] if b else None


def _bake_device():
    """The GPU when the build asks for it with --gpu and one is really there. Otherwise the CPU, so a bake never fails over this."""
    if "--gpu" not in sys.argv:
        return "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "HIP"
    prefs.get_devices()
    found = [d for d in prefs.devices if d.type == "HIP"]
    for d in prefs.devices:
        d.use = d.type == "HIP"
    print(f"bake device: {[d.name for d in found] or 'CPU, no HIP device found'}", flush=True)
    return "GPU" if found else "CPU"


def bake_module(col, out_dir, sky_path, sky_gain, sun, lamps, size=2048, samples=64, skip_bake=False):
    """Bakes the light that the real-time pass does not draw and writes `<module>.hdr`."""
    import numpy as np

    scene = bpy.context.scene
    target = [o for o in col.objects if o.type == "MESH" and "noshadow" not in o.name and "lm" in o.data.uv_layers]
    if not target:
        return None
    out_path = pathlib.Path(out_dir) / f"{col.name}.hdr"
    if skip_bake:
        return out_path

    scene.render.engine = "CYCLES"
    scene.cycles.device = _bake_device()
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 2
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 9
    scene.render.bake.margin = 8
    scene.render.bake.use_clear = True

    # Glass goes away while baking, so sky light reaches the rooms cleanly.
    glass = [o for o in bpy.data.objects if o.type == "MESH" and "noshadow" in o.name]
    for o in glass:
        o.hide_render = True

    img = bpy.data.images.new(f"lm_{col.name}", size, size, float_buffer=True, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    nodes = []
    mats = {s.material for o in target for s in o.material_slots if s.material}
    for m in mats:
        node = m.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = img
        uv = m.node_tree.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "lm"
        m.node_tree.links.new(uv.outputs[0], node.inputs[0])
        m.node_tree.nodes.active = node
        nodes.append((m, node, uv))
    for o in target:
        o.data.uv_layers["lm"].active = True
    _select_only(target)

    world = bpy.data.worlds.get("bake") or bpy.data.worlds.new("bake")
    scene.world = world
    world.use_nodes = True
    wn = world.node_tree
    wn.nodes.clear()
    bg = wn.nodes.new("ShaderNodeBackground")
    outn = wn.nodes.new("ShaderNodeOutputWorld")
    wn.links.new(bg.outputs[0], outn.inputs[0])
    env = wn.nodes.new("ShaderNodeTexEnvironment")
    env.image = _bake_sky_image(sky_path)
    mapn = wn.nodes.new("ShaderNodeMapping")
    coord = wn.nodes.new("ShaderNodeTexCoord")
    wn.links.new(coord.outputs["Generated"], mapn.inputs[0])
    wn.links.new(mapn.outputs[0], env.inputs[0])
    # The game's u = atan(x, -z) / 2pi + 0.5. In Blender terms -z is +y, so a quarter turn lines the two up.
    mapn.inputs["Rotation"].default_value = (0, 0, math.radians(90))
    wn.links.new(env.outputs[0], bg.inputs[0])

    # Pass 1: sky and glowing surfaces, direct and bounced. No real-time pass draws these.
    bg.inputs[1].default_value = sky_gain
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = False
    bpy.ops.object.bake(type="DIFFUSE")
    first = np.array(img.pixels[:], dtype=np.float32)

    # Pass 2: only the bounce of the real-time sun and lamps. Their direct part is drawn live.
    bg.inputs[1].default_value = 0.0
    saved = {}
    for m in bpy.data.materials:
        socket = _emission_nodes(m)
        if socket is not None:
            saved[m] = socket.default_value
            socket.default_value = 0.0
    made = []
    if sun:
        data = bpy.data.lights.new("sun", "SUN")
        data.energy = sun["intensity"]
        data.color = sun["color"]
        data.angle = math.radians(1.0)
        ob = bpy.data.objects.new("sun", data)
        scene.collection.objects.link(ob)
        d = Vector(G(*sun["direction"])).normalized()
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = d.to_track_quat("Z", "Y")
        made.append(ob)
    for L in lamps:
        data = bpy.data.lights.new("lamp", "POINT")
        data.energy = L["intensity"] * 4.0 * math.pi
        data.color = L["color"]
        data.shadow_soft_size = 0.1
        ob = bpy.data.objects.new("lamp", data)
        ob.location = G(*L["position"])
        scene.collection.objects.link(ob)
        made.append(ob)
    scene.render.bake.use_pass_direct = False
    bpy.ops.object.bake(type="DIFFUSE")
    second = np.array(img.pixels[:], dtype=np.float32)

    for m, s in saved.items():
        _emission_nodes(m).default_value = s
    for ob in made:
        data = ob.data
        bpy.data.objects.remove(ob)
        bpy.data.lights.remove(data)

    total = (first + second).reshape(size, size, 4)[..., :3]
    # Blender's rows start at the bottom. The game samples the first row at v = 0, which glTF calls the top.
    total = total[::-1]

    # Remove bake noise: an edge-aware blur that keeps the empty atlas gaps out of the result.
    total = _denoise(total)
    _write_hdr(out_path, total)

    for m, node, uv in nodes:
        m.node_tree.nodes.remove(node)
        m.node_tree.nodes.remove(uv)
    bpy.data.images.remove(img)
    for o in glass:
        o.hide_render = False
    for o in target:
        o.data.uv_layers[0].active = True
    return out_path


def _bake_sky_image(path):
    """The sky for baking: smaller, and without the sun disc, which the bake adds as a real lamp."""
    import numpy as np

    existing = bpy.data.images.get("bake_sky")
    if existing:
        return existing
    with open(path, "rb") as f:
        while f.readline().strip():
            pass
        parts = f.readline().split()
        h, w = int(parts[1]), int(parts[3])
        rgbe = np.frombuffer(f.read(h * w * 4), dtype=np.uint8).reshape(h, w, 4).astype(np.float32)
    scale = np.where(rgbe[..., 3] > 0, np.power(2.0, rgbe[..., 3] - 136.0), 0.0)
    rgb = rgbe[..., :3] * scale[..., None]
    step = max(w // 2048, 1)
    usable_h = (h // step) * step
    usable_w = (w // step) * step
    small = rgb[:usable_h, :usable_w].reshape(usable_h // step, step, usable_w // step, step, 3).mean(axis=(1, 3))
    small = np.minimum(small, 6.0)
    sh, sw, _ = small.shape
    img = bpy.data.images.new("bake_sky", sw, sh, float_buffer=True, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    flat = np.ones((sh, sw, 4), dtype=np.float32)
    flat[..., :3] = small[::-1]
    img.pixels.foreach_set(flat.ravel())
    img.pack()
    return img


def _denoise(img):
    import numpy as np

    mask = (img.sum(axis=2) > 1e-6).astype(np.float32)
    out = img * mask[..., None]
    for _ in range(2):
        acc = np.zeros_like(out)
        wgt = np.zeros(mask.shape, dtype=np.float32)
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                w = np.exp(-(dx * dx + dy * dy) / 3.0)
                acc += np.roll(np.roll(out, dy, 0), dx, 1) * w
                wgt += np.roll(np.roll(mask, dy, 0), dx, 1) * w
        out = np.where(mask[..., None] > 0, acc / np.maximum(wgt[..., None], 1e-4), out)
    return out


def _write_hdr(path, img):
    import numpy as np

    h, w, _ = img.shape
    peak = img.max(axis=2)
    exponent = np.ceil(np.log2(np.maximum(peak, 1e-9)))
    scale = 256.0 / np.power(2.0, exponent)
    rgbe = np.zeros((h, w, 4), dtype=np.uint8)
    rgbe[..., :3] = np.clip(img * scale[..., None], 0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(peak > 1e-9, np.clip(exponent + 128, 0, 255), 0).astype(np.uint8)
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {h} +X {w}\n".encode())
        f.write(rgbe.tobytes())


def export_module(col, out_dir):
    objs = [o for o in col.objects if o.type == "MESH"]
    _select_only(objs)
    path = pathlib.Path(out_dir) / f"{col.name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_image_format="JPEG", export_image_quality=88,
                              export_materials="EXPORT", export_cameras=False, export_lights=False)
    return path


def export_prop(asset, out_dir, res="1k", name=None):
    """A loose prop as its own file with its origin at the centre of its bounds."""
    reset()
    col = collection("prop")
    objs = place_model(col, asset, (0, 0, 0), res=res)
    _select_only(objs)
    lo = Vector((1e9, 1e9, 1e9))
    hi = -lo
    bpy.context.view_layer.update()
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    center = (lo + hi) * 0.5
    for o in objs:
        o.matrix_world = Matrix.Translation(-center) @ o.matrix_world
    path = pathlib.Path(out_dir) / f"{name or asset}.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_image_format="JPEG", export_image_quality=88)
    return str(path), [float(v) for v in (hi - lo)]


# --- building parts ----------------------------------------------------------

FONT = "/usr/local/share/fonts/g/GoogleSansFlex_VariableFont_GRAD,ROND,opsz,slnt,wdth,wght.ttf"


def wall(col, name, a, b, y0, y1, thick, mat, tile=2.0, bevel=0.0):
    """A straight wall between two (x, z) points, centred on the line."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    yaw = math.degrees(math.atan2(-dz, dx))
    center = ((a[0] + b[0]) * 0.5, (y0 + y1) * 0.5, (a[1] + b[1]) * 0.5)
    return box(col, name, center, (length, y1 - y0, thick), mat, tile=tile, bevel=bevel, yaw=yaw)


def wall_with_gaps(col, name, a, b, y0, y1, thick, mat, gaps=(), tile=2.0):
    """A wall with door or window openings. A gap is (distance along the wall, width, bottom, top)."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    ux, uz = dx / length, dz / length
    at = lambda d: (a[0] + ux * d, a[1] + uz * d)
    cursor = 0.0
    n = 0
    for center, width, bottom, top in sorted(gaps):
        g0, g1 = center - width * 0.5, center + width * 0.5
        if g0 > cursor + 1e-3:
            wall(col, f"{name}_{n}", at(cursor), at(g0), y0, y1, thick, mat, tile)
            n += 1
        if bottom > y0 + 1e-3:
            wall(col, f"{name}_{n}", at(g0), at(g1), y0, bottom, thick, mat, tile)
            n += 1
        if top < y1 - 1e-3:
            wall(col, f"{name}_{n}", at(g0), at(g1), top, y1, thick, mat, tile)
            n += 1
        cursor = g1
    if cursor < length - 1e-3:
        wall(col, f"{name}_{n}", at(cursor), b, y0, y1, thick, mat, tile)


def panels(col, name, a, b, y0, y1, normal, mat, spacing=2.4, gap=0.04, depth=0.05, gaps=(), tile=2.0):
    """Raised wall panels with small shadow gaps. `normal` is the (x, z) direction into the room."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    ux, uz = dx / length, dz / length
    count = max(int(length / spacing), 1)
    step = length / count
    for i in range(count):
        d0, d1 = i * step + gap, (i + 1) * step - gap
        mid = (d0 + d1) * 0.5
        blocked = any(abs(mid - g[0]) < (g[1] + step) * 0.5 and g[2] < y1 and g[3] > y0 for g in gaps)
        if blocked:
            continue
        ca = (a[0] + ux * d0 + normal[0] * depth * 0.5, a[1] + uz * d0 + normal[1] * depth * 0.5)
        cb = (a[0] + ux * d1 + normal[0] * depth * 0.5, a[1] + uz * d1 + normal[1] * depth * 0.5)
        wall(col, f"{name}_{i}", ca, cb, y0, y1, depth, mat, tile, bevel=0.012)


def room(col, name, x0, x1, z0, z1, height, floor, ceiling, walls, doors=None, thick=0.3, tile_floor=2.0, floor_y=0.0):
    """A closed box room. doors maps a side (n, s, e, w) to gaps as in wall_with_gaps. North is -z."""
    doors = doors or {}
    cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
    w, d = x1 - x0, z1 - z0
    box(col, f"{name}_floor", (cx, floor_y - 0.15, cz), (w + thick * 2, 0.3, d + thick * 2), floor, tile=tile_floor)
    box(col, f"{name}_ceiling", (cx, floor_y + height + 0.15, cz), (w + thick * 2, 0.3, d + thick * 2), ceiling)
    t = thick * 0.5
    y0, y1 = floor_y, floor_y + height
    wall_with_gaps(col, f"{name}_wall_n", (x0, z0 - t), (x1, z0 - t), y0, y1, thick, walls, doors.get("n", ()))
    wall_with_gaps(col, f"{name}_wall_s", (x0, z1 + t), (x1, z1 + t), y0, y1, thick, walls, doors.get("s", ()))
    wall_with_gaps(col, f"{name}_wall_w", (x0 - t, z0), (x0 - t, z1), y0, y1, thick, walls, doors.get("w", ()))
    wall_with_gaps(col, f"{name}_wall_e", (x1 + t, z0), (x1 + t, z1), y0, y1, thick, walls, doors.get("e", ()))


def corridor(col, name, a, b, width, height, floor, ceiling, walls, rib, strip, rib_every=2.5):
    """A corridor between two (x, z) points with ribs and floor light strips."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    ux, uz = dx / length, dz / length
    nx, nz = -uz, ux
    yaw = math.degrees(math.atan2(-dz, dx))
    cx, cz = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
    box(col, f"{name}_floor", (cx, -0.15, cz), (length, 0.3, width + 0.6), floor, yaw=yaw)
    box(col, f"{name}_ceiling", (cx, height + 0.15, cz), (length, 0.3, width + 0.6), ceiling, yaw=yaw)
    for side in (-1, 1):
        ox, oz = nx * (width * 0.5 + 0.15) * side, nz * (width * 0.5 + 0.15) * side
        wall(col, f"{name}_wall{side}", (a[0] + ox, a[1] + oz), (b[0] + ox, b[1] + oz), 0, height, 0.3, walls)
        lx, lz = nx * (width * 0.5 - 0.05) * side, nz * (width * 0.5 - 0.05) * side
        box(col, f"nocol_noshadow_{name}_strip{side}", (cx + lx, 0.06, cz + lz), (length, 0.03, 0.03), strip, yaw=yaw)
    steps = max(int(length / rib_every), 1)
    for i in range(steps + 1):
        d = length * i / steps
        px, pz = a[0] + ux * d, a[1] + uz * d
        for side in (-1, 1):
            ox, oz = nx * (width * 0.5 - 0.06) * side, nz * (width * 0.5 - 0.06) * side
            box(col, f"{name}_rib{i}{side}", (px + ox, height * 0.5, pz + oz), (0.28, height, 0.12), rib, bevel=0.015, yaw=yaw)
        box(col, f"{name}_ribtop{i}", (px, height - 0.1, pz), (0.28, 0.2, width), rib, bevel=0.015, yaw=yaw)


def wedge(col, name, x0, x1, z0, z1, y0, y1, mat, axis="x", tile=2.0):
    """A ramp: it rises from y0 to y1 along the +axis direction."""
    if axis == "x":
        low = [(x0, y0, z0), (x0, y0, z1)]
        high = [(x1, y1, z0), (x1, y1, z1)]
        base = [(x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0)]
    else:
        low = [(x0, y0, z0), (x1, y0, z0)]
        high = [(x0, y1, z1), (x1, y1, z1)]
        base = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]
    verts = [G(*p) for p in base] + [G(*p) for p in (high[1], high[0])] if axis == "x" else [G(*p) for p in base] + [G(*p) for p in (high[1], high[0])]
    mesh = bpy.data.meshes.new(name)
    faces = [(0, 1, 2, 3), (0, 3, 5), (1, 4, 2), (0, 5, 4, 1), (3, 2, 4, 5)]
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    _uv_box(mesh, tile)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def sign(col, name, text, center, yaw, size, mat, depth=0.015):
    """Lit lettering in Opal's font. yaw is degrees from facing +z."""
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = text
    curve.size = size
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.extrude = depth
    try:
        curve.font = bpy.data.fonts.load(FONT, check_existing=True)
    except RuntimeError:
        pass
    obj = bpy.data.objects.new(name, curve)
    col.objects.link(obj)
    obj.data.materials.append(mat)
    obj.rotation_euler = (math.radians(90), 0, math.radians(yaw))
    obj.location = G(*center)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    new = bpy.data.objects.new(f"nocol_noshadow_{name}", mesh)
    new.matrix_world = obj.matrix_world.copy()
    col.objects.link(new)
    bpy.data.objects.remove(obj)
    return new


def screen_housing(col, name, center, yaw, width, height, mat, stand=None, stand_mat=None, bevel=0.012):
    """The body of a display. The real window lands on its front face."""
    ra = math.radians(yaw)
    nx, nz = math.sin(ra), math.cos(ra)
    c = (center[0] - nx * 0.035, center[1], center[2] - nz * 0.035)
    box(col, f"{name}_body", c, (width + 0.05, height + 0.05, 0.06), mat, bevel=bevel, yaw=yaw)
    if stand:
        sx, sz = center[0] - nx * 0.08, center[2] - nz * 0.08
        box(col, f"{name}_neck", (sx, (center[1] + stand) * 0.5, sz), (0.08, center[1] - stand, 0.05), stand_mat or mat, yaw=yaw)
        box(col, f"{name}_foot", (sx, stand + 0.012, sz), (0.32, 0.024, 0.22), stand_mat or mat, bevel=0.006, yaw=yaw)
