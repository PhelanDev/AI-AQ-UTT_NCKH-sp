"""Compatibility entrypoint for the gated Lite pipeline."""
from pathlib import Path
import subprocess  # Retained for callers checking the legacy entrypoint.
import sys

ROOT = Path(__file__).resolve().parents[2]

def main():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from mlops.scripts.train_all_lite import main as train_lite
    return train_lite()

if __name__ == "__main__":
    main()
