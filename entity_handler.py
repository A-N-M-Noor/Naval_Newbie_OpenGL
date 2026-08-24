from __future__ import annotations

from OpenGL.GL import *
from OpenGL.GLUT import *
from OpenGL.GLU import *

from utils import *
from enum import Enum

from particles import Particle, Particles

import math, random

from stats_handler import StatsHandler

_particles_manager : Particles = None
_bullets_manager : Bullets_Handler = None
_ships_handler : Ships_Handler = None
_islands: list[Island] = []
_stats_handler: StatsHandler = None

def set_particles_manager(particles_manager):
    global _particles_manager
    _particles_manager = particles_manager

def set_bullets_manager(bullets_manager):
    global _bullets_manager
    _bullets_manager = bullets_manager

def set_islands(islands):
    global _islands
    _islands = islands

def set_ships_handler(ships_handler):
    global _ships_handler
    _ships_handler = ships_handler

def set_stats_handler(stats_handler):
    global _stats_handler
    _stats_handler = stats_handler

class SubIsland:
    def __init__(self, position, size):
        self.position = position
        self.size = size
        self.color = (random.uniform(0.2, 0.4), random.uniform(0.6, 0.9), random.uniform(0.2, 0.4))
        
        self.trees = []
        if size > 15:
            num_trees = random.randint(1, int(size / 4))
            for _ in range(num_trees):
                r = random.uniform(0, size / 2 * 0.8)
                theta = random.uniform(0, 2 * math.pi)
                tx = r * math.cos(theta)
                ty = r * math.sin(theta)
                tz = math.sqrt(max(0, (size / 2)**2 - r**2))
                self.trees.append((tx, ty, tz))

    def draw(self):
        glPushMatrix()
        glTranslatef(self.position[0], self.position[1], self.position[2])
        glColor3f(*self.color)
        glutSolidSphere(self.size/2, 20, 20)
        
        for tx, ty, tz in self.trees:
            glPushMatrix()
            glTranslatef(tx, ty, tz)
            
            # Trunk
            glColor3f(0.36, 0.25, 0.20)
            glPushMatrix()
            glTranslatef(0, 0, 0.5)
            glScalef(0.4, 0.4, 1.0)
            glutSolidCube(1.0)
            glPopMatrix()
            
            # Leaves
            glColor3f(0.1, random.uniform(0.3, 0.6), 0.1)
            glTranslatef(0, 0, 1.2)
            glutSolidSphere(1.2, 8, 8)
            glPopMatrix()
            
        glPopMatrix()

class Island:
    def __init__(self, position, size, sub_count):
        self.position = position
        self.size = size
        self.sub_count = sub_count

        self.sub_islands = []

        for _ in range(sub_count):
            sub_size = random.uniform(0.35, 0.6) * size
            ang = random.uniform(0, 2 * math.pi)
            d = (size - sub_size)/2

            sub_x = position[0] + d * math.cos(ang)
            sub_y = position[1] + d * math.sin(ang)
            self.sub_islands.append(SubIsland(position=(sub_x, sub_y, -sub_size/4), size=sub_size))

    def draw(self):
        for sub_island in self.sub_islands:
            sub_island.draw()      

g = 1.7
v = 80.0
v_tpd = 25.0

class Bullets_Handler:
    def __init__(self):
        self.bullets = []

    def add_bullet(self, bullet):
        self.bullets.append(bullet)


    def update(self, player_ship, dt):
        global _particles_manager

        for i in range(len(self.bullets)- 1, -1, -1):
            bullet: Bullet = self.bullets[i]

            bullet.update(dt)

            if bullet.is_torpedo and bullet.distance_travelled > bullet.max_dist:
                bullet.explode_water()
                del self.bullets[i]

            if bullet.position[2] < 10: #ship level
                global _ships_handler
                deleted = False
                for ship in _ships_handler.ships + [player_ship]:
                    if ship.is_player and bullet.player_bullet:
                        continue
                    if not ship.is_player and not bullet.player_bullet:
                        continue
                    if not cube_collide(bullet.position, ship.position, ship.size[0]*3):
                        continue

                    if bullet.collide_ship(ship):
                        bullet.explode_fire()
                        ship.take_damage(bullet.damage)
                        deleted = True
                        break
                if deleted:
                    del self.bullets[i]
                    continue

            if bullet.position[2] < 20: #island level 
                global _islands
                deleted = False
                for island in _islands:
                    if bullet.collide_island(island):
                        bullet.explode_fire()
                        deleted = True
                        break
                if deleted:
                    del self.bullets[i]
                    continue

            if bullet.position[2] <= 0 and not bullet.is_torpedo:
                bullet.explode_water()

                del self.bullets[i]
                continue

    def draw(self):
        for bullet in self.bullets:
            bullet.draw()

class Bullet:
    def __init__(self, position, damage = 10, player_bullet = True):
        self.position = position
        self.last_position = position

        self.velocity = [0.0, 0.0, 0.0]
        self.distance_travelled = 0.0
        self.h_spd = 0.0
        self.max_dist = 300.0

        self.trail_segments = [self.position.copy()]
        self.player_bullet = player_bullet
        
        self.damage = damage


        self.is_torpedo = False

    def get_bullet_est_time(self, target):
        self.set_bullet_trajectory(target)
        dst = dist_3D(self.position, target)
        t = dst / self.h_spd
        return t

    def set_bullet_trajectory(self, target):
            position = self.position
            
            self.dir = [target[0] - position[0], target[1] - position[1]]
    
            d = math.sqrt(self.dir[0]**2 + self.dir[1]**2)
            h = position[2] - target[2]
            if d != 0:
                self.dir[0] /= d
                self.dir[1] /= d
    
    
            D = v**4 + 2* (v**2) * g * h - (g**2) * (d**2)
            if D >= 0:
                vf = d * math.sqrt( (v**2 + g*h + math.sqrt(D)) / (2 * (d**2 + h**2)) )
                vz = (g*d) / (2*vf) - (h*vf) / d
    
                self.velocity = [vf * self.dir[0], vf * self.dir[1], vz]
                self.h_spd = vf
                return True
            return False


    def explode_fire(self):
        global _particles_manager

        if _particles_manager is not None:
            _particles_manager.add_particle_p(
                position=[self.position[0], self.position[1], self.position[2]],
                velocity=[0, 0, 0.0],
                lifetime=random.uniform(1.0, 1.5),
                size=random.uniform(1, 2),
                color=(1.0, random.uniform(0.7, 0.8), random.uniform(0.20, 0.40))
            )

    def explode_water(self):
        global _particles_manager

        if _particles_manager is not None:
            _particles_manager.add_particle_p(
                position=[self.position[0], self.position[1], 0],
                velocity=[0, 0, -1.0],
                lifetime=random.uniform(1.0, 1.5),
                size=random.uniform(2, 4),
                color=(0.7, 1.0, 1.0)
            )

    def set_torpedo_trajectory(self, target):
        self.is_torpedo = True
        self.damage *= 4
        
        position = self.position
        self.dir = [target[0] - position[0], target[1] - position[1], 0]

        self.dir = set_mag(self.dir, 1.0)

        self.h_spd = v_tpd
        self.velocity = [self.dir[0] * v_tpd, self.dir[1] * v_tpd, 0.0]

        return True

    def is_col_island(self, island: Island):
            for sub_island in island.sub_islands:
                if dist_3D(self.position, sub_island.position) < (sub_island.size/2):
                    dir = [self.position[0] - sub_island.position[0], self.position[1] - sub_island.position[1], self.position[2] - sub_island.position[2]]
                    dir = set_mag(dir, sub_island.size/2)
                    self.position[0] = sub_island.position[0] + dir[0]
                    self.position[1] = sub_island.position[1] + dir[1]
                    self.position[2] = sub_island.position[2] + dir[2]

                    if self.is_torpedo:
                        self.position[2] = 0.1
                    return True
            return False
    
    def collide_island(self, island: Island):
        if cube_collide(self.position, island.position, island.size*2):
            col = self.is_col_island(island)
            if col:
                return True
        return False

    def collide_ship(self, ship: Ship):
        p = None
        if self.player_bullet and not ship.is_player:
            p = line_intersect_box_r(ship.position, scale_nD(ship.size, [1.05, 3.0, 2.0]), ship.heading, self.last_position, self.position)
        else:
            p = line_intersect_box_r(ship.position, scale_nD(ship.size, [1.05, 2.5, 2.0]), ship.heading, self.last_position, self.position)

        if p:
            self.position = p
            return True
        return False

    def add_bubbles(self, pos, spread, diverge = 0.1, init_size=0.5, quantity=3):
        global _particles_manager
        if _particles_manager is None:
            return
    
        for _ in range(quantity):
            x = random.uniform(-spread, spread)
            y = random.uniform(-spread, spread)
            particle_position = [pos[0] + x, pos[1] + y, 0]
            a = random.uniform(0, 2 * math.pi)
            particle_velocity = [math.cos(a) * diverge, math.sin(a) * diverge, 0]

            _particles_manager.add_particle_p(
                position=particle_position, 
                velocity=particle_velocity, 
                lifetime=random.uniform(3.0, 7.0),
                size=random.uniform(init_size/5.0, init_size)
            )
            
    def update(self, dt):
        self.last_position = self.position.copy()

        self.position[0] += self.velocity[0] * dt
        self.position[1] += self.velocity[1] * dt
        self.position[2] += self.velocity[2] * dt

        if self.is_torpedo:
            self.velocity[2] = 0.0
            self.position[2] = 0.0

        self.distance_travelled += self.h_spd * dt

        self.trail_segments.append(self.position.copy())

        if len(self.trail_segments) > 10:
            self.trail_segments.pop(0)

        if not self.is_torpedo:
            self.velocity[2] -= g * dt

        if self.is_torpedo:
            d = dist_2D(self.last_position, self.position)
            t = 0
            while t < 1:
                t += 1/d
                p = lerp_nD(self.last_position, self.position, t)
                self.add_bubbles(p, 0.0, 0.1, 0.2, 1)

    def draw(self):
        if self.is_torpedo:
            return
        
        glPushMatrix()
        glTranslatef(self.position[0], self.position[1], self.position[2])
        glColor3f(1.0, 1.0, 0.0)
        glutSolidSphere(0.2, 10, 10)
        glPopMatrix()

        for i in range(len(self.trail_segments)-1):
            p1 = self.trail_segments[i]
            p2 = self.trail_segments[i+1]
            glColor3f(1.0, 1.0, 0.3)
            glLineWidth(remap(i, 0, len(self.trail_segments)-1, 1.0, 5.0))
            draw_3D_line(p1, p2)

class Ship:
    def __init__(self, ship_type, position, rotation):
        if len(position) == 2:
            position.append(0.0)

        self.is_player = False
        self.ship_type = ship_type
        self.position = position
        self.last_position = position.copy()
        self.heading = rotation
        self.last_heading = rotation

        self.size = [6.0, 1.5, 1.5] if ship_type == SHIP_TYPE.DESTROYER else [10.0, 2.5, 1.7]

        self.max_speed = 5.0 if ship_type == SHIP_TYPE.DESTROYER else 2.50
        self.acceleration = 2.0 if ship_type == SHIP_TYPE.DESTROYER else 1.0
        self.max_turning_speed = math.pi/4 if ship_type == SHIP_TYPE.DESTROYER else math.pi/8
        self.turning_acceleration = math.pi/8 if ship_type == SHIP_TYPE.DESTROYER else math.pi/16

        self.speed = 0.0
        self.turn = 0.0

        self.max_hp = 100 if ship_type == SHIP_TYPE.DESTROYER else 200
        self.hp = self.max_hp
        self.damage = 10 if ship_type == SHIP_TYPE.DESTROYER else 20

        self.reload_time = 4.0 if ship_type == SHIP_TYPE.DESTROYER else 8.0
        self.load_status = 1.0

        self.torpedo_damage = 20 if ship_type == SHIP_TYPE.DESTROYER else 40
        self.torpedo_reload_time = self.reload_time * 5.0
        self.torpedo_load_status = 1.0
        
        self.throttle = 0.0
        self.steer = 0.0

        self.target = [0.0, 0.0, 0.0]

        self.turrets = []

        if ship_type == SHIP_TYPE.DESTROYER:
            self.turrets.append([2.0, 0.0, 0.75])
            self.turrets.append([-2.0, 0.0, 0.75])
        elif ship_type == SHIP_TYPE.BATTLESHIP:
            self.turrets.append([3.0, 0.0, 0.85])
            self.turrets.append([-3.0, 0.0, 0.85])

        self.stuck = False
        self.stuck_reverse = 30.0

        self.on_screen = True
        self.alive = True
    
    def move(self, throttle, steer, target):
        self.throttle = clamp(throttle, -1.0, 1.0)
        self.steer = clamp(steer, -1.0, 1.0)

        self.target[0] = target[0]
        self.target[1] = target[1]

    def add_bubbles(self, pos, spread, diverge=0.1, init_size=0.5, quantity=3):
        global _particles_manager
        if _particles_manager is None:
            return
    
        for _ in range(quantity):
            x = random.uniform(-spread, spread)
            y = random.uniform(-spread, spread)
            particle_position = [pos[0] + x, pos[1] + y, 0]
            a = random.uniform(0, 2 * math.pi)
            particle_velocity = [math.cos(a) * diverge, math.sin(a) * diverge, 0]

            _particles_manager.add_particle_p(
                position=particle_position, 
                velocity=particle_velocity, 
                lifetime=random.uniform(3.0, 7.0),
                size=random.uniform(init_size/5.0, init_size)
            )

    def add_fire(self, init_size, lifetime, quantity=3):
        global _particles_manager
        if _particles_manager is None:
            return

        for _ in range(quantity):
            particle_position = get_random_in_box_r(self.position, self.size, self.heading)
            particle_velocity = [0.0, 0.0, random.uniform(1.0, 2.0)]

            _particles_manager.add_particle_p(
                position=particle_position, 
                velocity=particle_velocity, 
                lifetime=random.uniform(lifetime[0], lifetime[1]),
                size=random.uniform(init_size/5.0, init_size),
                color=(1.0, random.uniform(0.5, 1.0), 0.0)
            )
    
    def update_controls(self, dt):
        target_speed = 0.0
        target_turn = 0.0

        if self.alive:
            target_speed = self.throttle * self.max_speed
            target_turn = self.steer * self.max_turning_speed * (self.speed / self.max_speed)
            
        if self.speed < target_speed:
            self.speed += self.acceleration * dt
            if self.speed > target_speed:
                self.speed = target_speed
        elif self.speed > target_speed:
            self.speed -= self.acceleration * dt
            if self.speed < target_speed:
                self.speed = target_speed

        if self.turn < target_turn:
            self.turn += self.turning_acceleration * dt
            if self.turn > target_turn:
                self.turn = target_turn
        elif self.turn > target_turn:
            self.turn -= self.turning_acceleration * dt
            if self.turn < target_turn:
                self.turn = target_turn

        self.last_position = self.position.copy()
        self.last_heading = self.heading

        self.heading += self.turn * dt
        self.position[0] += self.speed * math.cos(self.heading) * dt
        self.position[1] += self.speed * math.sin(self.heading) * dt 
    
    def move_towards_point(self, target_point, player_pos, dt):
        t_ang = math.atan2(target_point[1] - self.position[1], target_point[0] - self.position[0])

        ang_diff = t_ang - self.heading
        if ang_diff > math.pi:
            ang_diff -= 2 * math.pi
        elif ang_diff < -math.pi:
            ang_diff += 2 * math.pi

        steer = remap(ang_diff, -math.pi, math.pi, -1.0, 1.0)

        if self.stuck:
            self.stuck_reverse -= dt
            if self.stuck_reverse <= 0:
                self.stuck = False
                self.stuck_reverse = 30.0
            steer *= -1.0
            self.move(-1.0, steer, player_pos)
        else:
            self.move(1.0, steer, player_pos)

    def estimate_pos_after_t(self, ship: Ship, t, dt):
        spd = ship.speed
        turn = ship.turn

        ps = ship.position.copy()
        ph = ship.heading
        _t = 0
        while _t < t:
            _t += dt
            ps[0] += spd * math.cos(ph) * dt
            ps[1] += spd * math.sin(ph) * dt
            ph += turn * dt

        return ps

    def ship_ai(self, player_ship, dt):
        if not self.alive:
            return
        
        dst_plr = dist_2D(self.position, player_ship.position)
        global _islands

        closest_island = _islands[0]
        closest_dist = dist_2D(self.position, closest_island.position)
        
        for island in _islands:
            dst_isl = dist_2D(self.position, island.position)
            if dst_isl < closest_dist:
                closest_island = island
                closest_dist = dst_isl

        dst_isl = closest_dist
        ang_isl = math.atan2(closest_island.position[1] - self.position[1], closest_island.position[0] - self.position[0])
        ang_plr = math.atan2(player_ship.position[1] - self.position[1], player_ship.position[0] - self.position[0])

        target_point = player_ship.position

        if dst_isl < dst_plr:
            ang_diff = ang_isl - self.heading
            ang_offs = closest_island.size / dst_isl

            if abs(ang_plr - ang_isl) < ang_offs:
                new_ang = ang_isl + ang_offs if ang_diff < 0 else ang_isl - ang_offs
                target_point = [self.position[0] + dst_isl * math.cos(new_ang),
                                self.position[1] + dst_isl * math.sin(new_ang)]
            

        self.move_towards_point(target_point, player_ship.position, dt)

        if self.load_status >= 1.0 and dst_plr < 300.0:
            self.load_status = 0
            global _bullets_manager
            if _bullets_manager is not None:
                t_p = self.get_turret_pos()
                accuracy = random.uniform(0.0, 0.5)
                for turret_pos in t_p:
                    bullet = Bullet(position=[turret_pos[0], turret_pos[1], turret_pos[2]], damage=self.damage, player_bullet=False)

                    _t = bullet.get_bullet_est_time(player_ship.position)
                    est_pos = self.estimate_pos_after_t(player_ship, _t * accuracy, dt)
                    bullet.set_bullet_trajectory(get_random_in_box_r(est_pos, scale_nD(player_ship.size, [2.5, 3, 0.1]), player_ship.heading))
                    _bullets_manager.add_bullet(bullet)
        

    def dying(self, dt):
        if not self.on_screen:
            return
        
        self.position[2] -= 0.25 * dt
        self.add_fire(init_size=1, lifetime=(1.0, 2.0), quantity=3)
        if self.position[2] < -self.size[2]/2:
            self.on_screen = False
    
    def update(self, dt):
        self.load_status += dt / self.reload_time
        self.load_status = min(self.load_status, 1.0)

        self.torpedo_load_status += dt / self.torpedo_reload_time
        self.torpedo_load_status = min(self.torpedo_load_status, 1.0)

        self.update_controls(dt)

        if not self.alive:
            self.dying(dt)

        global _particles_manager
        if _particles_manager is not None:
            d = dist_2D(self.last_position, self.position)
            if d > 0:
                t = 0
                while t < 1:
                    t += 1/d
                    p = lerp_nD(self.last_position, self.position, t)
                    self.add_bubbles(p, 1.5, 1.0, 0.5*(self.speed / self.max_speed), 3)

        for island in _islands:
            if rect_collide(self.position, island.position, island.size*2):
                if dist_2D(self.position, island.position) < island.size/2:
                    dir = [self.position[0] - island.position[0], self.position[1] - island.position[1], 0]
                    dir = set_mag(dir, island.size/2)
                    self.position[0] = island.position[0] + dir[0]
                    self.position[1] = island.position[1] + dir[1]

                    self.speed *= 0.5
                    self.stuck = True

    def take_damage(self, damage):
        global _stats_handler

        self.hp -= damage
        if not self.is_player and _stats_handler:
            _stats_handler.credit_balance(damage/75)       

        if self.hp <= 0:
            self.hp = 0

            if self.alive:
                if not self.is_player and _stats_handler is not None:
                    _stats_handler.credit_balance(10 if self.ship_type == SHIP_TYPE.DESTROYER else 17)
                self.alive = False
                global _particles_manager
                if _particles_manager is None:
                    return
                for _ in range(10):
                    _particles_manager.add_particle_p(
                        get_random_in_box_r(self.position, self.size, self.heading),
                        [0.0, 0.0, 0.0],
                        random.uniform(1.5, 3.5),
                        random.uniform(0.5, 1.0),
                        (1.0, random.uniform(0.5, 0.7), random.uniform(0.2, 0.4))
                    )

    def get_turret_pos(self):
        turret_positions = []
        for turret in self.turrets:
            turret_x = self.position[0] + turret[0] * math.cos(self.heading) - turret[1] * math.sin(self.heading)
            turret_y = self.position[1] + turret[0] * math.sin(self.heading) + turret[1] * math.cos(self.heading)
            turret_z = turret[2]
            turret_positions.append([turret_x, turret_y, turret_z])
        return turret_positions

    def draw_destroyer(self):
        glPushMatrix()
        
        if self.alive:
            hull_col = (0.6, 0.6, 0.6)
            bridge_col = (0.7, 0.7, 0.7)
        else:
            hull_col = (0.4, 0.4, 0.4)
            bridge_col = (0.4, 0.4, 0.4)

        # Hull
        glPushMatrix()
        glColor3f(*hull_col)
        glScalef(self.size[0] * 0.8, self.size[1], self.size[2] * 0.6)
        glutSolidCube(1.0)
        glPopMatrix()

        # Bow
        glPushMatrix()
        glColor3f(*hull_col)
        glTranslatef(self.size[0] * 0.4, 0.0, 0.0)
        glRotatef(90, 0, 1, 0)
        glutSolidCone(self.size[1] / 2, self.size[0] * 0.25, 10, 10)
        glPopMatrix()

        # Bridge
        glPushMatrix()
        glColor3f(*bridge_col)
        glTranslatef(-self.size[0] * 0.1, 0.0, self.size[2] * 0.4)
        glScalef(self.size[0] * 0.25, self.size[1] * 0.8, self.size[2] * 0.5)
        glutSolidCube(1.0)
        glPopMatrix()

        # Smoke stack
        glPushMatrix()
        glColor3f(0.2, 0.2, 0.2)
        glTranslatef(-self.size[0] * 0.35, 0.0, self.size[2] * 0.5)
        glScalef(0.3, 0.3, 1.0)
        glutSolidCube(1.0)
        glPopMatrix()

        glPopMatrix()

        look = math.degrees(math.atan2(self.target[1] - self.position[1], self.target[0] - self.position[0]) - self.heading)

        for turret in self.turrets:
            glPushMatrix()
            glTranslatef(turret[0], turret[1], turret[2])
            glRotatef(look, 0, 0, 1)
            
            # Turret Base
            glPushMatrix()
            glScalef(0.8, 0.6, 0.4)
            if self.alive:
                glColor3f(0.3, 0.3, 0.3)
            else:
                glColor3f(0.1, 0.1, 0.1)
            glutSolidCube(1.0)
            glPopMatrix()
            
            # Gun Barrel
            glPushMatrix()
            glTranslatef(0.4, 0.0, 0.0)
            glScalef(0.8, 0.1, 0.1)
            glColor3f(0.1, 0.1, 0.1)
            glutSolidCube(1.0)
            glPopMatrix()
            
            glPopMatrix()

    def draw_battleship(self):
        glPushMatrix()
        
        if self.alive:
            hull_col = (0.5, 0.5, 0.55)
            bridge_col = (0.6, 0.6, 0.65)
            tower_col = (0.7, 0.7, 0.75)
        else:
            hull_col = (0.3, 0.3, 0.35)
            bridge_col = (0.35, 0.35, 0.4)
            tower_col = (0.4, 0.4, 0.45)

        # Main Hull
        glPushMatrix()
        glColor3f(*hull_col)
        glScalef(self.size[0] * 0.85, self.size[1], self.size[2] * 0.6)
        glutSolidCube(1.0)
        glPopMatrix()
        
        # Bow
        glPushMatrix()
        glColor3f(*hull_col)
        glTranslatef(self.size[0] * 0.425, 0.0, 0.0)
        glRotatef(90, 0, 1, 0)
        glutSolidCone(self.size[1] / 2, self.size[0] * 0.15, 15, 15)
        glPopMatrix()
        
        # Superstructure Level 1
        glPushMatrix()
        glColor3f(*bridge_col)
        glTranslatef(0.0, 0.0, self.size[2] * 0.4)
        glScalef(self.size[0] * 0.4, self.size[1] * 0.7, self.size[2] * 0.4)
        glutSolidCube(1.0)
        glPopMatrix()
        
        # Superstructure Level 2 (Conning Tower)
        glPushMatrix()
        glColor3f(*tower_col)
        glTranslatef(self.size[0] * 0.1, 0.0, self.size[2] * 0.7)
        glScalef(self.size[0] * 0.15, self.size[1] * 0.5, self.size[2] * 0.4)
        glutSolidCube(1.0)
        glPopMatrix()
        
        # Smoke Stacks
        glColor3f(0.15, 0.15, 0.15)
        for x_offset in [-self.size[0] * 0.05, -self.size[0] * 0.2]:
            glPushMatrix()
            glTranslatef(x_offset, 0.0, self.size[2] * 0.6)
            glScalef(0.5, 0.5, 1.2)
            glutSolidCube(1.0)
            glPopMatrix()

        glPopMatrix()

        look = math.degrees(math.atan2(self.target[1] - self.position[1], self.target[0] - self.position[0]) - self.heading)

        for turret in self.turrets:
            glPushMatrix()
            glTranslatef(turret[0], turret[1], turret[2])
            glRotatef(look, 0, 0, 1)
            
            # Turret Base
            glPushMatrix()
            glScalef(1.2, 0.9, 0.6)
            if self.alive:
                glColor3f(0.3, 0.3, 0.3)
            else:
                glColor3f(0.1, 0.1, 0.1)
            glutSolidCube(1.0)
            glPopMatrix()
            
            # Double Gun Barrels
            glColor3f(0.1, 0.1, 0.1)
            for y_offset in [-0.25, 0.25]:
                glPushMatrix()
                glTranslatef(0.6, y_offset, 0.0)
                glScalef(1.2, 0.15, 0.15)
                glutSolidCube(1.0)
                glPopMatrix()
                
            glPopMatrix()

    def draw(self):
        glPushMatrix()
        glTranslatef(self.position[0], self.position[1], self.position[2])
        glRotatef(math.degrees(self.heading), 0, 0, 1)
        if self.ship_type == SHIP_TYPE.DESTROYER:
            self.draw_destroyer()
        elif self.ship_type == SHIP_TYPE.BATTLESHIP:
            self.draw_battleship()
        glPopMatrix()

class Ships_Handler:
    def __init__(self):
        self.ships = []

    def add_ship(self, ship):
        self.ships.append(ship)

    def update(self, player_ship, dt):
        for i in range(len(self.ships)-1, -1, -1):
            ship : Ship = self.ships[i]

            if ship.alive:
                ship.ship_ai(player_ship, dt)

            ship.update(dt)
            if not ship.on_screen:
                del self.ships[i]

    def draw(self):
        for ship in self.ships:
            ship.draw()

class Player:
    def __init__(self, position, rotation, ship_type=SHIP_TYPE.DESTROYER):
        global _stats_handler

        self.ship = Ship(ship_type, position, rotation)
        self.ship.is_player = True

        self.stats = _stats_handler.get_ship_stats(ship_type)

        _stats_handler.import_ship_stats(self.ship)

    def update(self, thr, steer, target, dt):
        self.ship.move(thr, steer, target)
        self.ship.update(dt)

    def draw(self):
        self.ship.draw()

    def switch_ship(self):
        global _stats_handler

        if self.ship.ship_type == SHIP_TYPE.BATTLESHIP:
            new_ship = Ship(SHIP_TYPE.DESTROYER, self.ship.position.copy(), self.ship.heading)
        else:
            new_ship = Ship(SHIP_TYPE.BATTLESHIP, self.ship.position.copy(), self.ship.heading)

        new_ship.is_player = True
        self.ship = new_ship

        _stats_handler.import_ship_stats(self.ship)
