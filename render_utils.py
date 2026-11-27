"""
render_utils.py
===============

Shared rendering support for Naval Newbie:

* a two-light "sun + sky" rig so surfaces actually shade instead of reading as
  flat silhouettes,
* a small mesh builder that computes smooth vertex normals for you,
* generic shape generators (tubes, lofted hulls, terrain domes) used by the
  tree and ship models,
* a lazily-compiled display list wrapper, so detailed models are uploaded to
  the driver once instead of being re-issued every frame.

Everything here sticks to fixed-function OpenGL (the same style the rest of
the project uses) and deliberately avoids GLU quadrics: hand-built meshes let
us taper, bend and vertex-colour shapes in ways gluCylinder/gluSphere cannot.
"""

from OpenGL.GL import *
from OpenGL.GLUT import *

import math

# --------------------------------------------------------------------------- #
#  tiny vector helpers
# --------------------------------------------------------------------------- #

def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def v_len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def v_unit(a, fallback=(0.0, 0.0, 1.0)):
    m = v_len(a)
    if m < 1e-9:
        return fallback
    return (a[0] / m, a[1] / m, a[2] / m)


def v_lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def c_scale(col, s):
    """Multiply a colour's brightness, staying inside [0, 1]."""
    return (min(1.0, max(0.0, col[0] * s)),
            min(1.0, max(0.0, col[1] * s)),
            min(1.0, max(0.0, col[2] * s)))


def c_lerp(a, b, t):
    t = min(1.0, max(0.0, t))
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


# --------------------------------------------------------------------------- #
#  lighting rig
# --------------------------------------------------------------------------- #

# Direction *towards* the sun, in world space. High and off the port bow, so
# ships get a lit side and a shaded side from most camera angles.
SUN_DIR = (0.42, -0.60, 0.68)

# A dim, cool fill from roughly the opposite side, standing in for skylight
# bouncing off the water. Without it, shadowed faces crush to black.
SKY_DIR = (-0.46, 0.38, 0.40)


def init_lighting():
    """Enable the lighting rig. Call once, after the GL context exists."""
    glEnable(GL_LIGHTING)
    glEnable(GL_LIGHT0)
    glEnable(GL_LIGHT1)

    # Lets every existing glColor3f() call keep working: colours are treated
    # as the ambient+diffuse material instead of a final pixel colour.
    glEnable(GL_COLOR_MATERIAL)
    glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)

    # Non-uniform glScalef() skews normals; this renormalises them.
    glEnable(GL_NORMALIZE)
    glShadeModel(GL_SMOOTH)

    # Safety net for hand-authored geometry: a triangle wound the wrong way
    # still gets sensible shading rather than turning black.
    glLightModeli(GL_LIGHT_MODEL_TWO_SIDE, GL_TRUE)
    glLightModelfv(GL_LIGHT_MODEL_AMBIENT, (0.26, 0.29, 0.34, 1.0))

    glLightfv(GL_LIGHT0, GL_AMBIENT, (0.0, 0.0, 0.0, 1.0))
    glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.80, 0.76, 0.68, 1.0))
    glLightfv(GL_LIGHT0, GL_SPECULAR, (0.40, 0.39, 0.36, 1.0))

    glLightfv(GL_LIGHT1, GL_AMBIENT, (0.0, 0.0, 0.0, 1.0))
    glLightfv(GL_LIGHT1, GL_DIFFUSE, (0.20, 0.25, 0.33, 1.0))
    glLightfv(GL_LIGHT1, GL_SPECULAR, (0.0, 0.0, 0.0, 1.0))

    glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, (0.11, 0.11, 0.11, 1.0))
    glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, 18.0)


def place_lights():
    """
    Position the lights in world space.

    GL_POSITION is transformed by the current modelview matrix, so this has to
    run *after* gluLookAt() every frame. Otherwise the lights get pinned to the
    camera and the whole scene looks like it is wearing a headlamp.
    """
    glLightfv(GL_LIGHT0, GL_POSITION, (SUN_DIR[0], SUN_DIR[1], SUN_DIR[2], 0.0))
    glLightfv(GL_LIGHT1, GL_POSITION, (SKY_DIR[0], SKY_DIR[1], SKY_DIR[2], 0.0))


def begin_unlit():
    """Draw emissive things (fire, tracers, HUD) at their literal colour."""
    glPushAttrib(GL_LIGHTING_BIT)
    glDisable(GL_LIGHTING)


def end_unlit():
    glPopAttrib()


# --------------------------------------------------------------------------- #
#  mesh builder
# --------------------------------------------------------------------------- #

class Mesh:
    """
    Collects triangles, then derives smooth per-vertex normals from the faces
    that share each vertex.

    Hard edges are produced by *not* sharing vertices: build a hull side and a
    deck as two separate meshes and the chine between them stays crisp. That is
    cheaper and more predictable than tracking crease angles.
    """

    __slots__ = ("verts", "norms", "cols", "tris")

    def __init__(self):
        self.verts = []
        self.norms = []
        self.cols = []
        self.tris = []

    def vert(self, p, col=None):
        self.verts.append((float(p[0]), float(p[1]), float(p[2])))
        self.norms.append([0.0, 0.0, 0.0])
        self.cols.append(col)
        return len(self.verts) - 1

    def tri(self, a, b, c):
        if a != b and b != c and a != c:
            self.tris.append((a, b, c))

    def quad(self, a, b, c, d):
        """Vertices in counter-clockwise order as seen from outside."""
        self.tri(a, b, c)
        self.tri(a, c, d)

    def strip(self, row_a, row_b):
        """Stitch two equal-length vertex rows into a quad strip."""
        for j in range(min(len(row_a), len(row_b)) - 1):
            self.quad(row_a[j], row_a[j + 1], row_b[j + 1], row_b[j])

    def fan(self, centre, ring, closed=True):
        n = len(ring)
        last = n if closed else n - 1
        for j in range(last):
            self.tri(centre, ring[j], ring[(j + 1) % n])

    def finish(self):
        """Accumulate area-weighted face normals onto their vertices."""
        verts = self.verts
        norms = self.norms
        for (a, b, c) in self.tris:
            pa, pb, pc = verts[a], verts[b], verts[c]
            # Un-normalised cross product => bigger faces carry more weight.
            n = v_cross(v_sub(pb, pa), v_sub(pc, pa))
            for i in (a, b, c):
                acc = norms[i]
                acc[0] += n[0]
                acc[1] += n[1]
                acc[2] += n[2]
        for i, acc in enumerate(norms):
            m = math.sqrt(acc[0] ** 2 + acc[1] ** 2 + acc[2] ** 2)
            if m < 1e-12:
                norms[i] = [0.0, 0.0, 1.0]
            else:
                norms[i] = [acc[0] / m, acc[1] / m, acc[2] / m]
        return self

    def emit(self, default_color=None):
        """Issue the mesh as immediate-mode triangles."""
        if not self.tris:
            return
        if default_color is not None:
            glColor3f(*default_color)
        verts, norms, cols = self.verts, self.norms, self.cols
        glBegin(GL_TRIANGLES)
        for (a, b, c) in self.tris:
            for i in (a, b, c):
                col = cols[i]
                if col is not None:
                    glColor3f(col[0], col[1], col[2])
                n = norms[i]
                glNormal3f(n[0], n[1], n[2])
                p = verts[i]
                glVertex3f(p[0], p[1], p[2])
        glEnd()

    def draw(self, default_color=None):
        self.finish()
        self.emit(default_color)


# --------------------------------------------------------------------------- #
#  generic shape generators
# --------------------------------------------------------------------------- #

def _frames(path):
    """
    Build a non-twisting orthonormal frame at every point of a path.

    Each frame is carried forward from the previous one (parallel transport)
    rather than derived from scratch, which stops tapered/curved tubes from
    corkscrewing where the tangent swings around.
    """
    n = len(path)
    tangents = []
    for i in range(n):
        if i == 0:
            t = v_sub(path[1], path[0])
        elif i == n - 1:
            t = v_sub(path[-1], path[-2])
        else:
            t = v_sub(path[i + 1], path[i - 1])
        tangents.append(v_unit(t))

    frames = []
    ref = (1.0, 0.0, 0.0)
    for i, t in enumerate(tangents):
        if i == 0:
            seed = ref if abs(v_dot(t, (0.0, 0.0, 1.0))) > 0.94 else (0.0, 0.0, 1.0)
            u = v_unit(v_cross(t, seed), fallback=(1.0, 0.0, 0.0))
        else:
            prev_u = frames[-1][0]
            # Project the previous u onto the plane normal to the new tangent.
            u = v_sub(prev_u, v_mul(t, v_dot(prev_u, t)))
            u = v_unit(u, fallback=(1.0, 0.0, 0.0))
        w = v_unit(v_cross(t, u))
        frames.append((u, w, t))
    return frames


def tube(path, radii, slices=8, cap_start=False, cap_end=False,
         colors=None, mesh=None):
    """
    A generalised cylinder swept along `path`.

    path   : list of 3D points (>= 2)
    radii  : per-point radius, or a single float
    colors : per-point colour, or a single colour, or None

    Radius 0 collapses that ring to a single apex vertex, so cones and pointed
    tips come for free.
    """
    if mesh is None:
        mesh = Mesh()
    n = len(path)
    if n < 2:
        return mesh

    if isinstance(radii, (int, float)):
        radii = [float(radii)] * n
    if not colors:
        colors = [None] * n
    elif isinstance(colors[0], (int, float)):
        colors = [colors] * n

    frames = _frames(path)
    rings = []
    for i in range(n):
        r = radii[i]
        col = colors[i]
        if r < 1e-6:
            rings.append([mesh.vert(path[i], col)] * slices)
        else:
            u, w, _t = frames[i]
            ring = []
            for j in range(slices):
                a = 2.0 * math.pi * j / slices
                offs = v_add(v_mul(u, math.cos(a) * r), v_mul(w, math.sin(a) * r))
                ring.append(mesh.vert(v_add(path[i], offs), col))
            rings.append(ring)

    for i in range(n - 1):
        ra, rb = rings[i], rings[i + 1]
        for j in range(slices):
            k = (j + 1) % slices
            mesh.quad(ra[j], ra[k], rb[k], rb[j])

    if cap_start and radii[0] > 1e-6:
        c = mesh.vert(path[0], colors[0])
        ring = rings[0]
        for j in range(slices):
            k = (j + 1) % slices
            mesh.tri(c, ring[k], ring[j])          # reversed: faces backwards
    if cap_end and radii[-1] > 1e-6:
        c = mesh.vert(path[-1], colors[-1])
        ring = rings[-1]
        for j in range(slices):
            k = (j + 1) % slices
            mesh.tri(c, ring[j], ring[k])
    return mesh


def straight_tube(base, height, r0, r1, slices=8, cap_start=False,
                  cap_end=False, colors=None, mesh=None, segments=1):
    """Convenience wrapper: a vertical tapered cylinder standing on `base`."""
    path, radii = [], []
    for i in range(segments + 1):
        t = i / segments
        path.append((base[0], base[1], base[2] + height * t))
        radii.append(r0 + (r1 - r0) * t)
    return tube(path, radii, slices, cap_start, cap_end, colors, mesh)


def box(mesh, centre, size, color=None, colors_by_face=None):
    """
    An axis-aligned box with explicit per-face normals.

    Preferred over glScalef()+glutSolidCube() because each face keeps a flat,
    correct normal and can be tinted independently.
    """
    cx, cy, cz = centre
    hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
    x0, x1 = cx - hx, cx + hx
    y0, y1 = cy - hy, cy + hy
    z0, z1 = cz - hz, cz + hz

    faces = (
        (((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)), "east"),
        (((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)), "west"),
        (((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)), "north"),
        (((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)), "south"),
        (((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)), "top"),
        (((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)), "bottom"),
    )
    for corners, name in faces:
        col = color
        if colors_by_face and name in colors_by_face:
            col = colors_by_face[name]
        idx = [mesh.vert(p, col) for p in corners]
        mesh.quad(idx[0], idx[1], idx[2], idx[3])
    return mesh


def ellipsoid(mesh, centre, radii, slices=8, stacks=6, color=None,
              color_fn=None, z_from=-1.0, z_to=1.0):
    """
    A UV ellipsoid. `color_fn(sz)` receives the normalised height (-1..1) so
    canopies can be tinted lighter on top and darker underneath, which fakes
    self-shadowing far more cheaply than real shadows.

    `z_from`/`z_to` clip the sphere vertically, letting callers skip geometry
    that will never be seen (e.g. the half of an island that is under water).
    """
    rx, ry, rz = radii
    cx, cy, cz = centre

    # Convert the z clip range into a polar-angle range. sz = -cos(phi), so the
    # angle for a given height is acos(-z); phi_a corresponds to z_from (the
    # bottom of the sweep) and phi_b to z_to.
    phi_a = math.acos(min(1.0, max(-1.0, -z_from)))
    phi_b = math.acos(min(1.0, max(-1.0, -z_to)))
    if abs(phi_b - phi_a) < 1e-9:
        return mesh

    rows = []
    for i in range(stacks + 1):
        phi = phi_a + (phi_b - phi_a) * (i / stacks)
        sz = -math.cos(phi)
        sr = math.sin(phi)
        row = []
        if sr < 1e-6:
            col = color_fn(sz) if color_fn else color
            row = [mesh.vert((cx, cy, cz + rz * sz), col)] * slices
        else:
            for j in range(slices):
                a = 2.0 * math.pi * j / slices
                p = (cx + rx * sr * math.cos(a),
                     cy + ry * sr * math.sin(a),
                     cz + rz * sz)
                col = color_fn(sz) if color_fn else color
                row.append(mesh.vert(p, col))
        rows.append(row)

    for i in range(stacks):
        ra, rb = rows[i], rows[i + 1]
        for j in range(slices):
            k = (j + 1) % slices
            mesh.quad(ra[j], ra[k], rb[k], rb[j])
    return mesh


def lines(segments, color, width=1.0):
    """Unlit line segments -- used for railings, rigging and aerials."""
    begin_unlit()
    glColor3f(*color)
    glLineWidth(width)
    glBegin(GL_LINES)
    for a, b in segments:
        glVertex3f(a[0], a[1], a[2])
        glVertex3f(b[0], b[1], b[2])
    glEnd()
    glLineWidth(1.0)
    end_unlit()


def bezier2(p0, p1, p2, t):
    """Quadratic Bezier in 2D, used to shape hull cross-sections."""
    mt = 1.0 - t
    return (mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
            mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1])


def smoothstep(a, b, x):
    if b - a < 1e-9:
        return 0.0
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


# --------------------------------------------------------------------------- #
#  lazily compiled display lists
# --------------------------------------------------------------------------- #

class LazyList:
    """
    Compiles a draw function into a GL display list on first use.

    Models are built at import time as plain Python, but display lists need a
    live GL context, so compilation is deferred until the first draw call. If
    the driver refuses to hand out a list we silently fall back to replaying
    the function directly.

    `prepare` runs once, immediately *before* this list is opened for
    compilation. Lists that bake references to other lists use it to compile
    their children: glCallList may be recorded inside a display list, but
    glNewList may not be nested, so the children cannot be compiled lazily from
    inside `fn`.
    """

    __slots__ = ("_fn", "_prepare", "_id", "_failed")

    def __init__(self, fn, prepare=None):
        self._fn = fn
        self._prepare = prepare
        self._id = None
        self._failed = False

    def ensure(self):
        """Compile the list without drawing it."""
        if self._id is not None or self._failed:
            return self._id
        if self._prepare is not None:
            prep, self._prepare = self._prepare, None
            prep()
        try:
            new_id = glGenLists(1)
            if not new_id:
                self._failed = True
                return None
            glNewList(new_id, GL_COMPILE)
            try:
                self._fn()
            finally:
                glEndList()
            self._id = new_id
        except Exception:
            self._failed = True
        return self._id

    def draw(self):
        self.ensure()
        if self._id is not None:
            glCallList(self._id)
        else:
            self._fn()

    __call__ = draw
