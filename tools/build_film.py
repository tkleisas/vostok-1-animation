"""Vostok 1 - a 4:12 Blender short film (252 s, a nod to 12 April).

Builds every set directly from the project assets (rocket + 3KA GLB, Site 1/5
pad GLB, SK-1 cosmonaut GLB, texture sets), animates the mission in Python and
renders frames with EEVEE (headless-friendly).

Usage:
    blender --background --factory-startup --python tools/build_film.py -- --stills "5,15,26"
    blender --background --factory-startup --python tools/build_film.py -- --frames 0 756 --outdir /tmp/film/frames
    python3 tools/encode_film.py            # ffmpeg encode + title overlays + audio

All coordinates in this file are the *app* coordinates used by launch.js
(x right, y up, z towards the camera/front) converted through A(x,y,z) to
Blender (x, -z, y).  Blender's Z is up.
"""
import bpy, bmesh, math, os, sys, random, time
from mathutils import Vector, Matrix, Quaternion, Euler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
FTEX = os.path.join(ASSETS, 'textures', 'film')
TEX = os.path.join(ASSETS, 'textures')

FPS = 12
DURATION = 252.0
RES_X, RES_Y = 1024, 576
SAMPLES = 4

# ------------------------------------------------------------------ cli
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(name, default=None, n=1):
    if name in ARGV:
        i = ARGV.index(name)
        if n == 1:
            return ARGV[i + 1]
        return ARGV[i + 1:i + 1 + n]
    return default


# ------------------------------------------------------------------ math
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def sstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def vlerp(a, b, t):
    return Vector(a).lerp(Vector(b), t)


def smooth_vec(a, b, t):
    return Vector(a).lerp(Vector(b), sstep(0, 1, t))


def A(x, y, z):
    """app (x, y up, z front) -> Blender (x, -z, y)."""
    return Vector((x, -z, y))


def image(path, noncolor=False):
    img = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    return img


def set_blend(mat):
    try:
        mat.surface_render_method = 'BLENDED'
    except Exception:
        pass
    try:
        mat.blend_method = 'BLEND'
    except Exception:
        pass


# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.render.image_settings.file_format = 'JPEG'
scene.render.image_settings.quality = 90
scene.eevee.taa_render_samples = SAMPLES
scene.eevee.use_raytracing = False
try:
    scene.eevee.shadow_ray_count = 1
    scene.eevee.shadow_step_count = 2
    scene.eevee.shadow_pool_size = '1024'
except Exception:
    pass
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.render.film_transparent = False

SETS = {}
for _name in ('pad', 'space', 'interior', 'landing'):
    _c = bpy.data.collections.new(_name)
    scene.collection.children.link(_c)
    SETS[_name] = _c


def new_col(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def activate_sets(*names):
    for k, c in SETS.items():
        c.hide_render = k not in names


def move_to_col(objs, col):
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)


def import_glb(path, col):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    move_to_col(new, col)
    out = {}
    for o in new:
        base = o.name.split('.')[0]
        if base not in out:
            out[base] = o
    if 'Cosmonaut' in out:
        for o in list(new):
            if o.type == 'MESH' and o is not out['Cosmonaut']:
                new.remove(o)
                bpy.data.objects.remove(o, do_unlink=True)
    return out, new


def new_empty(name, col, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.5
    e.location = loc
    col.objects.link(e)
    return e


def parent_top(root, objs):
    for o in objs:
        if o.parent is None:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)


def new_mesh(name, verts, faces, col, mat=None, uvs=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if uvs is not None:
        uvl = me.uv_layers.new(name='UVMap')
        for p in me.polygons:
            for li in p.loop_indices:
                vi = me.loops[li].vertex_index
                uvl.data[li].uv = uvs[vi]
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def prim(op, col, **kw):
    before = set(bpy.data.objects)
    op(**kw)
    new = [o for o in bpy.data.objects if o not in before]
    move_to_col(new, col)
    return new[0]


def look_at(obj, target, roll=0.0):
    d = Vector(target) - obj.location
    q = d.to_track_quat('-Z', 'Y')
    if roll:
        q = q @ Quaternion((0, 0, 1), roll)
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = q


def pose_gagarin(rig, t, seated=0.0, visor=0.0, motion=1.0, look=(0.0, 0.0)):
    if rig is None or rig.type != 'ARMATURE':
        return
    for pb in rig.pose.bones:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.location = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    bones = rig.pose.bones

    def rot_arm_axis(pb, axis_vec, angle):
        rest_inv = rig.data.bones[pb.name].matrix_local.to_3x3().inverted()
        ax = (rest_inv @ Vector(axis_vec)).normalized()
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion(ax, angle)

    # Breathing & subtle torso sway
    breath = math.sin(t * 1.55) * 0.014 * motion
    bones['Spine'].scale = (1.0 + breath, 1.0 + breath * 0.6, 1.0 + breath * 0.5)
    bones['Spine'].rotation_euler = (
        -0.08 * seated + math.sin(t * 1.55) * 0.015 * motion,
        math.sin(t * 0.45) * 0.025 * motion,
        math.sin(t * 0.35) * 0.030 * motion,
    )

    # Expressive head turn, nod, and tilt (plus optional shot-specific look bias)
    look_yaw, look_pitch = look
    head_yaw = look_yaw + (0.16 * math.sin(t * 0.55) + 0.06 * math.sin(t * 1.15 + 0.7)) * motion
    head_pitch = look_pitch + (0.08 * math.sin(t * 0.72 + 0.4) + 0.03 * math.sin(t * 1.55)) * motion
    head_roll = (0.055 * math.sin(t * 0.48 + 1.1)) * motion
    bones['Head'].rotation_mode = 'QUATERNION'
    bones['Head'].rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    rot_arm_axis(bones['Head'], (0, 0, 1), head_yaw)
    rot_arm_axis(bones['Head'], (1, 0, 0), head_pitch)
    rot_arm_axis(bones['Head'], (0, 1, 0), head_roll)

    # Hinged visor rotation cleanly up over forehead crown (no clipping through head)
    visor_open = clamp(-visor / 1.65)
    if 'Visor' in bones:
        bones['Visor'].rotation_mode = 'QUATERNION'
        bones['Visor'].rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        rot_arm_axis(bones['Visor'], (1, 0, 0), -1.32 * visor_open)

    # Natural eye gaze saccades + periodic realistic blinking
    eye_yaw = (look_yaw * 0.35 + 0.14 * math.sin(t * 0.95 + 0.5) + 0.06 * math.sin(t * 2.1)) * motion
    eye_pitch = (look_pitch * 0.35 + 0.07 * math.sin(t * 0.8 + 1.2)) * motion
    blink_cycle = (t * 0.27 + 0.15) % 1.0
    blink = 0.0
    if motion > 0.05 and blink_cycle < 0.065:
        blink = math.sin(math.pi * blink_cycle / 0.065)
    for side in ('L', 'R'):
        eb = bones.get('Eye.' + side)
        if eb is not None:
            eb.rotation_mode = 'QUATERNION'
            eb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
            rot_arm_axis(eb, (0, 0, 1), eye_yaw)
            rot_arm_axis(eb, (1, 0, 0), eye_pitch)
        lb = bones.get('Eyelid.' + side)
        if lb is not None:
            lb.rotation_mode = 'QUATERNION'
            lb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
            rot_arm_axis(lb, (1, 0, 0), 0.88 * blink)

    # Legs & expressive arms/forearms
    for sx, side in ((1, 'L'), (-1, 'R')):
        bones['Thigh.' + side].rotation_euler.x = -1.28 * seated
        bones['Shin.' + side].rotation_euler.x = 1.28 * seated
        bones['Foot.' + side].rotation_euler.x = 0.10 * seated
        bones['UpperArm.' + side].rotation_euler = (
            -0.18 * seated + 0.05 * math.sin(t * 0.65 + sx) * motion,
            0.0,
            sx * (0.04 * math.sin(t * 0.5 + 0.4) * motion),
        )
        bones['Forearm.' + side].rotation_euler = (
            -0.32 * seated + 0.09 * math.sin(t * 0.85 + sx * 0.8) * motion,
            0.0,
            0.0,
        )
        if 'Hand.' + side in bones:
            bones['Hand.' + side].rotation_euler.x = 0.08 * math.sin(t * 1.1 + sx) * motion


# ------------------------------------------------------------------ worlds
def make_world_sky(name, zen, hor, strength=1.0):
    w = bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new('ShaderNodeOutputWorld')
    bg = N.new('ShaderNodeBackground')
    L.new(bg.outputs[0], out.inputs['Surface'])
    tc = N.new('ShaderNodeTexCoord')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Generated'], sep.inputs[0])
    mr = N.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = -0.03
    mr.inputs['From Max'].default_value = 0.36
    L.new(sep.outputs['Z'], mr.inputs['Value'])
    ramp = N.new('ShaderNodeValToRGB')
    r = ramp.color_ramp
    r.elements[0].position = 0.0
    r.elements[0].color = (*hor, 1)
    r.elements[1].position = 1.0
    r.elements[1].color = (*zen, 1)
    e = r.elements.new(0.22)
    e.color = (*[lerp(hor[i], zen[i], 0.30) for i in range(3)], 1)
    L.new(mr.outputs['Result'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = strength
    return w


def make_world_stars(name, strength=1.0):
    w = bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new('ShaderNodeOutputWorld')
    bg = N.new('ShaderNodeBackground')
    tex = N.new('ShaderNodeTexEnvironment')
    tex.image = image(os.path.join(FTEX, 'stars_eq.png'))
    L.new(tex.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = strength
    L.new(bg.outputs[0], out.inputs['Surface'])
    return w


# ------------------------------------------------------------------ materials
MAT = {}


def mat_simple(name, rgb, rough=0.6, metal=0.0, em=0.0, em_col=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if em > 0:
        c = em_col or rgb
        b.inputs['Emission Color'].default_value = (*c, 1)
        b.inputs['Emission Strength'].default_value = em
    return m


def mat_image(name, path, rough=0.9, metal=0.0, tint=(1, 1, 1), alpha=False, emission=0.0,
              scale=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N['Principled BSDF']
    tex = N.new('ShaderNodeTexImage')
    tex.image = image(path)
    if scale is not None:
        tc = N.new('ShaderNodeTexCoord')
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (scale, scale, scale)
        L.new(tc.outputs['UV'], mp.inputs['Vector'])
        L.new(mp.outputs['Vector'], tex.inputs['Vector'])
    if tint != (1, 1, 1):
        mix = N.new('ShaderNodeMixRGB')
        mix.blend_type = 'MULTIPLY'
        mix.inputs['Fac'].default_value = 1.0
        L.new(tex.outputs['Color'], mix.inputs['Color1'])
        mix.inputs['Color2'].default_value = (*tint, 1)
        L.new(mix.outputs['Color'], b.inputs['Base Color'])
    else:
        L.new(tex.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if alpha:
        L.new(tex.outputs['Alpha'], b.inputs['Alpha'])
        set_blend(m)
    if emission > 0:
        L.new(tex.outputs['Color'], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = emission
    return m


def mat_emission_alpha(name, rgb=(1, 1, 1), strength=4.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (*rgb, 1)
    em.inputs['Strength'].default_value = strength
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    return m


def mat_sprite(name, tex_path, tint=(1, 1, 1), strength=1.0):
    """Billboard/sprite material: emission * texture, alpha from texture * Op."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new('ShaderNodeOutputMaterial')
    tex = N.new('ShaderNodeTexImage')
    tex.image = image(tex_path)
    em = N.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = strength
    mixc = N.new('ShaderNodeMixRGB')
    mixc.blend_type = 'MULTIPLY'
    mixc.inputs['Fac'].default_value = 1.0
    mixc.inputs['Color2'].default_value = (*tint, 1)
    L.new(tex.outputs['Color'], mixc.inputs['Color1'])
    L.new(mixc.outputs['Color'], em.inputs['Color'])
    op = N.new('ShaderNodeValue')
    op.name = 'Op'
    op.outputs[0].default_value = 1.0
    mul = N.new('ShaderNodeMath')
    mul.operation = 'MULTIPLY'
    L.new(tex.outputs['Alpha'], mul.inputs[0])
    L.new(op.outputs[0], mul.inputs[1])
    tr = N.new('ShaderNodeBsdfTransparent')
    mix = N.new('ShaderNodeMixShader')
    L.new(mul.outputs[0], mix.inputs['Fac'])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(em.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs['Surface'])
    set_blend(m)
    m['op_node'] = op.name
    return m


def mat_flame(name, em_strength=12.0):
    """Cone plume: Generated Z from tail (0) to nozzle (1)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new('ShaderNodeOutputMaterial')
    tc = N.new('ShaderNodeTexCoord')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(tc.outputs['Generated'], sep.inputs[0])
    ramp = N.new('ShaderNodeValToRGB')
    r = ramp.color_ramp
    r.elements[0].position = 0.0
    r.elements[0].color = (0.55, 0.11, 0.02, 1)
    r.elements[1].position = 1.0
    r.elements[1].color = (1.0, 0.93, 0.76, 1)
    e = r.elements.new(0.40)
    e.color = (1.0, 0.42, 0.10, 1)
    e2 = r.elements.new(0.72)
    e2.color = (1.0, 0.72, 0.32, 1)
    L.new(sep.outputs['Z'], ramp.inputs['Fac'])
    em = N.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = em_strength
    L.new(ramp.outputs['Color'], em.inputs['Color'])
    # alpha: fade toward tail, brighter at nozzle
    pw = N.new('ShaderNodeMath')
    pw.operation = 'POWER'
    L.new(sep.outputs['Z'], pw.inputs[0])
    pw.inputs[1].default_value = 2.3
    tr = N.new('ShaderNodeBsdfTransparent')
    mix = N.new('ShaderNodeMixShader')
    L.new(pw.outputs[0], mix.inputs['Fac'])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(em.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs['Surface'])
    set_blend(m)
    return m


# shared materials
M_STEEL = mat_simple('Film_Steel', (0.34, 0.35, 0.36), 0.35, 0.85)
M_DARK = mat_simple('Film_Dark', (0.035, 0.038, 0.042), 0.6, 0.3)
M_CHUTE_LINE = mat_simple('Film_ChuteLine', (0.75, 0.72, 0.65), 0.9)
M_INTERIOR = mat_simple('Film_Interior', (0.20, 0.23, 0.21), 0.55, 0.15)
M_INTERIOR_D = mat_simple('Film_InteriorDark', (0.055, 0.065, 0.06), 0.6, 0.1)
M_CONSOLE = mat_simple('Film_Console', (0.11, 0.13, 0.12), 0.45, 0.2)
M_SEAT = mat_simple('Film_Seat', (0.12, 0.085, 0.06), 0.75)
M_GLASS = mat_simple('Film_Glass', (0.75, 0.86, 1.0), 0.04, 0.0)
M_GLASS.node_tree.nodes['Principled BSDF'].inputs['Alpha'].default_value = 0.07
set_blend(M_GLASS)
M_CHAR = mat_simple('Film_Char', (0.045, 0.040, 0.036), 0.88, 0.15)
M_FLAKE = mat_simple('Film_Flake', (0.85, 0.83, 0.78), 0.55, 0.25)

EARTH_DAY_MAT = bpy.data.materials.new('Film_EarthDay')
EARTH_DAY_MAT.use_nodes = True
_nt = EARTH_DAY_MAT.node_tree
_b = _nt.nodes['Principled BSDF']
_tx = _nt.nodes.new('ShaderNodeTexImage')
_tx.image = image(os.path.join(TEX, 'earth', 'earth_day.jpg'))
_hs = _nt.nodes.new('ShaderNodeHueSaturation')
_hs.inputs['Saturation'].default_value = 1.5
_hs.inputs['Value'].default_value = 1.3
_nt.links.new(_tx.outputs['Color'], _hs.inputs['Color'])
_nt.links.new(_hs.outputs['Color'], _b.inputs['Base Color'])
_nt.links.new(_hs.outputs['Color'], _b.inputs['Emission Color'])
_b.inputs['Emission Strength'].default_value = 0.70
_b.inputs['Roughness'].default_value = 0.95
EARTH_NIGHT_MAT = mat_image('Film_EarthNight', os.path.join(TEX, 'earth', 'earth_night.jpg'),
                            rough=0.9, emission=0.15)
# clouds with alpha
EARTH_CLOUD_MAT = bpy.data.materials.new('Film_EarthClouds')
EARTH_CLOUD_MAT.use_nodes = True
_nt = EARTH_CLOUD_MAT.node_tree
_b = _nt.nodes['Principled BSDF']
_tx = _nt.nodes.new('ShaderNodeTexImage')
_tx.image = image(os.path.join(TEX, 'earth', 'earth_clouds.png'))
_nt.links.new(_tx.outputs['Color'], _b.inputs['Base Color'])
_am = _nt.nodes.new('ShaderNodeMath'); _am.operation = 'MULTIPLY'; _am.inputs[1].default_value = 0.68
_nt.links.new(_tx.outputs['Alpha'], _am.inputs[0])
# detached RGB output: drive Base Color as white, use only the alpha channel
_nt.links.new(_am.outputs[0], _b.inputs['Alpha'])
_b.inputs['Base Color'].default_value = (0.94, 0.96, 1.0, 1)
_b.inputs['Roughness'].default_value = 1.0
_b.inputs['Emission Color'].default_value = (0.86, 0.92, 1.0, 1)
_b.inputs['Emission Strength'].default_value = 0.55
for _l in list(_b.inputs['Base Color'].links):
    _nt.links.remove(_l)
set_blend(EARTH_CLOUD_MAT)

# atmosphere halo
EARTH_ATMO_MAT = bpy.data.materials.new('Film_EarthAtmo')
EARTH_ATMO_MAT.use_nodes = True
_nt = EARTH_ATMO_MAT.node_tree
_nt.nodes.clear()
_N, _L = _nt.nodes, _nt.links
_o = _N.new('ShaderNodeOutputMaterial')
_lw = _N.new('ShaderNodeLayerWeight')
_lw.inputs['Blend'].default_value = 0.22
_pw = _N.new('ShaderNodeMath')
_pw.operation = 'POWER'
_L.new(_lw.outputs['Fresnel'], _pw.inputs[0])
_pw.inputs[1].default_value = 3.4
_pm = _N.new('ShaderNodeMath'); _pm.operation = 'MULTIPLY'; _pm.inputs[1].default_value = 0.9
_L.new(_pw.outputs[0], _pm.inputs[0])
_em = _N.new('ShaderNodeEmission')
_em.inputs['Color'].default_value = (0.24, 0.52, 1.0, 1)
_em.inputs['Strength'].default_value = 0.55
_tr = _N.new('ShaderNodeBsdfTransparent')
_mx = _N.new('ShaderNodeMixShader')
_L.new(_pm.outputs[0], _mx.inputs['Fac'])
_L.new(_tr.outputs[0], _mx.inputs[1])
_L.new(_em.outputs[0], _mx.inputs[2])
_L.new(_mx.outputs[0], _o.inputs['Surface'])
set_blend(EARTH_ATMO_MAT)

print('materials ready')


# ------------------------------------------------------------------ helpers
def make_earth(name, radius, col):
    root = new_empty(name, col)
    day = prim(bpy.ops.mesh.primitive_uv_sphere_add, col, segments=72, ring_count=36, radius=radius)
    day.name = name + '_day'
    day.data.materials.append(EARTH_DAY_MAT)
    for p in day.data.polygons:
        p.use_smooth = True
    day.parent = root
    cl = prim(bpy.ops.mesh.primitive_uv_sphere_add, col, segments=72, ring_count=36,
              radius=radius * 1.012)
    cl.name = name + '_clouds'
    cl.data.materials.append(EARTH_CLOUD_MAT)
    for p in cl.data.polygons:
        p.use_smooth = True
    cl.parent = root
    cl.visible_shadow = False
    at = prim(bpy.ops.mesh.primitive_uv_sphere_add, col, segments=64, ring_count=32,
              radius=radius * 1.008)
    at.name = name + '_atmo'
    at.data.materials.append(EARTH_ATMO_MAT)
    for p in at.data.polygons:
        p.use_smooth = True
    at.parent = root
    at.visible_shadow = False
    root.visible_shadow = False
    return {'root': root, 'day': day, 'clouds': cl, 'atmo': at, 'radius': radius}


def make_flame(name, col, mat):
    # Cone opens away from the nozzle: narrow (radius2) at local z=0 (origin at
    # the engine), widening toward the tail at local z=-1.  The origin is the
    # nozzle so placing a flame at a nozzle position never extends up into the
    # rocket.
    ob = prim(bpy.ops.mesh.primitive_cone_add, col, vertices=24, radius1=1.0, radius2=0.28,
              depth=1.0)
    ob.name = name
    for v in ob.data.vertices:
        v.co.z -= 0.5                  # nozzle (narrow end) at z=0, tail at z=-1
    ob.data.update()
    ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.visible_shadow = False
    ob.rotation_mode = 'QUATERNION'
    return ob


class PuffPool:
    def __init__(self, name, col, tex, count, tint=(1, 1, 1), strength=1.2):
        self.col = col
        self.items = []
        me = new_mesh(name + '_mesh',
                      [(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)],
                      [(0, 1, 2, 3)], col, None,
                      uvs=[(0, 0), (1, 0), (1, 1), (0, 1)], smooth=False)
        self.mesh = me.data
        bpy.data.objects.remove(me, do_unlink=True)
        for i in range(count):
            mat = mat_sprite(f'{name}_m{i}', tex, tint, strength)
            ob = bpy.data.objects.new(f'{name}_{i}', self.mesh)
            ob.data.materials.clear() if i == 0 else None
            col.objects.link(ob)
            ob.data.materials.append(mat) if len(ob.data.materials) == 0 else None
            # per-object material: bpy mesh data shared can only hold one material slot list;
            # use object-level material slots instead
            ob.material_slots[0].link = 'OBJECT'
            ob.material_slots[0].material = mat
            ob.rotation_mode = 'QUATERNION'
            ob.visible_shadow = False
            ob.hide_render = True
            self.items.append({'ob': ob, 'mat': mat, 'op': mat.node_tree.nodes['Op']})


def eval_puffs(pool, specs, ts, cam):
    """specs: dicts with pos, vel, t0, life, s0, s1, op, roll, up, drag, kpow"""
    n = len(specs)
    for i, it in enumerate(pool.items):
        ob = it['ob']
        if i >= n:
            ob.hide_render = True
            continue
        sp = specs[i]
        dt = ts - sp['t0']
        life = sp['life']
        if dt <= 0 or dt >= life:
            ob.hide_render = True
            continue
        k = dt / life
        ob.hide_render = False
        drag = sp.get('drag', 0.35)
        adv = dt * (1.0 - drag * k * 0.5)
        vel = sp['vel']
        p = Vector(sp['pos']) + Vector(vel) * adv
        p.z += sp.get('up', 0.0) * dt * dt
        p.x += sp.get('sway', 0.0) * math.sin(dt * 1.3 + sp.get('seed', 0))
        s = sp['s0'] + (sp['s1'] - sp['s0']) * (k ** sp.get('kpow', 1.0))
        ob.location = p
        ob.scale = (s, s, s)
        ob.rotation_quaternion = cam.rotation_quaternion @ Quaternion((0, 0, 1), sp.get('roll', 0.0))
        fade = sp.get('fade', 'sin')
        if fade == 'sin':
            op = math.sin(math.pi * min(1.0, k * 1.02)) ** 0.75
        elif fade == 'in':
            op = sstep(0.0, 0.25, k) * (1 - sstep(0.65, 1.0, k))
        else:
            op = (1 - k) ** 1.2
        it['op'].outputs[0].default_value = clamp(op * sp.get('op', 1.0) * sp.get('ool', 1.0))
        it['mat'].node_tree.nodes['Emission'].inputs['Strength'].default_value = sp.get(
            'em', it['mat'].node_tree.nodes['Emission'].inputs['Strength'].default_value)


def glow_sprite(name, col, tex, tint=(1, 1, 1), strength=6.0):
    mat = mat_sprite(name + '_m', tex, tint, strength)
    me = bpy.data.meshes.new(name + '_mesh')
    me.from_pydata([(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)],
                   [], [(0, 1, 2, 3)])
    me.uv_layers.new(name='UVMap')
    for i, uv in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        me.uv_layers[0].data[i].uv = uv
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.rotation_mode = 'QUATERNION'
    ob.visible_shadow = False
    return {'ob': ob, 'mat': mat, 'op': mat.node_tree.nodes['Op']}


def place_sprite(sp, cam, pos, scale, opacity=1.0, roll=0.0):
    ob = sp['ob']
    ob.hide_render = opacity <= 0.001
    ob.location = pos
    ob.scale = (scale, scale, scale)
    ob.rotation_quaternion = cam.rotation_quaternion @ Quaternion((0, 0, 1), roll)
    sp['op'].outputs[0].default_value = opacity


def setup_camera():
    cd = bpy.data.cameras.new('FilmCam')
    cam = bpy.data.objects.new('FilmCam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.rotation_mode = 'QUATERNION'
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 5000
    return cam


def make_sun(name, col):
    ld = bpy.data.lights.new(name, 'SUN')
    ld.energy = 4.0
    ld.color = (1.0, 0.95, 0.88)
    ld.angle = math.radians(1.5)
    lo = bpy.data.objects.new(name, ld)
    col.objects.link(lo)
    lo.rotation_mode = 'QUATERNION'
    return lo


def aim_sun(lo, app_dir):
    """app_dir points TOWARDS the sun; light travels opposite."""
    d = A(*app_dir).normalized()
    lo.rotation_quaternion = (-d).to_track_quat('-Z', 'Y')


# ======================================================================
#  SET: PAD
# ======================================================================
print('building pad set...')
PAD, _pad_objs = import_glb(os.path.join(ASSETS, 'baikonur-pad.glb'), SETS['pad'])
PAD_ROCKET, _pad_rocket_objs = import_glb(os.path.join(ASSETS, 'vostok-1.glb'), SETS['pad'])
PAD_GAG, _pad_gag_objs = import_glb(os.path.join(ASSETS, 'gagarin.glb'), SETS['pad'])
pad_root = new_empty('PadRocketRoot', SETS['pad'])
parent_top(pad_root, _pad_rocket_objs)
pad_gag_root = new_empty('PadGagRoot', SETS['pad'])
parent_top(pad_gag_root, _pad_gag_objs)

PAD_HINGE = {}
for nm in ('Gantry_L', 'Gantry_R', 'Mast_L', 'Mast_R', 'Tulip_0', 'Tulip_1', 'Tulip_2', 'Tulip_3'):
    o = PAD[nm]
    o.rotation_mode = 'QUATERNION'
    PAD_HINGE[nm] = (o.location.copy(), o.rotation_quaternion.copy())

# light + world
sun_pad = make_sun('SunPad', SETS['pad'])
aim_sun(sun_pad, (-0.42, 0.735, 0.53))
sun_pad.data.energy = 5.2
world_pad = make_world_sky('WorldPad', (0.030, 0.095, 0.36), (0.42, 0.60, 0.84), 1.0)
try:
    world_pad.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0
except Exception:
    pass

# cross-fade the daytime sky into the starfield as the rocket climbs
_wn = world_pad.node_tree
_wN, _wL = _wn.nodes, _wn.links
_wout = [n for n in _wN if n.type == 'OUTPUT_WORLD'][0]
_wbg = _wout.inputs['Surface'].links[0].from_node
_wtex = _wN.new('ShaderNodeTexEnvironment')
_wtex.image = image(os.path.join(FTEX, 'stars_eq.png'))
_wbg2 = _wN.new('ShaderNodeBackground')
_wbg2.inputs['Strength'].default_value = 1.15
_wL.new(_wtex.outputs['Color'], _wbg2.inputs['Color'])
_wmix = _wN.new('ShaderNodeMixShader'); _wmix.name = 'AltMix'
_wval = _wN.new('ShaderNodeValue'); _wval.name = 'AltFade'
_wval.outputs[0].default_value = 0.0
_wL.new(_wval.outputs[0], _wmix.inputs['Fac'])
_wL.new(_wbg.outputs[0], _wmix.inputs[1])
_wL.new(_wbg2.outputs[0], _wmix.inputs[2])
_wL.new(_wmix.outputs[0], _wout.inputs['Surface'])
PAD_SKY_BASE = (0.42, 0.60, 0.84)
PAD_SKY_ZEN = (0.030, 0.095, 0.36)
PAD_SKY_BASE_HI = (0.085, 0.19, 0.48)
PAD_SKY_ZEN_HI = (0.004, 0.010, 0.030)


def set_pad_alt(k):
    """k in 0..1: 0 = sea-level daylight sky, 1 = black space with stars."""
    k = clamp(k)
    _wval.outputs[0].default_value = sstep(0.25, 1.0, k)
    ramp = [n for n in world_pad.node_tree.nodes if n.type == 'VALTORGB'][0]
    for el in ramp.color_ramp.elements:
        if el.position <= 0.01:
            a, b = PAD_SKY_BASE, PAD_SKY_BASE_HI
        elif el.position >= 0.99:
            a, b = PAD_SKY_ZEN, PAD_SKY_ZEN_HI
        else:
            a = [lerp(PAD_SKY_BASE[i], PAD_SKY_ZEN[i], 0.30) for i in range(3)]
            b = [lerp(PAD_SKY_BASE_HI[i], PAD_SKY_ZEN_HI[i], 0.30) for i in range(3)]
        el.color = (*[lerp(a[i], b[i], k) for i in range(3)], 1)
pad_fire_light = bpy.data.lights.new('PadFireLight', 'POINT')
pad_fire_light.energy = 0
pad_fire_light.color = (1.0, 0.55, 0.22)
pad_fire_light.shadow_soft_size = 3.0
pad_fire_light.use_shadow = False
pad_fire = bpy.data.objects.new('PadFireLight', pad_fire_light)
SETS['pad'].objects.link(pad_fire)
pad_fire.location = A(0, -8, 20)

# pad ground
pad_ground_mat = mat_image('PadGroundMat', os.path.join(TEX, 'steppe', 'steppe_albedo.jpg'),
                           rough=1.0, tint=(0.78, 0.76, 0.68), scale=70)
pad_ground = prim(bpy.ops.mesh.primitive_plane_add, SETS['pad'], size=6000, location=(0, 0, -16.0))
pad_ground.name = 'PadGround'
pad_ground.data.materials.append(pad_ground_mat)

# pad flames (children of pad_root -> local rocket frame)
FL_PAD = mat_flame('FlamePad', 5.5)
FL_PAD_CORE = mat_flame('FlamePadCore', 9.0)
pad_flame = make_flame('PadFlameMain', SETS['pad'], FL_PAD)
pad_flame.parent = pad_root
pad_flame_core = make_flame('PadFlameCore', SETS['pad'], FL_PAD_CORE)
pad_flame_core.parent = pad_root
pad_flames_b = []
for bx, by in ((2.775, 0), (0, 2.775), (-2.775, 0), (0, -2.775)):
    f = make_flame('PadFlameB', SETS['pad'], FL_PAD)
    f.parent = pad_root
    f.location = (bx, by, 0.02)
    pad_flames_b.append(f)

# pad pools
POOL_SMOKE = PuffPool('PadSmoke', SETS['pad'], os.path.join(FTEX, 'smoke_puff.png'), 120,
                      tint=(1.0, 0.985, 0.955), strength=1.25)
POOL_WISP = PuffPool('PadWisp', SETS['pad'], os.path.join(FTEX, 'smoke_wisp.png'), 16,
                     tint=(0.86, 0.92, 1.0), strength=0.85)
PAD_GLOW = glow_sprite('PadGlow', SETS['pad'], os.path.join(FTEX, 'sun_glow.png'),
                       tint=(1.0, 0.55, 0.22), strength=5.0)

# pad gagarin pose
pad_gag_obj = PAD_GAG['Cosmonaut']
pad_gag_rig = PAD_GAG.get('GagarinRig')
pad_gag_root.location = A(-29.0, -15.7, 48.0)
pad_gag_root.rotation_euler = (0, 0, 0.10)
pad_gag_root.hide_render = True


def pad_rig(lean=0.0, mast=0.0, tulip=0.0, lift=0.0, pitch=0.0):
    PAD['Gantry_L'].rotation_quaternion = Quaternion((0, -1, 0), 0.64 * lean) @ PAD_HINGE['Gantry_L'][1]
    PAD['Gantry_R'].rotation_quaternion = Quaternion((0, -1, 0), -0.64 * lean) @ PAD_HINGE['Gantry_R'][1]
    for nm, s in (('Mast_L', -1), ('Mast_R', 1)):
        ax = Vector((-0.866, -s * 0.5, 0)).normalized()
        PAD[nm].rotation_quaternion = Quaternion(ax, -1.12 * mast) @ PAD_HINGE[nm][1]
    for i, nm in enumerate(('Tulip_0', 'Tulip_1', 'Tulip_2', 'Tulip_3')):
        loc = PAD_HINGE[nm][0]
        phi = math.atan2(-loc.y, loc.x)        # app azimuth
        ax = Vector((-math.sin(phi), -math.cos(phi), 0))
        PAD[nm].rotation_quaternion = Quaternion(ax, -0.60 * tulip) @ PAD_HINGE[nm][1]
    pad_root.location = (0, 0, lift)
    pad_root.rotation_euler = (pitch, 0, 0)


def pad_flames_visible(main=0.0, core=0.0, boost=0.0, flick=0.0):
    f = 1.0 + 0.08 * math.sin(flick * 31.0) * math.sin(flick * 17.3 + 0.5)
    pad_flame.hide_render = main <= 0.01
    pad_flame.scale = (3.4 * (0.65 + 0.35 * main) * f, 3.4 * (0.65 + 0.35 * main) * f,
                       16.0 * main * f)
    pad_flame.location = (0, 0, 0.02)
    pad_flame_core.hide_render = core <= 0.01
    pad_flame_core.scale = (1.9 * f, 1.9 * f, 8.0 * core * f)
    pad_flame_core.location = (0, 0, 0.02)
    for i, ff in enumerate(pad_flames_b):
        ff.hide_render = boost <= 0.01
        ff.scale = (1.55 * f, 1.55 * f, 11.5 * boost * f)


def pad_steam_specs(seed=1, n=14, t_span=10.0):
    rnd = random.Random(seed)
    specs = []
    for i in range(n):
        x = rnd.uniform(-2.2, 2.2)
        z = rnd.uniform(8, 26)              # app height
        ang = rnd.uniform(0, 6.28)
        specs.append(dict(pos=A(x, z, 0.4 + rnd.uniform(-0.4, 0.4)),
                          vel=A(rnd.uniform(-0.35, 0.25), rnd.uniform(-1.4, -0.5), rnd.uniform(-0.1, 0.1)),
                          t0=rnd.uniform(-2.0, t_span), life=rnd.uniform(2.2, 3.8),
                          s0=0.5, s1=rnd.uniform(2.2, 3.4), op=0.20, roll=rnd.uniform(0, 6.28),
                          fade='sin', seed=rnd.random() * 10))
    return specs


def pad_smoke_specs(seed=2, t_span=16.0, density=1.0):
    rnd = random.Random(seed)
    specs = []
    n_trench = int(26 * density)
    for i in range(n_trench):
        t0 = rnd.uniform(0.2, t_span)
        specs.append(dict(pos=A(rnd.uniform(-8, 8), rnd.uniform(-13, -7), rnd.uniform(21, 27)),
                          vel=A(rnd.uniform(-4.5, 4.5), rnd.uniform(2.5, 6.5), rnd.uniform(8, 17)),
                          up=rnd.uniform(0.05, 0.35), t0=t0, life=rnd.uniform(4.5, 8.0),
                          s0=rnd.uniform(4.5, 7.5), s1=rnd.uniform(17, 32), op=0.92,
                          roll=rnd.uniform(0, 6.28), drag=0.55, kpow=0.8))
    n_deck = int(20 * density)
    for i in range(n_deck):
        t0 = rnd.uniform(0.2, t_span)
        ang = rnd.uniform(0, 6.28); rad = rnd.uniform(5, 15)
        specs.append(dict(pos=A(math.cos(ang) * rad, rnd.uniform(-3, 6), 4 + math.sin(ang) * rad + rnd.uniform(0, 10)),
                          vel=A(math.cos(ang) * rnd.uniform(2, 5), rnd.uniform(3, 6), math.sin(ang) * rnd.uniform(2, 5) + 3),
                          up=0.25, t0=t0, life=rnd.uniform(3.5, 7.0),
                          s0=rnd.uniform(3.5, 6.0), s1=rnd.uniform(14, 26), op=0.88,
                          roll=rnd.uniform(0, 6.28), drag=0.5, kpow=0.85))
    return specs


def liftoff_smoke_specs(seed=17):
    """Dense rolling pad cloud at lift-off plus a rising column that follows the rocket."""
    rnd = random.Random(seed)
    specs = []
    # huge billowing cloud rolling off the pad / flame trench toward camera
    for i in range(44):
        t0 = rnd.uniform(-2.2, 4.8)
        ang = rnd.uniform(-1.45, 1.45)
        rad = rnd.uniform(11, 28)
        x = math.sin(ang) * rad
        z = 14.0 + math.cos(ang) * rad * 1.15
        y = rnd.uniform(-14.5, 2.5)
        specs.append(dict(pos=A(x, y, z),
                          vel=A(rnd.uniform(-6.0, 6.0), rnd.uniform(3.0, 9.5),
                                rnd.uniform(2.5, 12.0)),
                          up=rnd.uniform(0.08, 0.40), t0=t0, life=rnd.uniform(5.0, 8.8),
                          s0=rnd.uniform(5.5, 9.5), s1=rnd.uniform(20.0, 36.0),
                          op=rnd.uniform(0.62, 0.88), roll=rnd.uniform(0, 6.28),
                          drag=0.64, kpow=0.78, fade='sin'))
    # puffy column trailing/climbing around the ascending vehicle
    for i in range(36):
        t0 = rnd.uniform(0.0, 13.8)
        rz = 2.5 * max(0.0, t0) + 0.72 * max(0.0, t0) ** 2
        y = rz + rnd.uniform(-16.0, 8.0)
        rad = rnd.uniform(5.0, 18.0)
        ang = rnd.uniform(0, 6.28)
        specs.append(dict(pos=A(math.cos(ang) * rad, y, math.sin(ang) * rad + rnd.uniform(0.0, 12.0)),
                          vel=A(math.cos(ang) * rnd.uniform(1.0, 5.0), rnd.uniform(2.0, 7.5),
                                math.sin(ang) * rnd.uniform(1.0, 5.0) + 2.5),
                          up=0.18, t0=t0, life=rnd.uniform(4.0, 7.0),
                          s0=rnd.uniform(4.0, 8.0), s1=rnd.uniform(15.0, 27.0),
                          op=rnd.uniform(0.48, 0.78), roll=rnd.uniform(0, 6.28),
                          drag=0.5, kpow=0.8, fade='sin'))
    return specs


# ======================================================================
#  SET: SPACE
# ======================================================================
print('building space set...')
SPT, _spt_objs = import_glb(os.path.join(ASSETS, 'vostok-1.glb'), SETS['space'])
space_root = new_empty('SpaceRoot', SETS['space'])
parent_top(space_root, _spt_objs)
SPT_INIT = {}
for k, o in SPT.items():
    o.rotation_mode = 'QUATERNION'
    SPT_INIT[k] = (o.location.copy(), o.rotation_quaternion.copy())
CAP_Z = 35.115   # spacecraft centre height in the rocket frame

sun_space = make_sun('SunSpace', SETS['space'])
sun_space.data.energy = 5.0
sun_space.data.color = (1.0, 0.97, 0.92)
world_space = make_world_stars('WorldSpace', 1.1)

EARTH_SPACE = make_earth('EarthSpace', 700, SETS['space'])

FL_SP = mat_flame('FlameSpace', 5.5)
FL_SP_CORE = mat_flame('FlameSpaceCore', 9.0)
sp_flame = make_flame('SpFlameCore', SETS['space'], FL_SP)
sp_flame.parent = space_root
sp_flame_core = make_flame('SpFlameCoreIn', SETS['space'], FL_SP_CORE)
sp_flame_core.parent = space_root
sp_flames_b = []
for bx, by in ((2.775, 0), (0, 2.775), (-2.775, 0), (0, -2.775)):
    f = make_flame('SpFlameB', SETS['space'], FL_SP)
    f.parent = space_root
    f.location = (bx, by, 0.02)
    sp_flames_b.append(f)
sp_flame_e = make_flame('SpFlameE', SETS['space'], FL_SP_CORE)
sp_flame_e.parent = space_root
sp_flame_e.location = (0, 0, 28.55)

# re-entry plasma / retro FX objects live in the space collection at world level
FL_RETRO = mat_flame('FlameRetro', 4.5)
retro_flame = make_flame('RetroFlame', SETS['space'], FL_RETRO)
retro_flame.hide_render = True

def make_plasma_mat(name, strength=10.0, core_alpha=0.14, rim_alpha=0.92, outer=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes, nt.links
    out = N.new('ShaderNodeOutputMaterial')
    tr = N.new('ShaderNodeBsdfTransparent')
    em = N.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = strength

    # UV: x = nose(0) -> tail(1), y = angle around circumference
    uv = N.new('ShaderNodeTexCoord')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(uv.outputs['UV'], sep.inputs['Vector'])

    # Stretched animated 3D noise for hypersonic plasma streaks flowing nose->tail
    mp = N.new('ShaderNodeMapping')
    mp.name = 'PlasmaFlow'
    mp.inputs['Scale'].default_value = (2.8, 2.8, 0.75 if not outer else 0.45)
    L.new(uv.outputs['Object'], mp.inputs['Vector'])
    ns = N.new('ShaderNodeTexNoise')
    ns.inputs['Scale'].default_value = 3.2 if not outer else 2.2
    ns.inputs['Detail'].default_value = 5.0
    ns.inputs['Roughness'].default_value = 0.62
    L.new(mp.outputs['Vector'], ns.inputs['Vector'])

    # Color gradient from blazing white-yellow stagnation nose -> orange sheath -> crimson wake
    col_ramp = N.new('ShaderNodeValToRGB')
    el = col_ramp.color_ramp.elements
    if not outer:
        el[0].position = 0.0;  el[0].color = (1.0, 0.96, 0.80, 1.0)
        el[1].position = 0.95; el[1].color = (0.55, 0.06, 0.01, 1.0)
        e1 = el.new(0.18); e1.color = (1.0, 0.72, 0.24, 1.0)
        e2 = el.new(0.45); e2.color = (1.0, 0.30, 0.03, 1.0)
    else:
        el[0].position = 0.0;  el[0].color = (1.0, 0.58, 0.16, 1.0)
        el[1].position = 0.95; el[1].color = (0.35, 0.05, 0.12, 1.0)
        e1 = el.new(0.32); e1.color = (0.95, 0.24, 0.03, 1.0)
        e2 = el.new(0.68); e2.color = (0.62, 0.08, 0.04, 1.0)
    L.new(sep.outputs['X'], col_ramp.inputs['Fac'])
    L.new(col_ramp.outputs['Color'], em.inputs['Color'])

    # Axial fade: strong at nose/shoulders, tapering smoothly into wake
    ax_ramp = N.new('ShaderNodeValToRGB')
    ael = ax_ramp.color_ramp.elements
    ael[0].position = 0.0;  ael[0].color = (1.0, 1.0, 1.0, 1.0)
    ael[1].position = 1.0;  ael[1].color = (0.0, 0.0, 0.0, 1.0)
    ae1 = ael.new(0.28); ae1.color = (0.92, 0.92, 0.92, 1.0)
    ae2 = ael.new(0.68); ae2.color = (0.35, 0.35, 0.35, 1.0)
    L.new(sep.outputs['X'], ax_ramp.inputs['Fac'])

    # Fresnel rim so silhouette wraps brightly around the visible charred capsule inside
    lw = N.new('ShaderNodeLayerWeight')
    lw.inputs['Blend'].default_value = 0.42 if not outer else 0.32
    fr_ramp = N.new('ShaderNodeValToRGB')
    fel = fr_ramp.color_ramp.elements
    fel[0].position = 0.0; fel[0].color = (core_alpha, core_alpha, core_alpha, 1.0)
    fel[1].position = 1.0; fel[1].color = (rim_alpha, rim_alpha, rim_alpha, 1.0)
    fe1 = fel.new(0.55); fe1.color = (core_alpha * 1.8, core_alpha * 1.8, core_alpha * 1.8, 1.0)
    L.new(lw.outputs['Facing'], fr_ramp.inputs['Fac'])

    # Stagnation nose boost (u < 0.16 glows solidly right across the leading heat shield)
    nose_ramp = N.new('ShaderNodeValToRGB')
    nel = nose_ramp.color_ramp.elements
    nel[0].position = 0.0;  nel[0].color = (0.78 if not outer else 0.42,) * 3 + (1.0,)
    nel[1].position = 0.24; nel[1].color = (0.0, 0.0, 0.0, 1.0)
    L.new(sep.outputs['X'], nose_ramp.inputs['Fac'])

    add_fr = N.new('ShaderNodeMath'); add_fr.operation = 'ADD'; add_fr.use_clamp = True
    L.new(fr_ramp.outputs['Color'], add_fr.inputs[0])
    L.new(nose_ramp.outputs['Color'], add_fr.inputs[1])

    # Modulate with flowing noise streaks (0.55 .. 1.35)
    ns_map = N.new('ShaderNodeMapRange')
    ns_map.inputs['From Min'].default_value = 0.25
    ns_map.inputs['From Max'].default_value = 0.78
    ns_map.inputs['To Min'].default_value = 0.45 if not outer else 0.25
    ns_map.inputs['To Max'].default_value = 1.25
    L.new(ns.outputs['Fac'], ns_map.inputs['Value'])

    mul1 = N.new('ShaderNodeMath'); mul1.operation = 'MULTIPLY'
    L.new(add_fr.outputs['Value'], mul1.inputs[0])
    L.new(ax_ramp.outputs['Color'], mul1.inputs[1])
    mul2 = N.new('ShaderNodeMath'); mul2.operation = 'MULTIPLY'; mul2.use_clamp = True
    L.new(mul1.outputs['Value'], mul2.inputs[0])
    L.new(ns_map.outputs['Result'], mul2.inputs[1])

    mix = N.new('ShaderNodeMixShader')
    L.new(mul2.outputs['Value'], mix.inputs['Fac'])
    L.new(tr.outputs[0], mix.inputs[1])
    L.new(em.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs['Surface'])
    set_blend(m)
    m.use_backface_culling = True
    return m


def make_plasma_sheath(name, col, mat, r_cap=1.28, z_nose=-1.30, z_tail=3.8, r_tail=1.82,
                       seg=48, rings=26):
    """Paraboloid/teardrop hypersonic bow-shock sheath wrapping a 1.15 m sphere.
    Local -Z is the leading stagnation nose (aligned with velocity/lead vector);
    local +Z streams aft into the wake."""
    verts, faces, uvs = [], [], []
    # Apex vertex at stagnation point
    verts.append((0.0, 0.0, z_nose))
    uvs.append((0.0, 0.5))
    for ir in range(1, rings + 1):
        u = ir / rings
        # Smooth bow-shock profile: spherical cap around heat shield, then flared wake
        if u < 0.35:
            th = (u / 0.35) * (math.pi * 0.5)
            z = z_nose + r_cap * (1.0 - math.cos(th))
            r = r_cap * math.sin(th)
        else:
            w = (u - 0.35) / 0.65
            z = (z_nose + r_cap) + (z_tail - (z_nose + r_cap)) * (w ** 1.15)
            r = lerp(r_cap, r_tail, w ** 0.72)
        for ia in range(seg):
            a = 2.0 * math.pi * ia / seg
            verts.append((r * math.cos(a), r * math.sin(a), z))
            uvs.append((u, ia / seg))
    for ia in range(seg):
        faces.append((0, 1 + ia, 1 + (ia + 1) % seg))
    for ir in range(rings - 1):
        a0 = 1 + ir * seg
        a1 = 1 + (ir + 1) * seg
        for ia in range(seg):
            ia2 = (ia + 1) % seg
            faces.append((a0 + ia, a1 + ia, a1 + ia2, a0 + ia2))
    ob = new_mesh(name, verts, faces, col, mat, uvs=uvs, smooth=True)
    ob.visible_shadow = False
    ob.hide_render = True
    return ob


plasma_mat = make_plasma_mat('PlasmaShell', strength=11.0, core_alpha=0.10, rim_alpha=0.92, outer=False)
plasma_mat2 = make_plasma_mat('PlasmaShellOuter', strength=5.5, core_alpha=0.04, rim_alpha=0.62, outer=True)
plasma_shell = make_plasma_sheath('PlasmaShell', SETS['space'], plasma_mat,
                                  r_cap=1.28, z_nose=-1.30, z_tail=3.8, r_tail=1.78)
plasma_shell2 = make_plasma_sheath('PlasmaShell2', SETS['space'], plasma_mat2,
                                   r_cap=1.46, z_nose=-1.48, z_tail=6.8, r_tail=2.55)

_pl_light_d = bpy.data.lights.new('PlasmaLight', 'POINT')
_pl_light_d.energy = 0.0
_pl_light_d.color = (1.0, 0.48, 0.14)
_pl_light_d.shadow_soft_size = 0.8
plasma_light = bpy.data.objects.new('PlasmaLight', _pl_light_d)
SETS['space'].objects.link(plasma_light)
plasma_light.hide_render = True

POOL_PLASMA = PuffPool('PlasmaTrail', SETS['space'], os.path.join(FTEX, 'smoke_wisp.png'), 36,
                       tint=(1.0, 0.52, 0.14), strength=4.2)
POOL_ICE = PuffPool('VentPuff', SETS['space'], os.path.join(FTEX, 'smoke_wisp.png'), 10,
                    tint=(0.85, 0.93, 1.0), strength=0.9)
SP_SUNSPR = glow_sprite('SpaceSunGlow', SETS['space'], os.path.join(FTEX, 'sun_glow.png'),
                        tint=(1.0, 0.9, 0.72), strength=7.0)
REENTRY_GLOW = glow_sprite('ReentryGlow', SETS['space'], os.path.join(FTEX, 'sun_glow.png'),
                           tint=(1.0, 0.58, 0.20), strength=6.5)


def sp_init_parts():
    for k, o in SPT.items():
        o.location, o.rotation_quaternion = SPT_INIT[k][0].copy(), SPT_INIT[k][1].copy()
        o.hide_render = False


def pose_stack(te):
    """te = seconds after lift-off; drives strap-ons, fairing, core, Block E."""
    # --- strap-ons (Korolev cross) ---
    dt = te - 119.0
    for i in range(4):
        phi = i * math.pi / 2
        u = Vector((math.cos(phi), math.sin(phi), 0))
        t = Vector((-math.sin(phi), math.cos(phi), 0))
        C = Vector((2.78 * math.cos(phi), 2.78 * math.sin(phi), 10.36))
        for nm in (f'Booster_{i + 1}', f'Fin_{i + 1}'):
            o = SPT[nm]
            if dt <= 0:
                o.location, o.rotation_quaternion = Vector((0, 0, 0)), Quaternion()
                o.hide_render = False
                continue
            kb = clamp(dt / 2.6)
            e = 1 - (1 - kb) * (1 - kb)
            after = max(0.0, dt - 2.6)
            ang = 1.42 * e + 0.10 * after
            roll = math.sin(phi * 2.3 + 1.0) * 0.10 * e + 0.05 * after
            q = Quaternion(t, ang) @ Quaternion((0, 0, 1), roll)
            fall = 3.3 * after + 0.32 * after * after
            off = u * (24 * e + 1.1 * after) + Vector((0, 0, -5.0 * (e ** 1.7) - fall))
            o.location = C + off - q @ C
            o.rotation_quaternion = q
            o.hide_render = fall > 420
        for ff in sp_flames_b:
            ff.hide_render = te > 118.5
        if dt > 0:
            for ff in sp_flames_b:
                ff.hide_render = True
    # --- shroud petals ---
    dtf = te - 154.0
    for nm, side in (('Payload_Fairing_L', 1), ('Payload_Fairing_R', -1)):
        o = SPT[nm]
        if dtf <= 0:
            o.location, o.rotation_quaternion = Vector((0, 0, 0)), Quaternion()
            o.hide_render = False
            continue
        kf = clamp(dtf / 1.6); e = 1 - (1 - kf) * (1 - kf)
        fall = 3.6 * dtf + 0.24 * dtf * dtf
        q = (Quaternion((0, 1, 0), side * (0.9 * e + 0.10 * dtf)) @
             Quaternion((1, 0, 0), 0.25 * e))
        C = Vector((0, 0, 36.0))
        off = Vector((side * (12 * e + 1.1 * dtf), 0, 12 * e - fall))
        o.rotation_quaternion = q
        o.location = C + off - q @ C
        o.hide_render = fall > 380
    # --- core stage + truss ---
    dtc = te - 299.0
    for nm in ('Core_Stage1', 'Lattice_Frame'):
        o = SPT[nm]
        if dtc <= 0:
            o.location, o.rotation_quaternion = Vector((0, 0, 0)), Quaternion()
            o.hide_render = False
            continue
        kc = clamp(dtc / 1.8); e = 1 - (1 - kc) * (1 - kc)
        fall = 0.55 * dtc + 0.025 * dtc * dtc
        q = (Quaternion((1, 0, 0), 0.42 * e + 0.04 * dtc) @
             Quaternion((0, 1, 0), -0.22 * e - 0.03 * dtc))
        C = Vector((0, 0, 14.4))
        off = Vector((0.9 * dtc, 0, -4.5 * e - fall))
        o.rotation_quaternion = q
        o.location = C + off - q @ C
        o.hide_render = fall > 420
    # --- Block E + spacecraft separation ---
    dts = te - 688.0
    ob = SPT['BlockE_Stage3']
    if dts <= 0:
        ob.location, ob.rotation_quaternion = Vector((0, 0, 0)), Quaternion()
        ob.hide_render = te > 299.0 and False or False
    else:
        e = 1 - (1 - clamp(dts / 1.2)) ** 2
        back = 5.2 * e + 0.55 * dts + 0.015 * dts * dts
        q = (Quaternion((1, 0, 0), 0.30 * e + 0.06 * dts) @
             Quaternion((0, 1, 0), 0.15 * e + 0.04 * dts))
        C = Vector((0, 0, 31.37))
        off = Vector((0, 0, -back))
        ob.rotation_quaternion = q
        ob.location = C + off - q @ C
        ob.hide_render = back > 60
    # --- flames ---
    core_on = (te < 299.0)
    ble_on = (te >= 296.0 and te < 677.0)
    bo_on = (te < 119.2)
    fl = 1.0 + 0.07 * math.sin(te * 7.1) * math.sin(te * 3.3 + 1)
    sp_flame.hide_render = not core_on
    sp_flame_core.hide_render = not core_on
    sp_flame.scale = (3.6 * fl, 3.6 * fl, 24.0 * fl)
    sp_flame.location = (0, 0, 0.02)
    sp_flame_core.scale = (1.9 * fl, 1.9 * fl, 9.0 * fl)
    sp_flame_core.location = (0, 0, 0.02)
    for ff in sp_flames_b:
        ff.hide_render = not bo_on
        ff.scale = (1.6 * fl, 1.6 * fl, 11.5 * fl)
    sp_flame_e.hide_render = not ble_on
    sp_flame_e.scale = (1.8 * fl, 1.8 * fl, 15.0 * fl)


# ======================================================================
#  SET: INTERIOR (Vostok cabin: cylindrical wall + round porthole)
# ======================================================================
print('building interior set...')
INT = {}
R_CAB = 1.05                       # cabin radius
THP = math.radians(74.0)           # porthole azimuth on the cylinder
PZ = 1.50                          # porthole height
PX = R_CAB * math.cos(THP)         # porthole centre x
WALL_Y = R_CAB * math.sin(THP)     # porthole centre y (wall surface)
PORT = Vector((PX, WALL_Y, PZ))
ER = Vector((math.cos(THP), math.sin(THP), 0))     # outward radial at porthole
ET = Vector((-math.sin(THP), math.cos(THP), 0))    # tangent along wall

Z_FLOOR, Z_CEIL = 0.08, 2.32


def cyl_pt(s, z, radius=R_CAB):
    """Point on the cabin cylinder: s = arc length along wall from porthole."""
    th = THP + s / radius
    return (radius * math.cos(th), radius * math.sin(th), z)


def make_cabin_shell(name, radius, y_off, mat, rho0=0.252, rho1=2.9, nr=26, na=96):
    """Closed 360-degree cylindrical cabin wall with a clean porthole cut-out."""
    nz = 36
    z0, z1 = Z_FLOOR - 0.06, Z_CEIL + 0.06
    rho_cut = 0.42                     # hidden under the porthole flange/rings
    verts, faces = [], []
    for iz in range(nz + 1):
        z = lerp(z0, z1, iz / nz)
        for ia in range(na):
            th = 2 * math.pi * ia / na
            verts.append((radius * math.cos(th), radius * math.sin(th), z))
    for iz in range(nz):
        zc = lerp(z0, z1, (iz + 0.5) / nz)
        for ia in range(na):
            thc = 2 * math.pi * (ia + 0.5) / na
            dth = (thc - THP + math.pi) % (2 * math.pi) - math.pi
            s = radius * dth
            if math.hypot(s, zc - PZ) < rho_cut:
                continue
            ia2 = (ia + 1) % na
            a0 = iz * na + ia; a1 = iz * na + ia2
            b0 = (iz + 1) * na + ia; b1 = (iz + 1) * na + ia2
            faces.append((a0, a1, b1, b0))
    ob = new_mesh(name, verts, faces, SETS['interior'], mat, smooth=True)
    return ob


def mat_leather(name, rgb, rough=0.5, nscale=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    if os.path.exists(os.path.join(TEX, 'suit', 'leather_normal.png')):
        tc = nt.nodes.new('ShaderNodeTexCoord')
        mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (4.0, 4.0, 4.0)
        nt.links.new(tc.outputs['UV'], mp.inputs['Vector'])
        tx = nt.nodes.new('ShaderNodeTexImage')
        tx.image = image(os.path.join(TEX, 'suit', 'leather_normal.png'), noncolor=True)
        nt.links.new(mp.outputs['Vector'], tx.inputs['Vector'])
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.80 * nscale
        nt.links.new(tx.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    return m


def make_rounded_box(name, size, mat, bevel=0.04, seg=3, col=None, smooth=True):
    o = prim(bpy.ops.mesh.primitive_cube_add, col or SETS['interior'], size=1.0)
    o.name = name
    o.scale = size
    try:
        bpy.ops.object.select_all(action='DESELECT')
    except Exception:
        pass
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.select_set(False)
    mod = o.modifiers.new('bevel', 'BEVEL')
    mod.width = bevel
    mod.segments = seg
    mod.limit_method = 'ANGLE'
    try:
        mod.harden_normals = True
    except Exception:
        pass
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    o.data.materials.append(mat)
    return o


M_LEATHER = mat_leather('Film_Leather', (0.145, 0.080, 0.045), 0.42)
M_LEATHER_DK = mat_leather('Film_LeatherDark', (0.060, 0.036, 0.023), 0.48)
M_PAD_DARK = mat_leather('Film_PadRubber', (0.045, 0.048, 0.05), 0.62)
M_INTERIOR = mat_simple('Film_Interior', (0.24, 0.27, 0.25), 0.55, 0.18)
M_OUTER = mat_simple('Film_OuterSkin', (0.06, 0.055, 0.05), 0.6, 0.4)
M_CONSOLE = mat_simple('Film_Console', (0.086, 0.10, 0.095), 0.45, 0.25)
M_SEAT = mat_simple('Film_Seat', (0.10, 0.07, 0.05), 0.75)

wall = make_cabin_shell('IntCabinWall', R_CAB, 0.0, M_INTERIOR)
wall_out = make_cabin_shell('IntCabinOuter', R_CAB + 0.085, 0.0, M_OUTER)

def orient_radial(ob, pos, mat=None):
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = ER.to_track_quat('Z', 'Y')
    ob.location = pos
    return ob

# porthole: flanges and rings that follow the cylinder surface, bolts, glass
def port_disc(name, r0, r1, radial, mat, seg=56):
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for r in (r0, r1):
            verts.append(cyl_pt(r * math.cos(a), PZ + r * math.sin(a), radial))
    for i in range(seg):
        i2 = (i + 1) % seg
        a0 = i * 2; a1 = i2 * 2
        faces.append((a0, a1, a1 + 1, a0 + 1))
    return new_mesh(name, verts, faces, SETS['interior'], mat, smooth=True)

def port_ring(name, r_major, r_minor, radial, mat, seg=56, tube=12):
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        s = r_major * math.cos(a); z = PZ + r_major * math.sin(a)
        th = THP + s / R_CAB
        N = Vector((math.cos(th), math.sin(th), 0))
        c = Vector(cyl_pt(s, z, radial))
        T = Vector((-math.sin(th), math.cos(th), 0))
        B = Vector((0, 0, 1))
        u = T * math.cos(a) + B * math.sin(a)
        for j in range(tube):
            b = 2 * math.pi * j / tube
            verts.append(c + N * (math.cos(b) * r_minor) + u * (math.sin(b) * r_minor))
    for i in range(seg):
        i2 = (i + 1) % seg
        for j in range(tube):
            j2 = (j + 1) % tube
            faces.append((i * tube + j, i2 * tube + j, i2 * tube + j2, i * tube + j2))
    return new_mesh(name, verts, faces, SETS['interior'], mat, smooth=True)

port_disc('PortFlangeIn', 0.250, 0.46, R_CAB - 0.010, M_INTERIOR)
port_disc('PortFlangeOut', 0.250, 0.50, R_CAB + 0.085 + 0.010, M_OUTER)
port_ring('PortRingIn', 0.272, 0.036, R_CAB - 0.012, M_STEEL)
port_ring('PortRingOut', 0.276, 0.038, R_CAB + 0.085 + 0.010, M_STEEL)
for side, radial, rbolt in ((1, R_CAB - 0.008, 0.305), (-1, R_CAB + 0.085 + 0.014, 0.305)):
    for i in range(12):
        a = i * math.pi / 6 + 0.26 * side
        s = rbolt * math.cos(a); z = PZ + rbolt * math.sin(a)
        p = Vector(cyl_pt(s, z, radial))
        th = THP + s / R_CAB
        b = prim(bpy.ops.mesh.primitive_cylinder_add, SETS['interior'], vertices=10, radius=0.014,
                 depth=0.026)
        b.data.materials.append(M_DARK)
        b.rotation_mode = 'QUATERNION'
        b.rotation_quaternion = Vector((math.cos(th), math.sin(th), 0)).to_track_quat('Z', 'Y')
        b.location = p
glass = prim(bpy.ops.mesh.primitive_cylinder_add, SETS['interior'], vertices=56, radius=0.238,
             depth=0.010)
glass.name = 'IntGlass'
glass.data.materials.append(M_GLASS)
orient_radial(glass, PORT - ER * 0.015)
glass.visible_shadow = False

# curved floor & ceiling with ring rib
def cabin_disc(name, z, mat, radius=R_CAB + 0.03, seg=56):
    verts = [(0, 0, z)]
    for i in range(seg):
        a = 2 * math.pi * i / seg
        verts.append((radius * math.cos(a), radius * math.sin(a), z))
    faces = [(0, 1 + i, 1 + (i + 1) % seg) for i in range(seg)]
    return new_mesh(name, verts, faces, SETS['interior'], mat, smooth=False)

cabin_disc('IntFloor', Z_FLOOR, M_INTERIOR_D)
cabin_disc('IntCeil', Z_CEIL, M_INTERIOR_D)
for z in (Z_FLOOR + 0.03, 1.08, 1.98, Z_CEIL - 0.03):
    rib = prim(bpy.ops.mesh.primitive_torus_add, SETS['interior'], major_radius=R_CAB - 0.025,
               minor_radius=0.028, major_segments=64, minor_segments=8, location=(0, 0, z))
    rib.data.materials.append(M_STEEL)
    for p in rib.data.polygons: p.use_smooth = True
# curved instrument console along the wall (arc 196..262 deg) + glowing dials
A0, A1 = math.radians(196), math.radians(262)
cs = []
for ia in range(13):
    th = lerp(A0, A1, ia / 12)
    for r in (R_CAB - 0.45, R_CAB - 0.12):
        for z in (0.62, 1.02):
            cs.append((r * math.cos(th), r * math.sin(th), z))
cf = []
for ia in range(12):
    b = ia * 4
    cf += [(b, b + 4, b + 5, b + 1), (b + 2, b + 3, b + 7, b + 6),
           (b, b + 1, b + 3, b + 2), (b + 4, b + 6, b + 7, b + 5),
           (b + 1, b + 5, b + 7, b + 3)]
con_ob = new_mesh('IntConsoleArc', cs, cf, SETS['interior'], M_CONSOLE, smooth=True)
_cmod = con_ob.modifiers.new('bevel', 'BEVEL'); _cmod.width = 0.02; _cmod.segments = 2
bpy.context.view_layer.objects.active = con_ob
bpy.ops.object.modifier_apply(modifier=_cmod.name)
for k, (th, col, em) in enumerate([(math.radians(206), (0.2, 0.8, 0.4), 2.0),
                                   (math.radians(219), (0.9, 0.5, 0.15), 1.6),
                                   (math.radians(232), (0.3, 0.65, 0.9), 1.6),
                                   (math.radians(245), (0.85, 0.85, 0.75), 1.2)]):
    dm = mat_simple(f'DialMat{k}', col, 0.4, 0.1, em=em)
    d = prim(bpy.ops.mesh.primitive_cylinder_add, SETS['interior'], vertices=20, radius=0.058,
             depth=0.02)
    d.data.materials.append(dm)
    rr = float(R_CAB - 0.46)
    orient_radial(d, Vector((rr * math.cos(th), rr * math.sin(th), 0.86)))
# Vzor optical sight hood + handrail pipe + seat
# Vzor optical sight hood: rounded padded housing with a lens, hugging the wall
th_v = math.radians(45.0)
vzr_root = new_empty('IntVzorRoot', SETS['interior'], (0.67, 0.68, 1.86))
vzr_root.rotation_euler = (0.0, 0.0, th_v - math.pi / 2)
_vzr_body = make_rounded_box('IntVzorBody', (0.24, 0.22, 0.30), M_PAD_DARK, bevel=0.05, seg=4)
_vzr_body.parent = vzr_root
_vzr_body.location = (0, 0.02, 0)
_vzr_lens = prim(bpy.ops.mesh.primitive_cylinder_add, SETS['interior'], vertices=28, radius=0.078,
                 depth=0.02, rotation=(math.pi / 2, 0, 0))
_vzr_lens.parent = vzr_root
_vzr_lens.location = (0, -0.112, -0.035)
_vzr_lens.data.materials.append(mat_simple('VzorLens', (0.015, 0.028, 0.040), 0.05, 0.35, em=0.10,
                                           em_col=(0.08, 0.20, 0.32)))
_vzr_ring = prim(bpy.ops.mesh.primitive_torus_add, SETS['interior'], major_radius=0.086,
                 minor_radius=0.014, major_segments=28, minor_segments=8,
                 rotation=(math.pi / 2, 0, 0))
_vzr_ring.parent = vzr_root
_vzr_ring.location = (0, -0.118, -0.035)
_vzr_ring.data.materials.append(M_STEEL)
for p in _vzr_ring.data.polygons: p.use_smooth = True
def pipe_arc(name, r, z, a0, a1, mat=M_STEEL):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = 0.022
    sp = cu.splines.new('POLY'); sp.points.add(16)
    for i in range(17):
        th = lerp(a0, a1, i / 16)
        sp.points[i].co = (r * math.cos(th), r * math.sin(th), z, 1.0)
    ob = bpy.data.objects.new(name, cu); SETS['interior'].objects.link(ob)
    cu.materials.append(mat)
    return ob
_pad_curve = pipe_arc('IntConsolePad', R_CAB - 0.30, 1.035, A0 + 0.04, A1 - 0.04, M_LEATHER)
_pad_curve.data.bevel_depth = 0.045
pipe_arc('IntPipe1', R_CAB - 0.05, 1.84, math.radians(108), math.radians(172), M_STEEL)
pipe_arc('IntPipe2', R_CAB - 0.08, 1.90, math.radians(112), math.radians(168), M_DARK)
# small warm lamp fixture on ceiling
lamp = prim(bpy.ops.mesh.primitive_cylinder_add, SETS['interior'], vertices=20, radius=0.055,
            depth=0.02, location=(-0.28, 0.25, Z_CEIL - 0.03))
lamp.data.materials.append(mat_simple('IntLampMat', (1.0, 0.78, 0.5), 0.4, 0.0, em=3.0))

# padded leather seat (rounded backrest, bolsters, contoured headrest with helmet clearance)
INT_SEAT = new_empty('IntSeatRoot', SETS['interior'])
def _seat_part(name, loc, size, mat, bevel=0.04, seg=3):
    o = make_rounded_box(name, size, mat, bevel=bevel, seg=seg)
    o.parent = INT_SEAT
    o.location = loc
    return o
_seat_part('SeatBack', (0, 0.29, 1.02), (0.44, 0.10, 0.58), M_LEATHER, 0.045, 4)
_seat_part('SeatHead', (0, 0.28, 1.42), (0.30, 0.095, 0.21), M_LEATHER, 0.042, 4)
for sx in (-1, 1):
    _seat_part('SeatBolster', (sx * 0.215, 0.22, 1.02), (0.075, 0.12, 0.48), M_LEATHER_DK, 0.035, 3)
    _seat_part('SeatStrap', (sx * 0.085, 0.232, 1.06), (0.036, 0.014, 0.48), M_CHUTE_LINE, 0.007, 2)
_seat_part('SeatCushion', (0, 0.02, 0.72), (0.42, 0.42, 0.10), M_LEATHER, 0.045, 4)
_seat_part('SeatBuckle', (0, 0.220, 1.00), (0.06, 0.02, 0.07), M_STEEL, 0.01, 2)
# keep seat near Yuri, against the wall behind the porthole side; hidden by default
def _seat_show(v):
    INT_SEAT.hide_render = not v
    for _o in INT_SEAT.children:
        _o.hide_render = not v
_seat_show(False)

# Yuri interior copy (gagarin.glb already has a clean parametric SK-1 opening & hinged visor)
INT_GAG, _int_gag_objs = import_glb(os.path.join(ASSETS, 'gagarin.glb'), SETS['interior'])
yuri = INT_GAG['Cosmonaut']
int_gag_rig = INT_GAG.get('GagarinRig')
yuri_root = int_gag_rig or yuri
for m in yuri.data.materials:
    mn = m.name or ''
    b = m.node_tree.nodes.get('Principled BSDF')
    if not b:
        continue
    if 'Skin' in mn:
        b.inputs['Roughness'].default_value = 0.48
    elif 'Helmet_White' in mn:
        b.inputs['Base Color'].default_value = (0.85, 0.85, 0.83, 1)
        b.inputs['Roughness'].default_value = 0.24
    elif 'Helmet_Frame' in mn:
        b.inputs['Base Color'].default_value = (0.50, 0.52, 0.54, 1)
        b.inputs['Roughness'].default_value = 0.28
        b.inputs['Metallic'].default_value = 0.65
    elif 'Suit_Orange' in mn:
        b.inputs['Base Color'].default_value = (0.62, 0.095, 0.012, 1)
    elif 'Suit_Dark' in mn or 'Glove_Orange' in mn:
        b.inputs['Base Color'].default_value = (0.52, 0.080, 0.012, 1)
    elif 'Headset' in mn:
        b.inputs['Base Color'].default_value = (0.07, 0.065, 0.06, 1)
        b.inputs['Roughness'].default_value = 0.65

# lights & background
sun_int = make_sun('SunInt', SETS['interior'])
sun_int.data.energy = 4.5
fill_int = bpy.data.lights.new('FillInt', 'AREA')
fill_int.energy = 22.0
fill_int.size = 1.4
fill_int.color = (1.0, 0.84, 0.68)
fill_int.use_shadow = False
fill_i = bpy.data.objects.new('FillInt', fill_int)
SETS['interior'].objects.link(fill_i)
fill_i.location = (-0.5, -0.6, 1.9)
look_at(fill_i, (0.0, 0.3, 1.35))
rim_int = bpy.data.lights.new('RimInt', 'POINT')
rim_int.energy = 8.0
rim_int.color = (0.45, 0.62, 1.0)
rim_int.shadow_soft_size = 0.3
rim_int.use_shadow = False
rim_i = bpy.data.objects.new('RimInt', rim_int)
SETS['interior'].objects.link(rim_i)
rim_i.location = (0.55, -0.45, 1.9)
spot_int = bpy.data.lights.new('FaceSpot', 'SPOT')
spot_int.energy = 0.0
spot_int.color = (1.0, 0.90, 0.78)
spot_int.spot_size = math.radians(38.0)
spot_int.spot_blend = 0.55
spot_int.use_shadow = False
spot_i = bpy.data.objects.new('FaceSpot', spot_int)
SETS['interior'].objects.link(spot_i)
spot_i.location = (PX, 1.5, 1.55)
look_at(spot_i, (PX, 0.30, 1.38))
world_int = make_world_stars('WorldInt', 0.65)
EARTH_WIN = make_earth('EarthWin', 26.0, SETS['interior'])
INT_SUNSPR = glow_sprite('IntSunGlow', SETS['interior'], os.path.join(FTEX, 'sun_glow.png'),
                         tint=(1.0, 0.86, 0.62), strength=8.0)


# ======================================================================
#  SET: LANDING (Saratov steppe)
# ======================================================================
print('building landing set...')
LCOL = SETS['landing']
GZ = -16.0
GAG_X = 12.0

land_ground_mat = mat_image('LandGroundMat', os.path.join(TEX, 'steppe', 'steppe_albedo.jpg'),
                            rough=1.0, tint=(0.84, 0.82, 0.70), scale=44)
land_ground = prim(bpy.ops.mesh.primitive_plane_add, LCOL, size=2400, location=(0, 0, GZ - 0.02))
land_ground.name = 'LandGround'
land_ground.data.materials.append(land_ground_mat)

# --- ploughed field mesh (x 12 +- ~13, y +- ~34) ---------------------------
plow_mat = bpy.data.materials.new('LandPlowMat')
plow_mat.use_nodes = True
_pnt = plow_mat.node_tree
_pb = _pnt.nodes['Principled BSDF']
_pb.inputs['Roughness'].default_value = 0.97
_ptc = _pnt.nodes.new('ShaderNodeTexCoord')
_pmp = _pnt.nodes.new('ShaderNodeMapping')
_pmp.inputs['Scale'].default_value = (0.35, 0.35, 0.35)
_pnt.links.new(_ptc.outputs['Object'], _pmp.inputs['Vector'])
_pns = _pnt.nodes.new('ShaderNodeTexNoise')
_pns.inputs['Scale'].default_value = 4.0
_pns.inputs['Detail'].default_value = 6.0
_pns.inputs['Roughness'].default_value = 0.62
_pnt.links.new(_pmp.outputs['Vector'], _pns.inputs['Vector'])
_prp = _pnt.nodes.new('ShaderNodeValToRGB')
_prp.color_ramp.elements[0].position = 0.30
_prp.color_ramp.elements[0].color = (0.050, 0.034, 0.022, 1)
_prp.color_ramp.elements[1].position = 0.72
_prp.color_ramp.elements[1].color = (0.145, 0.095, 0.060, 1)
_pnt.links.new(_pns.outputs['Fac'], _prp.inputs['Fac'])
_pnt.links.new(_prp.outputs['Color'], _pb.inputs['Base Color'])
_pns2 = _pnt.nodes.new('ShaderNodeTexNoise')
_pns2.inputs['Scale'].default_value = 28.0
_pns2.inputs['Detail'].default_value = 4.0
_pnt.links.new(_pmp.outputs['Vector'], _pns2.inputs['Vector'])
_pbp = _pnt.nodes.new('ShaderNodeBump')
_pbp.inputs['Strength'].default_value = 0.30
_pnt.links.new(_pns2.outputs['Fac'], _pbp.inputs['Height'])
_pnt.links.new(_pbp.outputs['Normal'], _pb.inputs['Normal'])
NU, NV = 64, 26
PLOW_RA, PLOW_RB, FUR, FAMP = 30.0, 9.0, 1.38, 0.055
pverts, pfaces, puvs = [], [], []
for j in range(NV + 1):
    for i in range(NU + 1):
        v = (j / NV * 2 - 1) * (PLOW_RA + 3)
        u = (i / NU * 2 - 1) * (PLOW_RB + 3.2)
        rho = math.hypot(v / PLOW_RA, u / PLOW_RB)
        wob = (math.sin(v * 0.23 + 1.3) * 0.5 + math.sin(u * 0.5 + 2.1) * 0.25) * 0.08
        m = 1 - sstep(0.74, 1.03, rho + wob)
        fur = math.cos(u / FUR * math.pi * 2 + math.pi + math.sin(v * 0.13) * 0.35)
        clod = (math.sin(v * 0.8 + u * 0.5) * 0.5 + math.sin(v * 1.7 - u * 1.1) * 0.5) * 0.02
        z = GZ + 0.015 + m * (0.070 + fur * FAMP + clod) - (1.0 - m) * 0.09
        X = GAG_X + u; Y = v
        pverts.append((X, Y, z))
        puvs.append((X / 7.5, Y / 7.5))
for j in range(NV):
    for i in range(NU):
        a = j * (NU + 1) + i
        pfaces.append((a, a + 1, a + NU + 2, a + NU + 1))
plow = new_mesh('LandPlow', pverts, pfaces, LCOL, plow_mat, uvs=puvs, smooth=True)
plow.visible_shadow = False

# --- snow patches ----------------------------------------------------------
snow_mat = mat_image('LandSnowMat', os.path.join(TEX, 'steppe', 'snow_albedo.jpg'),
                     rough=0.75, tint=(0.94, 0.96, 1.0))
snow_spots = [(-30, 24, 7.5, 4.4, 0.5), (26, -30, 6.5, 4.0, 1.2), (46, 28, 8.0, 4.8, 0.2),
              (-6, 52, 5.8, 3.4, 0.9), (-44, -22, 7.0, 4.2, 0.6), (66, -26, 6.8, 4.4, 1.5),
              (-18, -50, 6.2, 3.6, 0.3), (32, 58, 5.2, 3.0, 1.0), (88, 34, 6.0, 3.5, 0.7)]
for k, (su, sv, rx, ry, rot) in enumerate(snow_spots):
    s = prim(bpy.ops.mesh.primitive_uv_sphere_add, LCOL, segments=24, ring_count=10, radius=1.0,
             location=(GAG_X + su, sv, GZ + 0.02 + (0.14 if k % 2 else 0.22)))
    s.scale = (rx, ry, 0.07)
    s.rotation_euler = (0, 0, rot)
    s.data.materials.append(snow_mat)
    for p in s.data.polygons:
        p.use_smooth = True
    s.visible_shadow = False

# --- ravine with stream beyond Gagarin (to +X) -----------------------------
rav_base_x = GAG_X + 34.0
prof = [(-15, 0.0), (-8.5, 0.62), (-3.4, 0.20), (-1.7, 0.02), (1.7, 0.02), (3.4, 0.20),
        (8.5, 0.62), (15, 0.0)]
rav_mat = mat_image('LandRavineMat', os.path.join(TEX, 'steppe', 'steppe_albedo.jpg'),
                    rough=1.0, tint=(0.72, 0.72, 0.62), scale=8)
NS = 26
rv, rf, ruv = [], [], []
wv, wf = [], []
for i in range(NS + 1):
    y = lerp(-95, 95, i / NS)
    off = math.sin(y * 0.028) * 8.0 + math.sin(y * 0.061 + 1.2) * 2.2
    cx = rav_base_x + off
    for k, (d, h) in enumerate(prof):
        jag = (math.sin(y * 0.4 + d * 0.7) + math.sin(y * 0.9 - d)) * 0.03 * (1 if abs(d) < 4 else 0.4)
        rv.append((cx + d, y, GZ + 0.055 + h + jag))
        ruv.append(((cx + d) / 8, y / 8))
    wv.append((cx - 1.85, y, GZ + 0.10, cx + 1.85, y, GZ + 0.10))
NP = len(prof)
for i in range(NS):
    for k in range(NP - 1):
        a = i * NP + k
        rf.append((a, a + NP, a + 1, a + NP + 1))
rv_ob = new_mesh('LandRavine', rv, rf, LCOL, rav_mat, uvs=ruv, smooth=True)
water_mat = mat_simple('LandWater', (0.16, 0.26, 0.36), 0.08, 0.25, em=0.15, em_col=(0.22, 0.38, 0.55))
wverts, wfaces = [], []
for i in range(NS + 1):
    wverts.append((wv[i][0], wv[i][1], wv[i][2]))
    wverts.append((wv[i][3], wv[i][4], wv[i][5]))
for i in range(NS):
    wfaces.append((i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 3))
wat = new_mesh('LandStream', wverts, wfaces, LCOL, water_mat, smooth=True)
wat.visible_shadow = False

# --- hut, fence, bare trees ------------------------------------------------
hut_mat = mat_simple('LandHutWood', (0.24, 0.17, 0.11), 0.9)
hut_roof = mat_simple('LandHutRoof', (0.14, 0.13, 0.12), 0.85)
hut_dark = mat_simple('LandHutDark', (0.03, 0.03, 0.03), 0.9)
HUT = Vector((rav_base_x + 26.0, 16.0, GZ))
def lbox(name, center, size, mat, col=LCOL, rotz=0.0):
    o = prim(bpy.ops.mesh.primitive_cube_add, col, size=1.0, location=center)
    o.name = name; o.scale = size; o.rotation_euler = (0, 0, rotz)
    o.data.materials.append(mat)
    return o
lbox('HutBody', HUT + Vector((0, 0, 1.35)), (4.4, 7.4, 2.7), hut_mat)
# gable roof prism (ridge along y)
W, ZH, H0, HR, Y0, Y1 = 2.55, 2.32, 2.68, 3.85, -4.0, 4.0
rv_ = [(HUT.x + W, HUT.y + Y0, HUT.z + H0), (HUT.x - W, HUT.y + Y0, HUT.z + H0),
       (HUT.x, HUT.y + Y0, HUT.z + HR),
       (HUT.x + W, HUT.y + Y1, HUT.z + H0), (HUT.x - W, HUT.y + Y1, HUT.z + H0),
       (HUT.x, HUT.y + Y1, HUT.z + HR)]
rf_ = [(0, 1, 2), (3, 5, 4), (0, 2, 5, 3), (1, 4, 5, 2)]
roof = new_mesh('HutRoofM', rv_, rf_, LCOL, hut_roof, smooth=False)
lbox('HutDoor', HUT + Vector((2.22, 1.6, 0.95)), (0.08, 0.9, 1.9), hut_dark)
lbox('HutWin', HUT + Vector((2.22, -1.6, 1.65)), (0.08, 1.0, 0.8), hut_dark)
lbox('HutChimney', HUT + Vector((-0.7, -1.6, 4.05)), (0.45, 0.45, 1.4), hut_roof)
for i in range(15):
    a = -1.4 + i * 0.19
    fx = HUT.x + math.cos(a) * 8.5 + 1.0
    fy = HUT.y + math.sin(a) * 6.0 + 5.0
    lbox('FenceP', (fx, fy, GZ + 0.48), (0.07, 0.07, 0.95), hut_mat)
    if i < 14:
        a2 = a + 0.095
        lbox('FenceR', (HUT.x + math.cos(a2) * 8.5 + 1.0, HUT.y + math.sin(a2) * 6.0 + 5.0, GZ + 0.72),
             (0.04, 1.15, 0.06), hut_mat, rotz=-a2 + math.pi / 2)
bark_mat = mat_simple('LandBark', (0.085, 0.07, 0.055), 0.95)
rnd = random.Random(41261)
for t in range(8):
    tx = HUT.x + (rnd.random() - 0.5) * 22 - 5
    ty = HUT.y + (rnd.random() - 0.5) * 16 + 2
    th = 3.4 + rnd.random() * 2.3
    tr = prim(bpy.ops.mesh.primitive_cylinder_add, LCOL, vertices=6, radius=0.085,
              depth=th, location=(tx, ty, GZ + th / 2))
    tr.scale = (0.75, 0.75, 1.0)
    tr.data.materials.append(bark_mat)
    for b in range(3):
        bl = 0.9 + rnd.random() * 1.3
        aa = rnd.random() * math.pi * 2; tilt = 0.45 + rnd.random() * 0.45
        br = prim(bpy.ops.mesh.primitive_cylinder_add, LCOL, vertices=5, radius=0.03, depth=bl,
                  location=(tx + math.cos(aa) * math.sin(tilt) * bl * 0.42,
                            ty + math.sin(aa) * math.sin(tilt) * bl * 0.42,
                            GZ + th * (0.58 + 0.1 * b) + math.cos(tilt) * bl * 0.42))
        br.rotation_euler = (math.sin(aa) * tilt, -math.cos(aa) * tilt, 0)
        br.data.materials.append(bark_mat)

# --- Volga band far away ---------------------------------------------------
volga = prim(bpy.ops.mesh.primitive_plane_add, LCOL, size=1.0, location=(rav_base_x + 360, 40, GZ + 0.55))
volga.scale = (110, 1900, 1)
volga.data.materials.append(mat_simple('LandVolga', (0.20, 0.32, 0.46), 0.12, 0.2, em=0.35,
                                       em_col=(0.24, 0.40, 0.60)))
volga.visible_shadow = False

# --- lighting & world ------------------------------------------------------
sun_land = make_sun('SunLand', LCOL)
sun_land.data.energy = 5.6
sun_land.data.color = (1.0, 0.93, 0.83)
def aim_sun_bl(lo, d):
    lo.rotation_quaternion = (-Vector(d).normalized()).to_track_quat('-Z', 'Y')
aim_sun_bl(sun_land, (-0.52, -0.42, 0.62))
world_land = make_world_sky('WorldLand', (0.045, 0.14, 0.46), (0.56, 0.72, 0.90), 1.0)

# --- canopies --------------------------------------------------------------
def make_canopy(name, radius, line_len, tex_file, col=LCOL, gores=16, line_r=0.007,
                seg=64, rings=12):
    cap_ang = math.pi * 0.40
    ro = radius * math.cos(cap_ang)
    apex = radius * (1 - math.cos(cap_ang))
    seg = int(math.ceil(seg / gores) * gores)
    root = new_empty(name + '_root', col)

    def fabric_point(f, a):
        p = cap_ang * f
        rr = radius * math.sin(p)
        zz = line_len + radius * math.cos(p) - ro
        sc = 1 + 0.020 * math.cos(a * gores) * f * f + 0.010 * math.cos(a * gores * 0.5) * f
        sd = 0.035 * radius * math.cos(a * gores) * f * f
        return Vector((rr * sc * math.cos(a), rr * sc * math.sin(a), zz + sd))

    verts, faces, uvs = [], [], []
    verts.append((0, 0, line_len + apex)); uvs.append((0.0, 1.0))
    for ir in range(1, rings + 1):
        f = ir / rings
        for ia in range(seg):
            a = 2 * math.pi * ia / seg
            verts.append(tuple(fabric_point(f, a)))
            uvs.append((ia / seg * gores / 16.0, 1 - f))
    for ia in range(seg):
        faces.append((0, 1 + ia, 1 + (ia + 1) % seg))
    for ir in range(1, rings):
        a0 = 1 + (ir - 1) * seg; a1 = 1 + ir * seg
        for ia in range(seg):
            ia2 = (ia + 1) % seg
            faces.append((a0 + ia, a1 + ia, a1 + ia2, a0 + ia2))
    mat = mat_image(name + '_mat', tex_file, rough=0.92, alpha=False, emission=0.05)
    mat.use_backface_culling = False
    dome = new_mesh(name + '_dome', verts, faces, col, mat, uvs=uvs, smooth=True)
    dome.parent = root
    dome.visible_shadow = False

    cu = bpy.data.curves.new(name + '_lines', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = line_r
    cu.bevel_resolution = 1
    for ia in range(gores):
        a = 2 * math.pi * ia / gores
        rim = fabric_point(1.0, a)
        sp = cu.splines.new('POLY')
        sp.points.add(1)
        sp.points[0].co = (*rim, 1.0)
        sp.points[1].co = (0.10 * math.cos(a), 0.10 * math.sin(a), 0.0, 1.0)
    lines = bpy.data.objects.new(name + '_linesObj', cu)
    col.objects.link(lines)
    cu.materials.append(M_CHUTE_LINE)
    lines.parent = root
    lines.visible_shadow = False
    return {'root': root, 'dome': dome, 'lines': lines, 'radius': radius,
            'line_len': line_len, 'ro': ro, 'apex': apex,
            'base_vertices': [v.co.copy() for v in dome.data.vertices], 'draped': False}


print('  canopies...')
LAND_MAIN = make_canopy('LandMainChute', 4.2, 3.9, os.path.join(FTEX, 'chute_orange.png'), line_r=0.0065)
LAND_RES = make_canopy('LandResChute', 2.8, 8.4, os.path.join(FTEX, 'chute_orange.png'), gores=14,
                       line_r=0.005)
LAND_SA = make_canopy('LandSAChute', 8.2, 9.2, os.path.join(FTEX, 'chute_white.png'),
                      line_r=0.009, seg=64)

# --- Gagarin (landing copy) ------------------------------------------------
LAND_GAG, _land_gag_objs = import_glb(os.path.join(ASSETS, 'gagarin.glb'), LCOL)
land_gag_rig = LAND_GAG.get('GagarinRig')
land_gag_root = new_empty('LandGagRoot', LCOL)
parent_top(land_gag_root, _land_gag_objs)

# --- SA (landing copy, charred, only SA kept) ------------------------------
LAND_RK, _land_rk_objs = import_glb(os.path.join(ASSETS, 'vostok-1.glb'), LCOL)
sa_objs = []
for k, o in LAND_RK.items():
    if k.startswith('Vostok_SA'):
        sa_objs.append(o)
    else:
        o.hide_render = True
# detach SA meshes, keep world transform, find centre
bpy.context.view_layer.update()
for o in sa_objs:
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mw
bpy.context.view_layer.update()
mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
for o in sa_objs:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector((min(mn.x, w.x), min(mn.y, w.y), min(mn.z, w.z)))
        mx = Vector((max(mx.x, w.x), max(mx.y, w.y), max(mx.z, w.z)))
sa_center = (mn + mx) * 0.5
sa_root = new_empty('LandSARoot', LCOL)
for o in sa_objs:
    mw = o.matrix_world.copy()
    o.parent = sa_root
    o.matrix_parent_inverse = Matrix.Identity(4)
    o.location = mw.translation - sa_center
    o.rotation_euler = (0, 0, 0)
    # charred material
    o.data.materials.clear()
    o.data.materials.append(M_CHAR)
sa_root.location = (0, 0, GZ + 1.15)
bpy.context.view_layer.update()
# SA radius approx 1.15 (sphere 2.3 m)
sa_radius = 1.15

# --- jettisonable Hatch #1 + dark open hatchway on +X side of SA -----------
def make_sa_hatch(name, col, r_sph=1.155, r_ang=0.45, seg=28, rings=8):
    """Curved circular hatch cap centered on +X axis of the SA sphere."""
    verts, faces = [], []
    verts.append((r_sph, 0.0, 0.0))
    for ir in range(1, rings + 1):
        th = r_ang * (ir / rings)
        x = r_sph * math.cos(th)
        rr = r_sph * math.sin(th)
        for ia in range(seg):
            a = 2.0 * math.pi * ia / seg
            verts.append((x, rr * math.cos(a), rr * math.sin(a)))
    for ia in range(seg):
        faces.append((0, 1 + ia, 1 + (ia + 1) % seg))
    for ir in range(rings - 1):
        a0 = 1 + ir * seg
        a1 = 1 + (ir + 1) * seg
        for ia in range(seg):
            ia2 = (ia + 1) % seg
            faces.append((a0 + ia, a1 + ia, a1 + ia2, a0 + ia2))
    return new_mesh(name, verts, faces, col, M_CHAR, smooth=True)

M_HATCH_DARK = mat_simple('Film_HatchHole', (0.012, 0.012, 0.014), 0.95)
sa_hatch_hole = prim(bpy.ops.mesh.primitive_cylinder_add, LCOL, vertices=28,
                     radius=0.49, depth=0.14, location=(1.09, 0.0, 0.0),
                     rotation=(0.0, math.pi / 2, 0.0))
sa_hatch_hole.name = 'LandSAHatchHole'
sa_hatch_hole.data.materials.append(M_HATCH_DARK)
sa_hatch_hole.parent = sa_root
sa_hatch_hole.hide_render = True

sa_hatch = make_sa_hatch('LandSAHatch', LCOL)
sa_hatch.hide_render = True

# --- ejection seat + solid-fuel rocket plumes + drogue ---------------------
seat_root = new_empty('LandSeatRoot', LCOL)
seat_parts = []
for nm, loc, s in (('SeatBack', (0, 0.27, 0.55), (0.5, 0.10, 0.80)),
                   ('SeatPan', (0, 0.0, 0.06), (0.5, 0.5, 0.1)),
                   ('SeatHead', (0, 0.28, 1.02), (0.28, 0.10, 0.22)),
                   ('SeatPack', (0, 0.02, -0.10), (0.56, 0.56, 0.14))):
    ob = prim(bpy.ops.mesh.primitive_cube_add, LCOL, size=1.0, location=loc)
    ob.scale = s; ob.name = nm; ob.data.materials.append(M_DARK)
    ob.parent = seat_root
FL_SEAT = mat_flame('FlameSeatEject', 7.5)
seat_flames = []
for sx in (-0.16, 0.16):
    sf = make_flame(f'SeatFlame_{sx:+.2f}', LCOL, FL_SEAT)
    sf.parent = seat_root
    sf.location = (sx, 0.18, -0.16)
    sf.rotation_euler = (math.pi, 0.0, 0.0)
    sf.hide_render = True
    seat_flames.append(sf)
seat_drogue = make_canopy('LandSeatDrogue', 1.15, 1.9, os.path.join(FTEX, 'chute_white.png'),
                          gores=10, line_r=0.0045, seg=40, rings=8)
seat_drogue['root'].parent = seat_root

eject_flash = glow_sprite('LandEjectFlash', LCOL, os.path.join(FTEX, 'sun_glow.png'),
                          tint=(1.0, 0.72, 0.28), strength=14.0)
eject_flash['ob'].hide_render = True

# landing puffs & solid-rocket ejection exhaust smoke
POOL_DUST = PuffPool('LandDust', LCOL, os.path.join(FTEX, 'smoke_puff.png'), 26,
                     tint=(0.74, 0.64, 0.50), strength=1.0)
POOL_EJECT = PuffPool('LandEjectSmoke', LCOL, os.path.join(FTEX, 'smoke_puff.png'), 32,
                      tint=(0.94, 0.90, 0.84), strength=1.6)

print('sets built. objects:', len(bpy.data.objects))


# ======================================================================
#  CAMERA & SHOT LOGIC
# ======================================================================
cam = setup_camera()


def cam_pose(pos, tgt, lens=42.0, roll=0.0):
    cam.location = Vector(pos)
    look_at(cam, tgt, roll)
    cam.data.lens = lens


# ---------------------------------------------------------------- landing pose
def _pw(tl, pts):
    if tl <= pts[0][0]:
        return pts[0][1]
    for i in range(1, len(pts)):
        if tl <= pts[i][0]:
            t = (tl - pts[i - 1][0]) / (pts[i][0] - pts[i - 1][0])
            t = t * t * (3 - 2 * t)
            return lerp(pts[i - 1][1], pts[i][1], t)
    return pts[-1][1]


def gag_h(tl):
    return _pw(tl, [(-49, 49), (-45, 45), (-38, 35), (-24, 20), (-13, 10.5), (-6, 4.0), (-2.2, 1.2), (0, 0)])


def cap_h(tl):
    if tl >= -12:
        return 0.0
    return 44.0 * (sstep(0, 1, clamp((-12 - tl) / 37.0)) ** 1.15)


def pose_landing(tl, cam_):
    """tl = seconds relative to Gagarin's touchdown (0).
    Historical 7 km ejection sequence:
      tl = -46.8 : pyrotechnic Hatch #1 separation (flash + tumbling hatch)
      tl = -45.3 : ~1.5 s delay, then solid-fuel ejection seat rockets fire!
      tl = -45.3..-43.0 : Yuri in seat rockets cleanly out of open hatch with twin flames & smoke
      tl = -43.0..-38.5 : seat drogue stabilizes; at -38.5 seat separates & orange main canopy opens
      tl = -37.0..-34.5 : capsule white canopy opens below; reserve orange canopy opens at -36..-33
    """
    # ---- capsule (SA) ----
    ch = cap_h(tl)
    sa_pos = Vector((0.0, 0.0, GZ + 1.12 + ch))
    sa_root.location = sa_pos
    tlc = tl + 12.0          # seconds since SA touchdown
    tip = sstep(0.4, 1.8, tlc) if tlc > 0 else 0.0
    sa_root.rotation_mode = 'XYZ'
    sa_root.rotation_euler = (-1.12 * tip, 0.15 * tip, 0.25 * tip)

    # ---- Hatch #1 pyrotechnic separation at tl = -46.8 ----
    t_hatch = tl - (-46.8)
    sa_hatch_hole.hide_render = t_hatch < 0.0
    if -50.0 < tl < -35.0:
        sa_hatch.hide_render = False
        if t_hatch <= 0.0:
            sa_hatch.location = sa_pos
            sa_hatch.rotation_mode = 'XYZ'
            sa_hatch.rotation_euler = sa_root.rotation_euler
        else:
            sa_hatch.location = sa_pos + Vector((
                10.5 * t_hatch,
                -1.8 * t_hatch,
                4.2 * t_hatch - 4.8 * t_hatch * t_hatch,
            ))
            sa_hatch.rotation_mode = 'XYZ'
            sa_hatch.rotation_euler = (3.8 * t_hatch, 5.2 * t_hatch, 2.4 * t_hatch)
    else:
        sa_hatch.hide_render = True

    # ---- Gagarin ejection trajectory: inside SA before -45.3, rockets out at -45.3 ----
    t_ej = tl - (-45.3)
    gh = gag_h(tl)
    gp_glide = Vector((GAG_X + 14.0 * (clamp((0 - tl) / 46.0, 0, 1) ** 1.1),
                       0.4 * math.sin(tl * 0.35) * (1 if tl < 0 else 0), GZ + 0.02 + gh))
    if t_ej <= 0.0:
        gp = sa_pos + Vector((0.4, 0.0, -0.6))
        land_gag_root.hide_render = True
    else:
        land_gag_root.hide_render = False
        # Rocket launch from open +X hatchway smoothly blending into parachute glide
        out_k = sstep(0.0, 3.6, t_ej)
        arc_z = 3.0 * math.sin(math.pi * clamp(t_ej / 3.8, 0.0, 1.0)) * (1.0 - sstep(2.5, 4.5, t_ej))
        start_p = sa_pos + Vector((0.95, 0.0, -0.20))
        gp = vlerp(start_p, gp_glide, out_k) + Vector((0.0, 0.0, arc_z))
    land_gag_root.location = gp

    air = 1.0 if tl < -0.1 else max(0.0, 1.0 - (tl + 0.1) / 0.5)
    sw = 0.05 * air
    # Pitch back slightly along the rocket thrust axis during ejection burn
    burn_k = sstep(0.0, 0.25, t_ej) * (1.0 - sstep(2.0, 2.7, t_ej))
    land_gag_root.rotation_mode = 'XYZ'
    land_gag_root.rotation_euler = (math.sin(tl * 1.2) * sw * 0.6,
                                    math.sin(tl * 1.02 + 1.2) * sw - 0.52 * burn_k,
                                    -math.pi / 2)
    seated = 1.0 - sstep(-38.5, -36.5, tl)
    visor_angle = -1.65 * sstep(1.5, 4.0, tl)
    pose_gagarin(land_gag_rig, tl, seated=seated, visor=visor_angle, motion=0.55 + 0.45 * air)

    # ---- Gagarin main canopy (opens at seat separation tl = -38.5) ----
    def canopy_state(c, grp, riser, heap, lean=(0.0, 0.0), swing=(0.0, 0.0),
                     yaw_c=0.6, scale=1.0):
        cLow = c ** 0.55
        root = grp['root']; dome_obj = grp['dome']; lines = grp['lines']; ll = grp['line_len']
        root.location = vlerp(riser, heap, cLow)
        root.rotation_mode = 'XYZ'
        root.rotation_euler = (swing[0] * (1 - c) - 0.08 * c + 0.11 * c * c,
                               lean[1] * (1 - c) + swing[1] * (1 - c) + 0.07 * c * c,
                               yaw_c * c)
        root.scale = (scale * (1 + 0.05 * c), scale * (1 + 0.05 * c), scale)
        dome_obj.scale = (1.0, 1.0, 1.0)
        dome_obj.location.z = 0.05 * c
        if c > 0.002:
            seed = len(root.name) * 0.37
            rmax = grp['radius'] * math.sin(math.pi * 0.40)
            for v, base in zip(dome_obj.data.vertices, grp['base_vertices']):
                r = math.hypot(base.x, base.y)
                a = math.atan2(base.y, base.x)
                f = r / rmax
                wr = 1 + c * f * (0.075 * math.sin(a * 5 + seed) +
                                  0.045 * math.sin(a * 9 + seed * 2.1) +
                                  0.030 * math.sin(a * 13 + seed * 0.7))
                mound = 0.42 * max(0.0, 1 - f * 0.95) ** 1.6
                flat_z = (base.z - ll) * 0.10 + mound
                flat_z += (0.09 * math.sin(a * 4 + r * 1.8 + seed) +
                           0.05 * math.sin(base.x * 1.3 + seed) * math.cos(base.y * 1.2 - seed)) * f
                v.co.x = base.x * wr * (1 + 0.04 * c)
                v.co.y = base.y * wr * (1 - 0.07 * c)
                v.co.z = lerp(base.z, max(0.008, flat_z), c)
            dome_obj.data.update()
            grp['draped'] = True
        elif grp['draped']:
            for v, base in zip(dome_obj.data.vertices, grp['base_vertices']):
                v.co = base
            dome_obj.data.update()
            grp['draped'] = False
        lines.hide_render = c > 0.06

    def _show_canopy(grp, vis):
        grp['root'].hide_render = not vis
        grp['dome'].hide_render = not vis
        grp['lines'].hide_render = not vis

    main_open = sstep(-38.5, -36.5, tl)
    gc = sstep(0.0, 1.4, tl) if tl > 0 else 0.0
    rc = sstep(0.1, 1.5, tl) if tl > 0.1 else 0.0
    _show_canopy(LAND_MAIN, main_open > 0.01)
    if main_open > 0.01:
        riser_m = gp + Vector((0, 0, 1.48))
        heap_m = Vector((GAG_X - 4.8, 0.8, GZ + 0.055))
        canopy_state(gc, LAND_MAIN, riser_m, heap_m,
                     lean=(0.0, 0.0),
                     swing=(math.sin(tl * 1.05 + 0.4) * 0.035 * air, math.sin(tl * 1.12 + 2.0) * 0.05 * air),
                     yaw_c=0.65, scale=main_open)
    # ---- reserve canopy ----
    resk = sstep(-35.5, -32.5, tl)
    _show_canopy(LAND_RES, resk > 0.01)
    if resk > 0.01:
        riser_r = gp + Vector((0, 0, 1.42))
        heap_r = Vector((GAG_X + 1.6, -3.6, GZ + 0.05))
        canopy_state(rc, LAND_RES, riser_r, heap_r,
                     lean=(0.0, -0.26 - math.sin(tl * 1.0 + 0.8) * 0.03 * air),
                     swing=(math.sin(tl * 0.85 + 2.1) * 0.03 * air, 0.0),
                     yaw_c=1.25, scale=resk)

    # ---- capsule white canopy (opens AFTER ejection, at ~2.5 km: tl = -37.0..-34.5) ----
    bpy.context.view_layer.update()
    sa_chute_open = sstep(-37.0, -34.5, tl)
    cc = sstep(0.0, 1.8, tlc) if tlc > 0 else 0.0
    _show_canopy(LAND_SA, sa_chute_open > 0.01)
    if sa_chute_open > 0.01:
        riser_sa = Vector((0, 0, GZ + 1.12 + ch + 1.15))
        heap_sa = Vector((-10.5, -7.5, GZ + 0.06))
        canopy_state(cc, LAND_SA, riser_sa, heap_sa,
                     lean=(math.sin(tl * 0.6) * 0.02, 0.04 + math.sin(tl * 0.5 + 1) * 0.03),
                     swing=(0.0, 0.0), yaw_c=0.8, scale=sa_chute_open)

    # ---- ejection seat + twin solid-rocket plumes + drogue ----
    tse = tl - (-38.5)       # seat release at tl = -38.5
    if 0.0 < t_ej and tl < -34.0:
        seat_root.hide_render = False
        for ch_o in seat_root.children:
            if ch_o not in seat_flames and ch_o != seat_drogue['root']:
                ch_o.hide_render = False
        seat_root.rotation_mode = 'XYZ'
        if tse <= 0.0:
            seat_root.location = gp + Vector((-0.02, 0.0, 0.04))
            seat_root.rotation_euler = land_gag_root.rotation_euler
            # Twin solid-fuel rocket flames blazing during ejection launch (t_ej = 0..2.3 s)
            for idx, sf in enumerate(seat_flames):
                sf.hide_render = burn_k <= 0.02
                if burn_k > 0.02:
                    fl = (0.88 + 0.22 * math.sin(tl * 37.0 + idx * 1.7)) * burn_k
                    sf.scale = (0.24 * fl, 0.24 * fl, 1.85 * fl)
            # Seat stabilizing drogue deploys right as rocket burns out
            drog_k = sstep(1.8, 2.8, t_ej)
            _show_canopy(seat_drogue, drog_k > 0.02)
            if drog_k > 0.02:
                seat_drogue['root'].location = (0.0, 0.25, 2.05)
                seat_drogue['root'].rotation_euler = (0.0, 0.08 * math.sin(tl * 2.2), 0.0)
                seat_drogue['root'].scale = (drog_k, drog_k, drog_k)
        else:
            for sf in seat_flames:
                sf.hide_render = True
            fall = 16.0 * tse + 8.5 * tse * tse
            seat_root.location = gp + Vector((1.5 * tse, 0.0, 0.04 - fall))
            seat_root.rotation_euler = (0.9 * tse, 0.6 * tse, -math.pi / 2)
            _show_canopy(seat_drogue, False)
    else:
        seat_root.hide_render = True
        for ch_o in seat_root.children:
            ch_o.hide_render = True
        _show_canopy(seat_drogue, False)
        for sf in seat_flames:
            sf.hide_render = True

    # ---- pyrotechnic hatch flash & rocket ignition flash + smoke trail ----
    fl_hatch = (1.0 - sstep(0.0, 0.45, t_hatch)) if t_hatch >= 0.0 else 0.0
    fl_seat = (1.0 - sstep(0.0, 0.55, t_ej)) if t_ej >= 0.0 else 0.0
    if fl_hatch > 0.02:
        place_sprite(eject_flash, cam_, sa_pos + Vector((1.38, -0.25, 0.05)), 2.6 * fl_hatch + 0.6, fl_hatch, tl * 3.0)
    elif fl_seat > 0.02:
        place_sprite(eject_flash, cam_, sa_pos + Vector((1.45, -0.25, 0.15)), 3.4 * fl_seat + 0.8, fl_seat, tl * 5.0)
    else:
        eject_flash['ob'].hide_render = True

    ej_specs = []
    if -47.0 < tl < -35.0:
        rnd_e = random.Random(77)
        # Hatch pyrotechnic smoke burst at tl = -46.8
        for i in range(6):
            ej_specs.append(dict(
                pos=sa_pos + Vector((1.20, rnd_e.uniform(-0.2, 0.2), rnd_e.uniform(-0.2, 0.2))),
                vel=Vector((rnd_e.uniform(2.5, 5.5), rnd_e.uniform(-1.5, 1.5), rnd_e.uniform(-0.5, 2.0))),
                t0=-46.8 + i * 0.03, life=2.2, s0=0.45, s1=2.4, op=0.65,
                roll=rnd_e.uniform(0, 6.28), fade='in', drag=0.7, em=0.5))
        # Dense white-grey solid-rocket exhaust trail from tl = -45.3 to -42.8
        for i in range(24):
            tb = -45.3 + (i / 24.0) * 2.5
            uk = sstep(0.0, 3.2, tb - (-45.3))
            # approximate seat position along launch arc at time tb
            sa_tb = Vector((0.0, 0.0, GZ + 1.12 + cap_h(tb)))
            gp_tb = Vector((GAG_X + 14.0 * (clamp((0 - tb) / 46.0, 0, 1) ** 1.1), 0.0, GZ + 0.02 + gag_h(tb)))
            az_tb = 5.2 * math.sin(math.pi * clamp((tb + 45.3) / 3.8, 0.0, 1.0)) * (1.0 - sstep(2.5, 4.5, tb + 45.3))
            p_tb = vlerp(sa_tb + Vector((0.85, 0.0, -0.25)), gp_tb, uk) + Vector((0.0, 0.0, az_tb - 0.3))
            ej_specs.append(dict(
                pos=p_tb,
                vel=Vector((rnd_e.uniform(-3.0, -1.2), rnd_e.uniform(-0.8, 0.8), rnd_e.uniform(-3.5, -1.5))),
                t0=tb, life=3.6, s0=0.55, s1=rnd_e.uniform(2.6, 4.0), op=0.78,
                roll=rnd_e.uniform(0, 6.28), fade='in', drag=0.6, em=0.4))
    eval_puffs(POOL_EJECT, ej_specs, tl, cam_)

    # ---- dust ----
    specs = []
    if abs(tl + 12.0) < 6:
        rnd = random.Random(51)
        for i in range(16):
            ang = rnd.uniform(0, 6.28); sp = rnd.uniform(2.0, 5.0)
            specs.append(dict(pos=(0.9 * math.cos(ang), 0.9 * math.sin(ang), GZ + 0.2),
                              vel=(sp * math.cos(ang), sp * math.sin(ang), rnd.uniform(0.4, 1.4)),
                              t0=-12.0 + rnd.uniform(0, 0.3), life=rnd.uniform(1.6, 2.8),
                              s0=0.8, s1=rnd.uniform(4.2, 6.5), op=0.55, em=0.85,
                              roll=rnd.uniform(0, 6.28), fade='sin'))
    if abs(tl) < 6:
        rnd = random.Random(77)
        for i in range(10):
            ang = rnd.uniform(0, 6.28); sp = rnd.uniform(0.8, 2.2)
            specs.append(dict(pos=(gp.x + 0.3 * math.cos(ang), gp.y + 0.3 * math.sin(ang), GZ + 0.25),
                              vel=(sp * math.cos(ang), sp * math.sin(ang), rnd.uniform(0.3, 0.8)),
                              t0=rnd.uniform(0, 0.2), life=rnd.uniform(1.1, 1.9),
                              s0=0.3, s1=rnd.uniform(1.5, 2.4), op=0.5, em=0.85,
                              roll=rnd.uniform(0, 6.28), fade='sin'))
    eval_puffs(POOL_DUST, specs, tl, cam_)
    return gp, gh


# ------------------------------------------------------------------ PAD SHOTS
POOL_SMOKE_TINT_WARM = None


def reset_pad():
    set_pad_alt(0.0)
    pad_gag_root.hide_render = True
    pad_flame.hide_render = True
    pad_flame_core.hide_render = True
    for f in pad_flames_b:
        f.hide_render = True
    pad_fire.data.energy = 0.0
    PAD_GLOW['ob'].hide_render = True
    pad_root.location = (0, 0, 0)
    pad_root.rotation_euler = (0, 0, 0)
    for d in PAD_ROCKET.values():
        d.hide_render = False
    PAD.get('Vostok_Capsule', PAD_ROCKET.get('Vostok_Capsule', None))


def pad_world():
    scene.world = world_pad
    for w in (world_space, world_int, world_land):
        pass


def shot_pad(which, ts, dur, cam_):
    activate_sets('pad')
    scene.world = world_pad
    reset_pad()
    u = clamp(ts / dur)
    if which == 'wide':
        pad_rig(0, 0, 0, 0)
        cam_pose(A(lerp(-78, -58, sstep(0, 1, u)), lerp(9, 13, u), lerp(165, 126, u)),
                 A(0, lerp(17, 16, u), 0), lens=30)
        eval_puffs(POOL_WISP, pad_steam_specs(seed=5, n=12, t_span=12), ts, cam_)
        eval_puffs(POOL_SMOKE, [], ts, cam_)
    elif which == 'retract':
        lean = sstep(0.04, 0.55, u)
        mast = sstep(0.45, 0.82, u)
        pad_rig(lean, mast, 0.0, 0.0)
        cam_pose(A(lerp(-27, -20, u), lerp(4.5, 7.0, u), lerp(40, 29, u)),
                 A(0, lerp(15, 20, u), 0), lens=26)
        eval_puffs(POOL_WISP, pad_steam_specs(seed=6, n=14, t_span=14), ts, cam_)
        eval_puffs(POOL_SMOKE, [], ts, cam_)
    elif which == 'gagarin':
        pad_rig(0.0, 0.0, 0.0, 0.0)
        pad_gag_root.hide_render = False
        pose_gagarin(pad_gag_rig, ts, seated=0.0, visor=0.0, motion=0.65)
        ang = lerp(-0.43, -0.25, u)
        cx = -29.0 + math.sin(ang) * 4.1
        cz = 48.0 + math.cos(ang) * 4.1
        cam_pose(A(cx, -15.2, cz), A(-28.55, -14.45, 47.75), lens=22)
        eval_puffs(POOL_WISP, pad_steam_specs(seed=7, n=8, t_span=12), ts, cam_)
        eval_puffs(POOL_SMOKE, [], ts, cam_)
    elif which == 'ignition':
        # ignition at ts=2.0 (u=0.2)
        ig = sstep(1.7, 3.2, ts)
        tul = sstep(6.0, 8.6, ts)
        lift = max(0.0, ts - 7.2) ** 2 * 1.6
        pad_rig(1.0, 1.0, tul, lift)
        pad_flames_visible(main=sstep(1.7, 3.0, ts), core=sstep(1.7, 2.6, ts),
                           boost=sstep(1.8, 3.2, ts) * (1 - sstep(9.5, 10.5, ts)), flick=ts)
        fl = 0.8 + 0.2 * math.sin(ts * 29) * math.sin(ts * 13.3 + 0.7)
        pad_fire.data.energy = ig * fl * 26000.0
        pad_fire.location = A(0, -8, 19)
        place_sprite(PAD_GLOW, cam_, A(0, -11.5, 23.0), 17.0 * ig * fl, 0.85 * ig, 0)
        specs = pad_smoke_specs(seed=9, t_span=12.8, density=2.0)
        # keep particles born after this shot's ignition window
        specs = [sp for sp in specs if sp['t0'] > 1.7]
        for sp in specs:
            sp['t0'] -= 1.7
        eval_puffs(POOL_SMOKE, specs, ts - 1.7, cam_)
        eval_puffs(POOL_WISP, pad_steam_specs(seed=8, n=8, t_span=4), ts, cam_)
        cam_pose(A(lerp(-36, -31, u), lerp(3.6, 5.0, u), lerp(46, 40, u)),
                 A(0, lerp(3.5, 4.5, u), 8), lens=27)
    elif which == 'liftoff':
        # accelerating climb after lift-off; 15 s
        z = 2.5 * ts + 0.72 * ts * ts
        pad_rig(1.0, 1.0, 1.0, z)
        pad_flames_visible(main=1.0, core=1.0, boost=1.0, flick=ts)
        pad_fire.data.energy = 0.0
        PAD_GLOW['ob'].hide_render = True
        specs = liftoff_smoke_specs(seed=17)
        eval_puffs(POOL_SMOKE, specs, ts, cam_)
        eval_puffs(POOL_WISP, [], ts, cam_)
        cam_y = 4.5 + z * 0.80 + 1.0 * ts
        cam_z = 64.0 - 3.0 * u
        tilt = 14.0 * sstep(0.42, 0.92, u)
        cam_pose(A(lerp(-40, -32, u), cam_y, cam_z),
                 A(0, z * 0.92 + 16.0 + tilt, 0), lens=30)
        # sky deepens from blue to black + stars during the 15 s climb
        set_pad_alt(sstep(3.5, 15.0, ts))


# ------------------------------------------------------------------ SPACE SHOTS
POOL_PLASMA_HIDE = []


def reset_space():
    sp_init_parts()
    sp_flame.hide_render = True
    sp_flame_core.hide_render = True
    sp_flame_e.hide_render = True
    for f in sp_flames_b:
        f.hide_render = True
    retro_flame.hide_render = True
    plasma_shell.hide_render = True
    plasma_shell2.hide_render = True
    plasma_light.hide_render = True
    plasma_light.data.energy = 0.0
    SP_SUNSPR['ob'].hide_render = True
    REENTRY_GLOW['ob'].hide_render = True
    space_root.location = (0, 0, 0)
    space_root.rotation_mode = 'XYZ'
    space_root.rotation_euler = (0, 0, 0)
    EARTH_SPACE['root'].location = (0, 0, -755)
    EARTH_SPACE['root'].rotation_mode = 'XYZ'
    EARTH_SPACE['root'].rotation_euler = (0.30, 0.0, 2.2)
    EARTH_SPACE['clouds'].rotation_euler = (0, 0, 0)


def place_earth(drop=42.0, x=0.0, y=0.0, spin=2.2, tilt=0.30, cloud=0.0):
    r = EARTH_SPACE['root']
    r.location = (x, y, -700.0 - drop)
    r.rotation_euler = (tilt, 0.0, spin)
    EARTH_SPACE['clouds'].rotation_euler = (0, 0, cloud)


def space_lights():
    scene.world = world_space
    aim_sun_bl(sun_space, (-0.50, -0.52, 0.62))
    sun_space.data.energy = 5.0


def hide_except(prefixes):
    for k, o in SPT.items():
        if not any(k.startswith(p) for p in prefixes):
            o.hide_render = True


def shot_space(which, ts, dur, cam_):
    activate_sets('space')
    space_lights()
    reset_space()
    u = clamp(ts / dur)
    if which == 'ascent':
        te = 45.0 + ts * 6.5
        space_root.rotation_euler = (0.20, 0.22, 0.0)
        pose_stack(te)
        place_earth(drop=20, spin=1.2 + ts * 0.05)
        ang = lerp(-0.75, 0.10, u)
        r = 95.0
        cam_pose(A(math.sin(ang) * r, 7.0 + 4.0 * u, math.cos(ang) * r),
                 A(0, 10.0, 0), lens=32)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'korolev':
        te = 118.2 + ts * 0.62
        space_root.rotation_euler = (0.28, 0.30, 0.0)
        pose_stack(te)
        place_earth(drop=26, spin=2.8 + ts * 0.04)
        cam_pose(A(lerp(-56, -44, u), 13.0, lerp(84, 70, u)),
                 A(0, 12.5, 0), lens=28)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'fairing':
        te = 152.2 + ts * 1.35
        space_root.rotation_euler = (0.30, 0.26, 0.0)
        pose_stack(te)
        place_earth(drop=24, spin=3.4)
        cam_pose(A(lerp(-30, -22, u), 32.0, lerp(64, 52, u)),
                 A(0, 29.0, 0), lens=32)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'coresep':
        te = 297.2 + ts * 2.2
        space_root.rotation_euler = (0.26, 0.22, 0.0)
        pose_stack(te)
        place_earth(drop=24, spin=3.6 + ts * 0.05)
        cam_pose(A(lerp(-29, -23, u), 13.0, lerp(52, 45, u)),
                 A(0, 17.5 + ts * 0.8, 0), lens=28)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'blocke':
        te = 686.4 + ts * 1.3
        space_root.rotation_euler = (0.0, 0.0, 0.0)
        pose_stack(te)
        hide_except(('Vostok', 'BlockE'))
        SPT['BlockE_Stage3'].hide_render = False
        place_earth(drop=32, spin=1.55 + ts * 0.025)
        cam_pose(Vector((-21.0 + 3.0 * u, -21.0 + 3.0 * u, 43.0 + 1.0 * u)),
                 Vector((0.0, 0.0, 28.6 + 0.4 * u)), lens=30)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'retro':
        hide_except(('Vostok_SA', 'Vostok_PA'))
        space_root.rotation_euler = (0.10, 0.42, 0.08)
        place_earth(drop=26, spin=1.8, y=15)
        bpy.context.view_layer.update()
        cp = space_root.matrix_world @ Vector((0, 0, CAP_Z))
        flame = retro_flame
        flame.hide_render = False
        fl = 1 + 0.1 * math.sin(ts * 20)
        flame.location = space_root.matrix_world @ Vector((0, 0, 32.42))
        flame.rotation_mode = 'QUATERNION'
        flame.rotation_quaternion = space_root.rotation_euler.to_quaternion() @ Quaternion((1, 0, 0), 0.0)
        flame.scale = (1.05 * fl, 1.05 * fl, 5.4 * fl)
        off = Vector((lerp(-13.0, -11.0, u), lerp(-11.0, -9.0, u), 5.0))
        cam_pose(cp + off, cp + Vector((-1.6, 0.1, -2.7)), lens=32)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'reentry':
        # Keep Vostok_SA 100% visible throughout re-entry inside the wrapped bow-shock plasma!
        hide_except(('Vostok_SA',))
        space_root.rotation_euler = (0.30 + 0.08 * math.sin(ts * 0.6), 0.78 + 0.25 * sstep(0, 1, u), 0.15)
        place_earth(drop=72, x=40, y=30, spin=0.8 + ts * 0.22, tilt=0.30)
        bpy.context.view_layer.update()
        # SA sphere center sits ~1.12 m above the SA/PA interface (CAP_Z)
        sa_center = space_root.matrix_world @ Vector((0, 0, CAP_Z + 1.12))
        lead = (space_root.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
        wob = Vector((0.12 * math.sin(ts * 7.3), 0.10 * math.sin(ts * 5.9 + 1), 0.08 * math.cos(ts * 6.7)))
        # Dramatic 3/4 side-front angle showing the glowing bow-shock wrapped around the charred SA
        cam_pose(sa_center + A(-8.6 + 1.0 * math.sin(ts * 0.5), 5.8 + 0.6 * u, 3.8 - 0.8 * u) + wob,
                 sa_center - lead * 1.1 + wob * 0.4, lens=38)
        q_pl = lead.to_track_quat('-Z', 'Y')
        flick = 1.0 + 0.035 * math.sin(ts * 19.0) * math.sin(ts * 11.3)
        pl = plasma_shell
        pl.hide_render = False
        pl.location = sa_center
        pl.rotation_mode = 'QUATERNION'
        pl.rotation_quaternion = q_pl
        pl.scale = (flick, flick, 1.0 + 0.04 * math.sin(ts * 15.0))
        pl2 = plasma_shell2
        pl2.hide_render = False
        pl2.location = sa_center
        pl2.rotation_mode = 'QUATERNION'
        pl2.rotation_quaternion = q_pl
        pl2.scale = (1.0 + 0.05 * math.sin(ts * 21.0), 1.0 + 0.05 * math.cos(ts * 17.0), 1.06)
        # Animate hypersonic plasma flow streaks from nose (-Z) to tail (+Z)
        for pm, spd in ((plasma_mat, 9.5), (plasma_mat2, 13.0)):
            flow = pm.node_tree.nodes.get('PlasmaFlow')
            if flow:
                flow.inputs['Location'].default_value = (0.0, 0.0, -ts * spd)
        # Warm fiery plasma light illuminating the charred capsule's leading heat shield
        plasma_light.hide_render = False
        plasma_light.location = sa_center + lead * 1.45
        plasma_light.data.energy = 1600.0 * flick
        rnd = random.Random(404)
        specs = []
        for i in range(36):
            tb = (i / 36.0) * dur * 0.85
            v = lead * -1.0 * 24.0 * rnd.uniform(0.7, 1.25) + Vector((rnd.uniform(-1.8, 1.8), rnd.uniform(-1.8, 1.8), rnd.uniform(-1.5, 1.5)))
            specs.append(dict(pos=sa_center - lead * 1.5 + Vector((rnd.uniform(-0.7, 0.7), rnd.uniform(-0.7, 0.7), rnd.uniform(-0.7, 0.7))),
                              vel=v, t0=tb, life=0.9 + rnd.uniform(0.3, 0.7),
                              s0=0.55, s1=rnd.uniform(2.2, 3.8), op=0.68, roll=rnd.uniform(0, 6.28),
                              fade='in', drag=0.25, em=4.5))
        eval_puffs(POOL_PLASMA, specs, ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'sunrise':
        hide_except(())
        space_root.location = (15, 30, 16)
        space_root.rotation_euler = (0.2, 0.2, 0.4)
        place_earth(drop=22, x=0, y=40, spin=1.72 + ts * 0.012, tilt=0.32)
        aim_sun_bl(sun_space, (0.26, 0.90, 0.12))
        sun_space.data.energy = 7.0
        cam_pose(Vector((lerp(-38, -30, u), lerp(-165, -150, u), 14.0)),
                 Vector((16, 140, 4.0)), lens=28)
        place_sprite(SP_SUNSPR, cam_, Vector((44, 330, -55)), 68.0, 0.95, 0)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)
    elif which == 'titles':
        hide_except(())
        place_earth(drop=20, x=0, y=60, spin=1.58 + ts * 0.012, tilt=0.28)
        aim_sun_bl(sun_space, (-0.45, -0.70, 0.42))
        sun_space.data.energy = 5.5
        cam_pose(Vector((lerp(-72, -64, u), lerp(-170, -160, u), 42.0)),
                 Vector((12, 180, -10.0)), lens=28)
        eval_puffs(POOL_PLASMA, [], ts, cam_)
        eval_puffs(POOL_ICE, [], ts, cam_)


# ------------------------------------------------------------------ INTERIOR SHOTS
def reset_interior():
    yuri.hide_render = False
    EARTH_WIN['root'].hide_render = False
    INT_SUNSPR['ob'].hide_render = True
    EARTH_WIN['root'].scale = (1, 1, 1)
    EARTH_WIN['root'].location = (0, 60, 25)
    EARTH_WIN['root'].rotation_mode = 'XYZ'
    EARTH_WIN['root'].rotation_euler = (0.30, 0.0, 2.2)
    EARTH_WIN['clouds'].rotation_euler = (0, 0, 0)
    yuri_root.location = (0, 0, 0)
    yuri_root.rotation_mode = 'XYZ'
    yuri_root.rotation_euler = (0, 0, 0)
    pose_gagarin(int_gag_rig, 0.0, seated=1.0, visor=-1.65, motion=0.0)
    glass.hide_render = False
    _seat_show(False)
    fill_int.size = 1.4
    fill_i.location = (-0.5, -0.6, 1.9)
    look_at(fill_i, (0.0, 0.3, 1.35))
    fill_int.energy = 22.0
    spot_int.energy = 0.0
    rim_i.location = (0.55, -0.45, 1.9)
    rim_int.energy = 8.0
    rim_int.color = (0.45, 0.62, 1.0)


def place_yuri(head_x, head_y, yaw_deg, seat=True):
    yuri_root.location = (head_x, head_y, 0.0)
    yuri_root.rotation_mode = 'XYZ'
    yuri_root.rotation_euler = (0, 0, math.radians(yaw_deg))
    _seat_show(seat)
    if seat:
        # seat shares Yuri's facing with built-in clearance behind helmet & pack
        rad = math.radians(yaw_deg)
        INT_SEAT.location = (head_x, head_y, 0.0)
        INT_SEAT.rotation_mode = 'XYZ'
        INT_SEAT.rotation_euler = (0, 0, rad)


def shot_interior(which, ts, dur, cam_):
    activate_sets('interior')
    scene.world = world_int
    reset_interior()
    visor_angle = -1.65
    look_dir = (0.0, 0.0)
    if which == 'win_over':
        look_dir = (0.22, 0.04)     # turning head toward porthole to gaze at Earth
    elif which == 'win_outside':
        look_dir = (0.0, 0.03)      # looking out the porthole
    elif which == 'win_brace':
        visor_angle = lerp(-1.65, 0.0, sstep(1.2, 3.0, ts))
        look_dir = (-0.12, -0.05)   # glancing toward instruments, then bracing
    pose_gagarin(int_gag_rig, ts + (0.0 if which == 'win_over' else 13.0),
                 seated=1.0, visor=visor_angle, motion=1.0, look=look_dir)
    u = clamp(ts / dur)
    P = Vector((PX, WALL_Y, PZ))
    if which == 'win_over':
        # over-the-shoulder: Yuri's helmet + orange shoulder right foreground,
        # porthole left-centre with sunlit Earth sliding past
        place_yuri(0.42, 0.32, 220.0, seat=True)
        cp = vlerp(Vector((-0.58, -0.56, 1.64)), Vector((-0.48, -0.42, 1.58)), sstep(0, 1, u))
        cam_pose(cp, vlerp(Vector((0.82, 1.00, 1.50)), Vector((0.88, 1.00, 1.50)), sstep(0, 1, u)),
                 lens=25)
        d = (P - cp).normalized()
        side = d.cross(Vector((0, 0, 1))).normalized()
        ec = P + d * 42.0 + side * lerp(4.5, -3.5, u) + Vector((0, 0, lerp(-2.0, 2.0, u)))
        EARTH_WIN['root'].location = ec
        EARTH_WIN['root'].rotation_euler = (0.32, 0.10, 1.3 + ts * 0.05)
        EARTH_WIN['clouds'].rotation_euler = (0, 0, ts * 0.012)
        aim_sun_bl(sun_int, (-0.50, -0.58, 0.56))
        sun_int.data.energy = 6.5
        fill_int.energy = 30.0
        rim_int.energy = 14.0
        rim_i.location = (-0.2, -0.4, 1.9)
    elif which == 'win_outside':
        # camera outside the capsule looking through the porthole at Yuri's face
        place_yuri(PX, 0.30, 180.0)
        glass.hide_render = True
        cp = Vector((PX, lerp(2.86, 2.10, sstep(0, 1, u)), 1.50))
        cam_pose(cp, Vector((PX, 0.30, 1.43)), lens=44)
        EARTH_WIN['root'].location = (0, 60, 25)
        aim_sun_bl(sun_int, (0.34, 0.86, 0.38))
        sun_int.data.energy = 6.5
        fill_int.energy = 30.0
        fill_int.size = 1.4
        fill_i.location = (0.35, -0.40, 1.76)
        look_at(fill_i, (PX, 0.30, 1.42))
        spot_i.location = (PX + 0.08, 1.35, 1.60)
        look_at(spot_i, (PX, 0.30, 1.38))
        spot_int.energy = 14.0
        spot_int.spot_size = math.radians(32.0)
        rim_int.energy = 5.0
        rim_int.color = (1.0, 0.82, 0.64)
        rim_i.location = (0.75, 0.05, 1.55)
    elif which == 'win_porthole':
        # POV through the porthole: Earth limb + sunrise glow; helmet edge lower-left
        place_yuri(-0.18, 0.60, 150.0, seat=True)
        cp = vlerp(Vector((0.49, -0.44, 1.57)), Vector((0.45, -0.26, 1.54)), sstep(0, 1, u))
        d = (P - cp).normalized()
        cam_pose(cp, cp + d * 8.0, lens=27)
        upv = Vector((0, 0, 1))
        ang = math.radians(18.5)
        dd = (d * math.cos(ang) - upv * math.sin(ang)).normalized()
        ec = cp + dd * 70.0
        EARTH_WIN['root'].location = ec
        EARTH_WIN['root'].rotation_euler = (0.30, 0.0, 2.2 + ts * 0.22)
        EARTH_WIN['clouds'].rotation_euler = (0, 0, ts * 0.05)
        aim_sun_bl(sun_int, (0.16, 0.84, 0.50))
        sun_int.data.energy = 6.0
        fill_int.energy = 26.0
        fill_i.location = (0.25, -0.20, 1.78)
        fill_int.size = 1.2
        look_at(fill_i, (-0.05, 0.35, 1.42))
        rim_int.energy = 6.0
        rim_int.color = (1.0, 0.80, 0.60)
        ang2 = math.radians(8.5)
        esun = (d * math.cos(ang2) + upv * math.sin(ang2)).normalized()
        place_sprite(INT_SUNSPR, cam_, cp + esun * 62.0, 7.5, 0.95, 0)
    elif which == 'win_brace':
        # close on Yuri's face in 3/4 profile, warm porthole light on him
        place_yuri(-0.12, 0.20, 150.0)
        cp = vlerp(Vector((0.50, 0.68, 1.61)), Vector((0.44, 0.54, 1.56)), sstep(0, 1, u))
        tgt = Vector((-0.10, 0.20, 1.40))
        cam_pose(cp, tgt, lens=27)
        aim_sun_bl(sun_int, (0.58, 0.60, 0.40))
        sun_int.data.energy = 7.5
        fill_int.energy = 28.0
        fill_i.location = (0.42, 0.25, 1.78)
        fill_int.size = 1.0
        look_at(fill_i, (-0.10, 0.21, 1.40))
        rim_int.energy = 6.0
        rim_int.color = (1.0, 0.82, 0.64)


# ------------------------------------------------------------------ LANDING SHOTS
def shot_landing(which, ts, dur, cam_):
    activate_sets('landing')
    scene.world = world_land
    aim_sun_bl(sun_land, (-0.55, -0.42, 0.62))
    sun_land.data.energy = 5.6
    u = clamp(ts / dur)
    if which == 'ejection':
        # Full 7 km ejection sequence: hatch blow (-46.8), rocket seat launch (-45.3),
        # seat separation & orange main canopy (-38.5), SA white canopy (-37.0)
        tl = -48.5 + ts * 1.15
        gp, gh = pose_landing(tl, cam_)
        sa_p = Vector((0.0, 0.0, GZ + 1.12 + cap_h(tl)))
        track_k = sstep(-45.5, -43.5, tl)
        pull = sstep(-44.0, -35.5, tl)
        # Keep BOTH the open-hatched SA and Yuri rocketing out with twin plumes dead-center!
        pos_close = sa_p + Vector((4.8, -14.2, 2.8))
        tgt_hatch = sa_p + Vector((2.2, 0.0, 0.5))
        tgt_rocket = vlerp(sa_p, gp, 0.58) + Vector((0.0, 0.0, 0.9))
        tgt_close = vlerp(tgt_hatch, tgt_rocket, track_k)
        pos_wide = Vector((gp.x - 8.5, gp.y - 26.5, gp.z + 3.8))
        tgt_wide = Vector((lerp(sa_p.x, gp.x, 0.55), gp.y, lerp(sa_p.z, gp.z, 0.5) + 3.2))
        cam_pose(vlerp(pos_close, pos_wide, pull), vlerp(tgt_close, tgt_wide, pull),
                 lens=lerp(34.0, 26.0, pull))
    elif which == 'descent':
        tl = -17.0 + ts
        gp, gh = pose_landing(tl, cam_)
        nearG = sstep(-4.5, 0.3, tl)
        pos = Vector((gp.x - 4.2, gp.y - lerp(20.5, 11.0, nearG), gp.z + lerp(3.2, 2.9, nearG)))
        tgt = Vector((gp.x - 0.8, gp.y, gp.z + lerp(5.3, 2.7, nearG)))
        cam_pose(pos, tgt, lens=lerp(30.0, 34.0, nearG))
    elif which == 'tableau':
        tl = 14.0
        gp, gh = pose_landing(tl, cam_)
        k = sstep(0, 1, u)
        pos = vlerp(Vector((GAG_X - 7.5, -11.5, GZ + 2.4)), Vector((-6.0, -44.0, GZ + 13.0)), k)
        tgt = vlerp(Vector((GAG_X - 4.6, 0.0, GZ + 1.35)), Vector((26.0, 10.0, GZ + 1.2)), k)
        cam_pose(pos, tgt, lens=33)


# ------------------------------------------------------------------ SHOT TABLE
SHOTS = [
    (0, 9, 'pad', 'wide'),
    (9, 19, 'pad', 'gagarin'),
    (19, 31, 'pad', 'retract'),
    (31, 41, 'pad', 'ignition'),
    (41, 56, 'pad', 'liftoff'),
    (56, 66, 'space', 'ascent'),
    (66, 78, 'space', 'korolev'),
    (78, 83, 'space', 'fairing'),
    (83, 88, 'space', 'coresep'),
    (88, 100, 'interior', 'win_over'),
    (100, 112, 'interior', 'win_outside'),
    (112, 122, 'space', 'blocke'),
    (122, 134, 'interior', 'win_porthole'),
    (134, 140, 'space', 'retro'),
    (140, 152, 'space', 'reentry'),
    (152, 162, 'interior', 'win_brace'),
    (162, 178, 'landing', 'ejection'),
    (178, 196, 'landing', 'descent'),
    (196, 224, 'landing', 'tableau'),
    (224, 238, 'space', 'sunrise'),
    (238, 252, 'space', 'titles'),
]


def apply_shots_checks():
    t = 0.0
    for s in SHOTS:
        assert abs(s[0] - t) < 1e-6, f'shot gap at {t}: {s}'
        t = s[1]
    assert abs(t - DURATION) < 1e-6, f'total {t}'


apply_shots_checks()


def apply_frame(t_abs):
    t_abs = clamp(t_abs, 0.0, DURATION - 1e-4)
    for t0, t1, setname, which in SHOTS:
        if t0 <= t_abs < t1:
            ts = t_abs - t0
            dur = t1 - t0
            if setname == 'pad':
                shot_pad(which, ts, dur, cam)
            elif setname == 'space':
                shot_space(which, ts, dur, cam)
            elif setname == 'interior':
                shot_interior(which, ts, dur, cam)
            elif setname == 'landing':
                shot_landing(which, ts, dur, cam)
            return t0, t1, setname, which
    return None


def render_still(t_abs, path):
    info = apply_frame(t_abs)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print('STILL', round(t_abs, 2), info, '->', path)


def main():
    stills = arg('--stills')
    outdir = arg('--outdir', '/tmp/opencode/film/frames')
    os.makedirs(outdir, exist_ok=True)
    if stills:
        for tok in stills.split(','):
            t_abs = float(tok)
            render_still(t_abs, os.path.join(outdir, f'still_{t_abs:06.2f}.jpg'))
        return
    fr = arg('--frames', n=2)
    if fr:
        f0, f1 = int(fr[0]), int(fr[1])
        for fi in range(f0, f1):
            t_abs = fi / FPS
            path = os.path.join(outdir, f'f_{fi:05d}.jpg')
            if os.path.exists(path) and not arg('--overwrite'):
                continue
            apply_frame(t_abs)
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            if fi % 24 == 0:
                print('FRAME', fi, '/', f1, flush=True)


if __name__ == '__main__':
    main()
