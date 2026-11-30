"""Absolute locations of the ORIGINAL simulator's data (fastsim never duplicates CSV/JSON files)."""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
DATA_DIR = VENDOR / "cynthia_data"
CONFIG_DIR = VENDOR / "config"
VARIANTS_DIR = VENDOR / "variants"
VARIANTS_PRIVATE_DIR = VENDOR / "variants_private"
