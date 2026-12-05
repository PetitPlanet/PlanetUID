from pathlib import Path

from gsuid_core.data_store import get_res_path

MAIN_PATH = get_res_path("PlanetUID")
CONFIG_PATH: Path = MAIN_PATH / "config.json"
