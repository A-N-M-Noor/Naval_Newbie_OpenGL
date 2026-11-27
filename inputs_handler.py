from OpenGL.GL import *
from OpenGL.GLUT import *
from OpenGL.GLU import *

import time

try:
    import pyautogui
    # Disable PyAutoGUI's default 0.1s per-call sleep (which capped the game to 10 FPS)
    # and corner fail-safe so edge cursor positions cannot crash the game.
    pyautogui.PAUSE = 0
    pyautogui.FAILSAFE = False
except Exception:
    pyautogui = None


def _normalize_key(key):
    if isinstance(key, bytes) and len(key) == 1 and b'A' <= key <= b'Z':
        return key.lower()
    return key


class KeyboardInput:
    def __init__(self):
        self.keys_pressed = set()
        self.special_keys_pressed = set()

        self.key_callback = None

    def key_pressed(self, key, x, y):
        norm = _normalize_key(key)
        if self.key_callback is not None:
            self.key_callback(norm, False)
        self.keys_pressed.add(norm)

    def key_released(self, key, x, y):
        norm = _normalize_key(key)
        self.keys_pressed.discard(norm)
        self.keys_pressed.discard(key)

    def special_key_pressed(self, key, x, y):
        if self.key_callback is not None:
            self.key_callback(key, True)
        self.special_keys_pressed.add(key)

    def special_key_released(self, key, x, y):
        self.special_keys_pressed.discard(key)

    def isPressed(self, key):
        return _normalize_key(key) in self.keys_pressed


class MouseInput:
    def __init__(self):
        self.mouse_position = (0, 0)
        self.mouse_callback = None
        self.mouse_wheel_callback = None

        self.left_button_pressed = False
        self.right_button_pressed = False

        self.left_clicked = False
        self.left_click_time = 0.0

        self.right_clicked = False
        self.right_click_time = 0.0

    def is_right_clicked(self):
        if self.right_clicked and (time.time() - self.right_click_time) < 0.5:
            self.right_clicked = False
            return True
        self.right_clicked = False
        return False

    def is_left_clicked(self):
        if self.left_clicked and (time.time() - self.left_click_time) < 0.5:
            self.left_clicked = False
            return True
        self.left_clicked = False
        return False

    def _window_height(self):
        try:
            h = glutGet(GLUT_WINDOW_HEIGHT)
            return h if h and h > 0 else 700
        except Exception:
            return 700

    def mouse_click(self, button, state, x, y):
        self.mouse_position = (x, self._window_height() - y)

        if button == 3:  # Scroll up
            if self.mouse_wheel_callback is not None:
                self.mouse_wheel_callback(1)
            return
        elif button == 4:  # Scroll down
            if self.mouse_wheel_callback is not None:
                self.mouse_wheel_callback(-1)
            return

        if self.mouse_callback is not None:
            if button == GLUT_LEFT_BUTTON:
                self.left_button_pressed = state == GLUT_DOWN

                if state == GLUT_DOWN:
                    self.left_clicked = True
                    self.left_click_time = time.time()

                self.mouse_callback(button, state == GLUT_DOWN)
            elif button == GLUT_RIGHT_BUTTON:
                self.right_button_pressed = state == GLUT_DOWN

                if state == GLUT_DOWN:
                    self.right_clicked = True
                    self.right_click_time = time.time()

                self.mouse_callback(button, state == GLUT_DOWN)

    def mouse_wheel(self, wheel, direction, x, y):
        if self.mouse_wheel_callback is not None:
            self.mouse_wheel_callback(direction)

    def mouse_move(self, x, y):
        self.mouse_position = (x, self._window_height() - y)

    def set_pos(self, x, y):
        h = self._window_height()
        self.mouse_position = (x, h - y)

        # Prefer GLUT's native pointer warp (no Accessibility permissions or extra deps needed),
        # and fall back to pyautogui when glutWarpPointer is unavailable.
        try:
            if bool(glutWarpPointer):
                glutWarpPointer(int(x), int(y))
                return
        except Exception:
            pass

        if pyautogui is not None:
            try:
                wX, wY = glutGet(GLUT_WINDOW_X), glutGet(GLUT_WINDOW_Y)
                pyautogui.moveTo(wX + x, wY + y)
            except Exception:
                pass

    def get_pos(self):
        return self.mouse_position
