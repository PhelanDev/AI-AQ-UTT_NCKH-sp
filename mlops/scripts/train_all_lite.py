#!/usr/bin/env python3
"""Train exhibition models; eight-station research training is opt-in.

M1 is trained in TEMP, compiled against the current engine and checked for
checkpoint/header/scaler binding, arithmetic parity, INT8 loss and domain quality.
Central trainers retain their own output paths; this is not a transaction across
all four models. Exceptions stop the chain and are never reported as success.
"""

import os
from pathlib import Path
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def main(include_research_multistation=False):
    from mlops.scripts.artifact_release import (
        train_staged_lite, system_artifact_report, write_report,
    )

    os.chdir(ROOT_DIR)
    started = time.perf_counter()
    print("[1/4] Train M1 in TEMP; compile, parity and quality gates before publish")
    m1_report = train_staged_lite(ROOT_DIR)
    if include_research_multistation:
        print("[research only] Train eight-station central autoencoder")
        from mlops.scripts.train_central_autoencoder import train_autoencoder
        train_autoencoder(epochs=35)
    print("[3/4] Train central 24h forecaster")
    from mlops.scripts.train_central_forecaster import train_forecaster
    train_forecaster(epochs=15, batch_size=64, lr=1.5e-3)
    print("[4/4] Train unified central model")
    from mlops.scripts.train_unified_central_ai import train_unified_ai
    train_unified_ai(epochs=20, batch_size=64, lr=8e-4)

    # Re-open actual artifacts; do not turn absent metrics into plausible defaults.
    # The report distinguishes measured Lite quality from central metadata claims.
    report = system_artifact_report(ROOT_DIR, lite_report=m1_report)
    report["report_kind"] = "post-training artifact verification"
    report['deployment_mode'] = 'single_station'
    report['eight_station_research_training_enabled'] = bool(include_research_multistation)
    report["total_training_time_s"] = round(time.perf_counter() - started, 2)
    write_report(ROOT_DIR / "mlops/models/training_summary_report.json", report)
    print("All training steps returned and artifact compatibility checks passed. "
          "Central dataset quality is reported from trainer metadata, not independently re-evaluated.")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-research-multistation', action='store_true')
    main(include_research_multistation=parser.parse_args().include_research_multistation)
