# Bàn giao AI cho hệ thống AQ

Ngày chốt tài liệu: 03/12/2026.
Đề tài: Nghiên cứu và phát triển hệ thống giám sát chất lượng không khí thông minh tích hợp AI và IoT.
Phạm vi bàn giao: mô hình, chương trình demo, bằng chứng kiểm thử và giới hạn triển khai.
Người nhận nhiệm vụ báo cáo: Chất.

## Phiếu Tóm tắt Báo cáo Thứ 7

**Nhiệm vụ:** Nghiên cứu mô hình học máy dùng mô hình gì, code chạy chương trình ra sao?

| Nội dung cần báo cáo | Kết luận bàn giao |
|---|---|
| Hiệu chuẩn PM2.5 tại biên | M1 `StandardMLPLite`, mạng `8->32->16->1`, INT8 đối xứng |
| Dự báo PM2.5 trong 24 giờ | `SingleStationForecasterNet`, GRU dư 1 tầng, 4.920 tham số |
| Dị thường mặc định 1 trạm | Xu hướng Theil-Sen và độ lệch MAD |
| Phân loại và khuyến nghị | VN-AQI từ PM2.5 và `pi/air_quality_advisory.py` |
| Cảnh báo y tế cá nhân hóa | `PersonalizedHealthRiskNet` (`14->32->16->4`, ONNX) + hiệu chỉnh phản hồi SQLite + thẻ `#cardPersonalizedHealth` |
| Nhánh nghiên cứu | M2, M3, V5 và `RobustResMLP` |
| Thí nghiệm hiệu chuẩn | RF, ExtraTrees, HGB và các cấu hình có lịch sử nhân quả |
| Cách chạy minh họa | Dùng lệnh demo bên dưới từ thư mục gốc repo |

M1 nằm trong luồng mặc định nhưng chưa đạt cổng chất lượng để tuyên bố nghiệm thu.
Mô hình dự báo mặc định là GRU một trạm, tách biệt với M2 nghiên cứu.
M3 chưa chứng minh được tính độc lập của dữ liệu 8 trạm.
Các kết quả tốc độ được ghi nhận trên CPU máy chạy demo.
Chưa đo trực tiếp trên ESP32-S3 và Raspberry Pi 5 tại thực địa.

## Chạy chương trình minh họa

Chạy tại `D:\AQ` trong môi trường đã cài các phụ thuộc của dự án:

```powershell
python mlops/scripts/demo_ai_handover.py --mode full
```

Tài liệu này dùng kết quả demo đã tổng hợp, không phải một lần chạy mới.
Demo gồm hiệu chuẩn biên, dự báo, dị thường và khuyến nghị.
Nhánh biên của demo dùng checkpoint PyTorch float cùng cổng V1.
Kết quả đó không phải phép đo kernel INT8 trên thiết bị ESP.

| Tình huống demo | Kết quả đã ghi nhận |
|---|---|
| PM2.5 thô 35,5; điều kiện bình thường | PM2.5 sau hiệu chỉnh 32,5463; `tinyml` |
| PM2.5 thô 100; độ ẩm 92% | PM2.5 sau hiệu chỉnh 39,7291; `tinyml` |
| Gas raw 30.000, vượt miền 0 đến 1.089 | Giữ PM2.5 40,5; `raw_degraded` |
| Dự báo +1 giờ | PM2.5 56,5869; VN-AQI 111 |
| Dự báo +24 giờ | PM2.5 51,1914; VN-AQI 102 |
| Dị thường bình thường / đột biến | Điểm 3,4432 / 12,0678; ngưỡng 6,0 |
| Khuyến nghị mẫu | VN-AQI hiện tại 120; đỉnh 130 sau 19 giờ |

Đơn vị PM2.5 trong các bảng là µg/m³.
SGP41 raw ticks không được diễn giải thành VOC Index.

## Đối chiếu 6 mục tiêu và phần việc AI

Digest không chứa nguyên văn bảng phân công 6 mục tiêu.
Bảng dưới là ánh xạ kỹ thuật 1-1 theo sáu nhóm công việc của đề tài.
Không dùng các nhãn này như trích dẫn nguyên văn bảng phân công.
Cột REST nêu dữ liệu cần đối chiếu, không xác nhận URL hoặc phương thức HTTP.

| Mục tiêu đối chiếu | Module AI | Code hoặc định danh đã biết | REST API cần đối chiếu | Test hoặc bằng chứng | Tài liệu |
|---|---|---|---|---|---|
| 1. Thu nhận và chuẩn hóa thông số | Chuẩn hóa 4 kênh vật lý, cổng miền đầu vào M1 | `StandardMLPLite`; `model_data.h` | Số đo, trạng thái cảm biến, chế độ hiệu chỉnh; route chưa có trong digest | Bộ C++17 native 18/18, gồm SHT40 | [01](01-tong-quan-va-lua-chon-mo-hinh-ai.md) |
| 2. Hiệu chuẩn PM2.5 tại biên | M1 INT8 | `standard_mlp_lite.pt`; `model_data.h` | PM thô, PM hiệu chỉnh, `raw_degraded`; route chưa xác nhận | Challenger M1 `APPROVE`; 3 test cổng M1 còn fail | [02](02-dac-ta-chi-tiet-cac-mo-hinh-ai.md) |
| 3. Dự báo chất lượng không khí | GRU dư một trạm | `SingleStationForecasterNet`; `single_station_forecaster.onnx` | Dự báo 24h và P10/P50/P90; route chưa xác nhận | Holdout 2.254 cửa sổ; parity ONNX | [02](02-dac-ta-chi-tiet-cac-mo-hinh-ai.md) |
| 4. Phát hiện dữ liệu bất thường | Theil-Sen/MAD; M3 nghiên cứu | `MultiStationDeepAutoencoder`; `central_autoencoder.onnx` | `is_anomaly`, điểm và ngưỡng; route chưa xác nhận | Demo normal/spike; kiểm tra dữ liệu M3 không đạt | [02](02-dac-ta-chi-tiet-cac-mo-hinh-ai.md) |
| 5. Hiển thị, phân loại và khuyến nghị | VN-AQI, cảnh báo chung và AI y tế cá nhân hóa | `pi/air_quality_advisory.py`; `pi/personalized_health.py`; `PersonalizedHealthRiskNet` | `GET /api/advisory`; `GET/POST /api/health/profiles`, `/api/health/assess`, `/api/health/feedback` | Demo khuyến nghị và y tế cá nhân; Chrome `158.0.8127.108` `PASS` | [03](03-huong-dan-chay-code-va-quy-trinh-mlops.md) |
| 6. Kiểm chứng và bàn giao | Demo tổng hợp, hash, đánh giá theo miền | `mlops/scripts/demo_ai_handover.py`; hai tệp test M1 bên dưới | Đối chiếu payload với artifact; route chưa xác nhận | `912 passed, 3 failed`; bảng SHA-256 | [04](04-ket-qua-thuc-nghiem-danh-gia-va-gioi-han.md) |

Digest không cung cấp đường dẫn nguồn cho mọi lớp hoặc tên từng test dự báo.
Tên lớp và tên artifact trong bảng là điểm tra cứu, không phải đường dẫn nguồn suy đoán.

## Bằng chứng kiểm thử đã có

Nguồn số liệu là `handover_facts_digest.json`, được người giao việc chỉ định.
Mốc thu thập test: `2026-12-03T22:19:00.1077428+07:00`.

| Hạng mục | Kết quả | Cách diễn giải |
|---|---|---|
| Python (cập nhật 05/12/2026) | `912 passed, 3 failed, 3 warnings`, 142,20 giây | Đã gồm 5 test y tế cá nhân và mode `--mode health`; giữ nguyên 3 ca cổng chất lượng M1 |
| C++17 native | `18/18` | Kiểm tra native trên máy chạy test |
| Challenger firmware M1 | `APPROVE`, exit code 0 | Đạt kiểm tra triển khai; không thay cho chất lượng dữ liệu |
| Chrome smoke (cập nhật 05/12/2026) | `PASS` (Chrome `158.0.8127.108`, viewport `390x844`, 0 lỗi JS) | Xác nhận `#cardPersonalizedHealth`, chip hồ sơ và nút phản hồi triệu chứng hoạt động |

Ba test cổng chất lượng M1 được giữ nguyên, không hạ ngưỡng để làm xanh suite:

```text
tests/test_challenger_m1_r2_adversarial.py::TestEPACollocationEvaluation::test_out_of_time_epa_test_metrics
tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_collocation_r2_above_080
tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080
```

M1 có R² overall 0,73884, EPA 0,07873 và mùa ẩm 0,52484.
Cổng overall và mùa ẩm yêu cầu 0,80; các điều kiện EPA cũng chưa đạt.
Coverage P10/P90 trên test độc lập là 69,49%, thấp hơn 80% danh định.
M3 có 8 nhãn trạm nhưng chỉ 4 chuỗi phân biệt trong các frame dùng fit.

## Tài liệu chi tiết

1. [01. Tổng quan và lựa chọn mô hình AI](01-tong-quan-va-lua-chon-mo-hinh-ai.md)
2. [02. Đặc tả chi tiết các mô hình AI](02-dac-ta-chi-tiet-cac-mo-hinh-ai.md)
3. [03. Hướng dẫn chạy code và quy trình MLOps](03-huong-dan-chay-code-va-quy-trinh-mlops.md)
4. [04. Kết quả thực nghiệm, đánh giá và giới hạn](04-ket-qua-thuc-nghiem-danh-gia-va-gioi-han.md)

Bộ tài liệu bàn giao gồm README và bốn tài liệu chi tiết 01–04.

## Hình và báo cáo

- [Sơ đồ hệ sinh thái AI](../figures/fig_handover_ai_ecosystem_map.png)
- [Ma trận lựa chọn mô hình](../figures/fig_handover_model_selection_matrix.png)
- [Dự báo theo chân trời](../figures/fig_handover_forecast_horizons.png)
- [M1 và các calibrator](../figures/fig_handover_m1_and_calibrators.png)
- [Mô hình y tế cá nhân hóa và hiệu chỉnh ngưỡng](../figures/fig_handover_personalized_health.png)
- [Báo cáo Word bàn giao AI](../reports/Tai_Lieu_Ban_Giao_Mo_Hinh_AI_AQ_2026-12-03.docx)

## Điều kiện sử dụng kết quả

Active chỉ trạng thái luồng mặc định, không đồng nghĩa đã đạt mọi cổng nghiệm thu.
Research và Experimental chưa được coi là bản thay thế mô hình đang dùng.
Không suy từ parity số học sang độ chính xác ngoài thực địa.
Không suy từ kiểm thử native sang RAM, độ trễ hoặc điện năng trên thiết bị đích.
Không tuyên bố hệ thống đã đo đủ CO₂ và VOC tại `STATION_01`.
Không dùng điểm dị thường một trạm như xác suất hoặc kết luận nguyên nhân vật lý.
