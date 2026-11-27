from OpenGL.GL import *
from OpenGL.GLUT import *
from OpenGL.GLU import *

import math
import numpy as np
from utils import lerp, clamp


class CameraController:
    def __init__(self, fovY):
        self.distance = 5.0
        self.yaw = -5 * (np.pi / 4)
        self.pitch = np.deg2rad(30.0)
        self.z = 10.0
        self.position = np.array([0.0, 0.0, 5.0], dtype=np.float32)
        self.target = np.array([0.0, 0.0, 0.0], dtype=np.float32)

        self.up = np.array([0.0, 0.0, 1.0], dtype=np.float32)
        self.fovY = fovY
        self.aspect = 1.0

        self.dt = 0.0

    def move_camera(self, cursor_dir, scale, dt):
        sx, sy = scale[0], scale[1]
        if self.fovY < 60:
            sx *= 0.5
            sy *= 0.5
        self.dt = dt
        self.pitch += cursor_dir[1] * sy * dt
        self.yaw += cursor_dir[0] * sx * dt

        self.pitch = clamp(self.pitch, np.deg2rad(0.25), np.deg2rad(20))

    def zoom_camera(self, zoom_amount):
        self.distance += zoom_amount
        self.distance = clamp(self.distance, 5.0, 15.0)

    def update_cam(self, cam_target):
        self.target[0] = cam_target[0]
        self.target[1] = cam_target[1]
        self.target[2] = cam_target[2]

    def set_cam_pos(self, forced=False):
        d = self.distance

        if self.fovY < 60:
            d = 5.0

        b = d * np.cos(self.pitch)
        h = d * np.sin(self.pitch)

        x = b * np.cos(self.yaw)
        y = b * np.sin(self.yaw)

        dt = 1.0 if forced else self.dt
        t = 3 * dt

        self.position[0] = lerp(self.position[0], self.target[0] + x, t)
        self.position[1] = lerp(self.position[1], self.target[1] + y, t)
        self.position[2] = lerp(self.position[2], self.target[2] + h, t)

    def setupCamera(self):
        width = max(1, glutGet(GLUT_WINDOW_WIDTH))
        height = max(1, glutGet(GLUT_WINDOW_HEIGHT))

        self.aspect = width / height

        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()

        gluPerspective(self.fovY, self.aspect, 0.1, 5000)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()

        self.set_cam_pos()

        gluLookAt(
            self.position[0], self.position[1], self.position[2],
            self.target[0], self.target[1], self.target[2],
            self.up[0], self.up[1], self.up[2],
        )

    def get_target_pos(self, h=0.0):
        denom = float(self.target[2] - self.position[2])
        if abs(denom) < 1e-6:
            dx = float(self.target[0] - self.position[0])
            dy = float(self.target[1] - self.position[1])
            mag = math.hypot(dx, dy)
            if mag < 1e-6:
                return float(self.target[0]), float(self.target[1]), float(h)
            scale = 200.0 / mag
            return float(self.target[0] + dx * scale), float(self.target[1] + dy * scale), float(h)

        t = (h - float(self.position[2])) / denom

        x = float(self.position[0]) + t * float(self.target[0] - self.position[0])
        y = float(self.position[1]) + t * float(self.target[1] - self.position[1])
        z = float(h)

        return x, y, z
