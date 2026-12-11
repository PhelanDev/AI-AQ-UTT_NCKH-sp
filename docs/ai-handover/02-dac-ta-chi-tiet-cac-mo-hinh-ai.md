# Đặc tả chi tiết các mô hình AI

Ngày chốt: 03/12/2026. [Về trang chủ](README.md).
Nguồn số liệu và hash: `handover_facts_digest.json`.
Tên artifact không kèm thư mục là tên hoặc vai trò được digest cung cấp.
Các mô tả thiết kế do yêu cầu bàn giao cung cấp được phân biệt với số đo trong digest.

## Nhóm A: Đang vận hành mặc định, Active

Active chỉ luồng mặc định, không xác nhận đã qua mọi cổng chất lượng.

### A1. `SingleStationForecasterNet`

Mạng GRU dư 1 tầng, hidden size 32, nhận 9 đặc trưng và xuất 24 bước.
Tổng số tham số là 4.920; checkpoint 22.957 B; ONNX 22.285 B.
Bốn kênh vật lý là `pm25`, `pm10`, `temp_c`, `rh_percent`.

| Vị trí | Đặc trưng | Vai trò |
|---|---|---|
| 0 | `pm25` | Mức PM2.5 hiện tại và mốc dự báo dư |
| 1 | `pm10` | Kênh bụi bổ trợ |
| 2 | `temp_c` | Nhiệt độ |
| 3 | `rh_percent` | Độ ẩm tương đối |
| 4 | `diff_1h` | Biến thiên PM2.5 trong 1 giờ |
| 5 | `hour_sin` | Mã hóa chu kỳ giờ |
| 6 | `hour_cos` | Mã hóa chu kỳ giờ |
| 7 | `month_sin` | Mã hóa chu kỳ tháng |
| 8 | `month_cos` | Mã hóa chu kỳ tháng |

Công thức đầu ra theo thiết kế bàn giao:

```python
F.relu(x[:, -1, 0:1] + delta)
```

`delta` là đầu ra dự báo dư; mốc là PM2.5 cuối cửa sổ trong không gian đầu vào mô hình.
Phải dùng normalizer đi cùng artifact khi biến đổi về đơn vị vật lý.
Loss theo thiết kế là SmoothL1 kết hợp decay; digest không ghi hệ số decay.
Best epoch 9; best validation loss 0,01266598.

**Chống trùng và chia dữ liệu**

Đối chiếu SHA-256 chuỗi dữ liệu loại `HN_DONGANH` và `BN_YENPHONG` trùng `HN_HOANKIEM`.
Bốn nguồn giữ lại là `HANOI_GROUND`, `HN_HOANKIEM`, `HN_THANHXUAN`, `HP_DINHVU`.
Chia gộp theo thời gian với gap 48 giờ theo thiết kế bàn giao.
Digest ghi số cửa sổ nhưng không cung cấp mốc thời gian của từng fold GRU.

| Fold | Số cửa sổ | Mục đích |
|---|---:|---|
| Train | 46.739 | Học trọng số |
| Validation | 2.073 | Chọn checkpoint |
| Calibration | 1.711 | Hiệu chuẩn phần dư |
| Test | 2.254 | Đánh giá holdout |
| Hanoi test | 1.590 | Lát cắt Hà Nội, không phải fold cộng thêm |

Holdout overall: MAE 14,31830; RMSE 22,02661; R² 0,42835.
Persistence: MAE 18,33347; Damped Holt: MAE 23,95607.
Hanoi holdout: MAE 16,62464; RMSE 25,03650; R² 0,37206.

| Chân trời | MAE holdout | R² holdout | q10 phần dư | q50 phần dư | q90 phần dư |
|---|---:|---:|---:|---:|---:|
| +1h | 4,04143 | 0,90726 | -3,6018 | -0,2128 | 5,9427 |
| +3h | 9,80085 | 0,69108 | -10,8065 | -1,5833 | 13,6044 |
| +6h | 13,14344 | 0,48679 | -13,4004 | -1,1229 | 19,8075 |
| +12h | 15,79677 | 0,38190 | -12,6974 | -1,7066 | 24,0505 |
| +24h | 16,64843 | 0,29398 | -15,5102 | -4,1751 | 23,5384 |

P10/P50/P90 dùng các phân vị phần dư theo chân trời trên calibration riêng.
Hiệu chuẩn phải gắn với đúng checkpoint và normalizer qua SHA-256.
Digest có hash model, ONNX và normalizer; không có hash riêng của tệp hiệu chuẩn.
Không tuyên bố đã xác minh khóa hash tệp hiệu chuẩn ngoài ba hash được cung cấp.
Coverage calibration 80,0117%; coverage test 69,4857%, thấp hơn 80% danh định.
Parity ONNX max absolute diff là `1.1920928955078125e-07` trong đánh giá artifact.
Demo vật lý ghi sai khác tối đa `2.664327621459961e-05`, thuộc phép so sánh khác.
Demo CPU host: PyTorch 4,4561 ms; ONNX 0,4451 ms, không phải phép đo Pi 5.

### A2. `StandardMLPLite` M1

Kiến trúc `8->32->16->1`, 833 tham số, lượng tử hóa INT8 đối xứng.
Hằng số C++ gồm weights 784 B, biases 196 B, normalization 64 B và scales 12 B.
Tổng hằng số 1.056 B; checkpoint PyTorch 6.541 B.
Kernel inference có yêu cầu 0-heap theo thiết kế bàn giao.
Train 103.494 mẫu; validation 10.349 mẫu; test 8.674 mẫu.
Cổng V1 kiểm tra miền đầu vào và điều phối chế độ hiệu chỉnh.
Digest không cung cấp tên đầy đủ và công thức của cả 8 đặc trưng.
Đặc trưng `x[7]` chỉ nằm trong miền gas 0 đến 1.089.
SGP41 raw ticks vượt 1.089 phải trả `raw_degraded` và giữ PM thô.
Demo gas 30.000 giữ PM2.5 ở 40,5; `c_factor` là null.

| Chỉ tiêu | Kết quả | Kết luận |
|---|---:|---|
| Overall R² | 0,73884 | Dưới 0,80 |
| EPA R² | 0,07873 | Dưới 0,795 |
| EPA MAE | 3,87592 | Vượt 3 |
| Mùa ẩm R² | 0,52484 | Dưới 0,80 |
| Parity PM max error | 0,0000228882 | Đạt tolerance 0,0005 |
| Float → INT8 PM mean / p95 error | 0,03292 / 0,18130 | Kiểm tra chuyển đổi đạt |

Ba test cổng M1 còn fail; `quality.passed` là false.
Digest có bốn điều kiện chất lượng false, khác với số test case fail là ba.
Verdict challenger `APPROVE` không xóa các điều kiện chất lượng chưa đạt.

### A3. Theil-Sen / MAD

Bộ phát hiện mặc định 1 trạm dùng xu hướng bền vững và độ lệch MAD.
Khóa phương pháp demo là `theil_sen_trend_mad`.
Demo normal có điểm 3,44315; spike có điểm 12,06778; ngưỡng 6,0.
Cả hai dùng expected PM2.5 105,9525 trong kịch bản demo.
Đầu ra gồm `is_anomaly`, `anomaly_score`, `dynamic_threshold`, `expected_pm25`.
`cause_status` là `UNDETERMINED_SINGLE_STATION`.
`confidence_kind` là `uncalibrated_temporal_rule_score`, không phải xác suất.

### A4. `pi/air_quality_advisory.py`

Các hàm công khai là `classify_vn_aqi`, `classify_pm25`, `build_health_advisory`.
Chuẩn được đánh dấu bằng `QD_1459_QD_TCMT`; VN-AQI ở đây suy từ PM2.5.
Sáu bậc có cận trên 50, 100, 150, 200, 300, 500.
Nhãn lần lượt: Tốt, Trung bình, Kém, Xấu, Rất xấu, Nguy hại.
AQI làm tròn half-up và chặn tối đa 500; dữ liệu âm, bool hoặc không hữu hạn bị từ chối.
Thiếu cả PM2.5 và VN-AQI trả `UNAVAILABLE`; có dữ liệu hợp lệ trả `READY`.

| Mã cảnh báo | Điều kiện thực thi |
|---|---|
| `FORECAST_WORSENING` | Đủ 24 giá trị hợp lệ; AQI đỉnh >100 và tăng bậc hoặc tăng ít nhất 25 |
| `TEMPORAL_ANOMALY` | `anomaly.is_anomaly` đúng; chưa kết luận nguyên nhân vật lý |
| `CO2_ELEVATED` / `CO2_HIGH` | CO₂ từ 1.000 / 2.000 ppm |
| `VOC_ELEVATED` / `VOC_HIGH` | VOC Index từ 150 / 250, chỉ nhận miền 1 đến 500 |

Đỉnh là giá trị lớn nhất trong 24 giờ, với `peak_horizon_hour` từ 1 đến 24.
Kết quả gồm `current`, `forecast_summary`, `alerts`, `recommendations_vi`, `summary_vi`.
Các ngưỡng CO₂/VOC là logic bổ sung của module, không phải các bậc VN-AQI.

### A5. `PersonalizedHealthRiskNet` (Cảnh báo Y tế Cá nhân hóa, cập nhật 05/12/2026)

Kiến trúc mạng MLP bảng `Linear(14, 32) -> ReLU -> Dropout(0.1) -> Linear(32, 16) -> ReLU -> Linear(16, 4)` với 1.076 tham số, xuất ONNX Opset 17 (`parity max diff = 3.8147e-06 < 1e-4`), khai báo `clinical_scope = EPIDEMIOLOGICAL_GUIDELINE_PRIOR_NOT_CLINICAL_DIAGNOSIS`.

- **14 đặc trưng đầu vào**: `pm25`, `pm10`, `temp_c`, `rh_percent`, `co2_ppm`, `gas_proxy`, `age_norm`, `has_pm25_allergy`, `has_asthma_copd`, `has_cardiovascular`, `is_pregnant`, `outdoor_hours_norm`, `activity_factor`, `personal_sensitivity_offset`.
- **Chia dữ liệu huấn luyện**: lấy chuỗi đo thời tiết/PM2.5 Hà Nội trong `mlops/data/hanoi_hourly_aqi_weather.csv` chia theo thời gian `65% / 15% / 20%` với khoảng cách `48 giờ` (`18.200` mẫu train, `4.200` val, `4.928` test).
- **Đối chuẩn trên tập test**: `LogisticRegression` (Accuracy `0.8604`, Macro-F1 `0.8248`, Recall High+Critical `0.8443`), `PersonalizedHealthRiskNet` (Accuracy `0.8827`, Macro-F1 `0.8371`, Recall High+Critical `0.8862`), `HistGradientBoostingClassifier` (Accuracy `0.9602`, Macro-F1 `0.9501`, Recall High+Critical `0.9522`).
- **Tầng an toàn cứng & hiệu chỉnh cá nhân**: `pm25 >= 150` luôn ép `CRITICAL`; `pm25 >= 75` với hồ sơ nhạy cảm luôn từ `HIGH` trở lên; phản hồi `"none"` (`-0.06`), `"mild"` (`+0.12`), `"severe"` (`+0.28`, thêm `+0.08` nếu `pm25 <= 35`) cập nhật `personal_sensitivity_offset` bền vững trong SQLite (`health_profiles`, `symptom_feedback`).

## Nhóm B: Nhánh nghiên cứu, Research

| Mô hình | Kiến trúc và đầu vào | Kết quả được digest ghi nhận |
|---|---|---|
| M2 `DilatedTCNBiGRUForecaster` | 6.192 tham số; 14 đặc trưng | R² ghi nhận 0,65461; R² +24h 0,38540; MAE 24,13664 |
| M3 `MultiStationDeepAutoencoder` | 4.224 tham số; `48->32->16->32->48` | Best val loss 0,00634444; latent 16 |
| V5 `HierarchicalCentralAI` | 6.912 tham số; 16 đặc trưng; 2 đầu ra | Val R² 0,51346; MAE PM overall 20,34459 |
| `RobustResMLP` | 19.297 tham số; `5->96->96->96->1` | Digest không có metric chất lượng tương ứng |

M2 giữ tên lớp cũ nhưng thực thi GRU 1 tầng cùng linear head theo thiết kế bàn giao.
Không diễn giải tên lớp thành bằng chứng đang chạy TCN hoặc BiGRU.
R² tổng hợp M2 bằng giá trị R² +1h trong digest; không gán nó cho toàn bộ 24h.
V5 có hai đầu ra: dự báo 24h và tái dựng trạng thái hiện tại.
V5 có R² +1h 0,92643 và +24h 0,40028; đây không phải phép so sánh cùng fold với GRU Active.
M3 dùng sai số tái dựng, ngưỡng EMA 3σ và bộ phân loại 4 lớp dấu vết vật lý.
Baseline MSE mean 0,00095329; std 0,00156493.
Digest không cung cấp tên lớp dấu vết hoặc đánh giá phân loại đủ để xác nhận nguyên nhân.
M3 chỉ có 4/8 chuỗi phân biệt trên 1.641 frame fit; kiểm tra dữ liệu không đạt.
Nhóm trùng/affine gồm `STATION_01`, `STATION_02`, `STATION_03`, `STATION_05`, `STATION_08`.
Top-6 variance ratio 0,98113 là chẩn đoán phổ, không được dùng làm cổng độc lập.
Chuỗi phân biệt cũng chưa chứng minh nguồn gốc cảm biến độc lập ngoài thực địa.

## Nhóm C: Thí nghiệm hiệu chuẩn, Experimental

`compare_physical_calibrators.py` so HGB 63/127, ExtraTrees và RandomForest 4 kênh.
Đầu vào: `pm_used`, `dual_pm_abs_diff`, `temp_c`, `rh_percent`.
Fit 106.093 hàng; selection 11.832 hàng; gap 48 giờ.
RF được chọn có selection R² 0,68494, MAE 1,69619 và RMSE 2,37647.
Historical overall R² 0,30862; EPA 0,76185; mùa ẩm -0,11118.
Artifact RF 162.305.601 B, xấp xỉ 162,31 MB; chỉ dành thí nghiệm Python/Pi.
`causal_calibration.py` dùng 19 đặc trưng, EWMA 2/6/24h và 22 cấu hình RF/CatBoost/XGBoost theo thiết kế bàn giao.
Ứng viên EPA: EPA R² 0,81932; overall 0,35418; mùa ẩm -0,10465.
Ứng viên joint: EPA R² 0,81256; overall 0,57116; mùa ẩm -0,00164.
Cả hai chưa đạt quality gate, chưa publish và chưa được native verified.
Lịch sử dùng raw sensor theo hướng nhân quả; không dùng lịch sử nhãn đích.
Joint reset khi gap >24h và không điền gap; ứng viên EPA cold start từng hàng simulation.
Historical test đã được xem nhiều lần; không coi là nghiệm thu thực địa độc lập.
Không thay trọng số Active bằng các ứng viên này trong đợt bàn giao.

## Artifact và SHA-256 từ digest

Hash bên dưới được chép từ nguồn tổng hợp, không phải phép băm lại trong đợt viết.
Các vai trò `metadata`, `runtime_source` không được suy đoán thành đường dẫn cụ thể.

| Nhóm / artifact hoặc vai trò | SHA-256 |
|---|---|
| GRU `single_station_forecaster.pt` | `89413a19e7185c338054e3bc00ef542ee93b7d1673413fe8e76860d594fbad6f` |
| GRU `single_station_forecaster.onnx` | `ed59ca245d70167f4a240c86840c34449ec5ed2e8c1f8c07290e61bc51fe309e` |
| GRU normalizer | `047e695f3d7987bc02ab775cb2bc6804515b6a3075feda2373fa5160399c5cbe` |
| M1 checkpoint | `ffdd1b6af559599aa5f79b93d138724c2bb5c8ba6fda401f92fef47bfb8d54c8` |
| M1 metadata | `7cb2a88d789e31c0dcb6eb87fa1a9da5ed5579e791aca23a5a1d2e186474abbb` |
| M1 dataset | `0bdd41bbb28f86f82d74bfdbcf6bd24779b0e1b5b1e2f037b0cae886e9ffaaf7` |
| M1 verifier | `36e81d61cdde3fa569ebe14670b4fb6e523cce2e4029789be8cef9e701459964` |
| M1 header `model_data.h` | `ec37dde17b3f8d415c001dac24aa95b51496e0f6735a2e57ab9ddf749004555b` |
| M1 engine | `757489edb175f92a6bbbfd2b10fc7d0a4b16c4b3f1e54cf484afd2542d4db71c` |
| M1 interface | `74cb1be5fb0627921d47e5b19cf43466a97b196783d3d2c9cdcc51d30e7791fd` |
| M2 checkpoint | `3c5eeb63b1620c4944a920268dcf4e80246f6447d921a3451106671c29fa40c4` |
| M2 `central_forecaster.onnx` | `3a2e1ae4ed2544b54036c3f41341c42ce3ae2a98141bb600dcd1cb87c1b39b4f` |
| M2 metadata | `0a8b6f4d3b64cb1053310ebf8a936442d63cd19df7d592320f6afee738c485e4` |
| M2 runtime_source | `105b21dacebfea82651771c90d92cc78c308e6face65dbf3d98b00f2cf3fb492` |
| M3 checkpoint | `5c0fe9d67198b234ccd4281917dfe47beb0d76b11cac64665430ad040aef9589` |
| M3 `central_autoencoder.onnx` | `7f6140d01247f292d507c09a02af67d8e2d7eea33bf7fa133dc26e39f881e585` |
| M3 metadata | `9ffaa732f38aed465da57e7af63871261977fc8c03b0103f99276e1714154cd7` |
| M3 runtime_source | `27d839128e203b13b8f304688eb2b71936183acb3a0b1e3ffc05e30f5d725ff3` |
| V5 checkpoint | `58d5f1fb97f838af178552d2417abd53929fe111f37fd3ef5423d8fb22ab96ad` |
| V5 `central_unified_ai.onnx` | `6bb6f7664c1d99b355a8b02063e1a4e7883e49eaf6b4e54d7906a783768722fb` |
| V5 metadata | `95b429f1d79b299a34270244c24ed58eefd1167b39f1e7b959d1c18fbc943acc` |
| V5 runtime_source | `008de70596396dde82bb8f2d02b2014f3c91adba5d81bd5fa43781b131ee18cf` |
| Thí nghiệm source | `2558e212594177ea85b81d2aa5329889275310ddbd2e1ade6137dab8b670917a` |
| RF `selection.json` | `43d3a048c9e108250f3ba7a7ecd7f73a9acb0368f6f668197e21b0aaf770c806` |
| RF `selected.joblib` | `dececad137bf036d129fce5fe93dc3f96b77dc7aa3a8299cdf41cd997e23919c` |
| EPA candidate manifest | `73a59b2d25dbfcf24cc59a0ccabe671ede45fae94e03ede5a821e34b3b2204ec` |
| Joint candidate manifest | `c970eacc68b9078c5e5dcff3e3bfeb9b090f748e4a4cc0e5001e2a253fbdbd96` |
| `mlops/models/personalized_health_risk.pt` | `f7b45239bafae8c4dee8011ee6d81ff58596c0ad09b46a9fcf0ab340624deb03` |
| `mlops/models/personalized_health_risk.onnx` | `adde8d964a471e80cfc7c9a5a7ccb0943d90d3a93fd1b42a01fbcee5ccaa0ec0` |
| `mlops/models/personalized_health_risk_params.json` | `206c5043d0688482896af61fd13d598f7ed0c20be576b67bf26ec4dc30d75040` |

Digest không cung cấp SHA-256 cho `robust_resmlp_19k.pt` hoặc tệp hiệu chuẩn khoảng riêng.
Chưa có phép đo trực tiếp trên ESP32-S3 và Pi 5 tại thực địa để bổ sung vào bảng nghiệm thu.
