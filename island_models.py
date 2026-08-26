"""
island_models.py
================

Island surface and vegetation.

The old vegetation was a stack of `glutSolidCube` / `glutSolidCone` /
`glutSolidSphere` calls per tree, re-issued every frame for every tree on every
island. That was both the reason the trees read as toys and the reason large
islands were expensive to draw.

This module replaces it with three things:

1. **Real tree geometry.** Palms get a curved, swollen-based trunk and V-folded
   drooping fronds with serrated edges; conifers get ragged conical skirts
   rather than perfect cones; broadleaves get branching trunks and a canopy of
   varied, vertically-tinted blobs.
2. **A shaded terrain dome** with a sand beach at the waterline blending up into
   grass, plus rock showing through higher up. Built once as a unit sphere and
   scaled per sub-island.
3. **Display lists with two levels of detail.** Each tree variant is compiled
   once. Close sub-islands draw trees individually at full detail; distant ones
   replay a single pre-baked list of cheap stand-ins.

Every model is generated from a seeded RNG, so a given variant looks the same on
every run while still differing from its siblings.
"""

from OpenGL.GL import *

import math
import random

from render_utils import (Mesh, LazyList, tube, straight_tube, ellipsoid,
                          c_scale, c_lerp, smoothstep)

# --------------------------------------------------------------------------- #
#  palette
# --------------------------------------------------------------------------- #

BARK_PALM = (0.52, 0.45, 0.36)
BARK_PINE = (0.36, 0.26, 0.20)
BARK_BROAD = (0.42, 0.34, 0.26)
BARK_DEAD = (0.50, 0.39, 0.23)

# Base foliage colours. These are the *mid-tone* of each species, not its
# darkest value: the lighting rig multiplies them down to roughly a third on a
# surface facing away from the sun, so a palette picked to look right unlit
# leaves every shaded leaf reading as black.
PALM_GREEN = (0.30, 0.53, 0.21)
PINE_GREEN = (0.20, 0.37, 0.23)
BROAD_GREEN = (0.31, 0.52, 0.22)
SHRUB_GREEN = (0.34, 0.49, 0.23)
FROND_TIP = (0.61, 0.67, 0.27)
COCONUT = (0.46, 0.37, 0.24)

# Foliage does not simply get darker as it turns away from the light, it changes
# hue: sunlit leaves go warm and yellow because light passes *through* them,
# while shaded ones pick up the blue of the sky. Scaling brightness alone -- as
# the first pass did -- is what makes low-poly canopies read as painted plastic.
LEAF_SUN = (0.74, 0.78, 0.36)
LEAF_SHADE = (0.10, 0.20, 0.25)


def _leaf(base, t):
    """
    Tint a foliage colour for exposure `t`, 0 = deep inside the canopy,
    0.5 = ambient, 1 = full sun.

    This is baked per-vertex on top of the real lighting rather than instead of
    it. The rig knows which way a face points; it does not know that the face is
    buried under two metres of leaves, so a modest amount of hand-placed
    occlusion still earns its keep.
    """
    t = min(1.0, max(0.0, t))
    if t < 0.5:
        return c_lerp(LEAF_SHADE, base, t * 2.0)
    return c_lerp(base, LEAF_SUN, (t - 0.5) * 2.0 * 0.55)

SAND_WET = (0.50, 0.43, 0.33)
SAND_DRY = (0.84, 0.77, 0.60)
GRASS_LO = (0.19, 0.35, 0.15)
GRASS_HI = (0.35, 0.47, 0.22)
ROCK = (0.42, 0.40, 0.37)

# Biomes keep a single island visually coherent. Picking a tree type at random
# per tree -- as the original did -- produced pines standing next to palms,
# which is the fastest way to make an island look synthetic.
BIOME_TROPICAL = 0
BIOME_TEMPERATE = 1
BIOME_MIXED = 2
BIOMES = (BIOME_TROPICAL, BIOME_TEMPERATE, BIOME_MIXED)

TREE_KINDS = ("palm", "pine", "broadleaf", "shrub")
VARIANTS = 4

# A tree standing this far from the sub-island axis would have its base below
# the waterline. Derived from the sphere geometry: the dome's centre sits at
# -R/2, so the shoreline is at r = R*sqrt(3)/2 ~= 0.866R.
MAX_TREE_RADIUS_FRAC = 0.80


# --------------------------------------------------------------------------- #
#  faceted foliage
# --------------------------------------------------------------------------- #

def _blit_faceted(dst, src):
    """
    Copy `src` into `dst` with no vertices shared between triangles.

    Mesh.finish() averages each vertex's normal over every face that touches it,
    so a shared-vertex ellipsoid comes out perfectly smooth -- which is exactly
    why the first pass at these canopies read as green balloons. Giving every
    triangle its own three vertices leaves each facet with its own flat normal,
    and under a directional sun that breaks the mass up into something that
    reads as clumps of leaves catching the light at different angles.

    Costs three times the vertices, so the blobs it is used on are built at a
    lower tessellation to compensate. It is paid once per tree variant when the
    display list is compiled, never per frame.
    """
    verts, cols = src.verts, src.cols
    for (a, b, c) in src.tris:
        dst.tri(dst.vert(verts[a], cols[a]),
                dst.vert(verts[b], cols[b]),
                dst.vert(verts[c], cols[c]))
    return dst


def _lump(mesh, rng, amount, centre):
    """
    Push a mesh's vertices in and out along their own radius from `centre`.

    A canopy silhouetted against the sky is the most-looked-at part of a tree,
    and a perfect ellipse there is an instant tell. Displacing after the colours
    are assigned but before normals are computed means the facets tilt with the
    lumps rather than fighting them.
    """
    if amount <= 0.0:
        return mesh
    cx, cy, cz = centre
    for i, (x, y, z) in enumerate(mesh.verts):
        dx, dy, dz = x - cx, y - cy, z - cz
        s = 1.0 + rng.uniform(-amount, amount)
        mesh.verts[i] = (cx + dx * s, cy + dy * s, cz + dz * s)
    return mesh


# --------------------------------------------------------------------------- #
#  palm
# --------------------------------------------------------------------------- #

def _frond(mesh, base, yaw_deg, length, width, droop_deg, colour_root,
           colour_tip, samples=14, leaflets=13, lift_deg=32.0, curve_deg=0.0,
           fold=0.30):
    """
    One palm frond: a spine that arcs up and then droops over, carrying a
    V-folded blade that tapers to a point.

    The blade is two quad strips meeting at the spine, with the outer edges
    dropped below it -- that is the actual cross-section of a palm leaf, and it
    catches the light very differently from a flat card. The width is modulated
    by a high-frequency ripple so the silhouette is serrated like leaflets
    instead of being a smooth blob.

    `curve_deg` sweeps the spine sideways along its length. A frond that leaves
    the crown on a dead-straight bearing looks stamped; a real one twists as it
    grows, and half a dozen of them curving different ways is most of what makes
    a crown look grown rather than assembled.

    Doubles as a conifer branch: a short, narrow, hard-drooping frond with a
    coarse leaflet ripple is exactly the ragged needle spray a pine whorl is
    made of, which is cheaper than maintaining two blade builders.
    """
    yaw = math.radians(yaw_deg)
    curve = math.radians(curve_deg)

    spine, widths, folds, cols = [], [], [], []
    pos = list(base)
    step = length / samples
    for i in range(samples + 1):
        s = i / samples
        # Droops progressively harder towards the tip.
        ang = math.radians(lift_deg + (-droop_deg - lift_deg) * (s ** 1.7))
        # Sweep builds up along the leaf, so the base still points where the
        # caller aimed it and only the outer half wanders.
        a_yaw = yaw + curve * (s ** 1.4)
        if i > 0:
            ca, sa = math.cos(ang), math.sin(ang)
            pos[0] += math.cos(a_yaw) * ca * step
            pos[1] += math.sin(a_yaw) * ca * step
            pos[2] += sa * step
        spine.append(tuple(pos))

        # Bare petiole for the first fifth, widest around mid-leaf.
        if s <= 0.18:
            w = width * (s / 0.18) * 0.35
        else:
            u = min(1.0, (s - 0.18) / 0.82)
            # Clamped: at u == 1 floating point can make sin() a hair negative,
            # and a negative base with a fractional exponent returns a complex.
            arch = max(0.0, math.sin(math.pi * u))
            w = width * (arch ** 0.55) * (1.0 - 0.22 * u)
            w *= 0.80 + 0.20 * abs(math.sin(u * math.pi * leaflets))
        widths.append(w)
        # The V closes up towards the tip, which is what makes the last third of
        # a frond read as a folded blade rather than a flat ribbon.
        folds.append(w * fold * (1.0 + 0.9 * s))
        cols.append(c_lerp(colour_root, colour_tip, s ** 0.8))

    spine_row, left_row, right_row = [], [], []
    for i, p in enumerate(spine):
        w, f, col = widths[i], folds[i], cols[i]
        a_yaw = yaw + curve * ((i / samples) ** 1.4)
        sx, sy = -math.sin(a_yaw), math.cos(a_yaw)
        spine_row.append(mesh.vert(p, col))
        # The undersides of the blade face the water, so they read a stop or so
        # darker and cooler than the top of the midrib.
        edge_col = c_lerp(col, LEAF_SHADE, 0.20)
        left_row.append(mesh.vert((p[0] + sx * w, p[1] + sy * w, p[2] - f), edge_col))
        right_row.append(mesh.vert((p[0] - sx * w, p[1] - sy * w, p[2] - f), edge_col))

    mesh.strip(spine_row, left_row)
    mesh.strip(right_row, spine_row)
    return mesh


def _build_palm(rng, hi):
    m = Mesh()
    height = rng.uniform(3.0, 4.4)
    lean = rng.uniform(0.10, 0.28)
    segs = 7 if hi else 3
    slices = 7 if hi else 4

    path, radii, cols = [], [], []
    base_r = rng.uniform(0.085, 0.115)
    for i in range(segs + 1):
        t = i / segs
        path.append((lean * height * (0.85 * t * t + 0.15 * t), 0.0, height * t))
        # Palms are noticeably swollen at the foot and near-constant above it.
        # Kept slender: a thick trunk is what made the old cube stacks read as
        # toys, and a real coconut palm is roughly 1:25 thickness to height.
        radii.append(base_r * (0.60 + 0.85 * math.exp(-4.5 * t)) + 0.035)
        band = 0.92 + 0.08 * (i % 2)          # faint ring scars
        cols.append(c_scale(BARK_PALM, band * (0.84 + 0.22 * t)))
    tube(path, radii, slices, colors=cols, mesh=m)

    crown = path[-1]
    ellipsoid(m, crown, (0.11, 0.11, 0.14), 6, 3,
              color=c_scale(BARK_PALM, 0.66))

    # A coconut palm's crown spans about half its own height. The first pass used
    # ten short fronds and came out looking like a spider on a stick; the count
    # and the length both had to go up before it read as a palm.
    n_fronds = rng.randint(13, 17) if hi else 6
    samples = 14 if hi else 4
    leaflets = 13 if hi else 3
    for f in range(n_fronds):
        yaw = 360.0 * f / n_fronds + rng.uniform(-15.0, 15.0)
        # Fronds emerge over a short vertical span, not all from one point --
        # that is what gives a palm crown its shuttlecock depth. Newer fronds
        # sit higher and stand up more; older ones sit lower and droop harder.
        age = f / max(1, n_fronds - 1)
        root = _leaf(PALM_GREEN, 0.42 + 0.36 * (1.0 - age) * rng.uniform(0.6, 1.2))
        base = (crown[0] + rng.uniform(-0.03, 0.03),
                crown[1] + rng.uniform(-0.03, 0.03),
                crown[2] - 0.26 * age * rng.uniform(0.6, 1.0))
        _frond(m, base, yaw,
               length=height * rng.uniform(0.46, 0.62),
               width=rng.uniform(0.21, 0.29),
               droop_deg=rng.uniform(52.0, 96.0),
               colour_root=root,
               colour_tip=_leaf(c_lerp(root, FROND_TIP, 0.40), 0.78),
               samples=samples, leaflets=leaflets,
               lift_deg=rng.uniform(20.0, 52.0),
               curve_deg=rng.uniform(-38.0, 38.0))

    if hi:
        # A couple of spent fronds hanging down under the crown, and a small
        # cluster of coconuts. Both are strong "this is a real palm" cues.
        for f in range(2):
            _frond(m, crown, rng.uniform(0, 360),
                   length=rng.uniform(1.1, 1.5), width=0.13,
                   droop_deg=rng.uniform(100.0, 125.0),
                   colour_root=c_scale(BARK_DEAD, 1.0),
                   colour_tip=c_scale(BARK_DEAD, 0.75),
                   samples=8, leaflets=7, lift_deg=-10.0,
                   curve_deg=rng.uniform(-25.0, 25.0))
        for _ in range(rng.randint(2, 4)):
            a = rng.uniform(0, 2 * math.pi)
            rr = rng.uniform(0.10, 0.19)
            ellipsoid(m, (crown[0] + rr * math.cos(a),
                          crown[1] + rr * math.sin(a),
                          crown[2] - rng.uniform(0.10, 0.24)),
                      (0.082, 0.082, 0.072), 6, 4, color=COCONUT)
    return m


# --------------------------------------------------------------------------- #
#  conifer
# --------------------------------------------------------------------------- #

def _build_pine(rng, hi):
    """
    A conifer built from whorls of individual drooping branches.

    The first pass stacked eight jittered cones. Jittering a cone does not help:
    from any distance the eye still reads a smooth surface of revolution, which
    is why it came out looking like a moulded Christmas-tree ornament. What makes
    a conifer legible is that its outline is *made of branches* -- the gaps
    between them, and the way each one dips away from the trunk, matter more than
    the overall taper does.

    So each whorl is a ring of narrow needle sprays (the same blade builder the
    palm fronds use, run short and stiff), the whorls are rotated off each other
    so no two line up, and the trunk stays visible in the gaps.
    """
    m = Mesh()
    height = rng.uniform(4.0, 5.8)
    trunk_r = rng.uniform(0.075, 0.11)

    # The crown's shape lives in these four numbers, and both detail levels are
    # built from them, so the low one cannot drift out of silhouette.
    whorls = 12
    z_lo = height * 0.14
    z_hi = height * 0.90
    spread = height * 0.34

    def crown_r(t):
        """
        Branch reach at height fraction `t` through the crown.

        The taper deliberately stops short of zero. Letting it run out completely
        left the top two whorls with no reach at all, so the last fifth of the
        trunk stood bare above the foliage with a couple of tufts on it -- from
        any distance that reads as an aerial screwed into the tree, not as a
        crown coming to a point. The leader cone finishes the job instead.
        """
        return spread * ((1.0 - t) ** 0.62 * 0.82 + 0.18)

    def leader(mesh):
        """The short green spike above the top whorl, on both detail levels."""
        # Kept small: at any real size a smooth cone up here catches the light as
        # one hard-edged triangle and reads as a black arrowhead stuck on the
        # tree rather than as this year's growth.
        straight_tube(base=(0.0, 0.0, z_hi - height * 0.02),
                      height=height * 0.075, r0=crown_r(1.0) * 0.62, r1=0.0,
                      slices=6, segments=1,
                      colors=[_leaf(PINE_GREEN, 0.72), _leaf(PINE_GREEN, 0.98)],
                      mesh=mesh)

    if not hi:
        # The distant stand-in keeps a cone stack: at the range this is used the
        # individual branches would be sub-pixel anyway, and a few cones cost a
        # fraction of the vertices. Every number below comes from the crown
        # constants above, because the swap happens in front of the player and
        # any difference in outline shows up as a pop.
        straight_tube(base=(0.0, 0.0, 0.0), height=z_lo * 1.4,
                      r0=trunk_r, r1=trunk_r * 0.6, slices=4, segments=1,
                      colors=BARK_PINE, mesh=m)
        for i in range(5):
            t = i / 5.0
            z = z_lo + (z_hi - z_lo) * (t ** 0.86)
            # Each cone reaches most of the way to the crown tip, so the lower
            # ones overlap several above them and the stack has no gaps to show
            # trunk through.
            straight_tube(base=(0.0, 0.0, z),
                          height=(z_hi - z) * 0.55 + height * 0.09,
                          r0=crown_r(t), r1=0.0, slices=6, segments=1,
                          colors=[_leaf(PINE_GREEN, 0.32 + 0.46 * t),
                                  _leaf(PINE_GREEN, 0.50 + 0.46 * t)], mesh=m)
        leader(m)
        return m

    # The trunk stops at the top whorl rather than at the full height: the last
    # few centimetres of a tapering tube are hair-thin, and against the sky they
    # showed as a stray dark line above the crown.
    straight_tube(base=(0.0, 0.0, 0.0), height=z_hi,
                  r0=trunk_r, r1=trunk_r * 0.24, slices=6, segments=3,
                  colors=[c_scale(BARK_PINE, 1.08), BARK_PINE,
                          c_scale(BARK_PINE, 0.90), c_scale(BARK_PINE, 0.78)],
                  mesh=m)

    for i in range(whorls):
        t = i / (whorls - 1.0)
        # Whorls bunch up towards the crown, the way a leader's annual growth
        # shortens as the tree ages.
        z = z_lo + (z_hi - z_lo) * (t ** 0.86)
        reach = crown_r(t) * rng.uniform(0.86, 1.12)
        n_br = max(3, int(round(4 + 4 * (1.0 - t))))
        # Lower branches sit deeper in the tree's own shade.
        tone = _leaf(PINE_GREEN, 0.32 + 0.46 * t)
        tip = _leaf(PINE_GREEN, 0.50 + 0.46 * t)

        for b in range(n_br):
            # A fixed offset per whorl plus jitter: without the offset the
            # branches of successive whorls line up into vertical columns.
            yaw = 360.0 * b / n_br + i * 41.0 + rng.uniform(-14.0, 14.0)
            _frond(m, (rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), z),
                   yaw,
                   length=reach * rng.uniform(0.82, 1.18),
                   width=reach * rng.uniform(0.26, 0.38) + 0.05,
                   # Branches leave the trunk near level and sag towards the
                   # tips; the upper ones are younger and still angled up.
                   lift_deg=rng.uniform(-6.0, 16.0) + 22.0 * t,
                   droop_deg=rng.uniform(24.0, 52.0) * (1.0 - 0.5 * t),
                   colour_root=c_scale(tone, rng.uniform(0.90, 1.10)),
                   colour_tip=tip,
                   samples=5, leaflets=4,
                   curve_deg=rng.uniform(-30.0, 30.0),
                   fold=0.55)

    leader(m)
    return m


# --------------------------------------------------------------------------- #
#  broadleaf
# --------------------------------------------------------------------------- #

def _canopy_blob(mesh, centre, radius, tint, slices, stacks, flatten=0.80,
                 faceted=True, lumps=0.0, rng=None):
    """
    A canopy mass: lighter and warmer on top, cooler underneath.

    Faceted by default. A smooth ellipsoid has one continuous highlight sliding
    across it, which is what a balloon looks like; a faceted one has a scatter of
    small highlights at slightly different angles, which is what a bush looks
    like. Because the facets do the visual work, the tessellation can drop a
    step and still come out ahead.
    """
    def col(sz):
        # Only a modest baked gradient now. The lighting rig already darkens the
        # underside of the blob, so the range that used to run 0.70..1.08 would
        # be applied twice and crush the skirt to black.
        return _leaf(tint, 0.30 + 0.62 * (sz * 0.5 + 0.5))

    radii = (radius, radius * 0.94, radius * flatten)
    if not faceted:
        ellipsoid(mesh, centre, radii, slices, stacks, color_fn=col)
        return mesh

    tmp = Mesh()
    ellipsoid(tmp, centre, radii, slices, stacks, color_fn=col)
    if lumps and rng is not None:
        _lump(tmp, rng, lumps, centre)
    return _blit_faceted(mesh, tmp)


def _build_broadleaf(rng, hi):
    m = Mesh()
    height = rng.uniform(2.1, 3.1)
    bend = rng.uniform(-0.10, 0.10)
    slices = 7 if hi else 4

    path, radii, cols = [], [], []
    segs = 4 if hi else 2
    r0 = rng.uniform(0.13, 0.18)
    for i in range(segs + 1):
        t = i / segs
        path.append((bend * height * t * t, 0.0, height * t))
        radii.append(r0 * (1.0 - 0.62 * t) + 0.03)
        cols.append(c_scale(BARK_BROAD, 0.86 + 0.24 * t))
    tube(path, radii, slices, colors=cols, mesh=m)

    fork = (bend * height * 0.36, 0.0, height * 0.60)
    if hi:
        for b in range(rng.randint(3, 4)):
            a = 2.0 * math.pi * b / 3.0 + rng.uniform(-0.5, 0.5)
            out = rng.uniform(0.55, 0.95)
            up = rng.uniform(0.45, 0.80)
            tip = (fork[0] + out * math.cos(a), fork[1] + out * math.sin(a),
                   fork[2] + up)
            mid = (fork[0] + out * 0.45 * math.cos(a),
                   fork[1] + out * 0.45 * math.sin(a),
                   fork[2] + up * 0.62)
            tube([fork, mid, tip], [0.075, 0.05, 0.022], 5,
                 colors=c_scale(BARK_BROAD, 0.95), mesh=m)

    tint = c_scale(BROAD_GREEN, rng.uniform(0.88, 1.08))
    centre = (bend * height * 0.5, 0.0, height * 1.00)

    if not hi:
        # Distant stand-in: one smooth blob. Faceting it would cost three times
        # the vertices to describe detail that is well under a pixel. Its radii
        # and its small upward offset are matched to what the scattered blobs
        # below actually cover: they sit on the *surface* of a shell and are
        # biased towards the top of it, so the real crown reaches wider and
        # higher than the shell radius on its own suggests.
        _canopy_blob(m, (centre[0], centre[1], centre[2] + 0.16), 1.16, tint,
                     7, 5, flatten=0.56, faceted=False)
        return m

    # A broadleaf canopy is one wide, lumpy dome -- not a handful of separate
    # balls. Small blobs are scattered over the surface of an oblate shell so
    # they overlap into a single irregular mass, with one larger blob filling
    # the middle so the dome is not hollow when seen from below.
    spread = rng.uniform(0.76, 0.98)
    flat = rng.uniform(0.52, 0.68)
    _canopy_blob(m, centre, rng.uniform(0.50, 0.62), c_scale(tint, 0.92),
                 7, 4, flatten=0.78, lumps=0.10, rng=rng)

    n_blobs = rng.randint(15, 20)
    for i in range(n_blobs):
        # Golden angle keeps the azimuths from clustering.
        a = i * 2.3999632 + rng.uniform(-0.26, 0.26)
        v = rng.uniform(-0.34, 1.0)                 # bias towards the top
        sr = math.sqrt(max(0.0, 1.0 - v * v))
        rad = rng.uniform(0.22, 0.38)
        p = (centre[0] + spread * sr * math.cos(a),
             centre[1] + spread * sr * math.sin(a) * 0.92,
             centre[2] + spread * flat * v)
        # Sunlit crown, shaded skirt -- and the crown goes warmer, not just
        # brighter, which is most of why this reads as leaves.
        _canopy_blob(m, p, rad,
                     _leaf(tint, 0.34 + 0.46 * smoothstep(-0.6, 0.9, v)),
                     6, 4, flatten=0.86, lumps=0.16, rng=rng)
    return m


# --------------------------------------------------------------------------- #
#  shrub  (cheap ground cover -- breaks up bare terrain near the shoreline)
# --------------------------------------------------------------------------- #

def _build_shrub(rng, hi):
    """
    Low scrub, for breaking up bare ground near the shoreline.

    Built from leafy sprays rather than lumps. A cluster of faceted blobs works
    for a tree canopy, where each blob stands in for a whole branch's worth of
    leaves seen from far enough away, but a bush is only a metre across -- at
    that size the same blobs read as faceted boulders with moss on them, which
    is exactly what the first two passes looked like. Small arcing blades give it
    an open, leafy edge for a fraction of the vertices.
    """
    m = Mesh()
    tint = c_scale(SHRUB_GREEN, rng.uniform(0.86, 1.10))
    scale = rng.uniform(0.80, 1.25)

    if not hi:
        # Matched to the spread of the blades below rather than to the base mass,
        # which is the part of the detailed bush that actually forms its outline.
        # Rounder than the cost would suggest it needs to be: at six slices the
        # flattened blob is a hexagonal slab, and a straight-edged outline is far
        # more noticeable on a squat shape than a few extra triangles are.
        _canopy_blob(m, (0.0, 0.0, 0.15 * scale), 0.52 * scale, tint, 8, 4,
                     flatten=0.44, faceted=False)
        return m

    # One squat mass at the base so the bush is not hollow when looked into,
    # kept well below the height of the blades so it never forms the silhouette.
    # Not tinted right down to the deep-shade end: the lighting rig darkens its
    # underside as well, and the two together left a black hole under the bush.
    _canopy_blob(m, (0.0, 0.0, 0.14 * scale), 0.29 * scale,
                 _leaf(tint, 0.46), 7, 4, flatten=0.58, lumps=0.14, rng=rng)

    # Two rings of blades. The outer ones arch over and away, which is what gives
    # the bush its soft leafy outline; the inner ones are shorter and stand up
    # much more steeply, and they are there because without them the middle of
    # the bush is a gap with the base mass showing through it as a dark disc --
    # from above the whole thing then reads as a starfish rather than a shrub.
    for i in range(rng.randint(12, 16)):
        a = i * 2.3999632 + rng.uniform(-0.45, 0.45)
        rr = rng.uniform(0.02, 0.16) * scale
        _frond(m,
               (rr * math.cos(a), rr * math.sin(a),
                rng.uniform(0.04, 0.20) * scale),
               math.degrees(a) + rng.uniform(-30.0, 30.0),
               length=rng.uniform(0.34, 0.58) * scale,
               width=rng.uniform(0.09, 0.15) * scale,
               # Sprays leave low and arch over, so the outline is a soft mound
               # with leaf tips breaking it up rather than a hard shell.
               lift_deg=rng.uniform(38.0, 72.0),
               droop_deg=rng.uniform(55.0, 95.0),
               colour_root=_leaf(tint, 0.30 + 0.20 * rng.random()),
               colour_tip=_leaf(tint, 0.62 + 0.34 * rng.random()),
               samples=4, leaflets=3,
               curve_deg=rng.uniform(-45.0, 45.0),
               fold=0.42)

    for i in range(rng.randint(7, 10)):
        a = i * 1.7 + rng.uniform(-0.5, 0.5)
        rr = rng.uniform(0.0, 0.09) * scale
        _frond(m,
               (rr * math.cos(a), rr * math.sin(a), rng.uniform(0.10, 0.24) * scale),
               math.degrees(a) + rng.uniform(-40.0, 40.0),
               length=rng.uniform(0.20, 0.34) * scale,
               width=rng.uniform(0.08, 0.13) * scale,
               lift_deg=rng.uniform(64.0, 88.0),
               droop_deg=rng.uniform(30.0, 70.0),
               colour_root=_leaf(tint, 0.36 + 0.18 * rng.random()),
               colour_tip=_leaf(tint, 0.70 + 0.28 * rng.random()),
               samples=4, leaflets=3,
               curve_deg=rng.uniform(-55.0, 55.0),
               fold=0.44)
    return m


_BUILDERS = {
    "palm": _build_palm,
    "pine": _build_pine,
    "broadleaf": _build_broadleaf,
    "shrub": _build_shrub,
}


# --------------------------------------------------------------------------- #
#  compiled variants
# --------------------------------------------------------------------------- #

_lists = {}


def _tree_list(kind, variant, hi):
    key = (kind, variant, hi)
    lst = _lists.get(key)
    if lst is None:
        def build(kind=kind, variant=variant, hi=hi):
            # Same seed for both detail levels, so a tree's cheap stand-in has
            # the same proportions as its detailed version and swapping between
            # them does not pop.
            rng = random.Random(hash((kind, variant)) & 0xffffffff)
            _BUILDERS[kind](rng, hi).draw()
        lst = LazyList(build)
        _lists[key] = lst
    return lst


def pick_kind(biome, r_frac, rng):
    """
    Choose a species for a tree at radial fraction `r_frac` (0 = centre of the
    sub-island, 1 = shoreline).

    Real islands zone their vegetation: palms and scrub crowd the beach, taller
    timber fills the interior. Following that reads as deliberate rather than
    scattered.
    """
    shore = r_frac > 0.62
    if biome == BIOME_TROPICAL:
        if shore:
            return rng.choices(("palm", "shrub", "broadleaf"), (0.62, 0.28, 0.10))[0]
        return rng.choices(("palm", "broadleaf", "shrub"), (0.48, 0.42, 0.10))[0]
    if biome == BIOME_TEMPERATE:
        if shore:
            return rng.choices(("shrub", "broadleaf", "pine"), (0.46, 0.34, 0.20))[0]
        return rng.choices(("pine", "broadleaf", "shrub"), (0.58, 0.32, 0.10))[0]
    if shore:
        return rng.choices(("palm", "shrub", "broadleaf"), (0.40, 0.36, 0.24))[0]
    return rng.choices(("pine", "broadleaf", "palm", "shrub"), (0.32, 0.32, 0.24, 0.12))[0]


def generate_trees(rng, radius, biome, variant, count):
    """
    Scatter `count` trees over the dry part of a sub-island of `radius`.

    Returns records of (x, y, z, scale, yaw, lean, kind, variant) in the
    sub-island's local space -- i.e. relative to the dome centre, which sits
    R/2 below the waterline.
    """
    trees = []
    for _ in range(count):
        # sqrt(u) spreads the trees evenly over the projected disc. Without it
        # they pile up on the summit and leave the slopes bare.
        sr = MAX_TREE_RADIUS_FRAC * math.sqrt(rng.random())
        a = rng.uniform(0.0, 2.0 * math.pi)
        px, py, pz = surface_point(a, sr, variant)

        r_frac = sr / MAX_TREE_RADIUS_FRAC
        kind = pick_kind(biome, r_frac, rng)
        # Growth thins out towards the exposed shoreline.
        scale = rng.uniform(0.85, 1.35) * (1.0 - 0.28 * r_frac)
        if kind == "shrub":
            scale *= rng.uniform(0.9, 1.6)

        trees.append((px * radius, py * radius,
                      # Sunk slightly, so the trunk meets curved ground rather
                      # than balancing on a single point of it.
                      pz * radius - 0.14 * scale,
                      scale,
                      rng.uniform(0.0, 360.0),
                      rng.uniform(0.0, 6.0),
                      kind,
                      rng.randrange(VARIANTS)))
    return trees


def minimap_colour(biome):
    """A representative colour for a biome, for the minimap blobs."""
    if biome == BIOME_TROPICAL:
        return (0.24, 0.52, 0.24)
    if biome == BIOME_TEMPERATE:
        return (0.19, 0.42, 0.24)
    return (0.22, 0.48, 0.22)


def draw_trees_detailed(trees):
    """
    Per-tree transforms into the shared high-detail variant lists.

    Used for previews and as a fallback; in the game `bake_trees` is preferred,
    since it collapses the whole loop into a single glCallList.
    """
    for (x, y, z, scale, yaw, lean, kind, variant) in trees:
        glPushMatrix()
        glTranslatef(x, y, z)
        glRotatef(yaw, 0.0, 0.0, 1.0)
        if lean:
            glRotatef(lean, 1.0, 0.0, 0.0)
        glScalef(scale, scale, scale)
        _tree_list(kind, variant, True).draw()
        glPopMatrix()


def bake_trees(trees, hi):
    """
    Bake a whole sub-island's vegetation into one display list, so drawing it
    costs a single glCallList instead of seven Python-side GL calls per tree.

    Nested lists are the point here: the parent records only transforms and
    glCallList references, so the tree geometry itself is never duplicated no
    matter how many islands use it. The children must therefore be compiled
    first -- glCallList may be recorded inside a display list, but glNewList
    may not be nested.
    """
    children = [(x, y, z, scale, yaw, lean, _tree_list(kind, variant, hi))
                for (x, y, z, scale, yaw, lean, kind, variant) in trees]

    def prepare():
        for child in children:
            child[6].ensure()

    def build():
        for (x, y, z, scale, yaw, lean, lst) in children:
            glPushMatrix()
            glTranslatef(x, y, z)
            glRotatef(yaw, 0.0, 0.0, 1.0)
            if lean:
                glRotatef(lean, 1.0, 0.0, 0.0)
            glScalef(scale, scale, scale)
            lst.draw()
            glPopMatrix()

    return LazyList(build, prepare=prepare)


# --------------------------------------------------------------------------- #
#  terrain dome
# --------------------------------------------------------------------------- #

# How far the surface deviates from a perfect sphere, as a fraction of radius.
# Trees are placed on the same analytic surface (see `surface_point`), so this
# can be large enough to actually see without leaving them floating.
RELIEF = 0.055

# A handful of dome shapes. One shared unit dome would mean every island in the
# world had an identical shoreline; three phases plus a random yaw per
# sub-island is enough variety to hide the repetition, and still only three
# display lists for the whole map.
DOME_VARIANTS = 3

# Per-variant grass tinting, so islands differ in vegetation colour too.
_DOME_TINTS = ((1.00, 1.00, 1.00), (0.92, 1.04, 0.90), (1.08, 0.96, 0.86))


def _phase(variant):
    return (variant % DOME_VARIANTS) * 2.399963


def _terrain_noise(a, z, ph=0.0):
    """
    Low-frequency blotching, periodic around the dome so there is no seam.

    Only integer multiples of the azimuth appear, which keeps sin() continuous
    where the last ring meets the first.
    """
    v = (0.52 * math.sin(3.0 * a + z * 5.1 + ph)
         + 0.30 * math.sin(7.0 * a - z * 9.3 + ph * 1.7)
         + 0.18 * math.sin(11.0 * a + z * 3.7 - ph))
    return 0.5 + 0.5 * v


def _terrain_detail(a, z, ph=0.0):
    """Higher-frequency variation, for grass patchiness and exposed rock."""
    v = (0.55 * math.sin(17.0 * a - z * 14.0 + ph * 2.3)
         + 0.45 * math.sin(29.0 * a + z * 21.0 - ph * 1.3))
    return 0.5 + 0.5 * v


def _bump(a, z, ph=0.0):
    """Radial displacement multiplier at azimuth `a`, unit height `z`."""
    n = _terrain_noise(a, z, ph)
    d = _terrain_detail(a, z, ph)
    return 1.0 + RELIEF * ((n - 0.5) * 2.0 + 0.35 * (d - 0.5) * 2.0)


def surface_point(a, sr, variant=0):
    """
    The point on the displaced unit dome at azimuth `a` and horizontal radius
    `sr` (0 at the summit, 1 at the equator).

    Tree placement uses this so vegetation sits on the same bumpy ground the
    terrain mesh draws, rather than on the ideal sphere underneath it.
    """
    ph = _phase(variant)
    z = math.sqrt(max(0.0, 1.0 - sr * sr))
    b = _bump(a, z, ph)
    return (sr * math.cos(a) * b, sr * math.sin(a) * b, z * b)


def _terrain_colour(z, n, d, tint):
    """
    Colour by height, with the waterline at z = 0.5 in unit-sphere space.

    Bands: wet sand at the water's edge, dry sand up to roughly the treeline,
    then grass. The low-frequency term wobbles the treeline so the beach is not
    a perfect ring; the detail term mottles the grass and lets rock break
    through on the higher ground.
    """
    if z < 0.50:
        base = c_lerp(SAND_WET, SAND_DRY, smoothstep(0.40, 0.50, z))
    else:
        grass_lo = (GRASS_LO[0] * tint[0], GRASS_LO[1] * tint[1], GRASS_LO[2] * tint[2])
        grass_hi = (GRASS_HI[0] * tint[0], GRASS_HI[1] * tint[1], GRASS_HI[2] * tint[2])
        base = c_lerp(SAND_DRY, grass_lo,
                      smoothstep(0.545, 0.605 + 0.030 * n, z))
        base = c_lerp(base, grass_hi,
                      smoothstep(0.60, 0.99, z) * (0.45 + 0.55 * d))
        # Patchy tone so the grass is not one flat field.
        base = c_scale(base, 0.86 + 0.30 * d)
        rock = smoothstep(0.62, 0.93, n * 0.55 + d * 0.45) * smoothstep(0.60, 0.84, z)
        base = c_lerp(base, ROCK, rock * 0.80)
    return c_scale(base, 0.90 + 0.20 * n)


def _dome_mesh(variant):
    """
    A unit-radius dome, scaled per sub-island at draw time.

    Only the cap above z = 0.30 is generated: the sub-island's centre sits at
    -R/2, so everything below z = 0.5 is hidden by the water plane anyway.

    Returns the mesh rather than drawing it, so the offline preview harness can
    transform it without a GL context.
    """
    m = Mesh()
    slices, stacks = 40, 22
    z_lo, z_hi = 0.30, 1.0
    ph = _phase(variant)
    tint = _DOME_TINTS[variant % len(_DOME_TINTS)]

    rows = []
    for i in range(stacks + 1):
        z = min(1.0, z_lo + (z_hi - z_lo) * (i / stacks))
        sr = math.sqrt(max(0.0, 1.0 - z * z))
        row = []
        if sr < 1e-5:
            n = _terrain_noise(0.0, z, ph)
            d = _terrain_detail(0.0, z, ph)
            b = _bump(0.0, z, ph)
            row = [m.vert((0.0, 0.0, z * b),
                          _terrain_colour(z, n, d, tint))] * slices
        else:
            for j in range(slices):
                a = 2.0 * math.pi * j / slices
                n = _terrain_noise(a, z, ph)
                d = _terrain_detail(a, z, ph)
                row.append(m.vert(surface_point(a, sr, variant),
                                  _terrain_colour(z, n, d, tint)))
        rows.append(row)

    for i in range(stacks):
        ra, rb = rows[i], rows[i + 1]
        for j in range(slices):
            k = (j + 1) % slices
            m.quad(ra[j], ra[k], rb[k], rb[j])

    return m.finish()


def _build_dome(variant):
    _dome_mesh(variant).emit()


_domes = {}


def dome_list(variant):
    """The compiled terrain dome for one of the DOME_VARIANTS shapes."""
    v = variant % DOME_VARIANTS
    lst = _domes.get(v)
    if lst is None:
        lst = LazyList(lambda v=v: _build_dome(v))
        _domes[v] = lst
    return lst
