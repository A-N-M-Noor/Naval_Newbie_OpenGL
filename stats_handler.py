from pathlib import Path
import json
from pstats import Stats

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
            "total_ships_destroyed": 0,
            "total_damage_dealt": 0,
            "balance": 0,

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

    def load_stats(self):
        with open(SAVE_FILE, 'r') as f:
            data = json.load(f)
            self._merge_loaded_stats(self.stats, data)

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

    def save_stats(self):
        with open(SAVE_FILE, 'w') as f:
            json.dump(self.stats, f)

    def upgrade_stat(self, ship_type: str, stat_name: str):
        print(f"Upgrading {ship_type} stat: {stat_name}")