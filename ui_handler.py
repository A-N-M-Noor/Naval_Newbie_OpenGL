from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from naval_newbie import GameController

from OpenGL.GL import *
from OpenGL.GLUT import *
from OpenGL.GLU import *

import math, random
import numpy as np

from utils import (
    SHIP_TYPE,
    GameState,
    text_width,
    draw_text,
    draw_rect,
    draw_rect_hollow,
    draw_line,
    draw_arc,
    draw_circle,
    draw_filled_circle,
    conv_3d_2_2d,
    remap,
    clamp,
    between,
    pN_Cx,
    pN_Cy,
    quit_game,
)
from inputs_handler import KeyboardInput, MouseInput
from camera_controller import CameraController
from entity_handler import Ship, Ships_Handler, Player, Bullet, Bullets_Handler, Island
from entity_handler import set_ships_handler, set_particles_manager, set_bullets_manager, set_islands
from particles import Particle, Particles
from stats_handler import StatsHandler


class UI:
    def __init__(self, game_controller: GameController):
        self.gc: GameController = game_controller

        self.current_menu = self.gc.game_state
        self.last_menu = self.gc.game_state

        self.btn_h = ButtonsHandler(self)

    def click(self, x, y):
        return self.btn_h.click(x, y)

    def draw_menu_hud(self):
        gc: GameController = self.gc
        btn_h: ButtonsHandler = self.btn_h

        if gc.game_state == GameState.MENU:
            btn_h.btn(
                Button(
                    ID=0,
                    x=pN_Cx(0.5) - pN_Cy(0.12),
                    y=pN_Cy(0.88),
                    width=pN_Cy(0.24),
                    height=pN_Cy(0.06),
                    text="Battle!",
                    button_type=ButtonType.DANGER,
                    callback=gc.switch_game_state,
                    callback_args=(GameState.PLAYING,),
                )
            )

            btn_h.btn(
                Button(
                    ID=1,
                    x=pN_Cx(0.92),
                    y=pN_Cy(0.45),
                    width=pN_Cy(0.06),
                    height=pN_Cy(0.06),
                    text=">",
                    button_type=ButtonType.REGULAR,
                    callback=gc.switch_ship,
                )
            )

            btn_h.btn(
                Button(
                    ID=4,
                    x=pN_Cx(0.02),
                    y=pN_Cy(0.45),
                    width=pN_Cy(0.06),
                    height=pN_Cy(0.06),
                    text="<",
                    button_type=ButtonType.REGULAR,
                    callback=gc.switch_ship,
                )
            )

            btn_h.btn(
                Button(
                    ID=2,
                    x=pN_Cy(0.05),
                    y=pN_Cy(0.05),
                    width=pN_Cy(0.2),
                    height=pN_Cy(0.05),
                    text="Quit",
                    button_type=ButtonType.REGULAR,
                    callback=quit_game,
                )
            )

            btn_h.btn(
                Button(
                    ID=3,
                    x=pN_Cy(0.28),
                    y=pN_Cy(0.05),
                    width=pN_Cy(0.22),
                    height=pN_Cy(0.05),
                    text="Upgrades",
                    button_type=ButtonType.WARNING,
                    callback=gc.switch_game_state,
                    callback_args=(GameState.UPGRADES,),
                )
            )

            # Display current ship name and balance in main menu
            s_name = gc.player.ship.ship_type.name.capitalize()
            glColor3f(0.1, 0.2, 0.3)
            draw_text(pN_Cy(0.05), pN_Cy(0.94), f"Ship: {s_name}")
            draw_text(pN_Cy(0.05), pN_Cy(0.89), f"Balance: $ {gc.stats.stats['balance']:.2f}")

        elif gc.game_state == GameState.UPGRADES:
            btn_h.menu_set(GameState.UPGRADES)
            self.draw_upgrades_hud()

            btn_h.btn(
                Button(
                    ID=99,
                    x=pN_Cx(0.92),
                    y=pN_Cy(0.45),
                    width=pN_Cy(0.06),
                    height=pN_Cy(0.06),
                    text=">",
                    button_type=ButtonType.REGULAR,
                    callback=gc.switch_ship,
                )
            )

            btn_h.btn(
                Button(
                    ID=97,
                    x=pN_Cx(0.02),
                    y=pN_Cy(0.45),
                    width=pN_Cy(0.06),
                    height=pN_Cy(0.06),
                    text="<",
                    button_type=ButtonType.REGULAR,
                    callback=gc.switch_ship,
                )
            )

            btn_h.btn(
                Button(
                    ID=98,
                    x=pN_Cy(0.05),
                    y=pN_Cy(0.05),
                    width=pN_Cy(0.2),
                    height=pN_Cy(0.05),
                    text="Back to Menu",
                    button_type=ButtonType.REGULAR,
                    callback=gc.switch_game_state,
                    callback_args=(GameState.MENU,),
                )
            )

    def draw_upgrades_buttons(self, ship_type: SHIP_TYPE):
        gc: GameController = self.gc
        btn_h: ButtonsHandler = self.btn_h
        stats: StatsHandler = gc.stats

        ship_stats = stats.get_ship_stats(ship_type)
        base_stats = stats.get_base_stats(ship_type)
        currency = stats.stats["balance"]

        keys = list(ship_stats.keys())
        for i, key in enumerate(keys):
            stat = ship_stats[key]
            _y = pN_Cy(0.84 - i * 0.075)

            _max = base_stats[key]["Max"]
            lvl = stats.get_upgrade_level(ship_type, key)
            is_maxed = stats.is_stat_maxed(ship_type, key)
            cost = stats.get_upgrade_cost(ship_type, key)

            # Row background panel
            glColor3f(0.08, 0.12, 0.16)
            draw_rect(pN_Cy(0.04), _y - pN_Cy(0.01), pN_Cy(0.72), pN_Cy(0.055))
            glColor3f(0.3, 0.4, 0.5)
            draw_rect_hollow(pN_Cy(0.04), _y - pN_Cy(0.01), pN_Cy(0.72), pN_Cy(0.055))

            glColor3f(1.0, 1.0, 1.0)
            draw_text(pN_Cy(0.06), _y + pN_Cy(0.01), f"{key}: {stat:.2f}")
            draw_text(pN_Cy(0.42), _y + pN_Cy(0.01), f"Lvl {lvl}")

            btn_text = "MAX" if is_maxed else f"${cost}"
            is_disabled = is_maxed or (currency < cost)

            btn_h.btn(
                Button(
                    ID=10 + i,
                    x=pN_Cy(0.56),
                    y=_y - pN_Cy(0.005),
                    width=pN_Cy(0.18),
                    height=pN_Cy(0.045),
                    text=btn_text,
                    button_type=ButtonType.DISABLED if is_disabled else ButtonType.SUCCESS,
                    callback=stats.upgrade_stat,
                    callback_args=(ship_type, key, cost),
                )
            )

    def draw_upgrades_hud(self):
        gc: GameController = self.gc
        stats: StatsHandler = gc.stats

        glColor3f(0.1, 0.2, 0.3)
        draw_text(pN_Cy(0.05), pN_Cy(0.95), f"Balance: $ {stats.stats['balance']:.2f}")
        s_name = gc.player.ship.ship_type.name.capitalize()
        draw_text(pN_Cy(0.05), pN_Cy(0.90), f"Upgrading: {s_name} (use < > to switch)")

        self.draw_upgrades_buttons(gc.player.ship.ship_type)

    def draw_ship_marker(self, ship: Ship):
        gc: GameController = self.gc

        marker_p = [ship.position[0], ship.position[1], ship.size[2] + 1.0]
        pos_x, pos_y, visible = conv_3d_2_2d(marker_p, gc.cam)

        if not visible:
            return

        if ship.hp >= ship.max_hp:
            if ship.ship_type == SHIP_TYPE.DESTROYER:
                glColor3f(1.0, 0.5, 0.0)
            else:
                glColor3f(1.0, 0.0, 0.5)
            glLineWidth(3.0)
            draw_line(pos_x - 15, pos_y + 15, pos_x, pos_y)
            draw_line(pos_x + 15, pos_y + 15, pos_x, pos_y)

            if ship.ship_type == SHIP_TYPE.BATTLESHIP:
                draw_line(pos_x - 15, pos_y + 25, pos_x, pos_y + 10)
                draw_line(pos_x + 15, pos_y + 25, pos_x, pos_y + 10)
            glLineWidth(1.0)
            return

        if ship.alive:
            bar_w = pN_Cy(0.12)
            bar_h = pN_Cy(0.012)
            glColor3f(0.2, 0.2, 0.2)
            draw_rect(pos_x - bar_w / 2 - 1, pos_y + pN_Cy(0.04) - 1, bar_w + 2, bar_h + 2)
            ht = clamp(ship.hp / max(1.0, float(ship.max_hp)), 0.0, 1.0)
            glColor3f(1.0, 0.15, 0.15)
            draw_rect(pos_x - bar_w / 2, pos_y + pN_Cy(0.04), bar_w * ht, bar_h)

    def mm_x(self, x):
        gc: GameController = self.gc
        ms = pN_Cy(0.3)
        map_size = 600
        return remap(x, -map_size, map_size, gc.WIDTH - ms, gc.WIDTH)

    def mm_y(self, y):
        gc: GameController = self.gc
        ms = pN_Cy(0.3)
        map_size = 600
        return remap(y, -map_size, map_size, 0, ms)

    def draw_minimap(self):
        gc: GameController = self.gc
        ms = pN_Cy(0.3)

        # Background ocean box
        glColor3f(0.12, 0.55, 0.72)
        draw_rect(gc.WIDTH - ms, 0, ms, ms)
        glLineWidth(2.0)
        glColor3f(0.0, 0.0, 0.0)
        draw_rect_hollow(gc.WIDTH - ms, 0, ms, ms)
        glLineWidth(1.0)

        for island in gc.islands:
            for sub in island.sub_islands:
                x = self.mm_x(sub.position[0])
                y = self.mm_y(sub.position[1])
                glColor3f(sub.color[0], sub.color[1], sub.color[2])
                draw_filled_circle(x, y, remap(sub.size, 0, 1200, 0, ms / 2), segments=12)

        # Draw enemy ships (centered on their minimap position)
        for ship in gc.ships_handler.ships:
            x = self.mm_x(ship.position[0])
            y = self.mm_y(ship.position[1])
            if ship.ship_type == SHIP_TYPE.DESTROYER:
                glColor3f(1.0, 0.5, 0.0)
            else:
                glColor3f(1.0, 0.0, 0.5)
            if not ship.alive:
                glColor3f(0.2, 0.2, 0.2)
            draw_rect(x, y, pN_Cy(0.018), pN_Cy(0.009), ship.heading, centered=True)

        # Draw player ship (blue)
        x = self.mm_x(gc.player.ship.position[0])
        y = self.mm_y(gc.player.ship.position[1])
        glColor3f(0.0, 0.3, 1.0)
        draw_rect(x, y, pN_Cy(0.020), pN_Cy(0.010), gc.player.ship.heading, centered=True)

        # Draw target crosshair on minimap
        t_x = self.mm_x(gc.target_3D[0])
        t_y = self.mm_y(gc.target_3D[1])
        t_x = clamp(t_x, gc.WIDTH - ms, gc.WIDTH)
        t_y = clamp(t_y, 0, ms)

        glColor3f(1.0, 1.0, 0.0)
        draw_line(t_x, t_y + 5, t_x, t_y - 5)
        draw_line(t_x + 5, t_y, t_x - 5, t_y)

    def draw_ship_healtbar(self):
        gc: GameController = self.gc

        w = gc.WIDTH - pN_Cy(0.7)
        h = pN_Cy(0.05)
        x = gc.WIDTH / 2 - w / 2
        y = pN_Cy(0.04)

        # Background frame
        glColor3f(0.15, 0.15, 0.15)
        draw_rect(x - 2, y - 2, w + 4, h + 4)
        glColor3f(0.4, 0.0, 0.0)
        draw_rect(x, y, w, h)

        ht = clamp(gc.player.ship.hp / max(1.0, float(gc.player.ship.max_hp)), 0.0, 1.0)
        if ht > 0.0:
            if ht > 0.5:
                glColor3f(0.15, 0.95, 0.25)
            elif ht > 0.25:
                glColor3f(0.95, 0.85, 0.15)
            else:
                glColor3f(0.95, 0.20, 0.15)
            draw_rect(x, y, w * ht, h)

        # HP numeric label
        hp_str = f"HP: {int(gc.player.ship.hp)} / {int(gc.player.ship.max_hp)}"
        glColor3f(1.0, 1.0, 1.0)
        draw_text(gc.WIDTH / 2 - text_width(hp_str) / 2, y + h / 2 - 5, hp_str)

    def draw_playing_hud(self):
        gc: GameController = self.gc

        glColor3f(0.1, 0.2, 0.3)
        draw_text(pN_Cy(0.05), pN_Cy(0.95), f"Balance: $ {gc.stats.stats['balance']:.2f}")
        draw_text(
            pN_Cy(0.05),
            pN_Cy(0.91),
            f"Kills: {gc.ships_handler.enemies_defeated}   Threat: x{gc.get_difficulty_multiplier():.2f}",
        )

        # Reload reticle arcs around screen center
        l = clamp(gc.player.ship.load_status, 0.0, 1.0) * 90.0
        l_t = clamp(gc.player.ship.torpedo_load_status, 0.0, 1.0) * 90.0

        # Background arcs
        glColor3f(0.1, 0.1, 0.1)
        glLineWidth(4.0)
        draw_arc(pN_Cx(0.5), pN_Cy(0.5), pN_Cy(0.05), 135, 225, segments=25)
        draw_arc(pN_Cx(0.5), pN_Cy(0.5), pN_Cy(0.05), -45, 45, segments=25)

        # Filled progress arcs
        glLineWidth(2.5)
        # Left arc: Artillery reload (orange when ready)
        glColor3f(0.2, 1.0, 0.3) if l >= 89.9 else glColor3f(1.0, 0.8, 0.2)
        draw_arc(pN_Cx(0.5), pN_Cy(0.5), pN_Cy(0.05), 225 - l, 225, segments=25)
        # Right arc: Torpedo reload (cyan when ready)
        glColor3f(0.2, 0.8, 1.0) if l_t >= 89.9 else glColor3f(0.4, 0.6, 0.8)
        draw_arc(pN_Cx(0.5), pN_Cy(0.5), pN_Cy(0.05), -45, -45 + l_t, segments=25)

        # Center reticle dot and crosshairs
        glColor3f(0.2, 0.2, 0.2)
        glLineWidth(2.0)
        draw_circle(pN_Cx(0.5), pN_Cy(0.5), pN_Cy(0.008), segments=12)

        glLineWidth(1.0)
        draw_line(pN_Cx(0.495), pN_Cy(0.5) - pN_Cx(0.005), pN_Cx(0.505), pN_Cy(0.5) + pN_Cx(0.005))
        draw_line(pN_Cx(0.495), pN_Cy(0.5) + pN_Cx(0.005), pN_Cx(0.505), pN_Cy(0.5) - pN_Cx(0.005))
        draw_line(pN_Cx(0.55), pN_Cy(0.5), pN_Cx(0.9), pN_Cy(0.5))
        draw_line(pN_Cx(0.45), pN_Cy(0.5), pN_Cx(0.1), pN_Cy(0.5))

        for i in range(10):
            x = 0.55 + i * ((0.9 - 0.55) / 10)
            draw_line(pN_Cx(x), pN_Cy(0.495), pN_Cx(x), pN_Cy(0.505))

            x = 0.45 + i * ((0.1 - 0.45) / 10)
            draw_line(pN_Cx(x), pN_Cy(0.495), pN_Cx(x), pN_Cy(0.505))

        for ship in gc.ships_handler.ships:
            self.draw_ship_marker(ship)

        self.draw_minimap()
        self.draw_ship_healtbar()

    def draw_paused_hud(self):
        gc: GameController = self.gc
        btn_h: ButtonsHandler = self.btn_h

        glColor3f(0.1, 0.2, 0.3)
        draw_text(pN_Cy(0.05), pN_Cy(0.95), f"Balance: $ {gc.stats.stats['balance']:.2f}")

        # Semi-transparent dark overlay
        glColor3f(0.0, 0.0, 0.0)
        draw_text(pN_Cx(0.5) - 35, pN_Cy(0.65), "PAUSED")

        btn_h.btn(
            Button(
                ID=50,
                x=pN_Cx(0.5) - pN_Cy(0.2),
                y=pN_Cy(0.52),
                width=pN_Cy(0.4),
                height=pN_Cy(0.06),
                text="Resume",
                button_type=ButtonType.SUCCESS,
                callback=gc.switch_game_state,
                callback_args=(GameState.PLAYING,),
            )
        )

        btn_h.btn(
            Button(
                ID=51,
                x=pN_Cx(0.5) - pN_Cy(0.2),
                y=pN_Cy(0.44),
                width=pN_Cy(0.4),
                height=pN_Cy(0.06),
                text="Main Menu",
                button_type=ButtonType.WARNING,
                callback=gc.switch_game_state,
                callback_args=(GameState.MENU,),
            )
        )

        btn_h.btn(
            Button(
                ID=52,
                x=pN_Cx(0.5) - pN_Cy(0.2),
                y=pN_Cy(0.36),
                width=pN_Cy(0.4),
                height=pN_Cy(0.06),
                text="Quit",
                button_type=ButtonType.DANGER,
                callback=quit_game,
            )
        )

    def draw_game_over_hud(self):
        gc: GameController = self.gc
        btn_h: ButtonsHandler = self.btn_h

        glColor3f(0.9, 0.1, 0.1)
        draw_text(pN_Cx(0.5) - 55, pN_Cy(0.68), "GAME OVER")

        glColor3f(0.1, 0.2, 0.3)
        info_str = f"Enemies Defeated: {gc.ships_handler.enemies_defeated}   Final Balance: ${gc.stats.stats['balance']:.2f}"
        draw_text(pN_Cx(0.5) - text_width(info_str) / 2, pN_Cy(0.62), info_str)

        btn_h.btn(
            Button(
                ID=50,
                x=pN_Cx(0.5) - pN_Cy(0.2),
                y=pN_Cy(0.50),
                width=pN_Cy(0.4),
                height=pN_Cy(0.06),
                text="Restart Battle",
                button_type=ButtonType.SUCCESS,
                callback=gc.switch_game_state,
                callback_args=(GameState.PLAYING,),
            )
        )

        btn_h.btn(
            Button(
                ID=51,
                x=pN_Cx(0.5) - pN_Cy(0.2),
                y=pN_Cy(0.42),
                width=pN_Cy(0.4),
                height=pN_Cy(0.06),
                text="Main Menu",
                button_type=ButtonType.WARNING,
                callback=gc.switch_game_state,
                callback_args=(GameState.MENU,),
            )
        )

        btn_h.btn(
            Button(
                ID=52,
                x=pN_Cx(0.5) - pN_Cy(0.2),
                y=pN_Cy(0.34),
                width=pN_Cy(0.4),
                height=pN_Cy(0.06),
                text="Quit",
                button_type=ButtonType.DANGER,
                callback=quit_game,
            )
        )

    def draw_hud(self):
        gc: GameController = self.gc
        btn_h: ButtonsHandler = self.btn_h

        self.current_menu = gc.game_state

        if self.current_menu != self.last_menu:
            self.last_menu = self.current_menu
            btn_h.buttons = [None] * 100

        if self.current_menu in (GameState.MENU, GameState.UPGRADES):
            btn_h.menu_set(self.current_menu)
            self.draw_menu_hud()

        elif self.current_menu == GameState.PLAYING:
            btn_h.menu_set(GameState.PLAYING)
            self.draw_playing_hud()

        elif self.current_menu == GameState.PAUSED:
            btn_h.menu_set(GameState.PAUSED)
            self.draw_paused_hud()

        elif self.current_menu == GameState.GAME_OVER:
            btn_h.menu_set(GameState.GAME_OVER)
            self.draw_game_over_hud()


class ButtonType(Enum):
    REGULAR = 0
    SUCCESS = 1
    WARNING = 2
    DANGER = 3
    DISABLED = 4

    REGULAR_WIRE = 5
    SUCCESS_WIRE = 6
    WARNING_WIRE = 7
    DANGER_WIRE = 8
    DISABLED_WIRE = 9


class ButtonsHandler:
    def __init__(self, ui: UI):
        self.buttons: list[Button | None] = [None] * 100
        self.state: GameState = None
        self.ui: UI = ui

    def menu_set(self, state: GameState):
        self.state = state

    def btn(self, button: Button):
        self.buttons[button.ID] = button
        button.menu = self.state
        button.show()

    def click(self, x, y):
        for button in self.buttons:
            if button is None:
                continue
            if button.menu != self.state:
                continue

            if between(x, button.x, button.x + button.width) and between(
                y, button.y, button.y + button.height
            ):
                self.ui.gc.mouse.left_button_pressed = False
                self.ui.gc.mouse.right_button_pressed = False
                button.click()
                return True

        return False

    def show(self):
        for button in self.buttons:
            if button is not None and button.menu == self.state:
                button.show()

    def remove_button(self, button: Button):
        self.buttons[button.ID] = None


class Button:
    def __init__(
        self,
        ID,
        x,
        y,
        width,
        height,
        text,
        button_type=ButtonType.REGULAR,
        callback=None,
        callback_args=None,
    ):
        self.ID = ID
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.text = text
        self.button_type = button_type
        self.callback = callback
        self.callback_args = callback_args

        self.menu = None

    def get_color(self):
        if self.button_type in [ButtonType.SUCCESS, ButtonType.SUCCESS_WIRE]:
            return (0.15, 1.0, 0.25)
        elif self.button_type in [ButtonType.WARNING, ButtonType.WARNING_WIRE]:
            return (1.0, 1.0, 0.0)
        elif self.button_type in [ButtonType.DANGER, ButtonType.DANGER_WIRE]:
            return (1.0, 0.0, 0.0)
        elif self.button_type in [ButtonType.DISABLED, ButtonType.DISABLED_WIRE]:
            return (0.5, 0.5, 0.5)

        return (0.2, 0.2, 0.2)

    def show(self):
        glColor3f(*self.get_color())
        if self.button_type.value >= 5:
            glLineWidth(2.0)
            draw_rect_hollow(self.x, self.y, self.width, self.height)
            glLineWidth(1.0)
        else:
            draw_rect(self.x, self.y, self.width, self.height)

        if self.button_type.value < 5:
            if self.button_type in (ButtonType.REGULAR, ButtonType.DISABLED):
                glColor3f(1.0, 1.0, 1.0)
            else:
                glColor3f(0.0, 0.0, 0.0)
        else:
            glColor3f(*self.get_color())

        w = text_width(self.text)
        draw_text(self.x + self.width / 2 - w / 2, self.y + self.height / 2 - 5, self.text)

    def click(self):
        if self.button_type in (ButtonType.DISABLED, ButtonType.DISABLED_WIRE):
            return

        if self.callback is not None:
            if self.callback_args is not None:
                self.callback(*self.callback_args)
            else:
                self.callback()
