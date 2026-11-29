"""Small modelling kit: a mesh builder (boxes, cylinders, lathes with wood-friendly UVs and a
per-piece random attribute) and a terse way to wire shader nodes. Seeded, so every build matches."""
import math

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


def rng(seed):
    return np.random.RandomState(seed)


class Mesh:
    """Accumulates pieces into one mesh. UV u runs along each piece's grain (metres), v across."""

    def __init__(self, name, seed=1):
        self.name, self.r = name, rng(seed)
        self.v, self.f, self.uv, self.rnd, self.smooth = [], [], [], [], []

    def _add(self, verts, faces, uvs, smooth=False, rnd=None):
        n = len(self.v)
        r = self.r.rand(3) if rnd is None else rnd
        self.v += [tuple(p) for p in verts]
        self.rnd += [tuple(r)] * len(verts)
        for face, fuv in zip(faces, uvs):
            self.f.append([n + i for i in face])
            self.uv.append(fuv)
            self.smooth.append(smooth)

    def box(self, c, size, rot=(0, 0, 0), grain=None, rnd=None):
        """Box centred at c. grain = axis index the wood grain follows (default: the longest side)."""
        R = Euler(rot).to_matrix() if not isinstance(rot, Matrix) else rot
        h = [s / 2 for s in size]
        g = int(np.argmax(size)) if grain is None else grain
        off = self.r.rand() * 7.0
        corners = [Vector((sx * h[0], sy * h[1], sz * h[2])) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        idx = {(sx, sy, sz): i for i, (sx, sy, sz) in enumerate((a, b, c_) for a in (-1, 1) for b in (-1, 1) for c_ in (-1, 1))}
        faces, uvs = [], []
        for ax in range(3):
            for sgn in (-1, 1):
                o = [a for a in range(3) if a != ax]
                quad = []
                for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    key = [0, 0, 0]
                    key[ax], key[o[0]], key[o[1]] = sgn, s1, s2
                    quad.append(idx[tuple(key)])
                # winding: outward normal
                p = [corners[i] for i in quad]
                nrm = (p[1] - p[0]).cross(p[2] - p[0])
                if nrm[ax] * sgn < 0:
                    quad = quad[::-1]
                fu = []
                for i in quad:
                    l = corners[i]
                    if g != ax:
                        other = [a for a in o if a != g][0]
                        fu.append((l[g] + off, l[other] + off * 0.37))
                    else:           # end grain
                        fu.append((l[o[0]] * 0.15 + off, l[o[1]] + off * 0.37))
                faces.append(quad)
                uvs.append(fu)
        C = Vector(c)
        self._add([C + R @ p for p in corners], faces, uvs, rnd=rnd)

    def cyl(self, p0, p1, r0, r1=None, seg=14, caps=True, rnd=None, smooth=True):
        p0, p1 = Vector(p0), Vector(p1)
        r1 = r0 if r1 is None else r1
        ax = (p1 - p0)
        L = ax.length
        y = ax.normalized()
        t = Vector((0, 0, 1)) if abs(y.z) < 0.9 else Vector((1, 0, 0))
        x = y.cross(t).normalized()
        z = x.cross(y)
        off = self.r.rand() * 7.0
        verts, faces, uvs = [], [], []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            d = x * math.cos(a) + z * math.sin(a)
            verts += [p0 + d * r0, p1 + d * r1]
        for i in range(seg):
            j = (i + 1) % seg
            faces.append([2 * i, 2 * j, 2 * j + 1, 2 * i + 1])
            u0, u1 = off, off + L
            v0, v1 = i / seg * 2 * math.pi * r0, (i + 1) / seg * 2 * math.pi * r0
            uvs.append([(u0, v0), (u0, v1), (u1, v1), (u1, v0)])
        if caps:
            for end, r_ in ((0, r0), (1, r1)):
                ring = [2 * i + end for i in range(seg)]
                if end == 1:
                    ring = ring[::-1]
                faces.append(ring)
                uvs.append([(off + math.cos(2 * math.pi * i / seg) * r_ * 0.15, math.sin(2 * math.pi * i / seg) * r_) for i in range(seg)])
        self._add(verts, faces, uvs, smooth=smooth, rnd=rnd)

    def lathe(self, c, profile, seg=20, rnd=None, axis="z"):
        """Surface of revolution: profile = [(radius, height), ...] from bottom to top."""
        c = Vector(c)
        verts, faces, uvs = [], [], []
        n = len(profile)
        for i in range(seg):
            a = 2 * math.pi * i / seg
            for r_, h_ in profile:
                p = Vector((r_ * math.cos(a), r_ * math.sin(a), h_))
                if axis == "y":
                    p = Vector((p.x, -p.z, p.y))
                elif axis == "x":
                    p = Vector((p.z, p.y, -p.x))
                verts.append(c + p)
        for i in range(seg):
            j = (i + 1) % seg
            for k in range(n - 1):
                faces.append([i * n + k, j * n + k, j * n + k + 1, i * n + k + 1])
                uvs.append([(profile[k][1], i / seg), (profile[k][1], (i + 1) / seg), (profile[k + 1][1], (i + 1) / seg), (profile[k + 1][1], i / seg)])
        self._add(verts, faces, uvs, smooth=True, rnd=rnd)

    def grid(self, origin, du, dv, nu, nv, fn=None, rnd=None, smooth=True):
        """A nu x nv quad sheet from origin spanning du, dv; fn(u, v) -> offset vector (for cloth, cushions)."""
        o, du, dv = Vector(origin), Vector(du), Vector(dv)
        verts, faces, uvs = [], [], []
        for i in range(nu + 1):
            for j in range(nv + 1):
                u, v = i / nu, j / nv
                p = o + du * u + dv * v
                if fn:
                    p = p + Vector(fn(u, v))
                verts.append(p)
        for i in range(nu):
            for j in range(nv):
                a = i * (nv + 1) + j
                faces.append([a, a + nv + 1, a + nv + 2, a + 1])
                uvs.append([(i / nu, j / nv), ((i + 1) / nu, j / nv), ((i + 1) / nu, (j + 1) / nv), (i / nu, (j + 1) / nv)])
        self._add(verts, faces, uvs, smooth=smooth, rnd=rnd)

    def make(self, coll, mat, bevel=0.0, subsurf=0, solidify=0.0, auto_smooth=True):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.v, [], self.f)
        uvl = me.uv_layers.new(name="UVMap")
        flat = [uv for face in self.uv for uv in face]
        uvl.data.foreach_set("uv", np.array(flat, np.float32).ravel())
        me.polygons.foreach_set("use_smooth", np.array(self.smooth, bool))
        col = me.color_attributes.new("rnd", "FLOAT_COLOR", "POINT")
        col.data.foreach_set("color", np.concatenate([np.array(self.rnd, np.float32), np.ones((len(self.rnd), 1), np.float32)], 1).ravel())
        me.update()
        ob = bpy.data.objects.new(self.name, me)
        coll.objects.link(ob)
        if mat:
            me.materials.append(mat)
        if solidify:
            m = ob.modifiers.new("Solidify", "SOLIDIFY")
            m.thickness = solidify
        if bevel:
            m = ob.modifiers.new("Bevel", "BEVEL")
            m.width, m.segments, m.limit_method, m.angle_limit = bevel, 2, "ANGLE", math.radians(40)
            m.harden_normals = False
        if subsurf:
            m = ob.modifiers.new("Subsurf", "SUBSURF")
            m.levels = m.render_levels = subsurf
        return ob


# ---- shader wiring -----------------------------------------------------------------------------------
class Nodes:
    def __init__(self, name):
        self.mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.nt = self.mat.node_tree
        self.nt.nodes.clear()
        self.out = self.nt.nodes.new("ShaderNodeOutputMaterial")
        self.x = 0

    def n(self, kind, _in=None, **props):
        node = self.nt.nodes.new("ShaderNode" + kind)
        self.x -= 180
        node.location = (self.x, 0)
        for k, v in props.items():
            setattr(node, k, v)
        for k, v in (_in or {}).items():
            sock = node.inputs[k]
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, sock)
            else:
                sock.default_value = v
        return node

    def link(self, a, b):
        self.nt.links.new(a, b)

    def math(self, op, a, b=None, c=None, clamp=False):
        node = self.n("Math", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, node.inputs[i])
            else:
                node.inputs[i].default_value = v
        return node.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        node = self.n("Mix", data_type="RGBA", blend_type=blend)
        for sock, v in ((node.inputs[0], fac), (node.inputs[6], a), (node.inputs[7], b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.nt.links.new(v, sock)
            elif isinstance(v, (int, float)):
                sock.default_value = v
            else:
                sock.default_value = tuple(v) + ((1.0,) if len(v) == 3 else ())
        return node.outputs[2]

    def ramp(self, fac, stops, interp="LINEAR"):
        node = self.n("ValToRGB", {"Fac": fac})
        cr = node.color_ramp
        cr.interpolation = interp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for e, (pos, col) in zip(cr.elements, stops):
            e.position = pos
            e.color = tuple(col) + ((1.0,) if len(col) == 3 else ())
        return node.outputs["Color"]

    def noise(self, vec, scale, detail=4.0, rough=0.55, distortion=0.0, w=None):
        node = self.n("TexNoise", {"Vector": vec, "Scale": scale, "Detail": detail, "Roughness": rough, "Distortion": distortion})
        return node.outputs["Fac"], node.outputs["Color"]

    def mapping(self, vec, scale=(1, 1, 1), loc=(0, 0, 0), rot=(0, 0, 0)):
        return self.n("Mapping", {"Vector": vec, "Scale": scale, "Location": loc, "Rotation": rot}).outputs[0]

    def bump(self, height, strength=0.3, dist=0.01, normal=None):
        ins = {"Height": height, "Strength": strength, "Distance": dist}
        if normal is not None:
            ins["Normal"] = normal
        return self.n("Bump", ins).outputs[0]

    def bsdf(self, **ins):
        node = self.n("BsdfPrincipled", ins)
        self.nt.links.new(node.outputs[0], self.out.inputs[0])
        return node

    def emission(self, color, strength):
        node = self.n("Emission", {"Color": color, "Strength": strength})
        self.nt.links.new(node.outputs[0], self.out.inputs[0])
        return node


def collection(name, parent=None):
    """A fresh collection owned by the build (cleared if it exists)."""
    c = bpy.data.collections.get(name)
    if c:
        for ob in list(c.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
    else:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c
