"""
tests/test_challenger_m3_phase4_adversarial.py
Adversarial Stress-Testing Harness for Task 3 (Phase 4):
Empirical verification of SVD Rank-6 Collinearity Breaking and False Alarm Rate
under Natural Wind Oscillations for Multi-Station Autoencoder and Central Engine.
"""

import os
import sys
import math
import pytest
import numpy as np
import torch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from mlops.scripts.train_central_autoencoder import (
    prepare_48d_multistation_dataset, require_multistation_quality,
)
from pi.central_engine import CentralAIEngine


class TestM3Phase4EmpiricalAdversarial:
    """Adversarial stress-test suite for Milestone 3 (Phase 4)."""

    def test_research_rejects_copied_stations_and_preserves_seed_invariant_clean_frames(self):
        """
        Station IDs must contain distinct non-affine six-channel series.
        Clean input must never gain artificial spatial variance from a seed.
        SVD concentration is reported, not used to infer sensor independence.
        """
        test_seeds = [42, 100, 2026, 9999, 0, 777, 12345, 88888, 314159, 2024]
        reference = None
        print("\n--- Distinct source series and seed-invariant clean station frames ---")
        for seed in test_seeds:
            data = prepare_48d_multistation_dataset(seed=seed, return_metadata=True)
            quality = data[4]['dataset_quality']
            print(f"Seed {seed}: {quality['distinct_station_series_count']}/8 distinct series; "
                  f"SVD top-6={quality['spectral_diagnostic']['top6_variance_ratio']:.4%}")
            # Eight-station deployment is out of exhibition scope. Preserve a
            # regression on its real data defect; never synthesize independence.
            with pytest.raises(ValueError, match='distinct|affine|quality|independent'):
                require_multistation_quality(quality, required_stations=8)
            if reference is not None:
                for first, actual in zip(reference[:4], data[:4]):
                    np.testing.assert_array_equal(actual, first)
                assert data[4]['source_csv_sha256'] == reference[4]['source_csv_sha256']
            reference = data

    def test_natural_wind_oscillations_false_alarm_rate_1000_independent_frames(self):
        """
        Simulate 1,000 independent frames of natural clean atmospheric wind variations
        with +-8% to +-15% cross-station fluctuation across 8 stations.
        Each frame is evaluated independently against the calibrated baseline detector state.
        Empirically count false positives where res["anomaly"]["is_anomaly"] is True.
        Assert false alarm rate is <= 1.0% (target: 0.0%).
        """
        engine = CentralAIEngine()
        rng = np.random.default_rng(2026)

        n_trials = 1000
        false_alarms_count = 0
        scores = []
        thresholds = []

        # Baseline parameters from calibrated central_autoencoder_params.json
        base_mu = engine.anomaly_detector.mu_ema
        base_var = engine.anomaly_detector.var_ema

        # Atmospheric conditions: natural baseline variations [25, 55] ug/m3
        base_pm_levels = [28.0, 35.0, 42.0, 50.0]

        for i in range(n_trials):
            # Reset detector state to calibrated baseline for pure independent frame assessment
            engine.anomaly_detector.mu_ema = base_mu
            engine.anomaly_detector.var_ema = base_var

            base_pm = base_pm_levels[i % len(base_pm_levels)]
            fluct_pct = rng.uniform(0.08, 0.15)

            # 24h history with mild spatial variation
            hist = np.full((24, 8), base_pm, dtype=np.float32) + rng.normal(
                0, base_pm * 0.07, size=(24, 8)
            ).astype(np.float32)

            curr = np.zeros((8, 6), dtype=np.float32)
            wind_spd = rng.uniform(1.2, 4.5)
            wind_dir = rng.uniform(0.0, 360.0)

            for s in range(8):
                st_delta = rng.uniform(-fluct_pct, fluct_pct)
                st_pm25 = max(5.0, base_pm * (1.0 + st_delta) + rng.normal(0, 1.5))
                st_pm10 = st_pm25 * rng.uniform(1.2, 1.45)
                st_temp = 25.0 + rng.normal(0, 1.0)
                st_rh = np.clip(72.0 + rng.normal(0, 4.0), 30.0, 95.0)

                curr[s] = [st_pm25, st_pm10, st_temp, st_rh, wind_spd, wind_dir]

            res = engine.process_telemetry_frame(hist, curr.ravel())
            is_anom = res["anomaly"]["is_anomaly"]
            score = res["anomaly"]["anomaly_score"]
            thresh = res["anomaly"]["dynamic_threshold"]

            scores.append(score)
            thresholds.append(thresh)

            if is_anom:
                false_alarms_count += 1

        far_pct = (false_alarms_count / n_trials) * 100.0
        mean_score = float(np.mean(scores))
        max_score = float(np.max(scores))
        mean_thresh = float(np.mean(thresholds))

        print(f"\n--- 1,000 Natural Wind Fluctuation Frames (Independent) ---")
        print(f"Total Trials: {n_trials}")
        print(f"False Alarms Count: {false_alarms_count}")
        print(f"Empirical False Alarm Rate: {far_pct:.2f}% (Requirement <= 1.0%, Target 0.0%)")
        print(f"Mean Anomaly Score: {mean_score:.6f} | Max Score: {max_score:.6f}")
        print(f"Mean Dynamic Threshold: {mean_thresh:.6f}")

        assert far_pct <= 1.0, f"False alarm rate {far_pct:.2f}% exceeds strict 1.0% tolerance!"

    def test_natural_wind_oscillations_streaming_600_sequential_frames(self):
        """
        Simulate continuous operational deployment: 600 sequential frames streaming
        through CentralAIEngine with continuous temporal transitions and wind oscillations.
        Verify that the adaptive threshold maintains stability and false alarm rate <= 1.0%.
        """
        engine = CentralAIEngine()
        rng = np.random.default_rng(9999)

        n_frames = 600
        false_alarms_count = 0
        scores = []
        thresholds = []

        bg_pm = 38.0
        wind_spd = 2.5
        wind_dir = 90.0

        hist_buffer = np.full((24, 8), bg_pm, dtype=np.float32)

        for step in range(n_frames):
            bg_pm = np.clip(bg_pm + rng.normal(0, 0.4), 18.0, 70.0)
            wind_spd = np.clip(wind_spd + rng.normal(0, 0.1), 0.8, 6.0)
            wind_dir = (wind_dir + rng.normal(0, 3.0)) % 360.0

            curr_frame = np.zeros((8, 6), dtype=np.float32)
            for s in range(8):
                fluct = rng.uniform(-0.12, 0.12)
                s_pm = max(5.0, bg_pm * (1.0 + fluct) + rng.normal(0, 1.2))
                s_pm10 = s_pm * rng.uniform(1.22, 1.40)
                s_temp = 24.0 + rng.normal(0, 0.5)
                s_rh = 75.0 + rng.normal(0, 2.0)
                curr_frame[s] = [s_pm, s_pm10, s_temp, s_rh, wind_spd, wind_dir]

            hist_buffer = np.vstack([hist_buffer[1:], curr_frame[:, 0]])

            res = engine.process_telemetry_frame(hist_buffer, curr_frame.ravel())
            is_anom = res["anomaly"]["is_anomaly"]
            score = res["anomaly"]["anomaly_score"]
            thresh = res["anomaly"]["dynamic_threshold"]

            scores.append(score)
            thresholds.append(thresh)

            if is_anom:
                false_alarms_count += 1

        far_pct = (false_alarms_count / n_frames) * 100.0
        print(f"\n--- {n_frames} Continuous Streaming Frames ---")
        print(f"Total Sequential Frames: {n_frames}")
        print(f"False Alarms Count: {false_alarms_count}")
        print(f"Streaming False Alarm Rate: {far_pct:.2f}% (Requirement <= 1.0%)")
        print(f"Mean Score: {np.mean(scores):.6f} | Mean Threshold: {np.mean(thresholds):.6f}")

        assert far_pct <= 1.0, f"Sequential false alarm rate {far_pct:.2f}% exceeds 1.0% tolerance!"

    def test_positive_control_anomaly_detection_power(self):
        """
        Positive Controls: Ensure the model is NOT merely predicting 'False' unconditionally.
        Test critical real anomaly scenarios:
        1. Single-station sensor fault / catastrophic drift (+180 ug/m3).
        2. Real localized combustion/fire event across multiple downwind stations.
        Assert that true anomalies trigger is_anomaly=True with high jump ratio (> 2.5x).
        """
        engine = CentralAIEngine()
        rng = np.random.default_rng(42)

        hist_clean = np.full((24, 8), 40.0, dtype=np.float32)
        clean_curr = np.zeros((8, 6), dtype=np.float32)
        for s in range(8):
            clean_curr[s] = [40.0 + rng.normal(0, 2.0), 55.0, 25.0, 75.0, 2.5, 90.0]

        res_clean = engine.process_telemetry_frame(hist_clean, clean_curr.ravel())
        clean_score = res_clean["anomaly"]["anomaly_score"]
        assert res_clean["anomaly"]["is_anomaly"] is False

        # Positive Control 1: Single station catastrophic sensor drift (Station 3 = 260 ug/m3)
        fault_curr = clean_curr.copy()
        fault_curr[2, 0] = 260.0
        fault_curr[2, 1] = 310.0
        res_fault1 = engine.process_telemetry_frame(hist_clean, fault_curr.ravel())

        print(f"\n--- Positive Control 1: Single Station Sensor Drift ---")
        print(f"Clean Score: {clean_score:.6f} | Fault Score: {res_fault1['anomaly']['anomaly_score']:.6f}")
        print(f"Score Ratio: {res_fault1['anomaly']['anomaly_score'] / clean_score:.2f}x")
        assert res_fault1["anomaly"]["is_anomaly"] is True
        assert res_fault1["anomaly"]["anomaly_score"] > clean_score * 2.5

        # Positive Control 2: Localized Combustion / Fire plume (Stations 0, 1, 3 elevated)
        fire_curr = clean_curr.copy()
        for st_idx in [0, 1, 3]:
            fire_curr[st_idx, 0] = 165.0  # PM2.5 spike
            fire_curr[st_idx, 1] = 230.0  # PM10 spike
        res_fire = engine.process_telemetry_frame(hist_clean, fire_curr.ravel())

        print(f"\n--- Positive Control 2: Multi-Station Combustion Signature ---")
        print(f"Clean Score: {clean_score:.6f} | Fire Score: {res_fire['anomaly']['anomaly_score']:.6f}")
        print(f"Score Ratio: {res_fire['anomaly']['anomaly_score'] / clean_score:.2f}x")
        assert res_fire["anomaly"]["is_anomaly"] is True
        assert res_fire["anomaly"]["anomaly_score"] > clean_score * 3.0
