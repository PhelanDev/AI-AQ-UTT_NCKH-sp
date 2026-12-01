#!/usr/bin/env python3
"""
Legacy Full research exporter; writes model_data_multisensor_full.h only.
This does not export the deployed Lite model. Use artifact_release.py to verify
Lite, and train_all_lite.py for its staged training/publication pipeline.
"""

import os
import sys

project_directory = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, project_directory)
from mlops.scripts.quantize_multisensor_int8 import export_multisensor_int8

if __name__ == "__main__":
    export_multisensor_int8()
