# 04. Kết quả thực nghiệm, đánh giá và giới hạn

Mốc số liệu: 03/12/2026. Nguồn định lượng duy nhất là `handover_facts_digest.json`.
Các bảng làm tròn MAE/RMSE và R² đến 4 chữ số; không phát sinh phép đo mới trong lần biên soạn này.
MAE/RMSE PM2.5 dùng đơn vị µg/m³; R² không có đơn vị, có thể âm khi kém mốc trung bình.

## 1. Dự báo một trạm: cấu hình và phạm vi

`SingleStationForecasterNet` có 4.920 tham số, hidden size 32, 9 đặc trưng và 24 bước đầu ra.
Bốn kênh gốc là `pm25`, `pm10`, `temp_c`, `rh_percent`.
Năm đặc trưng còn lại là `diff_1h`, `hour_sin`, `hour_cos`, `month_sin`, `month_cos`.
Mô hình tốt nhất ở epoch 9, validation loss `0.01266598328948021`.
Train có 46.739 cửa sổ, validation 2.073, calibration 1.711 và test 2.254; Hà Nội có 1.590 cửa sổ test.
Các trạm được dùng: `HANOI_GROUND`, `HN_HOANKIEM`, `HN_THANHXUAN`, `HP_DINHVU`.
`HN_DONGANH` và `BN_YENPHONG` bị loại vì trùng `HN_HOANKIEM`.
Nhãn “toàn VN” dưới đây chỉ tập holdout gộp này, không chứng minh bao phủ đại diện toàn quốc.

### Holdout toàn VN, n = 2.254 cửa sổ

| Horizon | Neural MAE | Persistence MAE | Damped Holt MAE | Neural R² | Persistence R² | Damped Holt R² |
|---|---:|---:|---:|---:|---:|---:|
| +1h | 4.0414 | 4.3458 | 4.3445 | 0.9073 | 0.9033 | 0.8979 |
| +3h | 9.8008 | 11.1244 | 11.9848 | 0.6911 | 0.5815 | 0.5016 |
| +6h | 13.1434 | 16.5904 | 19.9252 | 0.4868 | 0.2084 | -0.0866 |
| +12h | 15.7968 | 21.7303 | 27.9295 | 0.3819 | -0.1406 | -0.8998 |
| +24h | 16.6484 | 18.5297 | 25.6573 | 0.2940 | 0.0701 | -0.6815 |

| Mô hình | MAE tổng thể | RMSE tổng thể | R² tổng thể |
|---|---:|---:|---:|
| SingleStationForecasterNet | 14.3183 | 22.0266 | 0.4283 |
| Persistence | 18.3335 | 28.2320 | 0.0609 |
| Damped Holt | 23.9561 | 37.3041 | -0.6396 |

### Holdout Hà Nội, n = 1.590 cửa sổ

| Horizon | Neural MAE | Persistence MAE | Damped Holt MAE | Neural R² | Persistence R² | Damped Holt R² |
|---|---:|---:|---:|---:|---:|---:|
| +1h | 4.8184 | 5.3395 | 5.3270 | 0.8959 | 0.8917 | 0.8858 |
| +3h | 11.5383 | 13.4867 | 14.5661 | 0.6536 | 0.5262 | 0.4346 |
| +6h | 15.3591 | 19.9487 | 24.0973 | 0.4333 | 0.1196 | -0.2090 |
| +12h | 18.3924 | 25.8938 | 33.3812 | 0.3203 | -0.2706 | -1.1242 |
| +24h | 19.2038 | 21.5391 | 30.1364 | 0.2236 | -0.0306 | -0.8856 |

| Mô hình | MAE tổng thể | RMSE tổng thể | R² tổng thể |
|---|---:|---:|---:|
| SingleStationForecasterNet | 16.6246 | 25.0365 | 0.3721 |
| Persistence | 21.8586 | 32.3024 | -0.0453 |
| Damped Holt | 28.7036 | 42.8029 | -0.8354 |

Neural có MAE thấp hơn hai baseline tại cả năm mốc được báo cáo trên hai tập.
R² suy giảm ở chân trời dài; kết quả +1h không đại diện cho khả năng dự báo +24h.

![Sai số và chất lượng dự báo theo chân trời](../figures/fig_handover_forecast_horizons.png)

### Khoảng dự báo P10/P90

Đây là khoảng dự báo thực nghiệm danh nghĩa 80%, không phải khoảng tin cậy ước lượng tham số.
Coverage calibration là `80.01%` trên 1.711 cửa sổ; independent test chỉ đạt `69.49%`.
Giá trị đầy đủ tương ứng là `0.8001168907071888` và `0.6948572907423839`.
Vì vậy không được giới thiệu dải P10/P90 là bảo đảm bao phủ 80% trên dữ liệu mới.

| Horizon | q10 phần dư | q50 phần dư | q90 phần dư |
|---|---:|---:|---:|
| +1h | -3.6018 | -0.2128 | 5.9427 |
| +3h | -10.8065 | -1.5833 | 13.6044 |
| +6h | -13.4004 | -1.1229 | 19.8075 |
| +12h | -12.6974 | -1.7066 | 24.0505 |
| +24h | -15.5102 | -4.1751 | 23.5384 |

### Parity và tốc độ host CPU

| Phép kiểm | Kết quả | Phạm vi |
|---|---:|---|
| PyTorch/ONNX theo metadata kiểm toán | max abs diff `1.1920928955078125e-7` | Tập kiểm parity của metadata |
| PyTorch/ONNX trong demo | max abs diff `2.664327621459961e-5` | Lượt demo trên cửa sổ Hà Nội |
| Suy luận PyTorch | `4.4561 ms` | CPU máy host của lượt demo |
| Suy luận ONNX | `0.4451 ms` | CPU máy host của lượt demo |

Hai số parity thuộc hai phép kiểm khác nhau; digest không đủ chi tiết để quy nguyên nhân chênh lệch.
Thời gian trên chưa phải benchmark Raspberry Pi 5, cũng chưa phải phân vị độ trễ hay tải đồng thời.
Checkpoint một trạm chiếm `22.957 byte`; ONNX `22.285 byte` là kích thước tệp, không phải RAM suy luận.

## 2. M1 edge TinyML và cận trên cổng V1

M1 là `StandardMLPLite(8,32,16,1)`, có 833 tham số.
Train có 103.494 mẫu, validation 10.349 và test 8.674.
Hằng số mô hình tổng cộng 1.056 byte: weights 784, biases 196, normalization 64 và scales 12.
Checkpoint `.pt` chiếm 6.541 byte; không nhầm với dung lượng hằng số nhúng.

| Miền M1 | n | R² | MAE | RMSE |
|---|---:|---:|---:|---:|
| Overall | 8.674 | 0.7388 | 7.0901 | 13.4531 |
| Simulation | 5.674 | 0.6383 | 8.7895 | 16.0642 |
| Wet RH>75% | 2.558 | 0.5248 | 10.6272 | 19.5231 |
| EPA | 3.000 | 0.0787 | 3.8759 | 5.9340 |

Wet là lát cắt đánh giá; không cộng số mẫu của bốn hàng thành tổng dữ liệu.
Cận trên V1 dưới đây lấy từ `gate_capacity_bound`, không phải kết quả một mô hình mới đã triển khai.

| Miền cận trên V1 | n | R² | MAE | RMSE |
|---|---:|---:|---:|---:|
| Overall | 8.674 | 0.7796 | 5.0243 | 12.3596 |
| Simulation | 5.674 | 0.6974 | 5.8446 | 14.6925 |
| Wet RH>75% | 2.558 | 0.6036 | 6.1731 | 17.8323 |
| EPA | 3.000 | 0.1262 | 3.4727 | 5.7791 |

M1 chưa đạt cả bốn điều kiện: Overall R²≥0.80, EPA R²≥0.795, EPA MAE≤3 và Wet R²≥0.80.
Cận trên V1 cũng chưa đạt các ngưỡng này; không thể chỉ viện dẫn lượng tử hóa để giải thích toàn bộ thiếu hụt.
Parity M1 đạt: sai khác hệ số cực đại `7.152557373046875e-7`, sai khác PM cực đại `2.288818359375e-5`.
Dung sai tương ứng là `2e-5` và `0.0005`; kết quả `passed=true`.
Float→INT8 cũng đạt: mean/P95 sai số hệ số `0.006560/0.039349`, sai số PM `0.032921/0.181296`.
Parity đạt chỉ xác nhận tính nhất quán triển khai trong phép kiểm, không sửa được chất lượng EPA thấp.

## 3. Các calibrator thử nghiệm

Thí nghiệm 4 kênh dùng `pm_used`, `dual_pm_abs_diff`, `temp_c`, `rh_percent`.
Fit có 106.093 hàng, selection 11.832 hàng; khoảng cách thời gian được ghi nhận là 48 giờ.
Fit kết thúc `2022-11-25T12:00:00`, selection bắt đầu `2022-11-27T13:00:00`.
Nguồn legacy có train cutoff `2023-02-15T16:00:00`; không nhầm cutoff này với ranh giới fit mới.

| Thuật toán 4 kênh trên selection | R² | MAE | RMSE |
|---|---:|---:|---:|
| hgb63 | 0.6791 | 1.6726 | 2.3984 |
| hgb127 | 0.6708 | 1.7036 | 2.4292 |
| extra_trees | 0.6688 | 1.6592 | 2.4367 |
| Random Forest, được chọn | 0.6849 | 1.6962 | 2.3765 |

Có 22 cấu hình thuật toán mới trong nhánh thử nghiệm nhân quả; digest không liệt kê điểm từng cấu hình.
Bảng sau đối chiếu kết quả historical test, mỗi ô ghi `R² / MAE / RMSE`.

| Ứng viên | Overall | EPA | Wet |
|---|---|---|---|
| Random Forest 4 kênh | 0.3086 / 14.1681 / 21.8890 | 0.7618 / 1.9659 / 3.0171 | -0.1112 / 25.3145 / 29.8552 |
| `epa_selected_candidate` | 0.3542 / 13.9966 / 21.1554 | 0.8193 / 1.7751 / 2.6279 | -0.1046 / 25.3190 / 29.7673 |
| `joint_selected_candidate` | 0.5712 / 9.3676 / 17.2390 | 0.8126 / 1.8385 / 2.6766 | -0.0016 / 20.1199 / 28.3455 |

EPA-selected có selection R² `0.7284`, MAE `1.4804`, RMSE `2.2066`.
Simulation của EPA-selected: n=5.674, R² `0.0461`, MAE `20.4585`, RMSE `26.0870`.
Simulation của joint-selected: n=5.674, R² `0.3685`, MAE `13.3483`, RMSE `21.2256`.
Manifest joint còn ghi `exact_simulation_test_rows=5688`; không đồng nhất con số đó với n=5.674 của bảng metrics.
EPA-selected dùng lịch sử raw nhân quả cho EPA và cold start cho từng hàng simulation.
Joint-selected dùng lịch sử raw nhân quả cho các luồng, reset khi gap >24 giờ và không lấp gap.
Hai ứng viên không dùng lịch sử target hay đặc trưng site/sensor; joint không dùng gas hoặc PM ratio.
Cả hai dung nạp 2 bản ghi trùng nhiệt độ với tolerance `0.001`, và khớp 3.000 hàng EPA test.
Cả hai đạt hai điều kiện EPA nhưng vẫn trượt Overall/Wet; `quality_passed=false`, chưa publish, chưa native-verified.
EPA-selected ghi rõ `active_model_weights_updated=false`; không coi ứng viên này là M1 firmware đang chạy.
Random Forest 4 kênh cũng chưa publish, quality chưa đạt; tệp joblib có `162.305.601 byte`.
Các kỳ lịch sử đã được xem trước hoặc xem lặp lại; đây chưa phải nghiệm thu thực địa độc lập.

![M1 và các ứng viên calibrator](../figures/fig_handover_m1_and_calibrators.png)

## 4. Nhánh nghiên cứu M2, M3, V5

| Nhánh | Kiến trúc; tham số | Kết quả được ghi nhận | Giới hạn diễn giải |
|---|---|---|---|
| M2 | DilatedTCNBiGRUForecaster; 6.192 | R² 0.6546; MAE 24.1366; RMSE 37.7780 | Digest không cung cấp split/n tương đương holdout một trạm |
| M3 | MultiStationDeepAutoencoder; 4.224 | best val loss 0.00634444; baseline MSE mean 0.00095329, std 0.00156493 | Đây là reconstruction/baseline, chưa phải độ chính xác phân loại anomaly |
| V5 | HierarchicalCentralAI; 6.912 | train R² 0.5717; val R² 0.5135; MAE PM tổng thể 20.3446 | Metrics validation, không thay cho holdout một trạm |

M2 có 14 đặc trưng; R² +1h/+6h/+24h lần lượt `0.6546/0.5312/0.3854`.
Parity đầu ra dự báo M2 là `1.1920928955078125e-7`; ONNX chiếm `27.944 byte`.
M3 có 48 đặc trưng, latent dim 16; parity reconstruction và latent đều `2.384185791015625e-7`.
M3 có 1.641 fit frames, 8 nhãn trạm nhưng chỉ 4 chuỗi phân biệt; cổng chất lượng dữ liệu không đạt.
Nhóm `STATION_01/02/03/05/08` bị đánh dấu trùng và affine; chuỗi khác nhau chưa chứng minh nguồn cảm biến độc lập.
Sáu thành phần phổ đầu giải thích `0.9811330064379059` phương sai; chỉ số này không được dùng làm cổng độc lập.
V5 có 16 đặc trưng, epoch 17, reconstruction error `0.00102838`, val loss `0.03091419`.

| Horizon V5 | R² | MAE |
|---|---:|---:|
| +1h | 0.9264 | 7.5073 |
| +3h | 0.7464 | 13.6848 |
| +6h | 0.5322 | 20.7651 |
| +12h | 0.4709 | 22.9920 |
| +24h | 0.4003 | 24.4534 |

Parity V5: forecast `1.7881393432617188e-7`, reconstruction `2.384185791015625e-7`.
Không xếp hạng M2/M3/V5 với forecaster một trạm chỉ bằng các điểm trên vì phạm vi đánh giá khác nhau.

## 5. Kiểm thử tự động mới nhất trong digest

Pytest cập nhật lúc `2026-12-05`: `912 passed, 3 failed, 3 warnings` trong `142.20s` (mã thoát `1`), bổ sung 5 kiểm thử y tế cá nhân hóa và chế độ CLI `--mode health`.
Đúng ba ca thất bại thuộc các cổng chất lượng M1 ESP được giữ nguyên:

```text
tests/test_challenger_m1_r2_adversarial.py::TestEPACollocationEvaluation::test_out_of_time_epa_test_metrics
tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_collocation_r2_above_080
tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080
```

C++17 native chu kỳ 15 phút: `18/18`, gồm ST7789 LCD SPI và SHT40 I2C; mã thoát `0`.
Challenger M1 firmware: `APPROVE (All checks PASSED!)`; mã thoát `0`.
Chrome smoke (`tests/dashboard_browser_smoke.py` với Chrome `158.0.8127.108`): **PASS** tại viewport mobile `390x844`, `0` lỗi JavaScript, xác nhận thẻ `#cardPersonalizedHealth` hiển thị, đủ 5 chip hồ sơ và hiệu chỉnh ngưỡng sau khi bấm phản hồi triệu chứng.

### Bảng phản hồi mô hình y tế cá nhân hóa tại PM2.5 = 58,0 µg/m³ (`demo_ai_handover.py --mode health`)

| Hồ sơ / Trạng thái | Offset nhạy cảm | Ngưỡng PM2.5 riêng | Điểm rủi ro | Mức cảnh báo |
|---|---:|---:|---:|---|
| `healthy_adult` (người lớn khỏe mạnh) | `0.00` | `44.8 µg/m³` | `0.5941` | `HIGH` |
| `default_allergy` (dị ứng bụi mịn) | `+0.20` | `30.5 µg/m³` | `0.7977` | `CRITICAL` |
| `default_allergy` sau phản hồi `"severe"` ở `32 µg/m³` | `+0.56` | `27.5 µg/m³` | `0.8211` | `CRITICAL` |
| `asthma_runner` (hen suyễn + chạy bộ) | `+0.35` | `17.1 µg/m³` | `0.9589` | `CRITICAL` |

## 6. Giới hạn trung thực & Kế hoạch khắc phục sau Thứ 7

Thứ Bảy tương ứng là **05/12/2026**; các việc sau đây là kế hoạch từ **06/12/2026**, chưa phải kết quả đã làm.
- Thu thập đối chứng cảm biến mới cho EPA và RH cao; khóa tập nghiệm thu theo thời gian trước khi chọn mô hình.
- Điều tra chênh lệch Simulation/EPA/Wet và giới hạn V1; giữ nguyên ngưỡng, không xóa ba test đang đỏ.
- Hiệu chuẩn lại P10/P90 trên tập riêng, kiểm tra coverage độc lập theo horizon, mùa và mức PM2.5.
- Đo RAM, độ trễ và tải đồng thời trên Raspberry Pi 5; đo INT8 và năng lượng chu kỳ thực trên ESP32-S3.
- Làm sạch provenance M3, loại chuỗi trùng/affine, bổ sung dữ liệu cảm biến độc lập trước đánh giá nhiều trạm.
- Làm rõ 5.688/5.674 hàng simulation trong manifest joint và lưu log Chrome cùng phiên bản, thời gian kiểm tra.
- Chỉ xét phát hành ứng viên sau kiểm định chất lượng, parity, native và nghiệm thu mới; hiện chưa ứng viên calibrator nào đủ điều kiện.
Xem [hướng dẫn vận hành](03-huong-dan-chay-code-va-quy-trinh-mlops.md) để tái chạy có kiểm soát.
