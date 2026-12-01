# Air Quality Monitoring and Forecasting System (AQ_Lite)

A two-tier AIoT research prototype for microclimate air quality monitoring and 24-hour $PM_{2.5}$ forecasting. The intended prototype station is at the University of Transport Technology (UTT), 54 Trieu Khuc, Thanh Xuan, Hanoi, Vietnam. Field acceptance remains pending.

The active runtime combines on-device TinyML on an ESP32-S3 with a single-station Raspberry Pi 5 gateway; multi-station interpolation and M3 models remain research-only.

**Current deployment scope: one physical station, `STATION_01`; eight-station spatial/M3 components are research-only.** The Pi gateway defaults to `SingleStationEngine` and its four-channel GRU forecaster (`single_station_forecaster.pt/.onnx`) using PM2.5, PM10, temperature and humidity. It uses Theil-Sen/MAD temporal change detection and checkpoint/normalizer-bound calibration-fold intervals. On the chronological holdout, forecast R² is about 0.428 and empirical interval coverage is 69.49% versus the nominal 80%; field validation remains pending. The map is illustrative, not a measured pollution field.

Earlier retraining on November 30, 2026 updated only the eight-station M3 research autoencoder. Its reserved-fold PM2.5 reconstruction MAE decreased from 19.6820 to 2.8501 µg/m³. New M1, M2 and V5 candidates were retained separately because they did not pass all release checks; their active checkpoints remain unchanged. See [the retraining report](docs/reports/2026-11-30-model-retraining.md) for results, test failures and data limitations. For subsequent guarded runs, use `python mlops/scripts/retrain_verified_models.py` (M3 now requires explicit `--models m3`).

A subsequent source audit found only four distinct time series across the eight M3 station IDs; new training and releases now reject copied or affine station groups. The next M1 candidate improved EPA R² from 0.58977 to 0.64146, with a tradeoff in overall performance, and remains below the release requirement. No additional model weights were deployed. See [the improvement report](docs/reports/2026-11-30-model-improvements.md) for the changes and remaining five failed checks.

Source remediation now recovers all 15,000 EPA training rows' timestamps, sensor IDs and site IDs and uses a chronological EPA selection fold with a gap exceeding 48 hours. A further candidate reached EPA R²=0.65073 but still failed the release gate. The Open-Meteo downloaders now export separate context files and reject incomplete responses. A measured-station import command validates device identities, source hashes and station-series quality before replacement; see [the data recovery guide](docs/model-data-recovery.md). The [source remediation report](docs/reports/2026-11-30-source-remediation.md) records 651 passing tests and the same five unresolved model-quality failures.

---

## 1. System Overview

AQ_Lite uses a distributed architecture designed for low power consumption, deterministic memory allocation, and verifiable machine learning models.

```text
[ Edge Station: ESP32-S3 WROOM-1 ]
  ├── Sensors: dual Plantower PMS7003 (UART) + Sensirion SHT40 (I2C); optional SenseAir S8 + SGP41 drivers
  ├── Edge TinyML: Standard MLP only for complete in-domain channels; missing gases or SGP41 raw ticks outside 0..1089 use raw_degraded
  ├── Local Display: 2.0" ST7789 IPS LCD via SPI @ 20 MHz (VN-AQI Color Scale)
  └── Telemetry: Configured WiFi/LAN HTTP with ACK and RTC retry buffer
            │
            │ (15-Minute FSM Duty Cycle)
            ▼
[ Central Gateway: Raspberry Pi 5 ]
  ├── Data Ingestion: Validated, deduplicated event-time measurements in SQLite
  ├── Single-station Forecast: 4-channel GRU, Theil-Sen/MAD change detection and calibration-fold intervals
  ├── Exhibition Map: One marker and illustrative radial overlay; no measured wind or extra stations
  └── Web Dashboard: Native Python HTTP server with Leaflet.js real-time geospatial UI
```

### Core Operational Principles

- **Bounded TinyML Memory**: The inference kernel uses fixed-size float32 activation buffers and reads static INT8 weights. The model constants occupy 1,056 bytes: 784 bytes of weights, 196 of biases, 64 of normalization bounds and 12 of scales. This describes the kernel, not total firmware memory use.
- **Measured Artifact Compatibility**: Release verification builds the current C++ engine in TEMP and compares its outputs with the matching Lite checkpoint and quantized header. Host measurements do not establish ESP32-S3 inference latency; the earlier 0.30 µs hardware claim is unverified.
- **15-Minute Power Management FSM**: The firmware targets a 15-minute cycle with sensor preheating, burst sampling, calibration, telemetry/display refresh and deep sleep. Actual timing, current consumption and inference latency require measurements on the deployed hardware.
- **Measurement validation**: The gateway validates station identity, synchronized measurement time, finite channel values and sensor fault metadata before storing telemetry. Missing channels remain null. Statistical anomaly scores and the PM-based AQI are diagnostics; they do not certify regulatory compliance or remove all humidity error.

---

## 2. Technical Specifications

| Parameter | Edge Node (ESP32-S3) | Gateway Server (Raspberry Pi 5) |
| :--- | :--- | :--- |
| **Hardware** | ESP32-S3 WROOM-1 (Xtensa LX7 @ 240 MHz) | Broadcom BCM2712 Quad Cortex-A76 @ 2.4 GHz |
| **System Memory** | 512 KB SRAM, 384 KB ROM, Octal PSRAM isolated | 4 GB / 8 GB LPDDR4X SDRAM |
| **Primary Sensors** | Dual Plantower PMS7003 (UART), Sensirion SHT40 (I2C); optional SenseAir S8 (CO₂) and SGP41 raw VOC/NOx | Authenticated LAN HTTP telemetry; SQLite event history |
| **Model Architecture** | Standard MLP: 8 -> 32 -> 16 -> 1 (ReLU) | SingleStationForecasterNet: 4-channel GRU, 9 input features, 24-hour PM2.5 output |
| **Model Parameters** | 833 parameters | SingleStationForecasterNet: 4,920 parameters |
| **Quantization & Format** | INT8 weights; float32 biases/activations (`model_data.h`, 1,056 bytes of model constants) | Float32 ONNX / PyTorch artifacts; compatibility checked separately from quality |
| **Memory Allocation** | Fixed-size activation buffers in the inference kernel | Linux virtual memory |
| **Inference Latency** | ESP32-S3 measurement pending | See target-device benchmark evidence; host timings are not Pi measurements |
| **Accuracy / Performance** | Current header quality gates fail; see release report | Holdout R² about 0.428; interval coverage 69.49% vs 80% nominal; field validation pending |
| **Anomaly Detection** | Physical boundary sanity check | Active: Theil-Sen/MAD temporal change detector; autoencoder is research-only |
| **Spatial Mapping** | N/A | One-station illustrative map; eight-station IDW/M3 is research-only |
| **Testing Coverage** | Fresh native build plus checkpoint/header/scaler and numerical parity contracts | Run the current suite; old 17/17 and 46/46 counts are not current evidence |

---

## 3. Architecture Trade-Off: Academic Master vs. Production Lite

The repository contains Lite deployment artifacts and older Full research models. Their metrics must be evaluated on the same data and execution path before comparison. The current Lite quality gates do not pass:

| Evaluation Metric | Academic Master Edition (`research/academic-full`) | Production Lite Edition (`main`) | Engineering Rationale |
| :--- | :--- | :--- | :--- |
| **Edge Neural Model** | Residual MLP (ResMLP, LayerNorm, Skip Connections) | Standard MLP (2 hidden layers, ReLU) | Avoids overfitting on an 8-dimensional tabular feature vector. |
| **Edge Parameter Count** | 19,297 parameters | 833 parameters | Reduces parameter footprint by 23x. |
| **Weight Table Size** | Separate Full research header | 784 bytes weights; 1,056 bytes all model constants | Count weights, biases, scalers and scales separately. |
| **Edge Inference Latency** | No comparable target-device result established here | ESP32-S3 measurement pending | Native host parity does not measure target latency. |
| **Edge Calibration Accuracy** | Historical research metrics are not a deployment gate | Overall $R^2=0.73884$ (8,674 valid rows); EPA-tail $R^2=0.07873$ (3,000 rows) | Overall, EPA and wet-season quality gates must pass independently. |
| **Time-Series Forecaster** | Full multi-station models are research-only | Active: four-channel SingleStationForecasterNet GRU (4,920 parameters); holdout metrics disclosed above | Eight-station M2/M3 are not loaded by the default gateway |
| **Spatial Interpolation** | Ordinary Kriging (research) | One-station illustrative map; no interpolation in the active runtime | Multi-station IDW/Kriging retained for research |
| **Outlier Detection** | Historical research architectures; evaluate separately | Active: Theil-Sen/MAD temporal change detector | Autoencoder diagnostics remain research-only |

---

## 4. Repository Structure

```text
AQ/
├── esp/                              # ESP32-S3 C++ firmware and TinyML engine
│   ├── include/
│   │   ├── board_pins.h              # Hardware pinout, SPI LCD pins, Octal PSRAM lock
│   │   ├── firmware_config.h         # Unset defaults for private transport configuration
│   │   ├── model_data.h              # Lite INT8 weights + float32 biases/scalers/scales
│   │   └── tinyml_edge_engine.h      # 0-Heap inference engine declarations
│   ├── src/
│   │   ├── main_firmware.cpp         # Sensor acquisition and single deep-sleep owner
│   │   ├── tinyml_edge_engine.cpp    # INT8 weight storage with float32 arithmetic
│   │   ├── display_mqtt_hal.cpp      # Telemetry serializer and RTC offline buffer
│   │   └── telemetry_transport.cpp   # WiFi/HTTP delivery and bounded ACK parser
│   └── tests/                        # Native C++ contracts and hardware-branch mocks
├── pi/                               # Central Gateway services on Raspberry Pi 5
│   ├── central_engine.py             # Legacy/research multi-station engine
│   ├── single_station_engine.py      # Active four-channel GRU forecast and temporal detector
│   ├── single_station_model.py       # Shared runtime feature builder and neural model
│   ├── forecasting_engine.py         # Legacy/research multi-station forecasting models
│   ├── anomaly_engine.py             # Research autoencoder and multi-station physical signature rules
│   ├── spatial_temporal_engine.py    # Research-only multi-station spatial interpolation
│   ├── telemetry_store.py            # Validated event-time SQLite storage and hourly bins
│   └── web_server.py                 # Standard-library HTTP API and Leaflet dashboard
├── mlops/                            # Training and model quantization pipeline
│   ├── data/                         # Field co-location datasets (Hanoi, Beijing, Jakarta)
│   ├── models/                       # Checkpoints (.pt) and exported ONNX models
│   └── scripts/
│       ├── train_and_quantize_standard_mlp_lite.py # Edge MLP training and C header export
│       ├── train_lite_central_models.py           # Central GRU forecaster training
│       ├── train_single_station_forecaster.py # Active single-station GRU training and export
│       └── train_all_lite.py                      # Master pipeline for all four models
├── docs/                             # Engineering specifications and comparison reports
│   ├── SO_SANH_BAN_FULL_VA_LITE.md   # Architectural comparison and defense guide
│   └── reports/                      # Benchmark data and analytical records
└── tests/                            # Gateway, firmware, MLOps and artifact contracts
```

---

## 5. Build, Test, and Execution Guide

### 5.1. Native C++ Firmware Testing

The firmware unit tests compile on any standard C++17 compiler (MinGW, GCC, Clang) without requiring physical hardware:

```powershell
# Run from the repository root; all build outputs stay in TEMP
Set-Location esp

g++ -std=c++17 -O2 -Iinclude tests/test_firmware_15min_cycle.cpp src/display_mqtt_hal.cpp src/power_scheduler.cpp src/st7789_lcd_driver.cpp src/tinyml_edge_engine.cpp src/sensor_drivers.cpp -o "$env:TEMP\aq-firmware-15min.exe"
& "$env:TEMP\aq-firmware-15min.exe"

g++ -std=c++17 -O2 -Iinclude tests/test_challenger_m1_r2_firmware.cpp src/tinyml_edge_engine.cpp -o "$env:TEMP\aq-tinyml-m1.exe"
& "$env:TEMP\aq-tinyml-m1.exe"
```

### 5.2. Python Environment Setup and Gateway Tests

Install required dependencies and execute the automated test suite:

```powershell
# Run from the repository root

# Install dependencies
pip install -r requirements.txt

# Run all gateway and MLOps tests
pytest tests/ -v
```

### 5.3. Retraining and Model Export

To retrain the neural network models and regenerate the embedded C header:

```powershell
# Run from the repository root

# Verify existing artifacts without training; include hash-bound native metrics
# and sampled checkpoint/ONNX compatibility for the central models.
python mlops/scripts/artifact_release.py --all-models --report mlops/models/training_summary_report.json

# Train M1/M2/V5 research candidates; eight-station M3 is disabled by default.
# M1 trains in TEMP; compile, parity and domain quality
# gates must pass before replacing its deployment checkpoint/scaler/header.
python mlops/scripts/train_all_lite.py

# Explicit opt-in for the historical eight-station research pipeline:
python mlops/scripts/train_all_lite.py --include-research-multistation

# Optional comparison of new physical four-channel calibration algorithms.
# Outputs remain experimental; this command cannot publish ESP artifacts.
pip install -r mlops/requirements-experiments.txt
python mlops/scripts/compare_physical_calibrators.py --output mlops/runs/physical-candidates
```

These commands produce model candidates and verification reports; they do not change the active gateway's `SingleStationEngine` runtime selection. `train_all.py` and `run_training.bat` delegate to the Lite research pipeline. The standalone M1 trainer writes relative to its own project root and is invoked only in the pipeline's scratch project for release work. No training was run to regenerate the current verification report. Current Lite quality failures intentionally block publication; they are not skipped or assigned lower thresholds. The report's central quality metrics are explicitly historical metadata claims, while `.pt`/ONNX parity is measured on fresh probes.

Full research exporters write separate headers: `model_data_multisensor_full.h` and `model_data_19k.h`. They are not compatible replacements for the Lite `model_data.h` consumer. Use `artifact_release.py --require-quality` to obtain a nonzero exit status when the existing Lite quality requirements fail.

### 5.4. Launching the Gateway Web Server

Start the lightweight Python HTTP backend with the Leaflet.js real-time monitoring map:

```powershell
python -m pi.web_server 8080
```

Open `http://127.0.0.1:8080`. Startup shows `NO_DATA` until a valid measurement arrives. Production stores measurements in `pi/data/telemetry.sqlite3`; set `AQ_TELEMETRY_DB` to use another persistent location. Backfill is sorted by measurement time, and retries of an acknowledged measurement are idempotent. Inference errors preserve the saved measurement and its delivery ACK while reporting `INFERENCE_ERROR`.

For access from a device on a trusted LAN, set `AQ_BIND_HOST` to the gateway's interface address (or `0.0.0.0`) and set a private `AQ_API_KEY` before starting the server. Every POST then requires `Authorization: Bearer <token>`. Supply matching private firmware build flags: `AQ_STATION_ID="STATION_01"`, `AQ_WIFI_SSID`, `AQ_WIFI_PASSWORD`, `AQ_GATEWAY_URL="http://<gateway>:8080/api/telemetry"` and `AQ_API_KEY`. The firmware currently implements LAN HTTP, without TLS. An unconfigured device buffers measurements and never reports a successful delivery.

The `STATION_01` firmware acquires dual PMS7003 and SHT40 measurements and includes optional SenseAir S8 (CO₂) and SGP41 raw VOC/NOx drivers. If a required channel is missing or outside M1's trained feature domain—including raw SGP41 gas ticks above 1089—TinyML correction fails closed to `raw_degraded`, keeps the raw gas reading in telemetry, and leaves calibrated PM2.5 equal to the raw PM measurement. The gateway forecast uses only PM2.5, PM10, temperature and humidity, requires 24 occupied consecutive hourly bins, and does not synthesize missing hours. Four 15-minute samples are averaged within their clock hour; a short offline backfill does not become 24 hours of history. Data older than 30 minutes is marked stale.

Forecast interval sidecars are bound to the checkpoint and normalizer hashes. They contain fixed per-horizon signed residual quantiles. The API reports calibration sample count, empirical coverage and its scope; the existing validation folds were also used for historical checkpoint selection, so this coverage is not independent test or field coverage. See `docs/reports/2026-11-30-fix-verification.md` for verified changes and remaining acceptance failures.

---

## 6. Key Engineering Defenses

### Why use a Standard MLP rather than CNN or Transformer on the ESP32-S3?
The input vector consists of 8 sensor and derived features. A two-hidden-layer MLP is a compact tabular model with 833 parameters. Its weights occupy 784 bytes and all model constants occupy 1,056 bytes. Architecture size alone does not establish calibration quality; the current domain quality gates fail.

### How does symmetric INT8 quantization preserve accuracy?
Each layer's weights are mapped to signed INT8 using its own symmetric scale $S=\max(|W|)/127$ (or 1 for an all-zero matrix), rounding to nearest even and clipping to [-128,127]. Biases, normalized inputs, accumulation and activations remain float32:

$$W_{\text{int8}} = \text{clip}\left(\text{rint}\left(W_{\text{float}}/S\right), -128, 127\right)$$

`artifact_release.py` separately measures same-constants Python/C++ arithmetic error, float32-checkpoint-to-INT8 error, and absolute domain quality. The current header matches its checkpoint/scaler and passes numerical parity, but that does not make its EPA or overall calibration accurate enough for release. See `mlops/models/training_summary_report.json` for exact artifact hashes, sample counts, metrics and gate outcomes.

### Why use the single-station GRU on the Raspberry Pi 5?
The active `SingleStationForecasterNet` consumes 24 hourly rows of nine features derived from PM2.5, PM10, temperature, humidity and time. Its chronological holdout R² is about 0.428; calibration intervals cover 69.49% of holdout targets versus the nominal 80%, pending field validation. The checked-in 14-feature M2 and 16-feature unified models are research artifacts, not the default single-station runtime. Host parity and latency checks do not establish Raspberry Pi 5 latency, memory acceptance or field forecast accuracy. Run `python -m pi.benchmark_pi5` on the target device and use absolute process peak RSS for the memory gate; see `pi/benchmarks/README.md` for limitations of historical results.

---

## 7. License

This project is proprietary and confidential. All rights reserved by the University of Transport Technology (UTT) and PhelanDev. See the [LICENSE](LICENSE) file for details.
