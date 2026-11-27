from OpenGL.GL import *
from OpenGL.GLUT import *
from OpenGL.GLU import *

from math import sin, cos, pi, radians, degrees, sqrt
import sys

import numpy as np

_W, _H = 1000, 700

from enum import Enum


class SHIP_TYPE(Enum):
    DESTROYER = 0
    BATTLESHIP = 1


class GameState(Enum):
    MENU = 0
    UPGRADES = 1
    PLAYING = 2
    PAUSED = 3
    GAME_OVER = 4


def set_window_size(width, height):
    global _W, _H
    _W, _H = max(1, int(width)), max(1, int(height))


def rotate_point(px, py, cx, cy, theta):
    dx = px - cx
    dy = py - cy
    cos_t = np.cos(theta)
    sin_t = np.sin(theta)

    local_x = dx * cos_t - dy * sin_t
    local_y = dx * sin_t + dy * cos_t

    return cx + local_x, cy + local_y


def pN_Cx(x):
    return x * _W


def pN_Cy(y):
    return y * _H


def text_width(text, font=GLUT_BITMAP_HELVETICA_18):
    """Return pixel width of `text` for centering UI labels."""
    try:
        if bool(glutBitmapWidth):
            return sum(glutBitmapWidth(font, ord(ch)) for ch in text)
    except Exception:
        pass
    return len(text) * 9


def draw_text(x, y, text, font=GLUT_BITMAP_HELVETICA_18):
    glRasterPos2f(x, y)
    for ch in text:
        glutBitmapCharacter(font, ord(ch))


def draw_arc(x, y, radius, start_angle, end_angle, segments=100):
    start_angle = radians(start_angle)
    end_angle = radians(end_angle)

    glBegin(GL_LINE_STRIP)
    for i in range(segments + 1):
        angle = start_angle + (end_angle - start_angle) * (i / segments)
        glVertex2f(x + radius * np.cos(angle), y + radius * np.sin(angle))
    glEnd()


def draw_circle(x, y, radius, segments=100):
    glBegin(GL_LINE_LOOP)
    for i in range(segments):
        angle = 2 * pi * (i / segments)
        glVertex2f(x + radius * np.cos(angle), y + radius * np.sin(angle))
    glEnd()


def draw_filled_circle(x, y, radius, segments=100):
    glBegin(GL_TRIANGLES)
    for i in range(segments):
        angle1 = 2 * pi * (i / segments)
        angle2 = 2 * pi * ((i + 1) / segments)
        glVertex2f(x, y)
        glVertex2f(x + radius * np.cos(angle1), y + radius * np.sin(angle1))
        glVertex2f(x + radius * np.cos(angle2), y + radius * np.sin(angle2))
    glEnd()


def draw_line(x1, y1, x2, y2):
    glBegin(GL_LINES)
    glVertex2f(x1, y1)
    glVertex2f(x2, y2)
    glEnd()


def draw_triangle(x1, y1, x2, y2, x3, y3):
    glBegin(GL_TRIANGLES)
    glVertex2f(x1, y1)
    glVertex2f(x2, y2)
    glVertex2f(x3, y3)
    glEnd()


def begin2D(WIDTH, HEIGHT):
    glMatrixMode(GL_PROJECTION)
    glPushMatrix()
    glLoadIdentity()
    gluOrtho2D(0, WIDTH, 0, HEIGHT)
    glMatrixMode(GL_MODELVIEW)
    glPushMatrix()
    glLoadIdentity()
    glDisable(GL_DEPTH_TEST)
    # 2D overlays are flat art, not surfaces in the world: nothing here sets a
    # normal, so with the scene's lighting still on they would be shaded by
    # whatever normal happened to be left over from the last 3D draw. Turning
    # lighting off makes every glColor3f() in the UI mean exactly what it says.
    glPushAttrib(GL_LIGHTING_BIT)
    glDisable(GL_LIGHTING)


def end2D():
    glPopAttrib()
    glPopMatrix()
    glMatrixMode(GL_PROJECTION)
    glPopMatrix()
    glMatrixMode(GL_MODELVIEW)
    glEnable(GL_DEPTH_TEST)


def draw_rect(x, y, w, h, theta=0.0, centered=False):
    if centered:
        x0, x1_raw = x - w * 0.5, x + w * 0.5
        y0, y1_raw = y - h * 0.5, y + h * 0.5
        cx, cy = x, y
    else:
        x0, x1_raw = x, x + w
        y0, y1_raw = y, y + h
        cx, cy = x, y

    if theta != 0.0:
        x1, y1 = rotate_point(x0, y0, cx, cy, theta)
        x2, y2 = rotate_point(x1_raw, y0, cx, cy, theta)
        x3, y3 = rotate_point(x1_raw, y1_raw, cx, cy, theta)
        x4, y4 = rotate_point(x0, y1_raw, cx, cy, theta)

        glBegin(GL_QUADS)
        glVertex2f(x1, y1)
        glVertex2f(x2, y2)
        glVertex2f(x3, y3)
        glVertex2f(x4, y4)
        glEnd()
    else:
        glBegin(GL_QUADS)
        glVertex2f(x0, y0)
        glVertex2f(x1_raw, y0)
        glVertex2f(x1_raw, y1_raw)
        glVertex2f(x0, y1_raw)
        glEnd()


def draw_rect_hollow(x, y, w, h):
    glBegin(GL_LINE_LOOP)
    glVertex2f(x, y)
    glVertex2f(x + w, y)
    glVertex2f(x + w, y + h)
    glVertex2f(x, y + h)
    glEnd()


def draw_3D_line(p1, p2):
    glBegin(GL_LINES)
    glVertex3f(p1[0], p1[1], p1[2])
    glVertex3f(p2[0], p2[1], p2[2])
    glEnd()


def draw_box(center, size, theta=0.0):
    glPushMatrix()
    glTranslatef(center[0], center[1], center[2])
    glRotatef(np.rad2deg(theta), 0, 0, 1)
    glScalef(size[0], size[1], size[2])
    glutSolidCube(1.0)
    glPopMatrix()


def draw_box_bound(x_min, x_max, y_min, y_max, z_min, z_max):
    x_min, x_max = min(x_min, x_max), max(x_min, x_max)
    y_min, y_max = min(y_min, y_max), max(y_min, y_max)
    z_min, z_max = min(z_min, z_max), max(z_min, z_max)

    cntr = [(x_min + x_max) / 2, (y_min + y_max) / 2, (z_min + z_max) / 2]
    size = [x_max - x_min, y_max - y_min, z_max - z_min]
    draw_box(cntr, size)


def remap(value, leftMin, leftMax, rightMin, rightMax):
    leftSpan = leftMax - leftMin
    if leftSpan == 0:
        return rightMin
    rightSpan = rightMax - rightMin

    valueScaled = float(value - leftMin) / float(leftSpan)

    return rightMin + (valueScaled * rightSpan)


def clamp(value, min_value, max_value):
    return max(min_value, min(value, max_value))


def lerp(a, b, t):
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return a + (b - a) * t


def lerp_nD(a: list[float], b: list[float], t: float):
    outp = []
    if len(a) != len(b):
        return a

    for i in range(len(a)):
        outp.append(lerp(a[i], b[i], t))

    return outp


def between(v, a, b):
    return a <= v <= b


def cube_collide(pos1: list[float], pos2: list[float], size: list[float] | float) -> bool:
    x, y = pos1[0], pos1[1]
    z = pos1[2] if len(pos1) > 2 else 0.0
    x2, y2 = pos2[0], pos2[1]
    z2 = pos2[2] if len(pos2) > 2 else 0.0

    if isinstance(size, (int, float)):
        sx = sy = sz = float(size)
    else:
        sx, sy, sz = size
    sx, sy, sz = sx * 0.5, sy * 0.5, sz * 0.5

    return between(x, x2 - sx, x2 + sx) and between(y, y2 - sy, y2 + sy) and between(z, z2 - sz, z2 + sz)


def rect_collide(pos1: list[float], pos2: list[float], size: list[float] | float) -> bool:
    x, y = pos1[0], pos1[1]
    x2, y2 = pos2[0], pos2[1]

    if isinstance(size, (int, float)):
        sx = sy = float(size)
    else:
        sx, sy = size[0], size[1]
    sx, sy = sx * 0.5, sy * 0.5

    return between(x, x2 - sx, x2 + sx) and between(y, y2 - sy, y2 + sy)


def dist_3D(p1: list[float], p2: list[float]) -> float:
    return sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2 + (p1[2] - p2[2]) ** 2)


def dist_2D(p1: list[float], p2: list[float]) -> float:
    return sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2)


def set_mag(vec: list[float], mag: float) -> list[float]:
    x, y, z = vec
    current_mag = sqrt(x ** 2 + y ** 2 + z ** 2)
    if current_mag == 0:
        return [0, 0, 0]
    scale = mag / current_mag
    return [x * scale, y * scale, z * scale]


def conv_3d_2_2d(pos_3d: list[float], cam) -> tuple[float, float, bool]:
    if len(pos_3d) == 2:
        pos_3d = [pos_3d[0], pos_3d[1], 0.0]

    width = float(_W)
    height = float(_H)
    aspect = width / height if height != 0 else 1.0

    camera_pos = np.array(cam.position, dtype=float)
    camera_target = np.array(cam.target, dtype=float)
    camera_up = np.array(cam.up, dtype=float)

    forward = camera_target - camera_pos
    forward_norm = np.linalg.norm(forward)
    if forward_norm == 0:
        return 0.0, 0.0, False
    forward = forward / forward_norm

    right = np.cross(forward, camera_up)
    right_norm = np.linalg.norm(right)
    if right_norm == 0:
        right = np.array([1.0, 0.0, 0.0], dtype=float)
    else:
        right = right / right_norm

    true_up = np.cross(right, forward)

    rel = np.array(pos_3d, dtype=float) - camera_pos

    x_cam = float(np.dot(rel, right))
    y_cam = float(np.dot(rel, true_up))
    z_cam = float(np.dot(rel, forward))

    if z_cam <= 1e-6:
        return 0.0, 0.0, False

    half_fov = radians(float(cam.fovY) * 0.5)
    sin_half = np.sin(half_fov)
    focal = np.cos(half_fov) / sin_half if sin_half != 0 else 1.0

    x_ndc = (x_cam / z_cam) * (focal / aspect)
    y_ndc = (y_cam / z_cam) * focal

    screen_x = (x_ndc + 1.0) * 0.5 * width
    screen_y = (y_ndc + 1.0) * 0.5 * height

    return screen_x, screen_y, True


def is_point_in_box(box_center, box_size, theta, point):
    if len(box_center) == 2:
        x, y, z = box_center[0], box_center[1], 0.0
    else:
        x, y, z = box_center
    l, w, h = box_size
    x1, y1, z1 = point

    if not (z - h / 2 <= z1 <= z + h / 2):
        return False

    dx = x1 - x
    dy = y1 - y

    cos_t = np.cos(theta)
    sin_t = np.sin(theta)

    local_x = dx * cos_t + dy * sin_t
    local_y = -dx * sin_t + dy * cos_t

    if not (-l / 2 <= local_x <= l / 2):
        return False
    if not (-w / 2 <= local_y <= w / 2):
        return False

    return True


def line_intersect_box_r(
    box_center: list[float],
    box_size: list[float],
    theta: float,
    p1: list[float],
    p2: list[float],
    output_both: bool = False,
) -> list[float] | bool:
    dim = len(p1)
    center = list(box_center) + [0.0] * max(0, dim - len(box_center))

    p1_loc = [p1[i] - center[i] for i in range(dim)]
    p2_loc = [p2[i] - center[i] for i in range(dim)]

    cos_t = np.cos(-theta)
    sin_t = np.sin(-theta)

    def rot_z(p: list[float]) -> list[float]:
        x = p[0] * cos_t - p[1] * sin_t
        y = p[0] * sin_t + p[1] * cos_t
        res = [x, y]
        if dim > 2:
            res.extend(p[2:])
        return res

    p1_rot = rot_z(p1_loc)
    p2_rot = rot_z(p2_loc)

    d = [p2_rot[i] - p1_rot[i] for i in range(dim)]

    t_enter = float('-inf')
    t_exit = float('inf')

    axes = min(dim, len(box_size))
    half_size = [box_size[i] / 2.0 for i in range(axes)]

    for i in range(axes):
        if abs(d[i]) < 1e-8:
            if p1_rot[i] < -half_size[i] or p1_rot[i] > half_size[i]:
                return False
        else:
            t1 = (-half_size[i] - p1_rot[i]) / d[i]
            t2 = (half_size[i] - p1_rot[i]) / d[i]

            if t1 > t2:
                t1, t2 = t2, t1

            t_enter = max(t_enter, t1)
            t_exit = min(t_exit, t2)

            if t_enter > t_exit:
                return False

    t_lo = max(t_enter, 0.0)
    t_hi = min(t_exit, 1.0)

    if t_lo > t_hi:
        return False

    if output_both:
        return [
            [p1[i] + t_lo * (p2[i] - p1[i]) for i in range(dim)],
            [p1[i] + t_hi * (p2[i] - p1[i]) for i in range(dim)],
        ]
    return [p1[i] + t_lo * (p2[i] - p1[i]) for i in range(dim)]


def get_random_in_box_r(box_center, box_size, theta):
    l, w, h = box_size
    x = np.random.uniform(-l / 2, l / 2)
    y = np.random.uniform(-w / 2, w / 2)
    z = np.random.uniform(-h / 2, h / 2)

    cos_t = np.cos(theta)
    sin_t = np.sin(theta)

    rotated_x = x * cos_t - y * sin_t
    rotated_y = x * sin_t + y * cos_t

    if len(box_center) == 2:
        return [rotated_x + box_center[0], rotated_y + box_center[1], z]
    else:
        return [rotated_x + box_center[0], rotated_y + box_center[1], z + box_center[2]]


def scale_nD(vec: list[float], scale: list[float] | float) -> list[float]:
    if isinstance(scale, (int, float)):
        return [v * scale for v in vec]
    else:
        return [vec[i] * scale[i] for i in range(len(vec))]


def quit_game():
    # glutLeaveMainLoop is FreeGLUT-only and is None on Apple's GLUT.framework.
    if bool(glutLeaveMainLoop):
        glutLeaveMainLoop()
    else:
        try:
            win = glutGetWindow()
            if win:
                glutDestroyWindow(win)
        except Exception:
            pass
        sys.exit(0)
