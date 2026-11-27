from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from naval_newbie import GameController
    from entity_handler import Ship

from pathlib import Path
import json

from utils import SHIP_TYPE

HOME = Path.home()
SAVE_DIR = HOME / ".naval_newbie"
SAVE_FILE = SAVE_DIR / "stats.json"


class StatsHandler:
    def __init__(self, save_file: Path | str = SAVE_FILE):
        self.save_file = Path(save_file)
        self.save_file.parent.mkdir(parents=True, exist_ok=True)

        self.base_destroyer_stats = {
            "Speed": {
                "Base": 5.0,
                "Max": 10.0,
                "Increment": 0.5,
                "Starting_Cost": 50,
                "Cost_Multiplier": 1.1,
            },
            "Durability": {
                "Base": 400,
                "Max": 9999,
                "Increment": 50,
                "Starting_Cost": 100,
                "Cost_Multiplier": 1.2,
            },
            "Artillery Damage": {
                "Base": 40,
                "Max": 9999,
                "Increment": 5,
                "Starting_Cost": 100,
                "Cost_Multiplier": 1.2,
            },
            "Artillery Fire Rate": {
                "Base": 30,
                "Max": 120,
                "Increment": 2,
                "Starting_Cost": 70,
                "Cost_Multiplier": 1.1,
            },
            "Torpedo Damage": {
                "Base": 100,
                "Max": 9999,
                "Increment": 10,
                "Starting_Cost": 150,
                "Cost_Multiplier": 1.2,
            },
            "Torpedo Fire Rate": {
                "Base": 6,
                "Max": 18,
                "Increment": 0.4,
                "Starting_Cost": 300,
                "Cost_Multiplier": 1.6,
            },
        }

        self.base_battleship_stats = {
            "Speed": {
                "Base": 2.5,
                "Max": 5.0,
                "Increment": 0.25,
                "Starting_Cost": 75,
                "Cost_Multiplier": 1.1,
            },
            "Durability": {
                "Base": 800,
                "Max": 9999,
                "Increment": 100,
                "Starting_Cost": 150,
                "Cost_Multiplier": 1.2,
            },
            "Artillery Damage": {
                "Base": 80,
                "Max": 9999,
                "Increment": 10,
                "Starting_Cost": 150,
                "Cost_Multiplier": 1.2,
            },
            "Artillery Fire Rate": {
                "Base": 15,
                "Max": 60.0,
                "Increment": 1.0,
                "Starting_Cost": 105,
                "Cost_Multiplier": 1.1,
            },
            "Torpedo Damage": {
                "Base": 200,
                "Max": 9999,
                "Increment": 20,
                "Starting_Cost": 225,
                "Cost_Multiplier": 1.2,
            },
            "Torpedo Fire Rate": {
                "Base": 3,
                "Max": 9.0,
                "Increment": 0.2,
                "Starting_Cost": 450,
                "Cost_Multiplier": 1.6,
            },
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
                "Torpedo Fire Rate": 6,
            },
            "battleship": {
                "Speed": 2.5,
                "Durability": 800,
                "Artillery Damage": 80,
                "Artillery Fire Rate": 15,
                "Torpedo Damage": 200,
                "Torpedo Fire Rate": 3,
            },
        }

        if self.save_file.exists():
            self.load_stats()
        else:
            self.save_stats()

    def _resolve_ship_type(self, ship_type: SHIP_TYPE | str) -> SHIP_TYPE | None:
        if isinstance(ship_type, SHIP_TYPE):
            return ship_type
        if ship_type == "destroyer":
            return SHIP_TYPE.DESTROYER
        if ship_type == "battleship":
            return SHIP_TYPE.BATTLESHIP
        return None

    def get_base_stats(self, ship_type: SHIP_TYPE | str):
        resolved = self._resolve_ship_type(ship_type)
        if resolved == SHIP_TYPE.DESTROYER:
            return self.base_destroyer_stats
        if resolved == SHIP_TYPE.BATTLESHIP:
            return self.base_battleship_stats
        return None

    def credit_balance(self, amount):
        if amount <= 0:
            return
        self.stats["balance"] += amount
        self.save_stats()

    def debit_balance(self, amount):
        if amount < 0:
            return False
        if self.stats["balance"] + 1e-9 >= amount:
            self.stats["balance"] = max(0.0, self.stats["balance"] - amount)
            self.save_stats()
            return True
        return False

    def load_stats(self):
        try:
            with open(self.save_file, "r") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._merge_loaded_stats(self.stats, data)
                self._sanitize_stats()
        except (json.JSONDecodeError, OSError, TypeError, ValueError):
            # Fall back to defaults if the save file is unreadable or corrupt.
            pass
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

    def _sanitize_stats(self):
        bal = self.stats.get("balance", 0)
        if not isinstance(bal, (int, float)) or bal < 0:
            self.stats["balance"] = 0
        if self.stats.get("current_ship_type") not in ("destroyer", "battleship"):
            self.stats["current_ship_type"] = "destroyer"

        for ship_key, base_table in (("destroyer", self.base_destroyer_stats), ("battleship", self.base_battleship_stats)):
            ship_dict = self.stats[ship_key]
            for stat_name, meta in base_table.items():
                val = ship_dict.get(stat_name, meta["Base"])
                if not isinstance(val, (int, float)):
                    val = meta["Base"]
                val = max(meta["Base"], min(meta["Max"], val))
                ship_dict[stat_name] = round(val, 6)

    def get_ship_stats(self, ship_type: SHIP_TYPE | str):
        resolved = self._resolve_ship_type(ship_type)
        if resolved == SHIP_TYPE.DESTROYER:
            return self.stats["destroyer"]
        elif resolved == SHIP_TYPE.BATTLESHIP:
            return self.stats["battleship"]
        return None

    def get_upgrade_level(self, ship_type: SHIP_TYPE | str, stat_name: str) -> int:
        base_stats = self.get_base_stats(ship_type)
        ship_stats = self.get_ship_stats(ship_type)
        if base_stats is None or ship_stats is None or stat_name not in base_stats:
            return 0
        meta = base_stats[stat_name]
        lvl = (ship_stats[stat_name] - meta["Base"]) / meta["Increment"]
        return max(0, int(round(lvl)))

    def is_stat_maxed(self, ship_type: SHIP_TYPE | str, stat_name: str) -> bool:
        base_stats = self.get_base_stats(ship_type)
        ship_stats = self.get_ship_stats(ship_type)
        if base_stats is None or ship_stats is None or stat_name not in base_stats:
            return True
        return ship_stats[stat_name] + 1e-6 >= base_stats[stat_name]["Max"]

    def get_upgrade_cost(self, ship_type: SHIP_TYPE | str, stat_name: str) -> int:
        base_stats = self.get_base_stats(ship_type)
        if base_stats is None or stat_name not in base_stats:
            return 0
        meta = base_stats[stat_name]
        lvl = self.get_upgrade_level(ship_type, stat_name)
        return int(round(meta["Starting_Cost"] * (meta["Cost_Multiplier"] ** lvl)))

    def import_ship_stats(self, ship: Ship):
        ship_stats = self.get_ship_stats(ship.ship_type)
        if ship_stats is not None:
            # Speed upgrade governs top speed (`max_speed`), not initial velocity (`speed`).
            ship.max_speed = ship_stats["Speed"]
            ship.speed = 0.0
            ship.acceleration = max(1.0, ship.max_speed * 0.4)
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

    def get_ship_type_str(self, ship_type: SHIP_TYPE | str):
        resolved = self._resolve_ship_type(ship_type)
        if resolved == SHIP_TYPE.DESTROYER:
            return "destroyer"
        elif resolved == SHIP_TYPE.BATTLESHIP:
            return "battleship"
        return None

    def set_ship_type(self, ship_type: SHIP_TYPE):
        if ship_type == SHIP_TYPE.DESTROYER:
            self.stats["current_ship_type"] = "destroyer"
        elif ship_type == SHIP_TYPE.BATTLESHIP:
            self.stats["current_ship_type"] = "battleship"
        self.save_stats()

    def save_stats(self):
        with open(self.save_file, "w") as f:
            json.dump(self.stats, f, indent=4)

    def upgrade_stat(self, ship_type: SHIP_TYPE | str, stat_name: str, cost: float | int | None = None):
        resolved = self._resolve_ship_type(ship_type)
        ship_type_str = self.get_ship_type_str(resolved)
        base_stats = self.get_base_stats(resolved)

        if ship_type_str not in self.stats or base_stats is None:
            return False

        stats = self.stats[ship_type_str]
        if stat_name not in stats or stat_name not in base_stats:
            return False

        if self.is_stat_maxed(resolved, stat_name):
            return False

        actual_cost = self.get_upgrade_cost(resolved, stat_name) if cost is None else cost

        if self.debit_balance(actual_cost):
            meta = base_stats[stat_name]
            new_val = min(meta["Max"], round(stats[stat_name] + meta["Increment"], 6))
            stats[stat_name] = new_val
            self.save_stats()
            return True
        return False
