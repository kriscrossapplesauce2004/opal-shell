# Blender script: a small test room that exercises every material path. Run: blender -b -P make_test_room.py -- OUT.glb
import bpy, sys, math
out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)

def mat(name, color, metal=0.0, rough=0.6, emit=None, emit_strength=0.0, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Transmission Weight"].default_value = transmission
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    return m

def box(name, loc, size, m):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(m)
    return o

wall = mat("wall", (0.72, 0.70, 0.66), rough=0.85)
floor_m = mat("floor", (0.30, 0.20, 0.13), rough=0.28)
ceil_m = mat("ceil", (0.8, 0.8, 0.8), rough=0.9)
metal = mat("metal", (0.9, 0.9, 0.92), metal=1.0, rough=0.18)
red = mat("red", (0.65, 0.06, 0.05), rough=0.4)
strip = mat("strip", (0.0, 0.0, 0.0), emit=(0.35, 0.65, 1.0), emit_strength=14.0)
glass = mat("glass", (0.9, 0.97, 1.0), rough=0.12, transmission=1.0)

# Blender's Z is up. The glTF export turns Z into Y.
box("floor", (0, 0, -0.1), (14, 10, 0.2), floor_m)
box("ceiling", (0, 0, 3.6), (14, 10, 0.2), ceil_m)
box("wall_back", (0, 5, 1.75), (14, 0.2, 3.5), wall)
box("wall_left", (-7, 0, 1.75), (0.2, 10, 3.5), wall)
box("wall_right_a", (7, -3, 1.75), (0.2, 4, 3.5), wall)
box("wall_right_b", (7, 3.5, 1.75), (0.2, 3, 3.5), wall)
box("wall_right_top", (7, 0.5, 3.05), (0.2, 3, 0.9), wall)
box("wall_right_low", (7, 0.5, 0.35), (0.2, 3, 0.7), wall)
box("wall_front", (0, -5, 1.75), (14, 0.2, 3.5), wall)
box("crate_a", (-2.5, 1.5, 0.5), (1, 1, 1), red)
box("crate_b", (-1.3, 2.2, 0.35), (0.7, 0.7, 0.7), metal)
box("plinth", (2, 2, 0.4), (1.2, 1.2, 0.8), wall)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(2, 2, 1.3), segments=48, ring_count=24)
s = bpy.context.object; s.name = "sphere"; s.data.materials.append(metal); bpy.ops.object.shade_smooth()
box("noshadow_strip", (0, 4.85, 3.0), (10, 0.05, 0.08), strip)
box("noshadow_glass", (0, 0, 1.2), (3, 0.04, 2.4), glass)

bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True)
