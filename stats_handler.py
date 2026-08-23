from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from naval_newbie import GameController
    from entity_handler import Ship

from pathlib import Path
import json
from pstats import Stats

from utils import SHIP_TYPE

HOME = Path.home()
SAVE_DIR = HOME / ".naval_newbie"
SAVE_FILE = SAVE_DIR / "stats.json"

class StatsHandler:
    def __init__(self):
        if not SAVE_DIR.exists():
            SAVE_DIR.mkdir(parents=True)

        self.base_destroyer_stats = {
            "Speed": {
                "Base": 5.0,
                "Max": 10.0,
                "Increment": 0.5,
                "Starting_Cost": 50,
                "Cost_Multiplier": 1.1
            },
            "Durability": {
                "Base": 400,
                "Max": 9999,
                "Increment": 50,
                "Starting_Cost": 100,
                "Cost_Multiplier": 1.2
            },
            "Artillery Damage": {
                "Base": 40,
                "Max": 9999,
                "Increment": 5,
                "Starting_Cost": 100,
                "Cost_Multiplier": 1.2
            },
            "Artillery Fire Rate": {
                "Base": 30,
                "Max": 120,
                "Increment": 2,
                "Starting_Cost": 70,
                "Cost_Multiplier": 1.1
            },
            "Torpedo Damage": {
                "Base": 100,
                "Max": 9999,
                "Increment": 10,
                "Starting_Cost": 150,
                "Cost_Multiplier": 1.2
            },
            "Torpedo Fire Rate": {
                "Base": 6,
                "Max": 18,
                "Increment": 0.4,
                "Starting_Cost": 300,
                "Cost_Multiplier": 1.6
            }
        }

        self.base_battleship_stats = {
            "Speed": {
                "Base": 2.5,
                "Max": 5.0,
                "Increment": 0.25,
                "Starting_Cost": 75,
                "Cost_Multiplier": 1.1
            },
            "Durability": {
                "Base": 800,
                "Max": 9999,
                "Increment": 100,
                "Starting_Cost": 150,
                "Cost_Multiplier": 1.2
            },
            "Artillery Damage": {
                "Base": 80,
                "Max": 9999,
                "Increment": 10,
                "Starting_Cost": 150,
                "Cost_Multiplier": 1.2
            },
            "Artillery Fire Rate": {
                "Base": 15,
                "Max": 60.0,
                "Increment": 1.0,
                "Starting_Cost": 105,
                "Cost_Multiplier": 1.1
            },
            "Torpedo Damage": {
                "Base": 200,
                "Max": 9999,
                "Increment": 20,
                "Starting_Cost": 225,
                "Cost_Multiplier": 1.2
            },
            "Torpedo Fire Rate": {
                "Base": 3,
                "Max": 9.0,
                "Increment": 0.2,
                "Starting_Cost": 450,
                "Cost_Multiplier": 1.6
            }
        }

        self.stats = {
            "balance": 0,
            "current_ship_type": "destroyer",

            "destroyer": {
                "Speed": 5.0,
                "Durability": 400,
                "Artillery Damage": 40,
                "Artillery Fire Rate": 30,
                "Torpedo Damage": 100,
                "Torpedo Fire Rate": 6
            },

            "battleship": {
                "Speed": 2.5,
                "Durability": 800,
                "Artillery Damage": 80,
                "Artillery Fire Rate": 15,
                "Torpedo Damage": 200,
                "Torpedo Fire Rate": 3
            }
        }

        if SAVE_FILE.exists():
            self.load_stats()
        else:
            self.save_stats()

    def credit_balance(self, amount):
        self.stats["balance"] += amount
        self.save_stats()

    def debit_balance(self, amount):
        if self.stats["balance"] >= amount:
            self.stats["balance"] -= amount
            self.save_stats()
            return True
        else:
            return False

    def load_stats(self):
        with open(SAVE_FILE, 'r') as f:
            data = json.load(f)
            self._merge_loaded_stats(self.stats, data)
        self.save_stats()

    def _merge_loaded_stats(self, current_stats, loaded_stats):
        for key, current_value in current_stats.items():
            if key not in loaded_stats:
                continue

            loaded_value = loaded_stats[key]
            if isinstance(current_value, dict):
                if isinstance(loaded_value, dict):
                    self._merge_loaded_stats(current_value, loaded_value)
                continue

            current_stats[key] = loaded_value

    def get_ship_stats(self, ship_type:SHIP_TYPE):
        if ship_type == SHIP_TYPE.DESTROYER:
            return self.stats["destroyer"]
        elif ship_type == SHIP_TYPE.BATTLESHIP:
            return self.stats["battleship"]
        return None

    def import_ship_stats(self, ship: Ship):
        ship_stats = self.get_ship_stats(ship.ship_type)
        if ship_stats is not None:
            ship.speed = ship_stats["Speed"]
            ship.max_hp = ship_stats["Durability"]
            ship.hp = ship.max_hp
            ship.damage = ship_stats["Artillery Damage"]
            ship.reload_time = 60.0 / ship_stats["Artillery Fire Rate"]
            ship.torpedo_damage = ship_stats["Torpedo Damage"]
            ship.torpedo_reload_time = 60.0 / ship_stats["Torpedo Fire Rate"]


    def get_ship_type(self):
        if self.stats["current_ship_type"] == "destroyer":
            return SHIP_TYPE.DESTROYER
        elif self.stats["current_ship_type"] == "battleship":
            return SHIP_TYPE.BATTLESHIP
        return None

    def get_ship_type_str(self, ship_type: SHIP_TYPE):
        if ship_type == SHIP_TYPE.DESTROYER:
            return "destroyer"
        elif ship_type == SHIP_TYPE.BATTLESHIP:
            return "battleship"
        return None

    def set_ship_type(self, ship_type: SHIP_TYPE):
        if ship_type == SHIP_TYPE.DESTROYER:
            self.stats["current_ship_type"] = "destroyer"
        elif ship_type == SHIP_TYPE.BATTLESHIP:
            self.stats["current_ship_type"] = "battleship"
        self.save_stats()

    def save_stats(self):
        with open(SAVE_FILE, 'w') as f:
            json.dump(self.stats, f, indent=4)

    def upgrade_stat(self, ship_type: str, stat_name: str, cost: float | int):
        ship_type_str = self.get_ship_type_str(ship_type)

        if ship_type_str not in self.stats:
            return False

        stats = self.stats[ship_type_str]

        if stat_name not in stats:
            return False

        if self.debit_balance(cost):
            if ship_type == SHIP_TYPE.DESTROYER:
                self.stats["destroyer"][stat_name] += self.base_destroyer_stats[stat_name]["Increment"]
            elif ship_type == SHIP_TYPE.BATTLESHIP:
                self.stats["battleship"][stat_name] += self.base_battleship_stats[stat_name]["Increment"]
            self.save_stats()
        return False