"""
ship_models.py
==============

Hull and superstructure geometry for the two playable ship classes.

The previous ships were stacks of `glutSolidCube` and `glutSolidCone` calls
issued every frame. A box with a cone glued to one end is why they read as toys:
a real hull has no straight lines anywhere. Its deck edge rises towards the bow
(*sheer*), its cross-section changes from a deep V forward to a full, flat-bottomed
box amidships to a flat transom aft, its bow overhangs the waterline (*flare*),
and the stem is a raked curve rather than a vertical face.

So instead of primitives, both ships are **lofted**: a longitudinal profile
defines the deck line, the half-breadth and the keel at every station along the
length, a cross-section curve sweeps between keel and deck edge, and the whole
thing is stitched into one smooth-shaded mesh. Everything is expressed as a
fraction of overall length, so a class is described by proportions rather than
absolute numbers and one uniform `glScalef` places it at any size.

Two classes, deliberately contrasted so they are distinguishable at a glance
even in silhouette -- which matters, because the gameplay camera sits between
0.25 and 20 degrees of pitch, so ships are almost always seen against the sky:

* **Destroyer** -- WWII, Fletcher-flavoured. Raked stem, pronounced sheer, a
  forecastle break, two raked funnels, a tripod foremast with mattress radar,
  quintuple torpedo tubes amidships, depth charge racks on the quarterdeck.
  Busy, vertical, characterful.
* **Battleship** -- modern, Zumwalt-flavoured. Tumblehome sides that slope
  *inward* going up, near-plumb wave-piercing bow, one monolithic faceted
  deckhouse, an enclosed pyramidal mast carrying flat panel arrays, flush VLS
  cells and a helipad. Clean, angular, heavy.

Both are compiled into display lists at two levels of detail, and turrets are
built separately so they can be trained on the target independently of the hull.
"""

from OpenGL.GL import *

import math

from render_utils import (Mesh, LazyList, box, tube, straight_tube, ellipsoid,
                          bezier2, c_scale, c_lerp, smoothstep)

DESTROYER = "destroyer"
BATTLESHIP = "battleship"

# The hull occupies x in [-0.5, +0.5]; +x is forward. Everything else in this
# module is a fraction of that overall length.
STERN_X = -0.50
BOW_X = 0.50


# --------------------------------------------------------------------------- #
#  palette
# --------------------------------------------------------------------------- #

class Palette:
    """
    One ship's colour scheme, with a `dead` variant.

    Sinking ships used to be drawn by swapping a handful of glColor values.
    Vertex colours are baked into the display lists here, so instead the whole
    palette is desaturated and darkened towards soot at build time and the
    wreck gets its own compiled list.
    """

    def __init__(self, hull, deck, house, mast, trim, boot, below, accent,
                 dead=False):
        self.dead = dead
        self.hull = self._t(hull)
        self.deck = self._t(deck)
        self.house = self._t(house)
        self.mast = self._t(mast)
        self.trim = self._t(trim)
        self.boot = self._t(boot)
        self.below = self._t(below)
        self.accent = self._t(accent)

    def _t(self, col):
        if not self.dead:
            return col
        # Scorched: pull towards a dark neutral soot rather than just dimming,
        # so a burnt-out hulk does not look like the same ship at dusk.
        soot = (0.11, 0.10, 0.10)
        return c_lerp(c_scale(col, 0.45), soot, 0.45)


def _destroyer_palette(dead=False):
    return Palette(
        hull=(0.51, 0.54, 0.58),        # haze grey, faintly blue
        deck=(0.29, 0.31, 0.34),        # dark blue-grey steel deck
        house=(0.55, 0.58, 0.61),
        mast=(0.44, 0.47, 0.50),
        trim=(0.15, 0.15, 0.16),        # funnel caps, gun barrels
        boot=(0.10, 0.10, 0.11),        # boot topping at the waterline
        below=(0.33, 0.16, 0.14),       # anti-fouling red
        accent=(0.68, 0.70, 0.72),
        dead=dead)


def _battleship_palette(dead=False):
    # Kept a clear step darker and cooler than the destroyer -- a modern ship's
    # low-visibility grey -- but not so dark that the faceting stops reading.
    # Almost every panel on this ship faces partly downward, and a sloped panel
    # catches far less sun than a vertical one, so the paint has to start
    # brighter than it looks like it should on paper.
    return Palette(
        hull=(0.44, 0.47, 0.50),
        deck=(0.24, 0.26, 0.28),        # dark non-skid
        house=(0.43, 0.46, 0.49),
        mast=(0.39, 0.42, 0.45),
        trim=(0.14, 0.14, 0.15),
        boot=(0.09, 0.09, 0.10),
        below=(0.31, 0.15, 0.13),
        accent=(0.58, 0.61, 0.64),
        dead=dead)


# --------------------------------------------------------------------------- #
#  profile curves
# --------------------------------------------------------------------------- #

def _curve(keys, t):
    """
    Smooth piecewise interpolation through (t, value) keyframes.

    Hull shaping lives or dies on being able to tune one number at one station
    without disturbing the rest, so the profiles are keyframed rather than
    written as closed-form functions. `keys` must be sorted on t.
    """
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        t0, v0 = keys[i]
        t1, v1 = keys[i + 1]
        if t0 <= t <= t1:
            return v0 + (v1 - v0) * smoothstep(t0, t1, t)
    return keys[-1][1]


class HullSpec:
    """
    A hull class as proportions of overall length.

    `t` runs 0 at the stern to 1 at the bow throughout.
    """

    def __init__(self, half_beam, freeboard, draft, rake,
                 sheer, beam, keel, flare, tumble, fullness, rake_profile):
        self.half_beam = half_beam      # max half-breadth
        self.freeboard = freeboard      # deck edge above waterline, amidships
        self.draft = draft              # keel below waterline, amidships
        self.rake = rake                # how far the lower body sweeps aft
        self.sheer = sheer              # deck height, x freeboard
        self.beam = beam                # half-breadth, x half_beam
        self.keel = keel                # keel height, x draft (negative = down)
        self.flare = flare              # outward bulge of the topsides
        self.tumble = tumble            # inward lean of the topsides
        self.fullness = fullness        # section shape: 0 = sharp V, 1 = full box
        self.rake_profile = rake_profile

    # -- profile lookups ---------------------------------------------------- #

    def deck_z(self, t):
        return self.freeboard * _curve(self.sheer, t)

    def half_beam_at(self, t):
        return self.half_beam * _curve(self.beam, t)

    def keel_z(self, t):
        return self.draft * _curve(self.keel, t)

    def section(self, t, v):
        """
        A point on the cross-section at station `t`, `v` running 0 at the keel
        to 1 at the deck edge. Returns (y, z) in hull units.

        The section is a quadratic Bezier from keel to deck edge whose control
        point slides with `fullness`: pushed outboard it gives the full, flat
        floored, hard-bilged midship section, pulled in it gives the deep V that
        a bow needs to cut water.
        """
        full = _curve(self.fullness, t)
        flare = _curve(self.flare, t)
        tumble = _curve(self.tumble, t)

        ctrl = (0.26 + 0.82 * full, 0.08 + 0.26 * full)
        y, zf = bezier2((0.0, 0.0), ctrl, (1.0, 1.0), v)

        # Flare pushes the topsides out; tumblehome pulls them in. Both act only
        # on the upper part of the section, which is what makes a flared bow
        # overhang its own waterline.
        y *= 1.0 + flare * (v ** 2.2)
        y *= 1.0 - tumble * smoothstep(0.38, 1.0, v)

        kz = self.keel_z(t)
        z = kz + (self.deck_z(t) - kz) * zf
        return y * self.half_beam_at(t), z

    def x_at(self, t, v):
        """
        Longitudinal position, shifted aft low down by the rake profile.

        Without this the stem would be a vertical face at the forwardmost
        station -- a plumb bow. Sweeping the keel aft relative to the deck is
        what produces the raked stem and cut-away forefoot of a WWII hull.
        """
        x = STERN_X + (BOW_X - STERN_X) * t
        return x - self.rake * _curve(self.rake_profile, t) * (1.0 - v)

    def point(self, t, v, side=1.0):
        y, z = self.section(t, v)
        return (self.x_at(t, v), y * side, z)

    def deck_half_beam(self, t):
        return self.section(t, 1.0)[0]


# Fletcher-ish: marked sheer, a forecastle break just forward of the bridge,
# raked stem, cut-away forefoot. A real Fletcher is 9.5:1 on the waterline, but
# the game's collision box is 4:1, so the beam here is a deliberate compromise --
# fine enough to look fast, full enough that the model roughly fills the box it
# is being shot at through.
DESTROYER_HULL = HullSpec(
    half_beam=0.0850,
    freeboard=0.0335,
    draft=0.0430,
    rake=0.052,
    sheer=[(0.00, 1.00), (0.10, 0.93), (0.30, 0.88), (0.50, 0.90),
           (0.68, 0.97), (0.715, 1.00), (0.735, 1.30), (0.86, 1.42),
           (0.95, 1.60), (1.00, 1.74)],
    beam=[(0.00, 0.60), (0.04, 0.74), (0.12, 0.90), (0.26, 0.99),
          (0.44, 1.00), (0.58, 0.98), (0.72, 0.88), (0.85, 0.66),
          (0.94, 0.34), (0.985, 0.09), (1.00, 0.00)],
    keel=[(0.00, -0.66), (0.06, -0.92), (0.16, -1.00), (0.60, -1.00),
          (0.76, -0.94), (0.88, -0.70), (0.96, -0.24), (1.00, 0.42)],
    flare=[(0.00, 0.02), (0.30, 0.03), (0.55, 0.06), (0.75, 0.16),
           (0.90, 0.30), (1.00, 0.40)],
    tumble=[(0.00, 0.04), (0.35, 0.05), (0.70, 0.03), (1.00, 0.00)],
    fullness=[(0.00, 0.80), (0.10, 0.94), (0.34, 1.00), (0.55, 0.96),
              (0.72, 0.70), (0.86, 0.40), (0.95, 0.18), (1.00, 0.08)],
    rake_profile=[(0.00, 0.30), (0.10, 0.05), (0.70, 0.00), (0.88, 0.25),
                  (1.00, 1.00)],
)

# Zumwalt-ish: tumblehome topsides, near-plumb wave-piercing stem, deep flat
# transom, and almost no sheer -- a flat, purposeful deck line.
BATTLESHIP_HULL = HullSpec(
    half_beam=0.0950,
    freeboard=0.0380,
    draft=0.0425,
    rake=0.018,
    sheer=[(0.00, 0.98), (0.20, 0.97), (0.50, 0.99), (0.78, 1.05),
           (0.92, 1.14), (1.00, 1.22)],
    beam=[(0.00, 0.82), (0.06, 0.92), (0.18, 0.99), (0.40, 1.00),
          (0.62, 0.98), (0.78, 0.88), (0.90, 0.60), (0.97, 0.22),
          (1.00, 0.00)],
    keel=[(0.00, -0.80), (0.05, -0.98), (0.14, -1.00), (0.66, -1.00),
          (0.82, -0.96), (0.93, -0.78), (0.98, -0.34), (1.00, 0.30)],
    flare=[(0.00, 0.00), (0.60, 0.00), (0.86, 0.04), (1.00, 0.10)],
    # The signature feature: the topsides lean sharply inboard over most of the
    # length, so the deck is much narrower than the waterline. Held to about a
    # quarter rather than the real ship's third, or the deck ends up narrower
    # than the destroyer's despite the ship being half again as long.
    tumble=[(0.00, 0.18), (0.12, 0.24), (0.40, 0.25), (0.66, 0.23),
            (0.84, 0.16), (0.95, 0.08), (1.00, 0.03)],
    fullness=[(0.00, 0.92), (0.10, 0.98), (0.36, 1.00), (0.58, 0.95),
              (0.76, 0.72), (0.90, 0.40), (1.00, 0.12)],
    rake_profile=[(0.00, 0.40), (0.12, 0.05), (0.80, 0.00), (1.00, 1.00)],
)

SPECS = {DESTROYER: DESTROYER_HULL, BATTLESHIP: BATTLESHIP_HULL}


# --------------------------------------------------------------------------- #
#  weathering
# --------------------------------------------------------------------------- #

def _streak(x, z):
    """
    Cheap deterministic grime, so the topsides are not one flat field of grey.

    Vertical streaking dominates on a real hull (rain carries rust and salt down
    the sides), hence the much higher frequency in x than in z.
    """
    v = (0.55 * math.sin(x * 118.0) + 0.30 * math.sin(x * 271.0 + 1.7)
         + 0.15 * math.sin(z * 90.0 + x * 37.0))
    return 0.5 + 0.5 * v


def _hull_colour(pal, spec, t, v, x, z):
    """
    Colour a point on the shell by its height relative to the waterline.

    Three bands: anti-fouling below, a dark boot topping straddling the
    waterline, painted topsides above. The boot topping is the single strongest
    cue that a hull is floating in the water rather than resting on it.
    """
    if z < -0.004:
        col = pal.below
        # Slight darkening with depth; the underwater body is barely lit anyway.
        col = c_scale(col, 0.80 + 0.20 * smoothstep(-spec.draft, 0.0, z))
    else:
        col = pal.hull
        s = _streak(x, z)
        col = c_scale(col, 0.93 + 0.13 * s)
        # Fake contact shading just under the deck edge, where a real deck
        # overhang would occlude the sky.
        col = c_scale(col, 1.0 - 0.13 * smoothstep(0.86, 1.0, v))
        # Rust weeping from the hawse pipe, near the bow at deck level.
        if t > 0.86 and v > 0.55:
            rust = smoothstep(0.86, 0.97, t) * smoothstep(0.55, 0.95, v)
            col = c_lerp(col, (0.36, 0.22, 0.15), rust * 0.35 * s)

    # Boot topping: a narrow dark band straddling the waterline. Keep it tight
    # -- the painted band on a real ship is a small fraction of the freeboard,
    # and widening it swallows the topsides and makes the whole hull read black.
    half = spec.freeboard * 0.22
    if abs(z) < half:
        col = c_lerp(col, pal.boot, 1.0 - smoothstep(half * 0.40, half, abs(z)))
    return col


# --------------------------------------------------------------------------- #
#  hull shell, deck and transom
# --------------------------------------------------------------------------- #

def _build_shell(spec, pal, stations, rings):
    """
    The lofted outer shell, from the starboard deck edge round the keel to the
    port deck edge.

    Columns run continuously across the keel rather than being built as two
    mirrored halves, so the vertices along the centreline are shared and the
    normals blend smoothly instead of leaving a crease down the bottom of the
    boat.
    """
    m = Mesh()
    cols = 2 * rings
    grid = []
    for i in range(stations + 1):
        t = i / stations
        row = []
        for c in range(cols + 1):
            v = abs(rings - c) / rings
            side = 1.0 if c < rings else -1.0
            x, y, z = spec.point(t, v, side)
            row.append(m.vert((x, y, z),
                              _hull_colour(pal, spec, t, v, x, z)))
        grid.append(row)

    for i in range(stations):
        ra, rb = grid[i], grid[i + 1]
        for c in range(cols):
            # Wound so the outward face is front-facing: going aft-to-forward
            # along the hull with the section running starboard-deck -> keel ->
            # port-deck puts the outside on the left.
            m.quad(ra[c], rb[c], rb[c + 1], ra[c + 1])
    return m, grid


def _build_deck(spec, pal, stations, x_from=None, x_to=None):
    """
    The weather deck, as its own mesh so the deck edge stays a crisp chine.

    Sharing vertices with the shell would average the deck's up-facing normal
    with the hull side's outward-facing one and round off the one edge that
    most needs to read as an edge.
    """
    m = Mesh()
    # A real deck is cambered -- crowned at the centreline so water runs off.
    camber = spec.half_beam * 0.10
    port, stbd, mid = [], [], []
    for i in range(stations + 1):
        t = i / stations
        hb = spec.deck_half_beam(t)
        z = spec.deck_z(t)
        x = spec.x_at(t, 1.0)
        col = c_scale(pal.deck, 0.94 + 0.12 * _streak(x * 3.1, z))
        stbd.append(m.vert((x, hb, z), col))
        mid.append(m.vert((x, 0.0, z + camber * (hb / max(1e-6, spec.half_beam))),
                          c_scale(col, 1.04)))
        port.append(m.vert((x, -hb, z), col))

    # Wound mid->starboard and port->mid so the face normal comes out upward.
    # Strip order matters: `strip(a, b)` walks a[j], a[j+1], b[j+1], b[j], so
    # feeding the rows in the other order points the whole deck at the seabed.
    m.strip(mid, stbd)
    m.strip(port, mid)
    return m


def _build_transom(spec, pal, rings):
    """The flat stern face that closes the shell."""
    m = Mesh()
    ring = []
    for c in range(2 * rings + 1):
        v = abs(rings - c) / rings
        side = 1.0 if c < rings else -1.0
        x, y, z = spec.point(0.0, v, side)
        ring.append(m.vert((x, y, z), _hull_colour(pal, spec, 0.0, v, x, z)))
    centre = m.vert((spec.x_at(0.0, 0.5), 0.0,
                     (spec.keel_z(0.0) + spec.deck_z(0.0)) * 0.5),
                    c_scale(pal.hull, 0.86))

    # The shell columns run starboard deck edge -> keel -> port deck edge, so the
    # outline the shell hands over is *open* along the top. Fanning it alone
    # leaves a wedge-shaped hole between the two deck edges through which you see
    # the inside of the hull, so the run has to be closed across the deck line --
    # by way of a centreline vertex lifted to match the deck camber in
    # `_build_deck`, otherwise a small notch opens up on the centreline instead.
    hb = spec.deck_half_beam(0.0)
    camber = spec.half_beam * 0.10 * (hb / max(1e-6, spec.half_beam))
    top = m.vert((spec.x_at(0.0, 1.0), 0.0, spec.deck_z(0.0) + camber),
                 c_scale(pal.hull, 0.92))

    # Fanned starboard-to-port around the outline, which is the order that puts
    # the face normal aft rather than into the ship.
    for c in range(2 * rings):
        m.tri(centre, ring[c], ring[c + 1])
    m.tri(centre, ring[2 * rings], top)
    m.tri(centre, top, ring[0])
    return m


# --------------------------------------------------------------------------- #
#  superstructure primitives
# --------------------------------------------------------------------------- #
#
# Everything above the deck is built from one primitive: a prism swept through a
# stack of plan-view polygons. Deckhouses, funnels, masts, gun houses and radar
# panels are all the same operation with different plans, which keeps the two
# ships stylistically consistent and means only one piece of code has to get its
# winding right.

def _deck_z_x(spec, x):
    """Deck height at a longitudinal position (t and x differ only by 0.5)."""
    return spec.deck_z(min(1.0, max(0.0, x - STERN_X)))


def _deck_hw_x(spec, x):
    """Deck half-breadth at a longitudinal position."""
    return spec.deck_half_beam(min(1.0, max(0.0, x - STERN_X)))


def _plan(x0, x1, hw0, hw1=None, cut=0.10, yc=0.0):
    """
    A plan-view octagon from x0 (aft) to x1 (forward), corners chamfered.

    Counter-clockwise seen from above, which is what `_prism` needs for its
    outward-facing sides. The chamfer is what stops every deckhouse from reading
    as a shoebox; on the battleship it is pushed hard enough to become the
    faceted, radar-deflecting look. `yc` shifts the whole plan off the centreline
    for things that come in port/starboard pairs.
    """
    if hw1 is None:
        hw1 = hw0
    d = min(abs(x1 - x0), hw0 + hw1) * cut * 0.5
    return [(x1 - d, yc - hw1), (x1, yc - hw1 + d), (x1, yc + hw1 - d),
            (x1 - d, yc + hw1), (x0 + d, yc + hw0), (x0, yc + hw0 - d),
            (x0, yc - hw0 + d), (x0 + d, yc - hw0)]


def _prism(m, levels, col, top_col=None, cap_top=True, cap_bottom=False,
           ao=0.14):
    """
    Sweep a stack of `(z, plan)` levels into a faceted solid.

    Every side quad gets its own four vertices, so the panel edges stay sharp
    instead of being smoothed away -- superstructures are welded plate, not
    inflatable. `ao` darkens the lower levels a little, standing in for the light
    a deck traps down in its own corners.
    """
    n = len(levels)
    if n < 2:
        return m
    npt = len(levels[0][1])
    span = max(1, n - 1)
    for i in range(n - 1):
        z0, p0 = levels[i]
        z1, p1 = levels[i + 1]
        c0 = c_scale(col, 1.0 - ao * (1.0 - i / span))
        c1 = c_scale(col, 1.0 - ao * (1.0 - (i + 1) / span))
        for j in range(npt):
            k = (j + 1) % npt
            if (abs(p0[j][0] - p0[k][0]) < 1e-7
                    and abs(p0[j][1] - p0[k][1]) < 1e-7
                    and abs(p1[j][0] - p1[k][0]) < 1e-7
                    and abs(p1[j][1] - p1[k][1]) < 1e-7):
                continue                      # collapsed chamfer, no facet here
            a = m.vert((p0[j][0], p0[j][1], z0), c0)
            b = m.vert((p0[k][0], p0[k][1], z0), c0)
            c = m.vert((p1[k][0], p1[k][1], z1), c1)
            d = m.vert((p1[j][0], p1[j][1], z1), c1)
            m.quad(a, b, c, d)

    if cap_top:
        z, p = levels[-1]
        tc = top_col if top_col is not None else c_scale(col, 1.07)
        ring = [m.vert((q[0], q[1], z), tc) for q in p]
        ctr = m.vert((sum(q[0] for q in p) / npt,
                      sum(q[1] for q in p) / npt, z), tc)
        m.fan(ctr, ring)
    if cap_bottom:
        z, p = levels[0]
        bc = c_scale(col, 0.55)
        ring = [m.vert((q[0], q[1], z), bc) for q in p]
        ctr = m.vert((sum(q[0] for q in p) / npt,
                      sum(q[1] for q in p) / npt, z), bc)
        for j in range(npt):
            m.tri(ctr, ring[(j + 1) % npt], ring[j])
    return m


def _house(m, x0, x1, z0, z1, hw0, hw1, col, cut=0.10, top_col=None,
           taper=1.0, ao=0.14, cap_top=True, yc=0.0):
    """
    A deckhouse: one prism from z0 to z1 whose top plan is `taper` x the bottom.

    `taper < 1` gives tumblehome (walls leaning inboard, the modern look);
    `taper > 1` gives a flared, top-heavy WWII bridge front.
    """
    inset = (x1 - x0) * (1.0 - taper) * 0.5
    return _prism(m, [(z0, _plan(x0, x1, hw0, hw1, cut, yc)),
                      (z1, _plan(x0 + inset, x1 - inset,
                                 hw0 * taper, hw1 * taper, cut, yc))],
                  col, top_col=top_col, ao=ao, cap_top=cap_top)


def _band(m, x0, x1, z0, z1, hw0, hw1, col, cut=0.10, grow=1.0006, yc=0.0):
    """
    A thin skirt of colour wrapped round a deckhouse -- window strips, funnel
    caps, boot lines. Pushed a hair proud of the wall it decorates so it wins
    the depth test without needing polygon offset.
    """
    return _prism(m, [(z0, _plan(x0, x1, hw0 * grow, hw1 * grow, cut, yc)),
                      (z1, _plan(x0, x1, hw0 * grow, hw1 * grow, cut, yc))],
                  col, cap_top=False, ao=0.0)


def _funnel(m, x, z0, z1, hw0, hw1, rake, col, cap_col, cut=0.34, slices=3):
    """
    A raked, tapering funnel with a dark cap.

    Rake is the single cue that reads as "fast warship" from a distance, so the
    top plan is shifted aft rather than the whole thing being rotated -- which
    keeps the base sitting flat on the deck.
    """
    levels = []
    for i in range(slices + 1):
        f = i / slices
        z = z0 + (z1 - z0) * f
        hw = hw0 + (hw1 - hw0) * f
        cx = x - rake * f
        # Funnels are oval in plan: longer fore-and-aft than they are wide.
        levels.append((z, _plan(cx - hw * 1.45, cx + hw * 1.45, hw, hw, cut)))
    _prism(m, levels, col, cap_top=False, ao=0.16)
    z, p = levels[-1]
    hw = hw1
    cx = x - rake
    # The cap: a slightly proud ring of soot-black, then the closed top.
    _prism(m, [(z - (z1 - z0) * 0.06,
                _plan(cx - hw * 1.52, cx + hw * 1.52, hw * 1.07, hw * 1.07, cut)),
               (z, _plan(cx - hw * 1.5, cx + hw * 1.5, hw * 1.05, hw * 1.05, cut))],
              cap_col, top_col=c_scale(cap_col, 0.55), ao=0.0)
    return m


def _railing(m, spec, t0, t1, col, height=0.0125, inset=0.0035, steps=None,
             solid=False, z_off=0.0):
    """
    Deck-edge railings, as thin ribbons standing in the plane of the deck edge.

    The gameplay camera is clamped between 0.25 and 20 degrees of pitch, so ships
    are nearly always seen from close to sea level. That makes *vertical* ribbons
    the right cheat: a horizontal one would vanish edge-on, but these stay a full
    pixel or two tall and give the deck line the fine detail that separates a
    model from a block. Two-sided lighting means they read from either beam.
    """
    if steps is None:
        steps = max(4, int((t1 - t0) * 90.0))
    pts = []
    for i in range(steps + 1):
        t = t0 + (t1 - t0) * i / steps
        hw = max(0.0, spec.deck_half_beam(t) - inset)
        pts.append((spec.x_at(t, 1.0), hw, spec.deck_z(t) + z_off))

    bright = c_scale(col, 1.12)
    for side in (1.0, -1.0):
        if solid:
            lo = [m.vert((x, hw * side, z), c_scale(col, 0.88)) for x, hw, z in pts]
            hi = [m.vert((x, hw * side, z + height), bright) for x, hw, z in pts]
            m.strip(lo, hi)
            continue
        for frac, th in ((1.0, 0.0022), (0.52, 0.0016)):
            lo = [m.vert((x, hw * side, z + height * frac - th), col)
                  for x, hw, z in pts]
            hi = [m.vert((x, hw * side, z + height * frac), bright)
                  for x, hw, z in pts]
            m.strip(lo, hi)
        # Stanchions every few steps, so the gaps read as gaps.
        w = (pts[-1][0] - pts[0][0]) / max(1, steps) * 0.28
        for i in range(0, steps + 1, 3):
            x, hw, z = pts[i]
            a = m.vert((x - w, hw * side, z), col)
            b = m.vert((x + w, hw * side, z), col)
            c = m.vert((x + w, hw * side, z + height), bright)
            d = m.vert((x - w, hw * side, z + height), bright)
            m.quad(a, b, c, d)
    return m


def _grid_panel(m, x0, x1, y0, y1, nx, ny, col, z, gap=0.28, lid=None):
    """
    A flush grid of hatches -- VLS cells, deck gratings.

    Drawn as individual quads with the deck showing between them, because the
    gaps are what make it read as a grid rather than a dark rectangle.
    """
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny
    for i in range(nx):
        for j in range(ny):
            ax = x0 + dx * (i + gap * 0.5)
            bx = x0 + dx * (i + 1 - gap * 0.5)
            ay = y0 + dy * (j + gap * 0.5)
            by = y0 + dy * (j + 1 - gap * 0.5)
            c = col if lid is None or (i + j) % 3 else lid
            a = m.vert((ax, ay, z), c)
            b = m.vert((bx, ay, z), c)
            cc = m.vert((bx, by, z), c)
            d = m.vert((ax, by, z), c)
            m.quad(a, b, cc, d)
    return m


def _disc(m, cx, cy, z, r, col, slices=18, r_inner=None, ring_col=None):
    """A flat disc, optionally with a contrasting outer ring: the helipad."""
    ring = [m.vert((cx + r * math.cos(2 * math.pi * j / slices),
                    cy + r * math.sin(2 * math.pi * j / slices), z),
                   ring_col if ring_col is not None else col)
            for j in range(slices)]
    if r_inner:
        inner = [m.vert((cx + r_inner * math.cos(2 * math.pi * j / slices),
                         cy + r_inner * math.sin(2 * math.pi * j / slices), z),
                        col) for j in range(slices)]
        m.strip(ring + [ring[0]], inner + [inner[0]])
        ctr = m.vert((cx, cy, z), col)
        m.fan(ctr, inner)
    else:
        ctr = m.vert((cx, cy, z), col)
        m.fan(ctr, ring)
    return m


# --------------------------------------------------------------------------- #
#  destroyer topsides  (WWII, Fletcher-flavoured)
# --------------------------------------------------------------------------- #

def _destroyer_top(m, spec, pal, detail):
    """
    Everything above the destroyer's deck.

    Laid out the way the real thing was: guns at the ends, bridge tower forward
    of amidships, two raked funnels with the torpedo tubes between them, depth
    charge racks right aft. The silhouette is deliberately busy and vertical --
    that is what distinguishes it from the battleship at gameplay range, where
    the two are only a few dozen pixels tall.
    """
    hi = detail >= 1
    house, mast, trim, accent = pal.house, pal.mast, pal.trim, pal.accent
    deck = pal.deck
    glass = c_lerp(pal.trim, (0.10, 0.16, 0.22), 0.7)

    def dz(x):
        return _deck_z_x(spec, x)

    # -- forecastle: breakwater and ground tackle ------------------------- #
    # A breakwater is a shin-high chevron that throws boarding seas outboard.
    # It is a tiny piece of geometry that does a lot of work: it tells the eye
    # that the flat area forward is a *working deck*, not a lid.
    bw_x = 0.305
    bw_hw = _deck_hw_x(spec, bw_x) * 0.86
    z0 = dz(bw_x)
    for side in (1.0, -1.0):
        a = m.vert((bw_x - 0.018, 0.0, z0), c_scale(house, 0.95))
        b = m.vert((bw_x + 0.012, bw_hw * side, z0), c_scale(house, 0.95))
        c = m.vert((bw_x + 0.012, bw_hw * side, z0 + 0.012), accent)
        d = m.vert((bw_x - 0.018, 0.0, z0 + 0.014), accent)
        # Mirroring in y reverses the traversal direction, so the port half has
        # to be wound the other way round to keep facing forward into the sea.
        if side > 0.0:
            m.quad(a, b, c, d)
        else:
            m.quad(a, d, c, b)
    if hi:
        # Windlass and a pair of anchors sitting in their hawses.
        _house(m, 0.395, 0.425, dz(0.41), dz(0.41) + 0.010,
               0.014, 0.012, mast, cut=0.4)
        for side in (1.0, -1.0):
            # Stowed against the shell plating, so it has to be light enough not
            # to read as a hole punched in the bow.
            hy = _deck_hw_x(spec, 0.455) * 0.70 * side
            _house(m, 0.443, 0.465, dz(0.46) - 0.020, dz(0.46) - 0.011,
                   0.005, 0.004, c_scale(mast, 0.86), cut=0.5, yc=hy)

    # -- bridge tower ------------------------------------------------------ #
    # Three tiers, each stepped in and up: main deckhouse, pilothouse, then the
    # open bridge with the director on top. Stepping is what gives the WWII
    # destroyer its layered, top-heavy look.
    b_aft, b_fwd = 0.075, 0.238
    b_z = dz(0.16)
    _house(m, b_aft, b_fwd, b_z, b_z + 0.030,
           _deck_hw_x(spec, b_aft) * 0.80, _deck_hw_x(spec, b_fwd) * 0.72,
           house, cut=0.16, taper=0.98)
    p_aft, p_fwd = 0.108, 0.212
    p_z = b_z + 0.030
    _house(m, p_aft, p_fwd, p_z, p_z + 0.019, 0.036, 0.031, house,
           cut=0.30, taper=0.97)
    # Bridge windows: a dark strip right round the front of the pilothouse.
    _band(m, p_aft + 0.004, p_fwd, p_z + 0.010, p_z + 0.016, 0.036, 0.031,
          glass, cut=0.30)
    o_z = p_z + 0.019
    _house(m, 0.128, 0.190, o_z, o_z + 0.013, 0.026, 0.022, house, cut=0.34)
    if hi:
        # Main battery director: a squat box with a rangefinder poking out each
        # side, the most recognisable thing on a WWII bridge roof.
        d_z = o_z + 0.013
        _house(m, 0.145, 0.175, d_z, d_z + 0.014, 0.015, 0.013, mast, cut=0.4)
        # One wide, flat arm rather than two stubs: the rangefinder was a single
        # long optical baseline straight through the director.
        _band(m, 0.153, 0.167, d_z + 0.004, d_z + 0.010, 0.027, 0.027,
              trim, cut=0.16)
        _prism(m, [(d_z + 0.014, _plan(0.150, 0.170, 0.011, 0.011, 0.5)),
                   (d_z + 0.021, _plan(0.156, 0.164, 0.006, 0.006, 0.5))],
               mast, ao=0.05)

    # -- foremast --------------------------------------------------------- #
    # A tripod: one vertical leg on the centreline and two splayed aft. Real
    # tripods carry the top weight without stays, and the splay reads clearly
    # against the sky even when the mast is only a few pixels wide.
    m_x, m_top = 0.132, o_z + 0.076
    legs = [((m_x, 0.0), (m_x, 0.0))]
    if hi:
        legs += [((m_x - 0.038, 0.021), (m_x - 0.004, 0.003)),
                 ((m_x - 0.038, -0.021), (m_x - 0.004, -0.003))]
    for (bx, by), (tx, ty) in legs:
        tube([(bx, by, dz(bx) + 0.030), (tx, ty, m_top)],
             [0.0028, 0.0015], slices=5 if hi else 4, colors=mast, mesh=m)
    if hi:
        # Yardarm plus a mattress air-search array: a flat rectangular frame,
        # angled up a touch, which is unmistakably 1943.
        tube([(m_x, -0.048, m_top - 0.026), (m_x, 0.048, m_top - 0.026)],
             0.0013, slices=4, colors=mast, mesh=m)
        _prism(m, [(m_top - 0.006, _plan(m_x - 0.004, m_x + 0.004,
                                         0.023, 0.023, 0.06)),
                   (m_top + 0.010, _plan(m_x - 0.001, m_x + 0.001,
                                         0.023, 0.023, 0.06))],
               c_scale(mast, 0.82), ao=0.0)
        # Whip aerials, raked aft.
        for side in (1.0, -1.0):
            tube([(m_x - 0.006, 0.028 * side, m_top - 0.030),
                  (m_x - 0.030, 0.038 * side, m_top + 0.008)],
                 [0.0009, 0.0004], slices=4, colors=mast, mesh=m)

    # -- funnels, torpedo tubes, amidships deckhouse ---------------------- #
    a_aft, a_fwd = -0.205, 0.070
    a_z = dz(-0.07)
    _house(m, a_aft, a_fwd, a_z, a_z + 0.022,
           _deck_hw_x(spec, a_aft) * 0.62, _deck_hw_x(spec, a_fwd) * 0.66,
           house, cut=0.14, taper=0.99)
    _funnel(m, 0.036, a_z + 0.022, a_z + 0.070, 0.0225, 0.0165, 0.010,
            house, trim, slices=3 if hi else 1)
    _funnel(m, -0.118, a_z + 0.022, a_z + 0.062, 0.0205, 0.0150, 0.009,
            house, trim, slices=3 if hi else 1)

    if hi:
        # Quintuple torpedo tubes on the centreline between the funnels, stowed
        # fore-and-aft as they were at sea.
        t_x, t_z = -0.040, a_z + 0.026
        _house(m, t_x - 0.010, t_x + 0.010, a_z + 0.022, t_z, 0.012, 0.012,
               mast, cut=0.4)
        for k, dy in enumerate((-0.0155, -0.0078, 0.0, 0.0078, 0.0155)):
            r = 0.0058
            tube([(t_x - 0.032, dy, t_z + r), (t_x + 0.034, dy, t_z + r)],
                 r, slices=6, cap_start=True, cap_end=True,
                 colors=c_scale(mast, 0.94 + 0.04 * (k % 2)), mesh=m)

        # Boats on davits, and liferafts stacked against the deckhouse: the
        # clutter that makes a warship look inhabited.
        for bx in (-0.010, -0.160):
            for side in (1.0, -1.0):
                by = _deck_hw_x(spec, bx) * 0.78 * side
                bz = a_z + 0.024
                _prism(m, [(bz, _plan(bx - 0.026, bx + 0.026,
                                      0.0035, 0.0035, 0.5, by)),
                           (bz + 0.011, _plan(bx - 0.030, bx + 0.030,
                                              0.0085, 0.0085, 0.5, by))],
                       accent, ao=0.10)
                # Two davit arms curving outboard over the gunwale.
                for ox in (-0.024, 0.024):
                    tube([(bx + ox, by * 0.75, bz - 0.006),
                          (bx + ox, by * 0.75, bz + 0.020),
                          (bx + ox, by * 1.28, bz + 0.014)],
                         0.0012, slices=4, colors=mast, mesh=m)
        for rx in (0.062, -0.172):
            for side in (1.0, -1.0):
                ry = _deck_hw_x(spec, rx) * 0.66 * side
                tube([(rx - 0.012, ry, a_z + 0.010),
                      (rx + 0.012, ry, a_z + 0.010)],
                     0.0055, slices=6, cap_start=True, cap_end=True,
                     colors=c_scale(accent, 0.92), mesh=m)

        # 40 mm gun tubs flanking the after funnel -- round, which contrasts
        # nicely with all the boxes.
        for side in (1.0, -1.0):
            gy = _deck_hw_x(spec, -0.075) * 0.72 * side
            gz = a_z + 0.022
            _prism(m, [(gz, _plan(-0.088, -0.062, 0.012, 0.012, 0.85, gy)),
                       (gz + 0.011, _plan(-0.090, -0.060, 0.014, 0.014,
                                          0.85, gy))],
                   house, cap_top=False, ao=0.10)
            for q in (-0.004, 0.004):
                tube([(-0.078 + q, gy, gz + 0.009),
                      (-0.056 + q, gy, gz + 0.013)], 0.0016, slices=4,
                     colors=trim, mesh=m)

    # -- after deckhouse, mainmast, depth charges ------------------------- #
    q_z = dz(-0.255)
    _house(m, -0.300, -0.212, q_z, q_z + 0.017,
           _deck_hw_x(spec, -0.300) * 0.60, _deck_hw_x(spec, -0.212) * 0.62,
           house, cut=0.20)
    tube([(-0.258, 0.0, q_z + 0.017), (-0.262, 0.0, q_z + 0.070)],
         [0.0024, 0.0011], slices=5 if hi else 4, colors=mast, mesh=m)
    if hi:
        tube([(-0.260, -0.030, q_z + 0.052), (-0.260, 0.030, q_z + 0.052)],
             0.0011, slices=4, colors=mast, mesh=m)
        # Depth charge racks: two rails of drums running off the stern.
        for side in (1.0, -1.0):
            ry = 0.016 * side
            rz = dz(-0.455) + 0.006
            for k in range(4):
                cx = -0.418 - k * 0.019
                tube([(cx, ry, rz), (cx + 0.013, ry, rz)], 0.0062,
                     slices=6, cap_start=True, cap_end=True,
                     colors=c_scale(trim, 1.5 + 0.1 * (k % 2)), mesh=m)
            tube([(-0.398, ry, rz - 0.005), (-0.487, ry, rz - 0.003)],
                 0.0016, slices=4, colors=mast, mesh=m)

    # -- deck edge railings ----------------------------------------------- #
    if hi:
        # Split at the forecastle break, and stopped short of the stem where the
        # deck narrows to nothing.
        _railing(m, spec, 0.755, 0.975, accent, height=0.0135)
        _railing(m, spec, 0.045, 0.700, accent, height=0.0125)
    return m


# --------------------------------------------------------------------------- #
#  battleship topsides  (modern, Zumwalt-flavoured)
# --------------------------------------------------------------------------- #

def _battleship_top(m, spec, pal, detail):
    """
    Everything above the battleship's deck.

    The design language is the opposite of the destroyer's on purpose. Where the
    destroyer is a scatter of small round things stacked up a tripod, this is one
    continuous faceted mass leaning inboard, with nothing sticking out of it. No
    railings amidships, no boats on davits, no rigging: every surface is a flat
    plate set at an angle. Fewer, bigger shapes -- which reads as *heavy* rather
    than merely large, and stays legible when the ship is far away.
    """
    hi = detail >= 1
    house, mast, trim, accent = pal.house, pal.mast, pal.trim, pal.accent
    glass = c_lerp(pal.trim, (0.09, 0.15, 0.20), 0.75)
    dark = c_scale(pal.trim, 1.3)

    def dz(x):
        return _deck_z_x(spec, x)

    base_z = dz(0.02)

    # -- the deckhouse ----------------------------------------------------- #
    # Three stacked plans, each narrower than the one below, so the walls lean
    # inboard continuously from deck to roof and carry the hull's tumblehome
    # right up through the superstructure. The chamfer is heavy: no corner on
    # this ship is a right angle.
    #
    # Height is the thing to be disciplined about here. A real ship of this type
    # carries a deckhouse roughly twice its freeboard; going much past that
    # turns the hull into a raft with a shed on it, which is exactly what the
    # first version of this looked like.
    _prism(m, [(base_z,         _plan(-0.150, 0.196, 0.048, 0.042, 0.34)),
               (base_z + 0.040, _plan(-0.144, 0.190, 0.041, 0.035, 0.34)),
               (base_z + 0.076, _plan(-0.137, 0.182, 0.033, 0.027, 0.34))],
           house, ao=0.18)
    # Bridge windows: one dark slot, well up the front face.
    _band(m, 0.146, 0.189, base_z + 0.058, base_z + 0.067, 0.038, 0.032,
          glass, cut=0.34)
    if hi:
        # Mission bay doors amidships and the hangar door right aft: large flat
        # panels a shade darker than the wall, which is all the detail a
        # stealth-shaped side wants. The bands wrap both sides at once.
        _band(m, -0.030, 0.055, base_z + 0.010, base_z + 0.034,
              0.046, 0.045, c_scale(house, 0.86), cut=0.34)
        _band(m, -0.147, -0.128, base_z + 0.008, base_z + 0.036,
              0.046, 0.046, c_scale(house, 0.82), cut=0.34)

    # -- second tier and the enclosed mast --------------------------------- #
    t_z = base_z + 0.076
    _prism(m, [(t_z,         _plan(0.020, 0.168, 0.028, 0.023, 0.34)),
               (t_z + 0.030, _plan(0.028, 0.160, 0.022, 0.018, 0.34))],
           house, ao=0.12)
    m_z = t_z + 0.030
    # The mast is not a mast at all on a ship like this: it is a faceted
    # pyramid with the arrays buried inside it.
    _prism(m, [(m_z,         _plan(0.048, 0.136, 0.019, 0.016, 0.32)),
               (m_z + 0.026, _plan(0.056, 0.126, 0.013, 0.011, 0.32)),
               (m_z + 0.044, _plan(0.064, 0.112, 0.007, 0.006, 0.32))],
           mast, ao=0.10)
    # Flat panel arrays: a dark ring low on the pyramid stands in for the four
    # fixed radar faces without needing four separate patches.
    _band(m, 0.052, 0.132, m_z + 0.005, m_z + 0.018, 0.018, 0.015,
          dark, cut=0.32)
    if hi:
        tube([(0.088, 0.0, m_z + 0.044), (0.088, 0.0, m_z + 0.068)],
             [0.0022, 0.0009], slices=5, colors=mast, mesh=m)

    # -- weapons and flight deck ------------------------------------------- #
    if hi:
        # Flush VLS, forward and aft of the deckhouse. Peripheral cells are the
        # modern signature: the deck is a lid with hatches in it.
        for x0, x1 in ((0.216, 0.268), (-0.226, -0.174)):
            _grid_panel(m, x0, x1, -0.050, 0.050, 3, 6, dark,
                        dz((x0 + x1) * 0.5) + 0.0016,
                        gap=0.30, lid=c_scale(dark, 1.35))
        # Close-in weapon mounts: one forward on the deckhouse shoulder, one
        # aft. Squat cylinders, the only round shapes on the whole ship.
        for cx, cz in ((0.190, t_z), (-0.144, base_z + 0.076)):
            _prism(m, [(cz, _plan(cx - 0.014, cx + 0.014, 0.013, 0.013, 0.85)),
                       (cz + 0.014, _plan(cx - 0.011, cx + 0.011,
                                          0.010, 0.010, 0.85))],
                   accent, ao=0.10)
            tube([(cx, 0.0, cz + 0.014), (cx, 0.0, cz + 0.022)],
                 [0.008, 0.005], slices=8, colors=mast, mesh=m)

    # Helipad, right aft where the deck is widest abaft the after gun.
    h_x = -0.395
    h_z = dz(h_x) + 0.0015
    h_r = min(0.055, _deck_hw_x(spec, h_x) * 0.86)
    _disc(m, h_x, 0.0, h_z, h_r, c_scale(pal.deck, 0.80),
          slices=20 if hi else 10, r_inner=h_r * 0.80,
          ring_col=c_scale(pal.accent, 1.05))

    # -- minimal railings -------------------------------------------------- #
    if hi:
        # Only where there is genuinely open deck. A modern warship's midships
        # railings fold flat, and leaving them off keeps the mass uncluttered.
        _railing(m, spec, 0.735, 0.930, accent, height=0.0110)
        _railing(m, spec, 0.055, 0.230, accent, height=0.0110)
    return m


# --------------------------------------------------------------------------- #
#  turrets
# --------------------------------------------------------------------------- #
#
# Built as separate meshes around their own origin, because they train on the
# target independently of the hull. The origin is the centre of the barbette at
# deck level, so the drawing code only has to translate and yaw.

def _destroyer_turret(pal, detail):
    """An enclosed WWII 5-inch single mount."""
    m = Mesh()
    hi = detail >= 1
    house, mast, trim = pal.house, pal.mast, pal.trim

    # Barbette: the armoured cylinder the mount sits in and turns on.
    _prism(m, [(-0.010, _plan(-0.017, 0.017, 0.017, 0.017, 0.8)),
               (0.004, _plan(-0.016, 0.016, 0.016, 0.016, 0.8))],
           c_scale(mast, 0.92), cap_top=False, ao=0.12)
    # Gun house: sloped front, flat sides, slightly overhanging back. The slope
    # is the whole character of the thing.
    _prism(m, [(0.004, _plan(-0.025, 0.021, 0.017, 0.0155, 0.26)),
               (0.015, _plan(-0.024, 0.018, 0.016, 0.014, 0.26)),
               (0.024, _plan(-0.022, 0.011, 0.013, 0.010, 0.30))],
           house, ao=0.13)
    if hi:
        # Sight hoods either side of the face.
        for side in (1.0, -1.0):
            _house(m, 0.008, 0.017, 0.017, 0.022, 0.004, 0.004, mast,
                   cut=0.5, yc=0.011 * side)
    # Barrel, with a fatter jacket at the breech and a muzzle ring.
    tube([(0.010, 0.0, 0.0165), (0.030, 0.0, 0.0175), (0.074, 0.0, 0.0195)],
         [0.0052, 0.0034, 0.0026], slices=7 if hi else 5,
         cap_end=True, colors=trim, mesh=m)
    if hi:
        tube([(0.070, 0.0, 0.0193), (0.076, 0.0, 0.0196)], 0.0032,
             slices=7, cap_end=True, colors=c_scale(trim, 1.5), mesh=m)
    return m


def _battleship_turret(pal, detail):
    """A faceted stealth gun house with twin heavy barrels."""
    m = Mesh()
    hi = detail >= 1
    house, mast, trim = pal.house, pal.mast, pal.trim

    _prism(m, [(-0.014, _plan(-0.031, 0.031, 0.031, 0.031, 0.8)),
               (0.004, _plan(-0.029, 0.029, 0.029, 0.029, 0.8))],
           c_scale(mast, 0.90), cap_top=False, ao=0.14)
    # Three plans stacked into a wedge that leans in on every face -- the same
    # language as the deckhouse, so the turret looks like part of the ship
    # rather than something bolted on.
    _prism(m, [(0.004, _plan(-0.044, 0.036, 0.030, 0.026, 0.34)),
               (0.024, _plan(-0.040, 0.026, 0.024, 0.018, 0.34)),
               (0.038, _plan(-0.035, 0.014, 0.015, 0.010, 0.40))],
           house, ao=0.15)
    for side in (1.0, -1.0):
        y = 0.0125 * side
        tube([(0.010, y, 0.026), (0.034, y, 0.028), (0.122, y, 0.032)],
             [0.0072, 0.0050, 0.0040], slices=8 if hi else 5,
             cap_end=True, colors=trim, mesh=m)
        if hi:
            # Blast bag at the shield, muzzle brake at the business end.
            tube([(0.008, y, 0.0258), (0.020, y, 0.0268)], 0.0082,
                 slices=8, colors=c_scale(mast, 0.85), mesh=m)
            tube([(0.116, y, 0.0317), (0.126, y, 0.0322)], 0.0048,
                 slices=8, cap_end=True, colors=c_scale(trim, 1.5), mesh=m)
    return m


# --------------------------------------------------------------------------- #
#  assembly, level of detail and caching
# --------------------------------------------------------------------------- #

# (stations, rings) for the lofted hull at each detail level. The low level is
# used for distant ships, where the hull is a couple of dozen pixels long and a
# 30-station loft is indistinguishable from a 78-station one.
_LOD = {1: (80, 9), 0: (30, 5)}

_TOPS = {DESTROYER: _destroyer_top, BATTLESHIP: _battleship_top}
_TURRETS = {DESTROYER: _destroyer_turret, BATTLESHIP: _battleship_turret}
_PALETTES = {DESTROYER: _destroyer_palette, BATTLESHIP: _battleship_palette}

# Where the trainable mounts sit, as (x, z) fractions of overall length, resolved
# against the deck line so a gun never floats above or sinks into its deck. The
# game reads these to place muzzle flashes, so they are part of the public
# interface rather than an implementation detail.
TURRET_MOUNTS = {
    DESTROYER: [(x, _deck_z_x(DESTROYER_HULL, x)) for x in (1.0 / 3.0, -1.0 / 3.0)],
    BATTLESHIP: [(x, _deck_z_x(BATTLESHIP_HULL, x)) for x in (0.30, -0.30)],
}

# Height of the gun axis above its own mount, as a fraction of overall length --
# roughly the trunnion height of the barrels built in the turret meshes above.
# The game spawns a shell and its muzzle flash at the mount, so without this the
# flash goes off inside the deck plating instead of at the gun.
GUN_Z = {DESTROYER: 0.0175, BATTLESHIP: 0.0280}

# Beyond this many world units a ship drops to its low-detail lists.
DETAIL_DIST = 150.0

_body_cache = {}
_turret_cache = {}


def _body_meshes(kind, dead, detail):
    spec = SPECS[kind]
    pal = _PALETTES[kind](dead)
    stations, rings = _LOD[detail]
    shell, _grid = _build_shell(spec, pal, stations, rings)
    parts = [shell,
             _build_deck(spec, pal, stations),
             _build_transom(spec, pal, rings)]
    top = Mesh()
    _TOPS[kind](top, spec, pal, detail)
    parts.append(top)
    return parts


def body_list(kind, dead=False, detail=1):
    """Display list for one hull plus superstructure, normalised to length 1."""
    key = (kind, bool(dead), detail)
    got = _body_cache.get(key)
    if got is None:
        def build(k=kind, d=dead, lv=detail):
            for part in _body_meshes(k, d, lv):
                part.draw()
        got = LazyList(build)
        _body_cache[key] = got
    return got


def turret_list(kind, dead=False, detail=1):
    """Display list for one trainable mount, normalised to length 1."""
    key = (kind, bool(dead), detail)
    got = _turret_cache.get(key)
    if got is None:
        def build(k=kind, d=dead, lv=detail):
            _TURRETS[k](_PALETTES[k](d), lv).draw()
        got = LazyList(build)
        _turret_cache[key] = got
    return got


def draw_ship(kind, length, dead=False, detail=1, look_deg=0.0):
    """
    Draw a whole ship at the origin, bow along +x, waterline at z = 0.

    The caller has already applied the ship's position and heading. Scaling is
    uniform and taken from the overall length alone, so a class cannot be
    stretched or squashed out of proportion by the gameplay numbers -- which is
    exactly what made the old primitive ships look like bath toys.
    """
    glPushMatrix()
    glScalef(length, length, length)
    body_list(kind, dead, detail).draw()
    for (mx, mz) in TURRET_MOUNTS[kind]:
        glPushMatrix()
        glTranslatef(mx, 0.0, mz)
        glRotatef(look_deg, 0.0, 0.0, 1.0)
        turret_list(kind, dead, detail).draw()
        glPopMatrix()
    glPopMatrix()


def prime(kind):
    """
    Compile a class's lists up front.

    Worth doing at load time for the classes the player can be in: building the
    detailed hull is a few hundred milliseconds of Python, and paying that on the
    frame where an enemy first comes over the horizon is a visible hitch.
    """
    for detail in (1, 0):
        body_list(kind, False, detail).ensure()
        turret_list(kind, False, detail).ensure()


def turret_mounts(kind, length):
    """
    Gun positions in world units, for muzzle flashes and shell spawns.

    The x stays over the mount's centre of rotation rather than out at the muzzle:
    a turret trains, so the muzzle is somewhere on a circle around the mount and
    there is no single right answer until the gun has been laid. The height is the
    gun axis, which is the part that would be visibly wrong.
    """
    gz = GUN_Z[kind]
    return [[mx * length, 0.0, (mz + gz) * length]
            for (mx, mz) in TURRET_MOUNTS[kind]]



