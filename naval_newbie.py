import time, random
import numpy as np
from enum import Enum

from OpenGL.GL import *
from OpenGL.GLUT import *
from OpenGL.GLU import *

from utils import *
from inputs_handler import KeyboardInput, MouseInput
from camera_controller import CameraController
from entity_handler import Ship, Ships_Handler, Player, Bullet, Bullets_Handler, Island
from entity_handler import (
    set_ships_handler,
    set_particles_manager,
    set_bullets_manager,
    set_islands,
    set_stats_handler,
    set_camera_pos,
)
from particles import Particle, Particles
from render_utils import init_lighting, place_lights, begin_unlit, end_unlit
import ship_models as ship_gfx

from stats_handler import StatsHandler

from ui_handler import UI


class GameController:
    def __init__(self):
        self.WIDTH = 1000
        self.HEIGHT = 700
        self.cursor_hidden = False

        self.keyboard = KeyboardInput()
        self.keyboard.key_callback = self.handle_key

        self.mouse = MouseInput()
        self.mouse.mouse_callback = self.handle_click
        self.mouse.mouse_wheel_callback = self.handle_scroll

        self.cam = CameraController(fovY=90)
        self.cam_vals = [self.cam.distance, self.cam.yaw, self.cam.pitch, self.cam.z, self.cam.fovY]

        self.last_frame_time = time.time()
        self.dt = 0.016

        self.game_state = GameState.MENU

        self.stats = StatsHandler()
        set_stats_handler(self.stats)

        self.player = Player(position=[0, 0], rotation=0, ship_type=self.stats.get_ship_type())
        self.target_3D = [0.0, 0.0, 0.0]

        self.bullets_manager = Bullets_Handler()
        set_bullets_manager(self.bullets_manager)

        self.particle_manager = Particles()
        set_particles_manager(self.particle_manager)

        self.islands = []
        set_islands(self.islands)
        self.set_environment()

        self.ships_handler = Ships_Handler()
        set_ships_handler(self.ships_handler)

        self.ui = UI(self)

    def get_difficulty_multiplier(self) -> float:
        """Endless scaling multiplier based on enemy kills."""
        return 1.0 + (self.ships_handler.enemies_defeated * 0.12)

    def clear_all(self):
        self.islands.clear()
        self.ships_handler.ships.clear()
        self.ships_handler.enemies_defeated = 0
        self.bullets_manager.bullets.clear()
        self.particle_manager.particles.clear()

        self.player = Player(position=[0, 0], rotation=0, ship_type=self.stats.get_ship_type())

        self.cam = CameraController(fovY=90)
        self.dt = 0.016
        self.cam.update_cam(cam_target=[self.player.ship.position[0], self.player.ship.position[1], 2.0])
        self.cam.set_cam_pos(forced=True)

    def reset_game(self):
        self.clear_all()
        self.set_environment()

        for _ in range(2):
            self.add_ship()

    def add_ship(self):
        diff = self.get_difficulty_multiplier()
        for _ in range(100):
            d_ang = random.uniform(0, 2 * np.pi)
            dst = random.uniform(300, 520)
            x = self.player.ship.position[0] + dst * np.cos(d_ang)
            y = self.player.ship.position[1] + dst * np.sin(d_ang)

            if not between(x, -520, 520) or not between(y, -520, 520):
                continue

            col = False
            for ship in self.ships_handler.ships:
                if dist_2D([x, y], ship.position) < 200:
                    col = True
                    break

            if not col:
                for island in self.islands:
                    if dist_2D([x, y], island.position) < island.size + 60:
                        col = True
                        break

            if not col:
                s_type = SHIP_TYPE.DESTROYER if random.random() < 0.5 else SHIP_TYPE.BATTLESHIP
                ship = Ship(position=[x, y], rotation=random.uniform(0, np.pi * 2), ship_type=s_type)
                ship.apply_difficulty(diff)
                self.ships_handler.add_ship(ship)
                return

    def set_environment(self):
        island_count = random.randint(20, 30)
        attempts = 0
        while len(self.islands) < island_count and attempts < 200:
            attempts += 1
            pos = [random.uniform(-480, 480), random.uniform(-480, 480), 0]
            if dist_2D(pos, self.player.ship.position) < 120:
                continue

            size = random.uniform(50, 60)
            overlap = False
            for isl in self.islands:
                if dist_2D(pos, isl.position) < (isl.size + size) * 0.7:
                    overlap = True
                    break
            if overlap:
                continue

            sub_count = random.randint(8, 16)
            island = Island(position=pos, size=size, sub_count=sub_count)
            self.islands.append(island)

    def set_cursor_hidden(self, hidden):
        self.cursor_hidden = hidden
        try:
            if hidden:
                glutSetCursor(GLUT_CURSOR_NONE)
            else:
                glutSetCursor(GLUT_CURSOR_LEFT_ARROW)
        except Exception:
            pass

    def is_cursor_hidden(self):
        return self.cursor_hidden

    def sync_cursor_visibility(self):
        self.set_cursor_hidden(self.game_state == GameState.PLAYING)

    def handle_key(self, key, is_special):
        if is_special:
            pass
        else:
            # Escape key (ASCII 27) or 'p' pauses / unpauses the game
            if key in (b'\x1b', b'p'):
                if self.game_state == GameState.PLAYING:
                    self.switch_game_state(GameState.PAUSED)
                elif self.game_state == GameState.PAUSED:
                    self.mouse.set_pos(self.WIDTH // 2, self.HEIGHT // 2)
                    self.switch_game_state(GameState.PLAYING)

            if key == b'z':
                if self.cam.fovY == 90:
                    self.cam.fovY = 15
                else:
                    self.cam.fovY = 90

    def handle_click(self, button, is_pressed):
        ui_clicked = False
        if button == GLUT_LEFT_BUTTON and is_pressed:
            ui_clicked = self.ui.click(self.mouse.mouse_position[0], self.mouse.mouse_position[1])

        if ui_clicked:
            return

        if self.game_state == GameState.PLAYING:
            if is_pressed and button == GLUT_LEFT_BUTTON:
                self.shoot_bullet()
            elif is_pressed and button == GLUT_RIGHT_BUTTON:
                self.shoot_torpedo()

    def handle_scroll(self, direction):
        if self.game_state == GameState.PLAYING:
            if direction > 0:
                self.cam.zoom_camera(-0.5)
            else:
                self.cam.zoom_camera(0.5)

    def switch_ship(self):
        if self.game_state not in (GameState.PLAYING, GameState.PAUSED):
            self.player.switch_ship()
            self.stats.set_ship_type(self.player.ship.ship_type)

    def begin_scene(self):
        """
        Set up the view, then the lights, then tell the entities where the eye is.

        Order matters. GL_POSITION is multiplied by the modelview matrix, so the
        lights have to be placed *after* gluLookAt() or they end up welded to the
        camera and the whole scene looks like it is wearing a headlamp. The camera
        position goes to the entity module so islands and ships can pick a level
        of detail from how far away they actually are.
        """
        self.cam.setupCamera()
        place_lights()
        set_camera_pos(
            (
                float(self.cam.position[0]),
                float(self.cam.position[1]),
                float(self.cam.position[2]),
            )
        )

    def draw_sea(self, extent=1000.0):
        """The water plane. Needs a normal now that the scene is lit."""
        glNormal3f(0.0, 0.0, 1.0)
        glBegin(GL_QUADS)
        glColor3f(0.0, 0.62, 0.86)
        glVertex3f(-extent, -extent, 0)
        glVertex3f(-extent, extent, 0)
        glVertex3f(extent, extent, 0)
        glVertex3f(extent, -extent, 0)
        glEnd()

    def show_menu(self):
        self.begin_scene()

        self.cam.distance = 15.0
        self.cam.fovY = 62
        if self.game_state == GameState.MENU:
            self.cam.yaw = -5 * (np.pi / 4)
        else:
            self.cam.yaw = 5 * (np.pi / 4)
        self.cam.pitch = np.deg2rad(30)

        self.draw_sea()
        self.draw_dock()
        self.player.draw()

    def draw_dock(self):
        glPushMatrix()

        glColor3f(0.5, 0.5, 0.5)
        draw_box_bound(-4, 11, 2, 4, 0, 1)
        draw_box_bound(-4, 11, -2, -4, 0, 1)

        glColor3f(0.4, 0.4, 0.4)
        draw_box_bound(10, 30, 2, 14, 0, 1.5)
        draw_box_bound(10, 30, -2, -14, 0, 1.5)

        glColor3f(0.45, 0.45, 0.45)
        draw_box_bound(9, 31, -4.25, -1.75, 0, 2)
        draw_box_bound(9, 31, 4.25, 1.75, 0, 2)

        glColor3f(0.7, 0.7, 0.7)
        draw_box_bound(12.5, 27.5, -7.5, -2.5, 0, 6)
        draw_box_bound(12.5, 27.5, 7.5, 2.5, 0, 6)
        draw_box_bound(12.5, 27.5, -7.5, 7.5, 6, 6.5)

        glColor3f(0.0, 0.0, 0.0)
        draw_box_bound(12.75, 27.25, -7.25, 7.25, 0, 6.25)

        glColor3f(0.6, 0.6, 0.6)
        draw_box_bound(13, 1000, -1000, 1000, 0, 0.75)
        draw_box_bound(100, 1000, -1000, 1000, 0, 1000)

        draw_box_bound(-1000, 1000, 500, 1000, 0, 1000)
        draw_box_bound(-1000, 1000, -500, -1000, 0, 1000)

        glPopMatrix()

    def get_target_3D(self):
        t_3D = self.cam.get_target_pos(h=0.0)

        for ship in self.ships_handler.ships:
            p = line_intersect_box_r(
                ship.position,
                scale_nD(ship.size, [4, 3.0, 6.0]),
                ship.heading,
                self.cam.position,
                t_3D,
                output_both=True,
            )
            if p:
                p1 = p[0]
                p2 = p[1]
                if p1 and p2:
                    return [(p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, (p1[2] + p2[2]) / 2]
                return p1

        return t_3D

    def show_game(self):
        self.begin_scene()

        self.draw_sea()

        self.target_3D = self.get_target_3D()

        self.player.draw()
        self.ships_handler.draw()

        for island in self.islands:
            island.draw()

        # Smoke, fire, spray and tracers are emissive: they should read at their
        # literal colour instead of being shaded by the sun, and they are drawn
        # last so they blend over the solid scene rather than into it.
        begin_unlit()
        self.particle_manager.draw()
        self.bullets_manager.draw()
        end_unlit()

    def showScreen(self):
        glClearColor(0.5, 1.0, 1.0, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glViewport(0, 0, self.WIDTH, self.HEIGHT)

        set_window_size(self.WIDTH, self.HEIGHT)

        if self.game_state in (GameState.MENU, GameState.UPGRADES):
            self.show_menu()

        elif self.game_state in (GameState.PLAYING, GameState.PAUSED, GameState.GAME_OVER):
            self.show_game()

        begin2D(self.WIDTH, self.HEIGHT)
        self.ui.draw_hud()
        end2D()

        glutSwapBuffers()

    def switch_game_state(self, new_state):
        if new_state == GameState.MENU:
            if self.game_state in (GameState.PLAYING, GameState.PAUSED, GameState.GAME_OVER):
                self.clear_all()

        if new_state in (GameState.PAUSED, GameState.GAME_OVER):
            if self.game_state != GameState.PLAYING:
                return
            self.cam_vals = [
                self.cam.distance,
                self.cam.yaw,
                self.cam.pitch,
                self.cam.z,
                self.cam.fovY,
            ]

            self.cam.pitch = np.deg2rad(25)
            self.cam.fovY = 90

        elif new_state == GameState.PLAYING:
            if self.game_state == GameState.PAUSED:
                (
                    self.cam.distance,
                    self.cam.yaw,
                    self.cam.pitch,
                    self.cam.z,
                    self.cam.fovY,
                ) = self.cam_vals
            else:
                self.reset_game()

        self.game_state = new_state
        self.sync_cursor_visibility()

    def player_control(self):
        thr = 0.0
        if self.keyboard.isPressed(b'w'):
            thr += 1.0
        if self.keyboard.isPressed(b's'):
            thr -= 1.0

        ster = 0.0
        if self.keyboard.isPressed(b'a'):
            ster += 1.0
        if self.keyboard.isPressed(b'd'):
            ster -= 1.0

        self.player.update(thr, ster, self.target_3D, self.dt)

    def shoot_bullet(self):
        if self.player.ship.load_status < 1.0:
            return
        turrets = self.player.ship.get_turret_pos()
        fired = False
        for turret in turrets:
            bullet = Bullet(position=turret.copy(), damage=self.player.ship.damage, player_bullet=True)
            spread = 0.25
            tg = [
                self.target_3D[0] + random.uniform(-spread, spread),
                self.target_3D[1] + random.uniform(-spread, spread),
                0.0,
            ]
            if bullet.set_bullet_trajectory(target=tg):
                self.bullets_manager.add_bullet(bullet)
                fired = True
        if fired:
            self.player.ship.load_status = 0.0

    def shoot_torpedo(self):
        if self.player.ship.torpedo_load_status < 1.0:
            return
        bullet = Bullet(
            position=self.player.ship.position.copy(),
            damage=self.player.ship.torpedo_damage,
            player_bullet=True,
        )
        if bullet.set_torpedo_trajectory(
            target=self.target_3D, fallback_heading=self.player.ship.heading
        ):
            self.bullets_manager.add_bullet(bullet)
            self.player.ship.torpedo_load_status = 0.0

    def game_play_update(self):
        # Endless spawns maintain wave engagement
        if len(self.ships_handler.ships) < 2:
            self.add_ship()

        self.cam.update_cam(cam_target=[self.player.ship.position[0], self.player.ship.position[1], 2.0])
        cP = self.mouse.get_pos()
        cD = (cP[0] - self.WIDTH // 2, cP[1] - self.HEIGHT // 2)
        if cD[0] != 0 or cD[1] != 0:
            self.cam.move_camera(cursor_dir=cD, scale=[-0.01, -0.01], dt=self.dt)
        self.mouse.set_pos(self.WIDTH // 2, self.HEIGHT // 2)

        self.particle_manager.update(self.dt)

        self.player_control()
        self.ships_handler.update(self.player.ship, self.dt)

        if self.mouse.left_button_pressed:
            self.shoot_bullet()

        if self.mouse.right_button_pressed:
            self.shoot_torpedo()

        self.bullets_manager.update(self.player.ship, self.dt)

        if not self.player.ship.on_screen:
            self.switch_game_state(GameState.GAME_OVER)

    def idle(self):
        current_time = time.time()
        raw_dt = current_time - self.last_frame_time
        # Clamp dt to avoid physics spiral / tunneling after pause or window drag
        self.dt = min(max(raw_dt, 0.001), 0.1)
        self.last_frame_time = current_time

        w, h = glutGet(GLUT_WINDOW_WIDTH), glutGet(GLUT_WINDOW_HEIGHT)
        if w > 0 and h > 0:
            self.WIDTH, self.HEIGHT = w, h

        if self.game_state in (GameState.MENU, GameState.UPGRADES):
            self.cam.dt = self.dt
            self.cam.update_cam(cam_target=[0, 0, 0.0])

        elif self.game_state == GameState.PLAYING:
            self.game_play_update()

        elif self.game_state in (GameState.PAUSED, GameState.GAME_OVER):
            self.cam.update_cam(cam_target=[self.player.ship.position[0], self.player.ship.position[1], 2.0])
            self.cam.move_camera(cursor_dir=(np.sin(time.time()) * 20, 0), scale=[-0.01, -0.01], dt=self.dt)

        glutPostRedisplay()

    def main(self):
        glutInit()
        glutInitDisplayMode(GLUT_DOUBLE | GLUT_RGB | GLUT_DEPTH)
        glutInitWindowSize(self.WIDTH, self.HEIGHT)
        glutInitWindowPosition(50, 50)
        glutCreateWindow(b"Naval Newbie - 3D Warship Battle")

        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LESS)
        glClearDepth(1.0)

        # The context exists now, so the sun and sky lights can be set up. Every
        # existing glColor3f() call keeps working -- GL_COLOR_MATERIAL turns those
        # colours into the material rather than the final pixel.
        init_lighting()

        # Building the detailed hulls is a few hundred milliseconds of Python
        # each. Paying that here rather than on the frame an enemy first appears
        # keeps the frame time flat once play starts.
        ship_gfx.prime(ship_gfx.DESTROYER)
        ship_gfx.prime(ship_gfx.BATTLESHIP)

        self.sync_cursor_visibility()

        glutDisplayFunc(self.showScreen)
        glutKeyboardFunc(self.keyboard.key_pressed)
        glutKeyboardUpFunc(self.keyboard.key_released)
        glutSpecialFunc(self.keyboard.special_key_pressed)
        glutSpecialUpFunc(self.keyboard.special_key_released)
        glutMouseFunc(self.mouse.mouse_click)
        glutPassiveMotionFunc(self.mouse.mouse_move)
        glutMotionFunc(self.mouse.mouse_move)
        glutIdleFunc(self.idle)

        glutMainLoop()


if __name__ == "__main__":
    game = GameController()
    game.main()
