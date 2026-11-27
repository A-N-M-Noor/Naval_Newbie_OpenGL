"""
Unit tests for Naval Newbie core logic, physics, collisions, weapons, upgrades, and camera.
Run with:
    /opt/homebrew/bin/python3.14 -m unittest test_naval_newbie.py
"""

import unittest
import math
import tempfile
import shutil
from pathlib import Path

from utils import (
    SHIP_TYPE,
    GameState,
    between,
    clamp,
    lerp,
    remap,
    rotate_point,
    scale_nD,
    dist_2D,
    dist_3D,
    set_mag,
    cube_collide,
    rect_collide,
    is_point_in_box,
    line_intersect_box_r,
)
from stats_handler import StatsHandler
from entity_handler import (
    Ship,
    Player,
    Bullet,
    Bullets_Handler,
    Ships_Handler,
    Island,
    set_stats_handler,
    set_bullets_manager,
    set_particles_manager,
    set_ships_handler,
    set_islands,
)
from particles import Particle, Particles
from camera_controller import CameraController
from inputs_handler import KeyboardInput, MouseInput


class TestUtilsMath(unittest.TestCase):
    def test_clamp_and_between(self):
        self.assertEqual(clamp(5, 0, 10), 5)
        self.assertEqual(clamp(-5, 0, 10), 0)
        self.assertEqual(clamp(15, 0, 10), 10)
        self.assertTrue(between(5, 0, 10))
        self.assertTrue(between(0, 0, 10))
        self.assertTrue(between(10, 0, 10))
        self.assertFalse(between(-1, 0, 10))
        self.assertFalse(between(11, 0, 10))

    def test_lerp_and_remap(self):
        self.assertAlmostEqual(lerp(0.0, 10.0, 0.5), 5.0)
        self.assertAlmostEqual(lerp(0.0, 10.0, 0.0), 0.0)
        self.assertAlmostEqual(lerp(0.0, 10.0, 1.0), 10.0)
        self.assertAlmostEqual(lerp(0.0, 10.0, -0.5), 0.0)
        self.assertAlmostEqual(lerp(0.0, 10.0, 1.5), 10.0)

        self.assertAlmostEqual(remap(5, 0, 10, 0, 100), 50.0)
        self.assertAlmostEqual(remap(10, 0, 10, 0, 100), 100.0)
        self.assertAlmostEqual(remap(5, 5, 5, 10, 20), 10.0)  # zero span guard

    def test_vector_distance_and_mag(self):
        self.assertAlmostEqual(dist_2D([0, 0], [3, 4]), 5.0)
        self.assertAlmostEqual(dist_3D([0, 0, 0], [1, 2, 2]), 3.0)

        mag_vec = set_mag([3, 4, 0], 10.0)
        self.assertAlmostEqual(mag_vec[0], 6.0)
        self.assertAlmostEqual(mag_vec[1], 8.0)
        self.assertAlmostEqual(mag_vec[2], 0.0)
        self.assertEqual(set_mag([0, 0, 0], 5.0), [0, 0, 0])

    def test_scale_nD(self):
        self.assertEqual(scale_nD([1, 2, 3], 2.0), [2.0, 4.0, 6.0])
        self.assertEqual(scale_nD([1, 2, 3], [2, 3, 4]), [2, 6, 12])

    def test_rotate_point(self):
        rx, ry = rotate_point(1, 0, 0, 0, math.pi / 2)
        self.assertAlmostEqual(rx, 0.0, places=5)
        self.assertAlmostEqual(ry, 1.0, places=5)


class TestCollisions(unittest.TestCase):
    def test_cube_and_rect_collide(self):
        # Center [0, 0, 0], size 10 means extent [-5, +5] on all axes
        self.assertTrue(cube_collide([0, 0, 0], [2, 2, 2], 10))
        self.assertTrue(cube_collide([4.9, 0, 0], [0, 0, 0], 10))
        self.assertFalse(cube_collide([5.5, 0, 0], [0, 0, 0], 10))
        self.assertTrue(rect_collide([1, 1], [0, 0], 4))
        self.assertFalse(rect_collide([3, 3], [0, 0], 4))

    def test_is_point_in_box_rotated(self):
        # Box size [10, 4, 4] rotated 90 degrees around Z
        center = [0, 0, 0]
        size = [10, 4, 4]
        theta = math.pi / 2
        # A point along Y should now be along the box's long axis (10 / 2 = 5)
        self.assertTrue(is_point_in_box(center, size, theta, [0, 4, 0]))
        self.assertFalse(is_point_in_box(center, size, theta, [0, 6, 0]))
        # A point along X should now be along the narrow axis (4 / 2 = 2)
        self.assertTrue(is_point_in_box(center, size, theta, [1.5, 0, 0]))
        self.assertFalse(is_point_in_box(center, size, theta, [2.5, 0, 0]))

    def test_line_intersect_box_r(self):
        box_center = [0, 0, 0]
        box_size = [6, 2, 2]
        # Ray passing from [-10, 0, 0] to [10, 0, 0] through box
        hit = line_intersect_box_r(box_center, box_size, 0.0, [-10, 0, 0], [10, 0, 0])
        self.assertIsInstance(hit, list)
        self.assertAlmostEqual(hit[0], -3.0, places=4)

        # Ray missing the box completely
        miss = line_intersect_box_r(box_center, box_size, 0.0, [-10, 5, 0], [10, 5, 0])
        self.assertFalse(miss)


class TestStatsHandlerAndUpgrades(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.save_file = Path(self.temp_dir) / "test_stats.json"
        self.stats = StatsHandler(save_file=self.save_file)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_initial_defaults(self):
        self.assertEqual(self.stats.stats["balance"], 0)
        self.assertEqual(self.stats.get_ship_type(), SHIP_TYPE.DESTROYER)
        self.assertEqual(self.stats.get_ship_stats(SHIP_TYPE.DESTROYER)["Speed"], 5.0)
        self.assertEqual(self.stats.get_ship_stats(SHIP_TYPE.BATTLESHIP)["Durability"], 800)

    def test_credit_and_debit(self):
        self.stats.credit_balance(100)
        self.assertEqual(self.stats.stats["balance"], 100)
        success = self.stats.debit_balance(40)
        self.assertTrue(success)
        self.assertEqual(self.stats.stats["balance"], 60)
        fail = self.stats.debit_balance(100)
        self.assertFalse(fail)
        self.assertEqual(self.stats.stats["balance"], 60)

    def test_upgrade_progression(self):
        cost = self.stats.get_upgrade_cost(SHIP_TYPE.DESTROYER, "Speed")
        self.assertEqual(cost, 50)
        # Cannot afford
        self.assertFalse(self.stats.upgrade_stat(SHIP_TYPE.DESTROYER, "Speed"))

        # Credit and upgrade
        self.stats.credit_balance(100)
        upgraded = self.stats.upgrade_stat(SHIP_TYPE.DESTROYER, "Speed")
        self.assertTrue(upgraded)
        self.assertEqual(self.stats.get_upgrade_level(SHIP_TYPE.DESTROYER, "Speed"), 1)
        self.assertAlmostEqual(self.stats.get_ship_stats(SHIP_TYPE.DESTROYER)["Speed"], 5.5)
        self.assertEqual(self.stats.stats["balance"], 50)

    def test_persistence_across_instances(self):
        self.stats.credit_balance(500)
        self.stats.set_ship_type(SHIP_TYPE.BATTLESHIP)
        self.stats.upgrade_stat(SHIP_TYPE.BATTLESHIP, "Durability")

        # Reload from disk in a fresh instance
        new_handler = StatsHandler(save_file=self.save_file)
        self.assertEqual(new_handler.get_ship_type(), SHIP_TYPE.BATTLESHIP)
        self.assertEqual(new_handler.get_upgrade_level(SHIP_TYPE.BATTLESHIP, "Durability"), 1)
        self.assertEqual(new_handler.get_ship_stats(SHIP_TYPE.BATTLESHIP)["Durability"], 900)


class TestShipAndPlayerMechanics(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.save_file = Path(self.temp_dir) / "test_stats.json"
        self.stats = StatsHandler(save_file=self.save_file)
        set_stats_handler(self.stats)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_import_stats_sets_max_speed(self):
        ship = Ship(SHIP_TYPE.DESTROYER, [0, 0], 0.0)
        self.assertEqual(ship.speed, 0.0)
        self.stats.import_ship_stats(ship)
        self.assertEqual(ship.speed, 0.0)  # Initial speed must remain 0
        self.assertEqual(ship.max_speed, 5.0)

    def test_ship_movement_and_steering(self):
        ship = Ship(SHIP_TYPE.DESTROYER, [0, 0], 0.0)
        ship.move(1.0, 1.0, [100, 0, 0])
        # After 1 second of forward acceleration
        ship.update_controls(1.0)
        self.assertGreater(ship.speed, 0.0)
        self.assertGreater(ship.position[0], 0.0)

    def test_turning_requires_speed(self):
        ship = Ship(SHIP_TYPE.DESTROYER, [0, 0], 0.0)
        ship.move(0.0, 1.0, [100, 0, 0])
        ship.update_controls(1.0)
        # Ship had speed 0, so heading must not turn in place
        self.assertAlmostEqual(ship.heading, 0.0)

    def test_player_switch_ship(self):
        player = Player(position=[0, 0], rotation=0.0, ship_type=SHIP_TYPE.DESTROYER)
        self.assertEqual(player.ship.ship_type, SHIP_TYPE.DESTROYER)
        player.switch_ship()
        self.assertEqual(player.ship.ship_type, SHIP_TYPE.BATTLESHIP)
        player.switch_ship()
        self.assertEqual(player.ship.ship_type, SHIP_TYPE.DESTROYER)

    def test_ship_damage_and_coin_reward(self):
        ship = Ship(SHIP_TYPE.DESTROYER, [50, 50], 0.0)
        initial_bal = self.stats.stats["balance"]
        ship.take_damage(50)
        self.assertGreater(self.stats.stats["balance"], initial_bal)
        self.assertTrue(ship.alive)

        # Fatal damage awards kill bounty
        ship.take_damage(100)
        self.assertFalse(ship.alive)
        self.assertEqual(ship.hp, 0)


class TestBallisticsAndWeapons(unittest.TestCase):
    def test_bullet_trajectory_solution(self):
        bullet = Bullet(position=[0, 0, 2.0], damage=10, player_bullet=True)
        # Target at 100 meters away on the water
        success = bullet.set_bullet_trajectory(target=[100, 0, 0])
        self.assertTrue(success)
        self.assertGreater(bullet.h_spd, 0.0)
        self.assertAlmostEqual(bullet.dir[0], 1.0)
        self.assertAlmostEqual(bullet.dir[1], 0.0)

    def test_bullet_trajectory_gravity_update(self):
        bullet = Bullet(position=[0, 0, 2.0], damage=10, player_bullet=True)
        bullet.set_bullet_trajectory(target=[100, 0, 0])
        init_vz = bullet.velocity[2]
        bullet.update(0.5)
        self.assertLess(bullet.velocity[2], init_vz)  # gravity reduces vz

    def test_torpedo_trajectory(self):
        torpedo = Bullet(position=[0, 0, 0.0], damage=100, player_bullet=True)
        success = torpedo.set_torpedo_trajectory(target=[50, 0, 0])
        self.assertTrue(success)
        self.assertTrue(torpedo.is_torpedo)
        self.assertAlmostEqual(torpedo.velocity[2], 0.0)
        torpedo.update(1.0)
        self.assertAlmostEqual(torpedo.position[2], 0.0)  # torpedo stays at water level


class TestParticles(unittest.TestCase):
    def test_particle_lifecycle(self):
        p = Particle(position=[0, 0, 0], velocity=[1, 1, 1], lifetime=1.0)
        self.assertTrue(p.is_alive())
        p.update(0.5)
        self.assertEqual(p.position, [0.5, 0.5, 0.5])
        self.assertTrue(p.is_alive())
        p.update(0.6)
        self.assertFalse(p.is_alive())

    def test_particles_manager(self):
        mgr = Particles()
        mgr.add_particle_p(position=[0, 0, 0], velocity=[0, 0, 0], lifetime=0.5)
        mgr.add_particle_p(position=[0, 0, 0], velocity=[0, 0, 0], lifetime=1.5)
        self.assertEqual(len(mgr.particles), 2)
        mgr.update(0.6)
        self.assertEqual(len(mgr.particles), 1)


class TestCameraController(unittest.TestCase):
    def test_camera_zoom_and_clamp(self):
        cam = CameraController(fovY=90)
        cam.zoom_camera(20.0)
        self.assertEqual(cam.distance, 15.0)
        cam.zoom_camera(-30.0)
        self.assertEqual(cam.distance, 5.0)

    def test_target_pos_projection(self):
        cam = CameraController(fovY=90)
        cam.position = [0.0, -10.0, 10.0]
        cam.target = [0.0, 0.0, 0.0]
        # Ray passing from [0, -10, 10] through [0, 0, 0] at h=0 should hit [0, 0, 0]
        tx, ty, tz = cam.get_target_pos(h=0.0)
        self.assertAlmostEqual(tx, 0.0)
        self.assertAlmostEqual(ty, 0.0)
        self.assertAlmostEqual(tz, 0.0)


class TestInputsHandler(unittest.TestCase):
    def test_keyboard_key_normalization(self):
        kb = KeyboardInput()
        kb.key_pressed(b'W', 0, 0)
        self.assertTrue(kb.isPressed(b'w'))
        self.assertTrue(kb.isPressed(b'W'))
        kb.key_released(b'w', 0, 0)
        self.assertFalse(kb.isPressed(b'w'))


if __name__ == "__main__":
    unittest.main()
