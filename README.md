# Naval Newbie

A full-featured 3D naval warfare battle game built in Python using **OpenGL** and **GLUT**. Players take the helm of realistic naval warships in an endless single-player arena, navigate around procedurally scattered archipelagos, engage enemy warships with parabolic artillery cannons and torpedoes, earn coin bounties, and upgrade ship capabilities.

![Naval Newbie Preview](previews/ships.png)

---

## Table of Contents

- [Features](#features)
- [Requirements & Installation](#requirements--installation)
- [How to Run](#how-to-run)
- [Controls](#controls)
- [Gameplay Mechanics](#gameplay-mechanics)
  - [Warship Classes](#warship-classes)
  - [Combat & Ballistics](#combat--ballistics)
  - [Endless Waves & Enemy AI](#endless-waves--enemy-ai)
  - [Ship Upgrades & Autosave](#ship-upgrades--autosave)
  - [Procedural Islands & Vegetation](#procedural-islands--vegetation)
- [Running Unit Tests](#running-unit-tests)
- [Project Architecture](#project-architecture)
- [Recent Updates & Changelog](#recent-updates--changelog)

---

## Features

- **Realistic Hull & Superstructure Geometry:**
  - Authentically lofted ship models (sheer, flare, tumblehome, and raked stems) replacing rigid box primitives.
  - Multi-tier levels of detail (LOD) and compiled OpenGL display lists for smooth performance.
- **Physics-Based 3D Ballistics & Lead Aiming:**
  - Closed-form ballistic trajectory solver computing 3D launch angles with gravity simulation.
  - Predictive enemy AI aiming that computes target ship velocity, turn rates, and projectile transit times.
  - Slow-moving, high-yield torpedoes leaving authentic underwater bubble wakes.
- **Dynamic Endless Single-Player Mode:**
  - Progressive wave scaling: enemy ships become more durable, hit harder, reload quicker, and yield larger bounties as your kill count rises.
  - Anti-clumping separation physics and intelligent island-avoidance navigation steering.
- **Shipyard & Upgrade Progression:**
  - Spend earned battle coins on Speed, Durability, Artillery Damage, Fire Rate, Torpedo Damage, and Torpedo Fire Rate.
  - Separate, persistent progression tracks for both the Destroyer and Battleship.
  - Fault-tolerant JSON autosave located at `~/.naval_newbie/stats.json`.
- **Procedural Archipelago:**
  - Shaded terrain domes with realistic waterline sand blending, patchy grass, and rock outcroppings.
  - Biome-specific vegetation (palms, pines, broadleaves, and coastal shrubs) with two levels of detail.
- **Refined HUD & Menus:**
  - Dual circular reload indicators (artillery left, torpedo right).
  - Dynamic minimap displaying islands, friendly ships, enemy headings, and target crosshairs.
  - Responsive pause menu (`Escape` or `P`), game-over screen with battle summary, and shipyard UI.

---

## Requirements & Installation

Make sure you have **Python 3.9+** (tested up to Python 3.14) installed on your system.

### Install Dependencies

Install the necessary Python packages:

```bash
pip3 install pyopengl numpy pyautogui
```

> **Note for macOS users:** Python's native `GLUT.framework` is supported out-of-the-box. Pointer warping automatically utilizes native `glutWarpPointer` with fallback to `pyautogui`.

---

## How to Run

Launch the game using Python:

```bash
python3 naval_newbie.py
```

---

## Controls

### Navigation & Movement
| Key / Input | Action |
| :--- | :--- |
| `W` | Throttle forward (accelerate) |
| `S` | Throttle reverse (decelerate / back up) |
| `A` | Steer port (left) — *only turns while the ship is in motion* |
| `D` | Steer starboard (right) — *only turns while the ship is in motion* |

### Combat & Targeting
| Key / Input | Action |
| :--- | :--- |
| **Mouse Move** | Aim artillery cannons / orbit camera view |
| **Left Click** | Fire primary artillery shell volley |
| **Right Click** | Launch torpedoes towards target coordinates |
| **Mouse Wheel** | Zoom camera in / out |
| `Z` | Toggle binoculars / long-distance sniper zoom (90° ↔ 15° FOV) |

### Game Menus
| Key / Input | Action |
| :--- | :--- |
| `Escape` / `P` | Pause or Resume the current battle |
| `<` and `>` | Cycle ship selection in the main menu or upgrade yard |

---

## Gameplay Mechanics

### Warship Classes

| Attribute | Destroyer (Fletcher-inspired) | Battleship (Stealth-inspired) |
| :--- | :--- | :--- |
| **Role** | Swift skirmisher & torpedo ambusher | Heavy long-range artillery platform |
| **Max Speed** | Fast (5.0 knots base) | Slower, heavier (2.5 knots base) |
| **Turning Agility** | High | Moderate |
| **Hull Design** | Raked stem, sheer deck, two funnels, torpedo bank | Tumblehome stealth plating, enclosed radar mast |
| **Armament** | Rapid-fire 5-inch single mounts | Heavy twin-barrel main battery mounts |
| **Base HP** | 400 | 800 |

### Combat & Ballistics
- Artillery shells follow realistic parabolic arcs affected by gravity ($g = 1.7\,\text{m/s}^2$). Travel time depends on target distance.
- Enemy ships estimate your movement trajectory based on your current velocity and turning rate, firing lead shots.
- Torpedoes travel at water level ($v = 25.0\,\text{m/s}$) up to 300 meters, delivering devastating quadrupled damage.
- Dynamic reload meters wrap around your reticle: the left green arc tracks main artillery cannons, while the right cyan arc tracks torpedo tubes.

### Endless Waves & Enemy AI
- As enemy warships are sunk, reinforcements continuously spawn outside your visual range.
- Each kill increments the combat **Threat Multiplier**, steadily boosting enemy hitpoints, fire rate, and coin bounties.
- Ships feature collision avoidance: they bounce off island shorelines without tunneling and employ anti-clumping repulsions when maneuvering near each other.

### Ship Upgrades & Autosave
Coins earned from hitting and sinking enemy vessels can be invested into permanent upgrades:
1. **Speed:** Increases top throttle speed.
2. **Durability:** Boosts maximum hull hitpoints.
3. **Artillery Damage:** Increases shell explosive yield.
4. **Artillery Fire Rate:** Decreases cannon reload cycle time.
5. **Torpedo Damage:** Multiplies torpedo impact damage.
6. **Torpedo Fire Rate:** Shortens torpedo tube reload times.

All purchases and coin balances automatically serialize to `~/.naval_newbie/stats.json` after every upgrade and battle event.

---

## Procedural Islands & Vegetation

Islands are assembled from multi-layered terrain domes with height-based biomes:
- **Tropical:** Dominated by curved-trunk coconut palms and coastal shrubs.
- **Temperate:** Conifer-rich forests of pines, spruces, and broadleaves.
- **Mixed:** Layered combinations across multi-hill island geography.

![Island Grove Preview](previews/grove.png)

---

## Running Unit Tests

The repository includes a comprehensive `unittest` suite testing physics, collision detection, upgrades, weapons, and camera projections:

```bash
python3 -m unittest test_naval_newbie.py -v
```

All 25 automated tests verify:
- Vector mathematics, lerp, clamp, remap, and rotational transformations.
- 3D AABB, rotated OBB box collision, and ray-box intersection algorithms.
- Ballistic trajectory equations and gravity velocity degradation.
- Stat handler debit/credit balance mechanics, upgrade level math, and file persistence.
- Ship movement constraints (e.g. ships only turning while in motion) and damage accounting.
- Particle lifecycle and camera coordinate unprojection.

---

## Project Architecture

```
Naval_Newbie_OpenGL/
├── naval_newbie.py        # Main entry point, game loop, OpenGL/GLUT lifecycle
├── entity_handler.py      # Ship, Player, Bullet, Island, and AI management
├── ship_models.py         # Detailed 3D procedural ship hulls & turret models
├── island_models.py       # Procedural island domes, biomes & tree generation
├── render_utils.py        # Mesh builder, display list wrappers, lighting rig
├── ui_handler.py          # 2D HUD overlays, minimap, upgrade UI, and buttons
├── stats_handler.py       # Upgrade tiers, balancing formulas, and JSON save system
├── camera_controller.py   # Orbit camera, zoom, target projection, and LOD tracking
├── inputs_handler.py      # Keyboard, mouse motion, wheel scroll, and pointer warp
├── particles.py           # Smoke, fire, muzzle flash, water splash, and bubble trails
├── utils.py               # Math helpers, collision geometry, 3D->2D projection
├── test_naval_newbie.py   # Full unit test suite covering game logic & ballistics
└── previews/              # High-resolution renders of ships, islands, and trees
```

---

## Recent Updates & Changelog

### Version 2.0 (November 2026)
- **High-Performance Input System:** Removed the PyAutoGUI 100ms per-call sleep bottleneck and implemented native `glutWarpPointer` pointer recentering for fluid mouse aiming.
- **Ballistics & Weapons Overhaul:** Corrected torpedo launch vectors, added 3D torpedo models, and fixed turret elevation offsets.
- **Endless Battle Progression:** Integrated kill tracking, dynamic threat scaling, and continuous enemy wave reinforcement.
- **Robust Upgrade System:** Fixed the speed upgrade formula to govern top speed rather than initial velocity; added level counters and cost calculators.
- **Island Collision Resolution:** Replaced single-point checks with sub-island dome radius collision, preventing ships and torpedoes from clipping onto land.
- **Unit Testing Suite:** Added automated tests in `test_naval_newbie.py` covering all core modules.
- **Documentation & UI Polish:** Updated HUD centering, reload status meters, and pause menu controls (`Escape` key).
