"""Generate Yuri Gagarin in his Zvezda SK-1 pressure suit with MakeHuman
(MPFB) + procedural Blender modelling, export to assets/gagarin.glb.

Run:
    blender --background --factory-startup --python tools/build_cosmonaut.py

Research-driven details (see README):
  * Gagarin was 1.57 m; the final figure is 1.58 m from boot sole to helmet
    crown (the museum suit measures 158 x 50 x 38 cm).
  * Bright orange nylon/Lavsan coverall, bulky and soft (not a fitted suit),
    with ribbed soft-joint bellows at the knees and elbows and cloth folds.
  * Rigid non-removable white helmet with a large smoked double visor and
    the red "СССР" hand-painted above it just before launch.
  * Grey/white parachute harness webbing, chest ventilator connector with
    hoses, forearm mirror, orange gloves with leather palms and wrist
    bearings, tall black leather boots, inflatable neck collar.
Textures (fabric/leather normal maps and facial colour maps) are embedded in the GLB.
"""
import bpy, bmesh, math, os
from mathutils import Vector, Matrix, noise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEX_SUIT = os.path.join(ROOT, 'assets', 'textures', 'suit')
OUT = os.path.join(ROOT, 'assets', 'gagarin.glb')
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def sstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# ----------------------------------------------------------------- materials
def make_materials():
    mats = {}

    def mk(name, rgb, rough=0.7, metal=0.0, alpha=1.0, nrm=None, ns=1.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (*rgb, 1.0)
        b.inputs['Roughness'].default_value = rough
        b.inputs['Metallic'].default_value = metal
        b.inputs['Alpha'].default_value = alpha
        if alpha < 1.0:
            try:
                m.surface_render_method = 'BLENDED'
            except Exception:
                m.surface_render_method = 'DITHERED'
            try:
                m.blend_method = 'BLEND'
            except Exception:
                pass
        if nrm:
            img = bpy.data.images.load(os.path.join(TEX_SUIT, nrm))
            img.colorspace_settings.name = 'Non-Color'
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = img
            tex.location = (-620, -180)
            nmap = nt.nodes.new('ShaderNodeNormalMap')
            nmap.location = (-300, -180)
            nmap.inputs['Strength'].default_value = ns
            nt.links.new(tex.outputs['Color'], nmap.inputs['Color'])
            nt.links.new(nmap.outputs['Normal'], b.inputs['Normal'])
        mats[name] = m
        return m

    mk('Suit_Orange', (0.74, 0.145, 0.014), 0.74, nrm='fabric_normal.png', ns=0.26)
    mk('Suit_Dark', (0.58, 0.115, 0.014), 0.78, nrm='fabric_normal.png', ns=0.22)
    mk('Glove_Orange', (0.72, 0.14, 0.016), 0.74, nrm='fabric_normal.png', ns=0.20)
    mk('Glove_Leather', (0.135, 0.105, 0.078), 0.55, nrm='leather_normal.png', ns=0.22)
    mk('Skin', (0.68, 0.43, 0.30), 0.50)
    mk('Flight_Cap', (0.82, 0.80, 0.74), 0.88, nrm='fabric_normal.png', ns=0.16)
    mk('Eye_Ball', (1.0, 1.0, 1.0), 0.08)
    mk('Eyelid_Skin', (0.48, 0.28, 0.19), 0.54)
    mk('Eyebrow', (0.11, 0.068, 0.038), 0.85, alpha=1.0)
    mk('Helmet_White', (0.89, 0.89, 0.86), 0.22)
    mk('Helmet_Liner', (0.045, 0.048, 0.052), 0.85)
    mk('Helmet_Frame', (0.55, 0.57, 0.59), 0.26, 0.72)
    mk('Visor_Glass', (0.04, 0.05, 0.055), 0.04, 0.0, alpha=0.22)
    mk('Boot_Leather', (0.026, 0.021, 0.017), 0.40, nrm='leather_normal.png', ns=0.30)
    mk('Boot_Strap', (0.018, 0.014, 0.012), 0.5)
    mk('Webbing', (0.36, 0.35, 0.31), 0.90, nrm='fabric_normal.png', ns=0.32)
    mk('Webbing_Dark', (0.20, 0.20, 0.18), 0.90)
    mk('Pack', (0.40, 0.39, 0.32), 0.92, nrm='fabric_normal.png', ns=0.28)
    mk('Metal_Steel', (0.58, 0.60, 0.63), 0.26, 0.92)
    mk('Rubber_Dark', (0.038, 0.040, 0.046), 0.78)
    mk('Red_Accent', (0.62, 0.022, 0.015), 0.42)
    mk('Blue_Accent', (0.05, 0.14, 0.30), 0.52)
    mk('Mirror', (0.86, 0.89, 0.93), 0.08, 1.0)
    mk('Headset', (0.065, 0.060, 0.055), 0.55)
    for name, filename in (('Skin', 'face_diffuse.png'), ('Eyebrow', 'eyebrow.png'),
                           ('Eye_Ball', 'eye_diffuse.png')):
        m = mats[name]
        nt = m.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(os.path.join(TEX_SUIT, filename))
        nt.links.new(tex.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
        if name == 'Eyebrow':
            # darken eyebrow texture slightly so Gagarin's eyebrows read clearly in close-ups
            hsv = nt.nodes.new('ShaderNodeHueSaturation')
            hsv.inputs['Value'].default_value = 0.38
            hsv.inputs['Saturation'].default_value = 1.15
            nt.links.new(tex.outputs['Color'], hsv.inputs['Color'])
            nt.links.new(hsv.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
            nt.links.new(tex.outputs['Alpha'], nt.nodes['Principled BSDF'].inputs['Alpha'])
            m.surface_render_method = 'DITHERED'
    mats['Helmet_White'].node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value = 0.35
    mats['Eye_Ball'].node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value = 1.0
    mats['Eye_Ball'].node_tree.nodes['Principled BSDF'].inputs['Coat Roughness'].default_value = 0.03
    mats['Visor_Glass'].node_tree.nodes['Principled BSDF'].inputs['Coat Weight'].default_value = 1.0
    mats['Visor_Glass'].node_tree.nodes['Principled BSDF'].inputs['Coat Roughness'].default_value = 0.02
    mats['Suit_Orange'].node_tree.nodes['Principled BSDF'].inputs['Sheen Weight'].default_value = 0.16
    return mats


UV_SCALE = {
    'Suit_Orange': 0.055, 'Suit_Dark': 0.055, 'Glove_Orange': 0.05,
    'Glove_Leather': 0.05, 'Boot_Leather': 0.09, 'Boot_Strap': 0.09,
    'Webbing': 0.05, 'Webbing_Dark': 0.05, 'Pack': 0.06,
}


# ------------------------------------------------------------------ builder
class Builder:
    def __init__(self, name, mats):
        self.name = name
        self.mats = mats
        self.bm = bmesh.new()
        self.matnames = []

    def mi(self, mat):
        if mat not in self.matnames:
            self.matnames.append(mat)
        return self.matnames.index(mat)

    def _tag(self, verts, mat, smooth=None):
        fs = set()
        for v in verts:
            for f in v.link_faces:
                fs.add(f)
        i = self.mi(mat)
        for f in fs:
            f.material_index = i
            if smooth == 'all':
                f.smooth = True
            elif smooth == 'sides' and len(f.verts) == 4:
                f.smooth = True
        return fs

    def box(self, center, size, mat, rot=None):
        M = Matrix.Translation(Vector(center))
        if rot:
            M = M @ Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X')
        M = M @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        return self._tag(r['verts'], mat)

    def obox(self, center, axes, sizes, mat):
        u, v, w = (Vector(a).normalized() for a in axes)
        M3 = Matrix(((u.x * sizes[0], v.x * sizes[1], w.x * sizes[2]),
                     (u.y * sizes[0], v.y * sizes[1], w.y * sizes[2]),
                     (u.z * sizes[0], v.z * sizes[1], w.z * sizes[2])))
        M = Matrix.Translation(Vector(center)) @ M3.to_4x4()
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        return self._tag(r['verts'], mat)

    def beam(self, p0, p1, w, mat, h=None):
        a, b = Vector(p0), Vector(p1)
        d = b - a
        L = d.length
        if L < 1e-6:
            return
        if h is None:
            h = w
        M = (Matrix.Translation((a + b) * 0.5) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
             @ Matrix.Diagonal((w, h, L, 1.0)))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        self._tag(r['verts'], mat)

    def cyl(self, p0, p1, r, mat, seg=12, r2=None, caps=True, smooth=True):
        a, b = Vector(p0), Vector(p1)
        d = b - a
        L = d.length
        if L < 1e-6:
            return
        if r2 is None:
            r2 = r
        M = Matrix.Translation((a + b) * 0.5) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        res = bmesh.ops.create_cone(self.bm, cap_ends=caps, cap_tris=False, segments=seg,
                                    radius1=r, radius2=r2, depth=L, matrix=M)
        self._tag(res['verts'], mat, smooth='sides' if smooth else None)

    def sphere(self, center, r, mat, scale=(1, 1, 1), u=16, v=10):
        M = Matrix.Translation(Vector(center)) @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
        res = bmesh.ops.create_uvsphere(self.bm, u_segments=u, v_segments=v, radius=r, matrix=M)
        self._tag(res['verts'], mat, 'all')

    def ring(self, center, rx, ry, tube, mat, seg=28, tseg=8, normal=(0, 0, 1), axis_u=(1, 0, 0),
             y_curve=None):
        """Tube swept around an ellipse in the plane spanned by axis_u and axis_u x normal."""
        c = Vector(center)
        n = Vector(normal).normalized()
        ux = Vector(axis_u)
        ux = (ux - n * ux.dot(n)).normalized()
        uy = n.cross(ux)
        verts_grid = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            p = c + ux * (rx * math.cos(a)) + uy * (ry * math.sin(a))
            radial = (ux * (math.cos(a) / max(rx, 1e-4)) + uy * (math.sin(a) / max(ry, 1e-4))).normalized()
            ring_v = []
            for j in range(tseg):
                b = 2 * math.pi * j / tseg
                v = p + radial * (tube * math.cos(b)) + n * (tube * math.sin(b))
                if y_curve:
                    v.y += y_curve(p.x, p.z, a)
                ring_v.append(self.bm.verts.new(v))
            verts_grid.append(ring_v)
        faces = []
        mi_ = self.mi(mat)
        for i in range(seg):
            for j in range(tseg):
                a = verts_grid[i][j]
                b = verts_grid[(i + 1) % seg][j]
                cc = verts_grid[(i + 1) % seg][(j + 1) % tseg]
                d = verts_grid[i][(j + 1) % tseg]
                f = self.bm.faces.new((a, b, cc, d))
                f.material_index = mi_
                f.smooth = True

    def ribbon(self, pts, normals, width, thick, mat, closed=False):
        pts = [Vector(p) for p in pts]
        nrm = [Vector(n).normalized() for n in normals]
        n = len(pts)
        rows = []
        segs = n if closed else n - 1
        for i in range(n):
            if closed:
                t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            else:
                t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            s = t.cross(nrm[i]).normalized()
            w = width / 2.0
            nd = nrm[i] * (thick / 2.0)
            rows.append([self.bm.verts.new(pts[i] + s * w + nd), self.bm.verts.new(pts[i] - s * w + nd),
                         self.bm.verts.new(pts[i] - s * w - nd), self.bm.verts.new(pts[i] + s * w - nd)])
        mi_ = self.mi(mat)
        for i in range(segs):
            A = rows[i]
            B = rows[(i + 1) % n]
            for k in range(4):
                k2 = (k + 1) % 4
                f = self.bm.faces.new((A[k], B[k], B[k2], A[k2]))
                f.material_index = mi_
                f.smooth = False

    def tube_path(self, pts, r, mat, seg=8, joints=True):
        for a, b in zip(pts, pts[1:]):
            self.cyl(a, b, r, mat, seg)
        if joints:
            for p in pts[1:-1]:
                self.sphere(p, r * 1.02, mat, u=seg, v=max(4, seg // 2))

    def loft(self, rings, mat, seg=24, smooth=True, cap_top=False, cap_bottom=False, center_xy=(0, 0)):
        """rings: list of (z, rx, ry, dy). Elliptical loft around vertical axis."""
        grid = []
        for (z, rx, ry, dy) in rings:
            row = []
            for i in range(seg):
                a = 2 * math.pi * i / seg
                row.append(self.bm.verts.new((center_xy[0] + rx * math.cos(a),
                                              center_xy[1] + dy + ry * math.sin(a), z)))
            grid.append(row)
        mi_ = self.mi(mat)
        for k in range(len(rings) - 1):
            for i in range(seg):
                ni = (i + 1) % seg
                f = self.bm.faces.new((grid[k][i], grid[k][ni], grid[k + 1][ni], grid[k + 1][i]))
                f.material_index = mi_
                f.smooth = smooth
        if cap_top:
            f = self.bm.faces.new(grid[-1])
            f.material_index = mi_
        if cap_bottom:
            f = self.bm.faces.new(list(reversed(grid[0])))
            f.material_index = mi_

    def finish(self, uv=True):
        if uv:
            self.bm.normal_update()
            uv_layer = self.bm.loops.layers.uv.new('UVMap')
            for f in self.bm.faces:
                n = f.normal
                ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
                matname = self.matnames[f.material_index]
                scale = UV_SCALE.get(matname, 0.1)
                for l in f.loops:
                    c = l.vert.co
                    if ax >= ay and ax >= az:
                        u, v = c.y, c.z
                    elif ay >= ax and ay >= az:
                        u, v = c.x, c.z
                    else:
                        u, v = c.x, c.y
                    l[uv_layer].uv = (u / scale, v / scale)
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        obj = bpy.data.objects.new(self.name, me)
        for mn in self.matnames:
            me.materials.append(self.mats[mn])
        bpy.context.scene.collection.objects.link(obj)
        return obj


# ============================================================== base human
def build_body():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module='bl_ext.blender_org.mpfb')
    from bl_ext.blender_org.mpfb.entities.objectproperties import GeneralObjectProperties
    from bl_ext.blender_org.mpfb.services.assetservice import AssetService
    from bl_ext.blender_org.mpfb.services.humanservice import HumanService
    from bl_ext.blender_org.mpfb.services.targetservice import TargetService

    macro = TargetService.get_default_macro_info_dict()
    macro['gender'] = 1.0
    macro['cupsize'] = 0.0
    macro['age'] = 0.25
    macro['height'] = 0.47
    macro['muscle'] = 0.55
    macro['weight'] = 0.50
    human = HumanService.create_human(feet_on_ground=True, scale=0.1, macro_detail_dict=macro)
    groups = {}
    for name in ('body', 'scalp'):
        gi = human.vertex_groups[name].index
        groups[name] = {v.index for v in human.data.vertices
                        if any(g.group == gi and g.weight > 0.1 for g in v.groups)}
    for modifier in human.modifiers:
        modifier.show_viewport = False
        modifier.show_render = False
    bpy.context.view_layer.update()

    def bake(obj, name):
        dg = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
        baked = bpy.data.objects.new(name, mesh)
        baked.matrix_world = obj.matrix_world
        bpy.context.scene.collection.objects.link(baked)
        baked.data.transform(baked.matrix_world)
        baked.matrix_world = Matrix.Identity(4)
        baked.data.update()
        return baked

    baked = bake(human, 'Human')
    for key in human.keys():
        baked[key] = human[key]
    GeneralObjectProperties.set_value('object_type', 'Basemesh', entity_reference=baked)
    bpy.data.objects.remove(human, do_unlink=True)
    for v in baked.data.vertices:
        if v.index not in groups['body'] or v.co.z < 1.20:
            continue
        p = v.co.copy()
        cheek = math.exp(-((p.z - 1.330) / 0.058) ** 2)
        jaw = math.exp(-((p.z - 1.282) / 0.038) ** 2)
        p.x *= 1.0 + 0.055 * cheek + 0.030 * jaw
        # Subtle, natural warm smile (exact mouth height on 1.43m MPFB body is z ~ 1.268)
        if p.y < -0.080:
            ax = abs(p.x)
            mouth_z = math.exp(-((p.z - 1.268) / 0.017) ** 2)
            corner_x = sstep(0.008, 0.025, ax) * (1.0 - sstep(0.030, 0.050, ax))
            sw = mouth_z * corner_x
            p.z += 0.0048 * sw
            p.y += 0.0022 * sw
            p.x += (1.0 if p.x >= 0 else -1.0) * 0.0018 * sw
            # Very subtle cheek lift
            apple = math.exp(-((p.z - 1.298) / 0.018) ** 2) * math.exp(-((ax - 0.034) / 0.018) ** 2)
            p.z += 0.0016 * apple
            p.y -= 0.0010 * apple
        v.co = p
    baked.data.update()
    bpy.context.view_layer.update()

    parts = []
    for subdir, filename, name in (
            ('eyes', 'high-poly/high-poly.mhclo', 'Eyes'),
            ('eyebrows', 'eyebrow003/eyebrow003.mhclo', 'Eyebrows')):
        path = AssetService.find_asset_absolute_path(filename, asset_subdir=subdir)
        if not path:
            raise RuntimeError(f'MPFB asset not found: {filename}')
        asset = HumanService.add_mhclo_asset(
            path, baked, asset_type=subdir, subdiv_levels=0, material_type='NONE', set_up_rigging=False)
        bpy.context.view_layer.update()
        parts.append((name, bake(asset, name)))
        bpy.data.objects.remove(asset, do_unlink=True)
    return baked, parts, groups


def lower_arms(me, orig):
    """Bring the MPFB A-pose arms down to a relaxed stance (weighted rotation
    about the shoulder joints, so the torso/shoulder blend stays smooth)."""
    SH_X, SH_Z = 0.155, 1.135
    ANG = math.radians(25.0)
    for i, v in enumerate(me.vertices):
        sx = 1.0 if orig[i].x >= 0 else -1.0
        ax = abs(orig[i].x)
        w = clamp((ax - 0.100) / 0.130) * clamp((orig[i].z - 0.70) / 0.05)
        if w <= 0:
            continue
        th = sx * ANG * w
        c, s = math.cos(th), math.sin(th)
        px, pz = v.co.x - sx * SH_X, v.co.z - SH_Z
        v.co.x = sx * SH_X + px * c + pz * s
        v.co.z = SH_Z - px * s + pz * c
    me.update()


def box_uv_bm(bm, mats_get_scale):
    bm.normal_update()
    uv = bm.loops.layers.uv.new('UVMap')
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        scale = mats_get_scale(f.material_index)
        for l in f.loops:
            c = l.vert.co
            if ax >= ay and ax >= az:
                u, v = c.y, c.z
            elif ay >= ax and ay >= az:
                u, v = c.x, c.z
            else:
                u, v = c.x, c.y
            l[uv].uv = (u / scale, v / scale)


# ====================================================================== main
def main():
    human, face_parts, groups = build_body()
    mats = make_materials()
    me = human.data
    orig = [v.co.copy() for v in me.vertices]
    body_set = groups['body']
    hand_set = {i for i, co in enumerate(orig) if i in body_set and abs(co.x) > 0.335 and co.z < 0.95}
    foot_set = {i for i, co in enumerate(orig) if i in body_set and co.z < 0.16}
    head_set = {i for i, co in enumerate(orig)
                if (i in body_set or i in groups['scalp']) and co.z > 1.235}
    suit_set = {i for i, co in enumerate(orig)
                if i in body_set and i not in hand_set and i not in foot_set
                and i not in head_set and co.z > 0.295}
    # Clear all MakeHuman vertex groups now that we've extracted body_set/head_set/etc.,
    # so bm.from_mesh(me) never carries stale dvert indices into our joined Cosmonaut rig!
    human.vertex_groups.clear()
    lower_arms(me, orig)
    H = max(v.co.z for v in me.vertices)
    print('BODY H', round(H, 3))

    # hand / elbow landmarks after posing
    hands = {}
    elbows = {}
    for sx in (-1, 1):
        hv = [me.vertices[i].co.copy() for i in hand_set if (me.vertices[i].co.x > 0) == (sx > 0)]
        hc = sum(hv, Vector()) / len(hv)
        S = Vector((sx * 0.155, -0.02, 1.135))
        d = (hc - S).normalized()
        hands[sx] = hc
        elbows[sx] = S + d * ((hc - S).length * 0.48)
    print('hands', {k: tuple(round(x, 3) for x in v) for k, v in hands.items()})
    print('elbows', {k: tuple(round(x, 3) for x in v) for k, v in elbows.items()})

    objs = []
    temp_meshes = []

    # ------------------------------------------------------------- SUIT SHELL
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    kill = [f for f in bm.faces if not all(v.index in suit_set for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.normal_update()
    # inflate along the body normal into a soft, bulky pressure-suit silhouette
    for v in bm.verts:
        z = v.co.z
        bulk = 0.019
        bulk += 0.006 * sstep(0.72, 0.98, z) * (1 - sstep(1.05, 1.22, z))
        if z < 0.45:
            bulk = 0.017
        if z > 1.12:
            bulk = lerp(0.016, 0.011, sstep(1.12, 1.24, z))
        v.co += v.normal * bulk
    bm.normal_update()
    for _ in range(2):
        bmesh.ops.smooth_vert(bm, verts=list(bm.verts), factor=0.45,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    # cloth folds + ribbed soft-joint bellows + bellows at waist/crotch
    for v in bm.verts:
        p = v.co.copy()
        n = v.normal.copy()
        off = 0.0
        # knees: horizontal ribbed bellows
        if abs(p.x) > 0.035 and 0.33 < p.z < 0.50:
            wk = math.exp(-((p.z - 0.415) / 0.058) ** 2)
            off += 0.0068 * math.sin((p.z - 0.415) * 2 * math.pi / 0.030) * wk
        # elbows: ribbed bellows perpendicular to the forearm axis
        for sx in (-1, 1):
            if sx * p.x > 0.12:
                E = elbows[sx]
                d = (hands[sx] - E).normalized()
                s = (p - E).dot(d)
                if abs(s) < 0.085:
                    we = math.cos(math.pi * s / (2 * 0.085)) ** 2
                    off += 0.0058 * math.sin(s * 2 * math.pi / 0.028) * we
        # soft folds around waist, crotch, armpits and ankles
        nmask = 0.42
        nmask += 1.5 * math.exp(-((p.z - 0.79) / 0.09) ** 2)
        nmask += 1.2 * math.exp(-((p.z - 0.64) / 0.085) ** 2) * (1.0 if abs(p.x) < 0.13 else 0.25)
        nmask += 0.9 * math.exp(-((p.z - 0.33) / 0.05) ** 2)
        nz = noise.noise(p * 17.0) * 0.62 + noise.noise(p * 36.0) * 0.38
        off += 0.0125 * nz * nmask
        v.co = p + n * off
    bm.normal_update()
    suit_me = bpy.data.meshes.new('Suit')
    bm.to_mesh(suit_me)
    bm.free()
    suit = bpy.data.objects.new('Suit', suit_me)
    suit_me.materials.append(mats['Suit_Orange'])
    for p in suit_me.polygons:
        p.material_index = 0
        p.use_smooth = True
    # UVs for suit
    bm = bmesh.new(); bm.from_mesh(suit_me)
    box_uv_bm(bm, lambda i: 0.055)
    bm.to_mesh(suit_me); bm.free()
    bpy.context.scene.collection.objects.link(suit)
    objs.append(suit)

    # ---------------------------------------------------------------- GLOVES
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    kill = [f for f in bm.faces if not all(v.index in hand_set for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.0035
    bmesh.ops.smooth_vert(bm, verts=list(bm.verts), factor=0.25,
                          use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    for f in bm.faces:
        f.material_index = 1          # dark leather flying gloves
        f.smooth = True
    box_uv_bm(bm, lambda i: 0.05)
    gl_me = bpy.data.meshes.new('Gloves')
    bm.to_mesh(gl_me); bm.free()
    gl_me.materials.append(mats['Glove_Orange']); gl_me.materials.append(mats['Glove_Leather'])
    gloves = bpy.data.objects.new('Gloves', gl_me)
    bpy.context.scene.collection.objects.link(gloves)
    objs.append(gloves)

    # ----------------------------------------------------------- HEAD / FACE
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    kill = [f for f in bm.faces if not all(v.index in head_set for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.normal_update()
    face_me = bpy.data.meshes.new('Face')
    bm.to_mesh(face_me); bm.free()
    face_me.materials.append(mats['Skin'])
    for p in face_me.polygons:
        p.material_index = 0
        p.use_smooth = True
    face = bpy.data.objects.new('Face', face_me)
    bpy.context.scene.collection.objects.link(face)
    objs.append(face)

    # snug cloth shlemofon (white flight cap) over scalp/forehead/cheeks with smooth hem
    bm_cap = bmesh.new(); bm_cap.from_mesh(me); bm_cap.verts.ensure_lookup_table()
    kill_cap = [f for f in bm_cap.faces if not all(v.index in head_set for v in f.verts)]
    bmesh.ops.delete(bm_cap, geom=kill_cap, context='FACES')
    bm_cap.normal_update()
    # remove front face oval cleanly (open down through chin, framing forehead & cheeks)
    kill_front = []
    for f in bm_cap.faces:
        c = f.calc_center_median()
        if c.y < -0.036:
            ex = c.x / 0.062
            ez = (c.z - 1.312) / 0.086
            if ex * ex + ez * ez < 1.0 or (c.z < 1.295 and abs(c.x) < 0.056 and c.y < -0.052):
                kill_front.append(f)
    bmesh.ops.delete(bm_cap, geom=kill_front, context='FACES')
    bm_cap.normal_update()
    for v in bm_cap.verts:
        v.co += v.normal * 0.0038
    bmesh.ops.smooth_vert(bm_cap, verts=list(bm_cap.verts), factor=0.4,
                          use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm_cap.normal_update()
    for f in bm_cap.faces:
        f.smooth = True
    box_uv_bm(bm_cap, lambda i: 0.055)
    cap_me = bpy.data.meshes.new('FlightCap')
    bm_cap.to_mesh(cap_me); bm_cap.free()
    cap_me.materials.append(mats['Flight_Cap'])
    for p in cap_me.polygons:
        p.material_index = 0; p.use_smooth = True
    flight_cap = bpy.data.objects.new('FlightCap', cap_me)
    bpy.context.scene.collection.objects.link(flight_cap)
    objs.append(flight_cap)

    # anatomical UV-mapped eyeballs + upper eyelid blink shells (replace solid-white MPFB eyes)
    eye_part = dict(face_parts)['Eyes']
    eye_centers = {}
    for sx, side in ((1, 'L'), (-1, 'R')):
        points = [v.co for v in eye_part.data.vertices if (v.co.x > 0) == (sx > 0)]
        cx = (min(p.x for p in points) + max(p.x for p in points)) * 0.5
        cy = (min(p.y for p in points) + max(p.y for p in points)) * 0.5
        cz = (min(p.z for p in points) + max(p.z for p in points)) * 0.5
        eye_centers[side] = Vector((cx, cy, cz))

        # eyeball sphere with front-projected realistic iris/pupil/sclera UV
        bm_e = bmesh.new()
        r_eye = 0.0132
        res_e = bmesh.ops.create_uvsphere(bm_e, u_segments=32, v_segments=20, radius=r_eye,
                                          matrix=Matrix.Translation((cx, cy - 0.0004, cz)))
        uv_e = bm_e.loops.layers.uv.new('UVMap')
        ec = Vector((cx, cy - 0.0004, cz))
        for f in bm_e.faces:
            f.smooth = True
            for l in f.loops:
                d = (l.vert.co - ec).normalized()
                fwd = clamp(-d.y, -1.0, 1.0)
                theta = math.acos(fwd)
                rad = min(0.98, theta / (math.pi * 0.5))
                rxz = math.hypot(d.x, d.z)
                if rxz > 1e-6:
                    u = 0.5 + 0.5 * rad * (d.x / rxz)
                    v = 0.5 + 0.5 * rad * (d.z / rxz)
                else:
                    u, v = 0.5, 0.5
                l[uv_e].uv = (u, v)
        e_me = bpy.data.meshes.new(f'Eye_{side}')
        bm_e.to_mesh(e_me); bm_e.free()
        e_me.materials.append(mats['Eye_Ball'])
        e_obj = bpy.data.objects.new(f'Eye_{side}', e_me)
        bpy.context.scene.collection.objects.link(e_obj)
        vg_e = e_obj.vertex_groups.new(name=f'Eye.{side}')
        vg_e.add(list(range(len(e_me.vertices))), 1.0, 'REPLACE')
        objs.append(e_obj)

        # thin upper eyelid blink shell (rests tucked up inside upper socket; rotates down to blink)
        bm_lid = bmesh.new()
        r_lid = 0.0138
        # hemisphere dome covering top-front quadrant, tucked up when open (z > 0.25*r_lid)
        n_phi, n_th = 20, 8
        lid_grid = []
        for it in range(n_th + 1):
            # elevation from 22 deg to 88 deg above horizontal
            el = math.radians(22.0 + (88.0 - 22.0) * it / n_th)
            row = []
            for ip in range(n_phi + 1):
                az = math.radians(-78.0 + 156.0 * ip / n_phi)
                lx = r_lid * math.cos(el) * math.sin(az)
                ly = -r_lid * math.cos(el) * math.cos(az)
                lz = r_lid * math.sin(el)
                row.append(bm_lid.verts.new((cx + lx, cy - 0.0004 + ly, cz + lz)))
            lid_grid.append(row)
        for it in range(n_th):
            for ip in range(n_phi):
                f = bm_lid.faces.new((lid_grid[it][ip], lid_grid[it][ip + 1],
                                      lid_grid[it + 1][ip + 1], lid_grid[it + 1][ip]))
                f.smooth = True
        lid_me = bpy.data.meshes.new(f'Eyelid_{side}')
        bm_lid.to_mesh(lid_me); bm_lid.free()
        lid_me.materials.append(mats['Eyelid_Skin'])
        lid_obj = bpy.data.objects.new(f'Eyelid_{side}', lid_me)
        bpy.context.scene.collection.objects.link(lid_obj)
        vg_l = lid_obj.vertex_groups.new(name=f'Eyelid.{side}')
        vg_l.add(list(range(len(lid_me.vertices))), 1.0, 'REPLACE')
        objs.append(lid_obj)

    # remove solid-white MPFB Eyes object; keep only Eyebrows
    for name, part in face_parts:
        if name == 'Eyes':
            bpy.data.objects.remove(part, do_unlink=True)
            continue
        part.data.materials.clear()
        part.data.materials.append(mats['Eyebrow'])
        for p in part.data.polygons:
            p.use_smooth = False
        objs.append(part)

    # ----------------------------------------------------------------- BOOTS
    leg_centers = {}
    for sx in (-1, 1):
        lv = [me.vertices[i].co for i in suit_set if 0.18 < me.vertices[i].co.z < 0.32
              and (me.vertices[i].co.x > 0) == (sx > 0)]
        leg_centers[sx] = Vector((sum(v.x for v in lv) / len(lv), sum(v.y for v in lv) / len(lv), 0.0))
    # boot foot shells from the body's own feet
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    kill = [f for f in bm.faces if not all(v.index in foot_set for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.010
    for _ in range(2):
        bmesh.ops.smooth_vert(bm, verts=list(bm.verts), factor=0.4,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    for v in bm.verts:
        v.co.z = 0.036 + max(0.0, v.co.z) * 0.93
    bm.normal_update()
    for f in bm.faces:
        f.smooth = True
    box_uv_bm(bm, lambda i: 0.09)
    foot_me = bpy.data.meshes.new('BootFeet')
    bm.to_mesh(foot_me); bm.free()
    foot_me.materials.append(mats['Boot_Leather'])
    for p in foot_me.polygons:
        p.material_index = 0; p.use_smooth = True
    feet = bpy.data.objects.new('BootFeet', foot_me)
    bpy.context.scene.collection.objects.link(feet)
    objs.append(feet)

    bt = Builder('Boots', mats)
    for sx in (-1, 1):
        lc = leg_centers[sx]
        # tall calf-high leather shaft lofted around the leg centre
        rings = [
            (0.036, 0.066, 0.084, -0.010), (0.075, 0.064, 0.081, -0.006),
            (0.110, 0.064, 0.076, -0.002), (0.150, 0.070, 0.080, 0.0),
            (0.205, 0.079, 0.088, 0.0), (0.265, 0.086, 0.092, 0.0),
            (0.320, 0.089, 0.094, 0.0), (0.362, 0.094, 0.099, 0.0),
            (0.376, 0.090, 0.095, 0.0), (0.378, 0.072, 0.077, 0.0),
        ]
        bt.loft(rings, 'Boot_Leather', seg=22, smooth=True, center_xy=(lc.x, lc.y + 0.0))
        # two ankle/calf straps + buckles
        for zz, rr in ((0.155, 0.0715), (0.295, 0.0925)):
            bt.loft([(zz - 0.016, rr, rr + 0.008, 0.0), (zz + 0.016, rr, rr + 0.008, 0.0)],
                    'Boot_Strap', seg=22, smooth=True, center_xy=(lc.x, lc.y))
            bx = lc.x + sx * (rr + 0.004)
            bt.box((bx, lc.y - 0.028, zz), (0.016, 0.036, 0.040), 'Metal_Steel')
        # sole + heel
        bt.box((lc.x, lc.y - 0.072, 0.018), (0.112, 0.285, 0.036), 'Boot_Strap')
        bt.box((lc.x, lc.y - 0.13, 0.040), (0.104, 0.11, 0.026), 'Boot_Strap')   # toe welt
        bt.box((lc.x, lc.y + 0.022, 0.014), (0.100, 0.086, 0.028), 'Boot_Strap')  # heel block
        # side seam piping
        bt.tube_path([(lc.x + sx * 0.088, lc.y - 0.022, 0.09), (lc.x + sx * 0.092, lc.y - 0.02, 0.25),
                      (lc.x + sx * 0.094, lc.y - 0.015, 0.36)], 0.006, 'Boot_Strap', seg=6)

    # ---------------------------------------------------------------- HELMET
    # Authentic Zvezda SK-1 helmet (matching reference photos):
    # A snug spherical dome with a deep, wide "watermelon-slice" front cutout
    # extending almost to the full outer width of the sphere (~±73 deg longitude),
    # bordered by a riveted brushed-aluminum brow/face bezel, dark rubber seal,
    # slim white neck ring with front pressure valve & oxygen hose elbow, and
    # bold arched red "СССР" lettering on the crown above the brow.
    HC = Vector((0.0, -0.042, 1.340))
    HA, HB, HCZ = 0.138, 0.150, 0.156        # snug spherical/ellipsoidal dome radii
    HINGE_Y, HINGE_Z = HC.y, HC.z            # internal visor hinge axis inside helmet dome

    def cutout_dir(a, scale=1.0):
        """Unit direction on the helmet sphere for the wide watermelon-slice cutout boundary.
        lon=0 is front (-Y), lon=±pi/2 are left/right (±X), lat=+pi/2 is crown (+Z)."""
        c, s = math.cos(a), math.sin(a)
        # Wide spherical lune / watermelon-slice wedge: ±73 deg wide, +32 deg brow to -40 deg chin
        lon = clamp(1.27 * scale * c, -1.48, 1.48)
        lat = clamp((-0.05 + 0.62 * s - 0.06 * s * s) * scale, -1.15, 1.15)
        cl = math.cos(lat)
        return Vector((cl * math.sin(lon), -cl * math.cos(lon), math.sin(lat))).normalized()

    def ellip_pt(d, scale=1.0):
        return Vector((HC.x + HA * scale * d.x,
                       HC.y + HB * scale * d.y,
                       HC.z + HCZ * scale * d.z))

    def shell_pt_from_cutout(a, u, scale=1.0):
        """Parametric point on the helmet dome: u=0 is the exact watermelon-slice cutout rim,
        u=1 is the back pole (+Y). Smoothly tucks at the very bottom into the neck collar."""
        d0 = cutout_dir(a, 1.0)
        d1 = Vector((0.0, 1.0, 0.0))
        # Spherical linear interpolation (slerp) from cutout rim d0 to back pole d1
        dot = clamp(d0.dot(d1), -0.999, 0.999)
        om = math.acos(dot)
        if om < 1e-4:
            d = d0
        else:
            s0 = math.sin((1.0 - u) * om) / math.sin(om)
            s1 = math.sin(u * om) / math.sin(om)
            d = (d0 * s0 + d1 * s1).normalized()
        p = ellip_pt(d, scale)
        if p.z < 1.215:
            p.z = 1.215 - (1.215 - p.z) * 0.25
        return p

    hl = Builder('Helmet', mats)
    seg_a = 64
    rings_s = 22
    mi_w = hl.mi('Helmet_White')
    mi_in = hl.mi('Helmet_Liner')
    mi_rub = hl.mi('Rubber_Dark')
    mi_f = hl.mi('Helmet_Frame')

    # Outer white spherical shell with wide watermelon-slice cutout
    out_grid = []
    for iu in range(rings_s + 1):
        u = iu / rings_s
        row = [hl.bm.verts.new(shell_pt_from_cutout(2 * math.pi * ia / seg_a, u, 1.0))
               for ia in range(seg_a)]
        out_grid.append(row)
    back_out = hl.bm.verts.new(Vector((HC.x, HC.y + HB, HC.z)))
    for iu in range(rings_s):
        for ia in range(seg_a):
            nia = (ia + 1) % seg_a
            f = hl.bm.faces.new((out_grid[iu][ia], out_grid[iu][nia],
                                 out_grid[iu + 1][nia], out_grid[iu + 1][ia]))
            f.material_index = mi_w; f.smooth = True
    for ia in range(seg_a):
        nia = (ia + 1) % seg_a
        f = hl.bm.faces.new((out_grid[-1][ia], out_grid[-1][nia], back_out))
        f.material_index = mi_w; f.smooth = True

    # Dark inner helmet cavity liner (offset inward to leave internal visor pocket)
    in_grid = []
    for iu in range(rings_s + 1):
        u = iu / rings_s
        row = [hl.bm.verts.new(shell_pt_from_cutout(2 * math.pi * ia / seg_a, u, 0.895))
               for ia in range(seg_a)]
        in_grid.append(row)
    back_in = hl.bm.verts.new(Vector((HC.x, HC.y + HB * 0.895, HC.z)))
    for iu in range(rings_s):
        for ia in range(seg_a):
            nia = (ia + 1) % seg_a
            f = hl.bm.faces.new((in_grid[iu][ia], in_grid[iu + 1][ia],
                                 in_grid[iu + 1][nia], in_grid[iu][nia]))
            f.material_index = mi_in; f.smooth = True
    for ia in range(seg_a):
        nia = (ia + 1) % seg_a
        f = hl.bm.faces.new((in_grid[-1][ia], back_in, in_grid[-1][nia]))
        f.material_index = mi_in; f.smooth = True

    # Bridge cutout rim cleanly with dark recessed rubber seal
    for ia in range(seg_a):
        nia = (ia + 1) % seg_a
        f = hl.bm.faces.new((out_grid[0][ia], in_grid[0][ia], in_grid[0][nia], out_grid[0][nia]))
        f.material_index = mi_rub; f.smooth = True

    # Iconic SK-1 riveted metallic bezel strip & rubber gasket hugging the watermelon-slice cutout
    def add_cutout_strip(profiles, mat_i):
        """profiles: list of (cutout_scale, radial_shell_scale)."""
        grid = []
        for csc, rsc in profiles:
            row = []
            for ia in range(seg_a):
                a = 2 * math.pi * ia / seg_a
                d = cutout_dir(a, csc)
                row.append(hl.bm.verts.new(ellip_pt(d, rsc)))
            grid.append(row)
        for k in range(len(profiles) - 1):
            for ia in range(seg_a):
                nia = (ia + 1) % seg_a
                f = hl.bm.faces.new((grid[k][ia], grid[k + 1][ia],
                                     grid[k + 1][nia], grid[k][nia]))
                f.material_index = mat_i; f.smooth = True

    # Recessed dark rubber visor gasket right inside the rim
    add_cutout_strip([(0.92, 0.935), (0.95, 0.985), (0.985, 0.998)], mi_rub)
    # Brushed-aluminum riveted metallic bezel band along the cutout edge (like Photo 1)
    add_cutout_strip([(0.965, 0.996), (0.992, 1.016), (1.028, 1.016), (1.042, 0.998)], mi_f)
    # 18 distinct dark-ringed rivets along the metallic bezel
    for i in range(18):
        a = 2 * math.pi * i / 18
        d = cutout_dir(a, 1.008)
        hl.sphere(ellip_pt(d, 1.020), 0.0028, 'Rubber_Dark', u=8, v=6)
        hl.sphere(ellip_pt(d, 1.022), 0.0017, 'Metal_Steel', u=8, v=6)

    # Slimmer, snug white neck collar + metallic locking ring right under chin (like Photo 1 & 2)
    hl.loft([(1.158, 0.104, 0.112, 0.0), (1.174, 0.112, 0.120, 0.0), (1.198, 0.116, 0.124, 0.0),
             (1.220, 0.114, 0.122, 0.0), (1.234, 0.108, 0.116, 0.0)],
            'Helmet_White', seg=36, smooth=True, center_xy=(0.0, -0.036))
    hl.ring((0.0, -0.036, 1.156), 0.106, 0.114, 0.009, 'Rubber_Dark', seg=36, tseg=8)
    hl.ring((0.0, -0.036, 1.168), 0.111, 0.119, 0.0045, 'Helmet_Frame', seg=36, tseg=8)

    # Iconic front collar pressure-relief valve (black surround + metallic conical dial)
    hl.cyl((0.016, -0.142, 1.190), (0.016, -0.170, 1.186), 0.028, 'Rubber_Dark', 24)
    hl.cyl((0.016, -0.170, 1.186), (0.016, -0.180, 1.184), 0.020, 'Metal_Steel', 24, r2=0.014)
    # Right-collar (viewer's left) oxygen hose elbow + short corrugated hose
    hl.cyl((-0.068, -0.128, 1.196), (-0.086, -0.152, 1.192), 0.015, 'Metal_Steel', 16)
    hl.sphere((-0.086, -0.152, 1.192), 0.015, 'Metal_Steel', u=12, v=8)
    hl.tube_path([(-0.086, -0.152, 1.192), (-0.090, -0.158, 1.145),
                  (-0.088, -0.150, 1.075), (-0.084, -0.140, 1.015)],
                 0.013, 'Rubber_Dark', seg=10)

    # Subtle flush side pivot button on outer shell (hinge mechanism is internal, like Photo 1)
    for sx in (-1, 1):
        hl.cyl((sx * 0.134, HC.y - 0.012, HC.z - 0.010),
               (sx * 0.141, HC.y - 0.012, HC.z - 0.010), 0.0085, 'Helmet_White', 16)
        hl.cyl((sx * 0.141, HC.y - 0.012, HC.z - 0.010),
               (sx * 0.1425, HC.y - 0.012, HC.z - 0.010), 0.0045, 'Helmet_Frame', 14)

    # Separate internal sliding curved visor (glides cleanly inside the helmet shell pocket
    # between outer dome 1.00 and inner liner 0.895; weighted 100% to Visor bone)
    vb = Builder('VisorAssembly', mats)
    vs = 0.955
    rings_v = 8
    vgrid = []
    mi_v = vb.mi('Visor_Glass')
    d_center = Vector((0.0, -1.0, -0.05)).normalized()
    center_v = vb.bm.verts.new(ellip_pt(d_center, vs))
    for iu in range(1, rings_v + 1):
        uu = iu / rings_v
        row = []
        for ia in range(seg_a):
            a = 2 * math.pi * ia / seg_a
            d_rim = cutout_dir(a, 0.985)
            dot = clamp(d_center.dot(d_rim), -0.999, 0.999)
            om = math.acos(dot)
            if om < 1e-4:
                d = d_center
            else:
                d = (d_center * math.sin((1.0 - uu) * om) + d_rim * math.sin(uu * om)) / math.sin(om)
                d.normalize()
            row.append(vb.bm.verts.new(ellip_pt(d, vs)))
        vgrid.append(row)
    for ia in range(seg_a):
        f = vb.bm.faces.new((center_v, vgrid[0][ia], vgrid[0][(ia + 1) % seg_a]))
        f.material_index = mi_v; f.smooth = True
    for iu in range(rings_v - 1):
        for ia in range(seg_a):
            nia = (ia + 1) % seg_a
            f = vb.bm.faces.new((vgrid[iu][ia], vgrid[iu + 1][ia],
                                 vgrid[iu + 1][nia], vgrid[iu][nia]))
            f.material_index = mi_v; f.smooth = True
    # Slim internal sealing rim along the visor edge (visible as it slides down from brow)
    mi_vf = vb.mi('Helmet_Frame')
    tseg = 8; tr = 0.0032
    fgrid = []
    for ia in range(seg_a):
        a = 2 * math.pi * ia / seg_a
        d_rim = cutout_dir(a, 0.985)
        p = ellip_pt(d_rim, vs)
        d_next = cutout_dir(a + 0.05, 0.985)
        tang = (ellip_pt(d_next, vs) - p).normalized()
        outn = Vector((d_rim.x / HA, d_rim.y / HB, d_rim.z / HCZ)).normalized()
        rad = tang.cross(outn).normalized()
        row = []
        for j in range(tseg):
            b = 2 * math.pi * j / tseg
            row.append(vb.bm.verts.new(p + rad * (tr * math.cos(b)) + outn * (tr * math.sin(b))))
        fgrid.append(row)
    for ia in range(seg_a):
        nia = (ia + 1) % seg_a
        for j in range(tseg):
            nj = (j + 1) % tseg
            f = vb.bm.faces.new((fgrid[ia][j], fgrid[nia][j], fgrid[nia][nj], fgrid[ia][nj]))
            f.material_index = mi_vf; f.smooth = True
    visor_obj = vb.finish(uv=False)
    vg_v = visor_obj.vertex_groups.new(name='Visor')
    vg_v.add(list(range(len(visor_obj.data.vertices))), 1.0, 'REPLACE')
    objs.append(visor_obj)

    # Bold arched red "СССР" hand-painted on the forehead dome above the wide cutout
    cu = bpy.data.curves.new('CCCPCurve', 'FONT')
    cu.body = 'СССР'
    cu.font = bpy.data.fonts.load(FONT)
    cu.size = 0.088
    cu.space_character = 1.08
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.extrude = 0.0006
    txt = bpy.data.objects.new('CCCPText', cu)
    bpy.context.scene.collection.objects.link(txt)
    txt.rotation_euler = (math.pi / 2, 0.0, 0.0)
    bpy.context.view_layer.update()
    txt_mw = txt.matrix_world.copy()
    dg = bpy.context.evaluated_depsgraph_get()
    tme = bpy.data.meshes.new_from_object(txt.evaluated_get(dg))
    tme.transform(txt_mw)
    bpy.data.objects.remove(txt, do_unlink=True)
    # wrap lettering smoothly across the white forehead dome right above the brow bezel
    phi0 = 0.90
    for v in tme.vertices:
        tx, tz = v.co.x, v.co.z * 0.94
        th = tx / (HA * 1.02)
        ph = phi0 + tz / HCZ - 0.08 * (tx / HA) ** 2
        v.co.x = HC.x + (HA + 0.0020) * math.cos(ph) * math.sin(th)
        v.co.y = HC.y - (HB + 0.0020) * math.cos(ph) * math.cos(th)
        v.co.z = HC.z + (HCZ + 0.0020) * math.sin(ph)
    txt_me = tme
    txt_me.materials.append(mats['Red_Accent'])
    cccp = bpy.data.objects.new('CCCP', txt_me)
    bpy.context.scene.collection.objects.link(cccp)
    objs.append(cccp)

    # Inner headset ear cups and twin symmetric microphone booms (matching both reference photos)
    hs = Builder('FaceGear', mats)
    for sx in (-1, 1):
        hs.cyl((sx * 0.078, -0.046, 1.332), (sx * 0.098, -0.046, 1.332), 0.028, 'Headset', 20)
        hs.cyl((sx * 0.096, -0.046, 1.332), (sx * 0.102, -0.046, 1.332), 0.022, 'Rubber_Dark', 18)
        hs.tube_path([(sx * 0.084, -0.070, 1.294),
                      (sx * 0.064, -0.112, 1.278),
                      (sx * 0.032, -0.128, 1.276)],
                     0.0034, 'Metal_Steel', seg=8)
        hs.cyl((sx * 0.032, -0.128, 1.276), (sx * 0.025, -0.133, 1.276), 0.010, 'Rubber_Dark', 16)
        hs.cyl((sx * 0.025, -0.133, 1.276), (sx * 0.023, -0.134, 1.276), 0.0078, 'Headset', 16)

    # -------------------------------------------------------------- GEAR BODY
    gb = Builder('Gear', mats)
    # torso measurements from the posed body (plus suit bulk)
    def zband(z0, z1, side=None):
        return [me.vertices[i].co for i in suit_set if z0 <= me.vertices[i].co.z < z1
                and (side is None or ((me.vertices[i].co.x > 0) == (side > 0)))]

    def front_y(x, z, off=0.033):
        pts = [p for p in zband(z - 0.05, z + 0.05) if abs(p.x - x) < 0.06]
        if not pts:
            pts = zband(z - 0.07, z + 0.07)
        return min(p.y for p in pts) - off

    def back_y(x, z, off=0.033):
        pts = [p for p in zband(z - 0.05, z + 0.05) if abs(p.x - x) < 0.06]
        if not pts:
            pts = zband(z - 0.07, z + 0.07)
        return max(p.y for p in pts) + off

    wb = [p for p in zband(0.775, 0.815) if abs(p.x) < 0.160]
    wx = max(abs(p.x) for p in wb) + 0.040
    wy_min, wy_max = min(p.y for p in wb), max(p.y for p in wb)
    wcy = (wy_min + wy_max) / 2
    wry = (wy_max - wy_min) / 2 + 0.036
    # shoulder straps + back pack + waist belt
    for sx in (-1, 1):
        pts = [
            (sx * 0.062, front_y(0.062, 0.80) - 0.004, 0.805),
            (sx * 0.074, front_y(0.074, 0.90) - 0.004, 0.900),
            (sx * 0.084, front_y(0.084, 1.02) - 0.004, 1.020),
            (sx * 0.090, front_y(0.090, 1.095) - 0.004, 1.095),
            (sx * 0.092, -0.085, 1.148),
            (sx * 0.092, -0.015, 1.178),
            (sx * 0.088, back_y(0.088, 1.135) + 0.004, 1.135),
            (sx * 0.080, back_y(0.080, 1.03) + 0.004, 1.030),
            (sx * 0.068, back_y(0.068, 0.89) + 0.004, 0.890),
            (sx * 0.060, back_y(0.060, 0.80) + 0.004, 0.804),
        ]
        nrms = [(0, -1, 0.05), (0, -1, 0.05), (0, -1, 0.05), (0, -0.9, 0.2),
                (0, -0.5, 0.85), (0, 0.05, 1.0), (0, 0.7, 0.65), (0, 1, 0.15),
                (0, 1, 0.05), (0, 1, 0.05)]
        gb.ribbon(pts, nrms, 0.046, 0.010, 'Webbing')
    # waist belt
    pts = []; nrms = []
    N = 32
    for i in range(N):
        a = 2 * math.pi * i / N
        pts.append((wx * math.cos(a), wcy + wry * math.sin(a), 0.795))
        nrms.append((math.cos(a) / wx, math.sin(a) / wry, 0.0))
    gb.ribbon(pts, nrms, 0.052, 0.011, 'Webbing', closed=True)
    # thigh loops
    for sx in (-1, 1):
        tv = zband(0.485, 0.525, sx)
        tcx = sum(p.x for p in tv) / len(tv)
        tcy = sum(p.y for p in tv) / len(tv)
        trx = (max(p.x for p in tv) - min(p.x for p in tv)) / 2 + 0.030
        try_ = (max(p.y for p in tv) - min(p.y for p in tv)) / 2 + 0.032
        pts = []; nrms = []
        for i in range(24):
            a = 2 * math.pi * i / 24
            pts.append((tcx + trx * math.cos(a), tcy + try_ * math.sin(a), 0.508 - 0.010 * math.cos(a)))
            nrms.append((math.cos(a) / trx, math.sin(a) / try_, 0.0))
        gb.ribbon(pts, nrms, 0.040, 0.010, 'Webbing', closed=True)
        # leg-loop buckles + short vertical connector strap up to the belt
        gb.box((tcx + sx * (trx - 0.006), tcy - try_ * 0.55, 0.508), (0.030, 0.040, 0.050), 'Metal_Steel')
        gb.ribbon([(tcx + sx * (trx - 0.02), tcy - try_ * 0.45, 0.52),
                   (sx * 0.112, front_y(0.112, 0.66) + 0.01, 0.66),
                   (sx * 0.118, front_y(0.118, 0.78), 0.782)],
                  [(sx * 0.4, -1, 0)] * 3, 0.030, 0.008, 'Webbing')
    # chest cross strap
    xs = [-0.078, -0.05, -0.02, 0.02, 0.05, 0.078]
    pts = [(x, front_y(x, 0.985, 0.037), 0.985) for x in xs]
    gb.ribbon(pts, [(0, -1, 0.08)] * len(xs), 0.040, 0.010, 'Webbing')
    # metal buckles / adjusters
    for sx in (-1, 1):
        gb.box((sx * 0.080, front_y(0.080, 1.035, 0.045), 1.035), (0.044, 0.014, 0.050), 'Metal_Steel')
        gb.box((sx * 0.070, front_y(0.070, 0.88, 0.042), 0.88), (0.036, 0.012, 0.034), 'Metal_Steel')
    gb.box((0.0, wcy - wry - 0.006, 0.795), (0.060, 0.018, 0.056), 'Metal_Steel')
    gb.box((0.0, wcy - wry - 0.014, 0.795), (0.032, 0.008, 0.030), 'Webbing_Dark')

    # soft parachute pack on the back with riser straps and label
    pb_y = back_y(0, 0.94, 0.0) + 0.050
    gb.box((0.0, pb_y, 0.950), (0.225, 0.085, 0.265), 'Pack')
    gb.box((0.0, pb_y + 0.046, 0.985), (0.190, 0.022, 0.120), 'Pack')       # flap
    for sx in (-1, 1):
        gb.ribbon([(sx * 0.072, pb_y - 0.047, 1.078), (sx * 0.072, pb_y - 0.050, 0.99),
                   (sx * 0.072, pb_y - 0.047, 0.835)],
                  [(0, -1, 0)] * 3, 0.036, 0.010, 'Webbing_Dark')
        # risers arcing from the pack top to the shoulder harness
        gb.tube_path([(sx * 0.055, pb_y - 0.02, 1.085), (sx * 0.075, pb_y - 0.035, 1.15),
                      (sx * 0.090, -0.005, 1.175)], 0.009, 'Webbing_Dark', seg=6)
    gb.box((0.0, pb_y - 0.049, 0.925), (0.075, 0.006, 0.045), 'Webbing')     # stencilled label

    # circular chest ventilator with a silver three-spoke valve and twin hoses
    cy_ = front_y(0.0, 0.955, 0.026)
    gb.cyl((0.0, cy_, 0.955), (0.0, cy_ - 0.040, 0.955), 0.047, 'Rubber_Dark', 28)
    gb.cyl((0.0, cy_ - 0.040, 0.955), (0.0, cy_ - 0.047, 0.955), 0.037, 'Metal_Steel', 28)
    gb.cyl((0.0, cy_ - 0.047, 0.955), (0.0, cy_ - 0.051, 0.955), 0.014, 'Helmet_Frame', 20)
    for i in range(3):
        a = 2 * math.pi * i / 3
        p0 = (0.010 * math.cos(a), cy_ - 0.052, 0.955 + 0.010 * math.sin(a))
        p1 = (0.031 * math.cos(a), cy_ - 0.052, 0.955 + 0.031 * math.sin(a))
        gb.beam(p0, p1, 0.009, 'Helmet_White', h=0.005)
    port_pts = {}
    for sx, matp in ((1, 'Red_Accent'), (-1, 'Blue_Accent')):
        p0 = Vector((sx * 0.052, cy_ - 0.005, 0.934))
        p1 = p0 + Vector((sx * 0.010, -0.026, -0.008))
        gb.cyl(p0, p1, 0.015, matp, 14)
        gb.cyl(p1, p1 + Vector((0, -0.010, -0.003)), 0.011, 'Metal_Steel', 12)
        port_pts[sx] = p1 + Vector((0, -0.012, -0.004))
    for sx, matp in ((1, 'Rubber_Dark'), (-1, 'Rubber_Dark')):
        p0 = port_pts[sx]
        hpts = [tuple(p0),
                (sx * 0.052, p0.y - 0.024, 0.905),
                (sx * 0.088, p0.y + 0.004, 0.855),
                (sx * 0.112, p0.y + 0.040, 0.810),
                (sx * 0.120, 0.015, 0.800)]
        gb.tube_path(hpts, 0.0145, 'Rubber_Dark', seg=8)
    # pressure gauge on the chest strap (small dial)
    gb.cyl((-0.042, cy_ - 0.012, 0.985), (-0.042, cy_ - 0.026, 0.985), 0.024, 'Metal_Steel', 16)
    gb.cyl((-0.042, cy_ - 0.026, 0.985), (-0.042, cy_ - 0.030, 0.985), 0.019, 'Helmet_White', 16)

    # forearm mirror on the right sleeve (as on Gagarin's SK-1)
    sx = 1
    E = elbows[sx]; d = (hands[sx] - E).normalized()
    front = Vector((0, -1, 0))
    fn = (front - d * front.dot(d)).normalized()
    side = d.cross(fn).normalized()
    mp = E + d * 0.075 + fn * 0.060
    gb.obox(mp + fn * 0.004, (side, fn, d), (0.046, 0.008, 0.064), 'Webbing_Dark')
    gb.obox(mp + fn * 0.010, (side, fn, d), (0.040, 0.006, 0.058), 'Mirror')
    # gauntlet cuffs, wrist bearings and glove seams bridging sleeve to glove
    for sx in (-1, 1):
        E = elbows[sx]; d = (hands[sx] - E).normalized()
        wp = hands[sx] - d * 0.082
        n1 = Vector((0, 1, 0)) - d * d.y
        if n1.length < 1e-4:
            n1 = Vector((1, 0, 0))
        n1.normalize()
        gb.cyl(tuple(wp - d * 0.070), tuple(wp + d * 0.012), 0.054, 'Glove_Orange', 18,
               r2=0.044, caps=True)
        gb.ring(tuple(wp - d * 0.060), 0.052, 0.052, 0.008, 'Metal_Steel', seg=22, tseg=8,
                normal=tuple(d), axis_u=tuple(n1))
        gb.ring(tuple(wp - d * 0.024), 0.049, 0.049, 0.007, 'Glove_Orange', seg=22, tseg=8,
                normal=tuple(d), axis_u=tuple(n1))

    # covered front zipper (stops cleanly below the neck collar) and stitched thigh pockets
    zip_pts = [(0.0, front_y(0.0, z, 0.030) - 0.003, z) for z in (0.82, 0.94, 1.05, 1.135)]
    gb.tube_path(zip_pts, 0.004, 'Rubber_Dark', seg=6)
    gb.box((0.009, front_y(0.009, 1.11, 0.036), 1.11), (0.012, 0.008, 0.027), 'Metal_Steel')
    for sx in (-1, 1):
        py = front_y(sx * 0.102, 0.585, 0.026)
        gb.box((sx * 0.102, py, 0.585), (0.098, 0.010, 0.130), 'Suit_Orange')
        gb.box((sx * 0.102, py - 0.008, 0.648), (0.104, 0.010, 0.030), 'Suit_Dark')
        for dx in (-0.045, 0.045):
            gb.tube_path([(sx * 0.102 + dx, py - 0.007, 0.525),
                          (sx * 0.102 + dx, py - 0.007, 0.632)], 0.0018, 'Suit_Dark', seg=5, joints=False)

    gear = gb.finish(uv=True)
    helmet = hl.finish(uv=True)
    boots = bt.finish(uv=True)
    facegear = hs.finish(uv=False)
    # Tag head-unit objects explicitly so helmet collar, face, flight cap, mics & CCCP move 100% rigidly with Head
    for head_obj in (face, flight_cap, helmet, cccp, facegear):
        vg_h = head_obj.vertex_groups.new(name='Head')
        vg_h.add(list(range(len(head_obj.data.vertices))), 1.0, 'REPLACE')
    objs += [helmet, boots, gear, facegear]
    # the MakeHuman base body was only a scaffold for the suit regions
    bpy.data.objects.remove(human, do_unlink=True)

    # ------------------------------------------------------------- JOIN ALL
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = suit
    bpy.ops.object.join()
    fig = bpy.context.active_object
    fig.name = 'Cosmonaut'
    # scale so overall height (boot sole to helmet crown) is 1.58 m and put feet at z=0
    bpy.context.view_layer.update()
    zs = [(fig.matrix_world @ v.co).z for v in fig.data.vertices]
    xs = [(fig.matrix_world @ v.co).x for v in fig.data.vertices]
    ys = [(fig.matrix_world @ v.co).y for v in fig.data.vertices]
    zmin, zmax = min(zs), max(zs)
    k = 1.58 / (zmax - zmin)
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2
    for v in fig.data.vertices:
        v.co.x = (v.co.x - cx) * k
        v.co.y = (v.co.y - cy) * k
        v.co.z = (v.co.z - zmin) * k
    fig.data.update()

    arm_data = bpy.data.armatures.new('GagarinRig')
    rig = bpy.data.objects.new('GagarinRig', arm_data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')

    def P(p):
        return Vector(((p[0] - cx) * k, (p[1] - cy) * k, (p[2] - zmin) * k))

    def bone(name, a, b, parent=None):
        b_ = arm_data.edit_bones.new(name)
        b_.head = P(a)
        b_.tail = P(b)
        if parent:
            b_.parent = arm_data.edit_bones[parent]

    bone('Root', (0, 0, 0), (0, 0, 0.20))
    bone('Pelvis', (0, 0, 0.70), (0, 0, 0.86), 'Root')
    bone('Spine', (0, 0, 0.86), (0, 0, 1.17), 'Pelvis')
    bone('Head', (0, 0, 1.17), (0, 0, 1.43), 'Spine')
    # Visor pivot centered on the exact hinge axis (rotates cleanly up over crown)
    bone('Visor', (0.0, HINGE_Y, HINGE_Z), (0.0, HINGE_Y - 0.14, HINGE_Z), 'Head')
    for side in ('L', 'R'):
        ec = eye_centers[side]
        bone('Eye.' + side, ec, ec + Vector((0, -0.025, 0)), 'Head')
        bone('Eyelid.' + side, ec, ec + Vector((0, -0.025, 0)), 'Head')
    for sx, side in ((1, 'L'), (-1, 'R')):
        bone('Thigh.' + side, (sx * 0.085, 0, 0.76), (sx * 0.085, 0, 0.43), 'Pelvis')
        bone('Shin.' + side, (sx * 0.085, 0, 0.43), (sx * 0.085, 0, 0.10), 'Thigh.' + side)
        bone('Foot.' + side, (sx * 0.085, 0, 0.10), (sx * 0.085, -0.14, 0.08), 'Shin.' + side)
        shoulder = Vector((sx * 0.155, -0.02, 1.135))
        bone('UpperArm.' + side, shoulder, elbows[sx], 'Spine')
        bone('Forearm.' + side, elbows[sx], hands[sx], 'UpperArm.' + side)
        d = (hands[sx] - elbows[sx]).normalized()
        bone('Hand.' + side, hands[sx], hands[sx] + d * 0.075, 'Forearm.' + side)
    bpy.ops.object.mode_set(mode='OBJECT')

    # Preserve pre-assigned exact vertex groups (Head parts, Visor, Eye.L/R, Eyelid.L/R)
    special_names = {'Head', 'Visor', 'Eye.L', 'Eye.R', 'Eyelid.L', 'Eyelid.R'}
    groups = {}
    for name in arm_data.bones.keys():
        groups[name] = fig.vertex_groups.get(name) or fig.vertex_groups.new(name=name)
    special_indices = {groups[n].index for n in special_names}

    for v in fig.data.vertices:
        if any(g.group in special_indices and g.weight > 0.5 for g in v.groups):
            continue
        x, y, z = v.co.x / k + cx, v.co.y / k + cy, v.co.z / k + zmin
        ax = abs(x)
        if z > 1.225:
            groups['Head'].add([v.index], 1.0, 'REPLACE')
        elif ax > 0.145 and z > 0.56:
            side = 'L' if x > 0 else 'R'
            ez = elbows[1 if x > 0 else -1].z
            hz = hands[1 if x > 0 else -1].z
            if z < hz + 0.045:
                groups['Hand.' + side].add([v.index], 1.0, 'REPLACE')
            elif z > ez + 0.04:
                groups['UpperArm.' + side].add([v.index], 1.0, 'REPLACE')
            elif z < ez - 0.04:
                groups['Forearm.' + side].add([v.index], 1.0, 'REPLACE')
            else:
                t = clamp((z - (ez - 0.04)) / 0.08)
                groups['Forearm.' + side].add([v.index], 1.0 - t, 'REPLACE')
                groups['UpperArm.' + side].add([v.index], t, 'REPLACE')
        elif z < 0.79 and (z < 0.56 or ax < 0.22):
            side = 'L' if x > 0 else 'R'
            if z < 0.13:
                groups['Foot.' + side].add([v.index], 1.0, 'REPLACE')
            elif z < 0.39:
                groups['Shin.' + side].add([v.index], 1.0, 'REPLACE')
            elif z < 0.47:
                t = clamp((z - 0.39) / 0.08)
                groups['Shin.' + side].add([v.index], 1.0 - t, 'REPLACE')
                groups['Thigh.' + side].add([v.index], t, 'REPLACE')
            else:
                groups['Thigh.' + side].add([v.index], 1.0, 'REPLACE')
        elif z < 0.86:
            groups['Pelvis'].add([v.index], 1.0, 'REPLACE')
        else:
            groups['Spine'].add([v.index], 1.0, 'REPLACE')
    mod = fig.modifiers.new('GagarinRig', 'ARMATURE')
    mod.object = rig
    fig.parent = rig
    rig.show_in_front = True
    print('FIGURE verts:', len(fig.data.vertices), 'tris:', sum(len(p.vertices) - 2 for p in fig.data.polygons),
          'height:', round(1.58, 3), 'scale:', round(k, 3))
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_yup=True)
    print('EXPORTED', OUT, os.path.getsize(OUT))


if __name__ == '__main__':
    main()
