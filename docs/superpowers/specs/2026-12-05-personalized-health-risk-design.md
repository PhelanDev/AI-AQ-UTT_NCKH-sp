# Đặc tả Thiết kế: Mô hình Cảnh báo Rủi ro Y tế Cá nhân hóa & Thẻ Cảnh báo Dashboard

- **Ngày**: 2026-12-05
- **Phạm vi**: Mô hình học máy `PersonalizedHealthRiskNet` (PyTorch + ONNX), hiệu chỉnh phản hồi triệu chứng theo từng người dùng (SQLite), REST API `/api/health/*`, thẻ cảnh báo cỡ lớn `#cardPersonalizedHealth`, cập nhật CLI demo và bộ tài liệu bàn giao (Markdown + PNG 300 DPI + DOCX).
- **Giới hạn lâm sàng (`clinical_scope`)**: `EPIDEMIOLOGICAL_GUIDELINE_PRIOR_NOT_CLINICAL_DIAGNOSIS` — hệ thống cung cấp cảnh báo dự phòng dựa trên ngưỡng dịch tễ (WHO AQG 2021, Quyết định 1459/QĐ-TCMT, hệ số thông khí US-EPA) kết hợp hiệu chỉnh cá nhân, không thay thế chẩn đoán bác sĩ.

## 1. Vector 14 Đặc trưng Đầu vào (`HEALTH_FEATURES`)
1. `pm25` (µg/m³): nồng độ bụi mịn hiện tại `[0, 1000]`.
2. `pm10` (µg/m³): nồng độ bụi thô hiện tại `[0, 2000]`.
3. `temp_c` (°C): nhiệt độ môi trường `[-20, 60]`.
4. `rh_percent` (%): độ ẩm tương đối `[0, 100]`.
5. `co2_ppm` (ppm): CO₂ trong không gian `[300, 10000]`.
6. `gas_proxy`: chỉ số khí VOC `[0, 1000]`.
7. `age_norm`: chuẩn hóa tuổi `clip(age_years / 100.0, 0.0, 1.0)`.
8. `has_pm25_allergy`: cờ dị ứng/kích ứng bụi mịn, viêm mũi dị ứng (`0` hoặc `1`).
9. `has_asthma_copd`: cờ hen suyễn hoặc COPD (`0` hoặc `1`).
10. `has_cardiovascular`: cờ bệnh tim mạch (`0` hoặc `1`).
11. `is_pregnant`: cờ thai phụ (`0` hoặc `1`).
12. `outdoor_hours_norm`: chuẩn hóa thời gian ở ngoài trời `clip(outdoor_hours / 12.0, 0.02, 1.0)`.
13. `activity_factor`: hệ số thông khí phổi (`rest=1.0`, `walk=1.8`, `run=3.2`).
14. `personal_sensitivity_offset`: độ lệch nhạy cảm cá nhân lưu bền vững `[-1.5, 2.0]` (mặc định `0.0`).

## 2. Phân tầng Rủi ro & Hard Safety Floors (`RISK_TIERS`)
- 4 lớp phân loại: `LOW` (0), `MODERATE` (1), `HIGH` (2), `CRITICAL` (3).
- **Liều hít vào hiệu dụng**: kết hợp `pm25`, `pm10`, thời gian tiếp xúc, `activity_factor`, nhiệt độ/độ ẩm cực trị, CO₂, VOC và tổng trọng số bệnh lý nền + `personal_sensitivity_offset`.
- **Hard Safety Floors (bất khả xâm phạm)**:
  - `pm25 >= 150.0` (hoặc `vn_aqi >= 200`): tối thiểu `CRITICAL`.
  - `pm25 >= 75.0`: tối thiểu `HIGH` nếu hồ sơ có bất kỳ nhóm nhạy cảm nào (`has_pm25_allergy`, `has_asthma_copd`, `has_cardiovascular`, `is_pregnant`, `age_years < 12` hoặc `age_years >= 65`).
  - `pm25 >= 55.0` và `co2_ppm >= 1500.0`: tối thiểu `MODERATE`.

## 3. Kiến trúc Mô hình & Huấn luyện
- **Mạng nơ-ron bảng (`PersonalizedHealthRiskNet`)**: `Linear(14, 32) -> ReLU -> Dropout(0.1) -> Linear(32, 16) -> ReLU -> Linear(16, 4)`.
- **Chia dữ liệu**: lấy chuỗi thời tiết/bụi mịn thực tế tại `mlops/data/hanoi_hourly_aqi_weather.csv` chia theo thứ tự thời gian `65% train / 15% val / 20% test` với khoảng cách `>= 48h` giữa các tập, ghép lưới hồ sơ y tế và ngữ cảnh vận động.
- **Đối chuẩn (Benchmark)**: so sánh `LogisticRegression`, `HistGradientBoostingClassifier` và `PersonalizedHealthRiskNet`; xuất `.pt`, `.onnx` (Opset 17, `onnx.checker` + sai số `< 1e-4`), và `_params.json` vào `mlops/models/personalized_health_risk.*`.

## 4. Hiệu chỉnh Trực tuyến theo Phản hồi Triệu chứng (`update_personal_sensitivity`)
- 3 mức phản hồi: `"none"` (`-0.06`), `"mild"` (`+0.12`), `"severe"` (`+0.28`), giới hạn trong `[-1.5, 2.0]`.
- Khi `symptom_level in ("mild", "severe")` và `pm25_at_report <= 35.0`, tăng thêm `+0.08` để dịch chuyển ngưỡng cảnh báo cá nhân xuống sớm hơn cho người đặc biệt nhạy cảm bụi mịn.
- `estimate_personal_pm25_threshold(profile)` trả về ngưỡng PM2.5 khuyến nghị riêng cho người dùng hiện tại (`<= 55.0` với hồ sơ thông thường, thấp hơn rõ rệt khi có bệnh nền hoặc offset dương).

## 5. Lưu trữ SQLite & REST API (`/api/health/*`)
- Bảng SQLite (tái sử dụng `TelemetryStore.connection`):
  - `health_profiles(profile_id PRIMARY KEY, display_name, age_years, has_pm25_allergy, has_asthma_copd, has_cardiovascular, is_pregnant, outdoor_hours, activity_level, personal_sensitivity_offset, updated_at)`
  - `symptom_feedback(id AUTOINCREMENT, profile_id, recorded_at, pm25_at_report, vn_aqi_at_report, symptom_level, symptom_notes, offset_before, offset_after)`
- 5 hồ sơ mẫu khởi tạo sẵn (`default_allergy` mặc định, `healthy_adult`, `asthma_runner`, `elderly_cardio`, `child_sensitive`).
- Endpoints trên `pi/web_server.py`:
  - `GET /api/health/profiles` | `POST /api/health/profiles` (kiểm tra `Origin` + `AQ_API_KEY` Bearer trên `POST`)
  - `GET /api/health/assess?profile_id=...` | `POST /api/health/assess`
  - `POST /api/health/feedback`
- **Fail-closed**: Khi trạng thái đo trạm là `NO_DATA` hoặc `STALE` (hoặc cảm biến lỗi), trả về `risk_tier = "UNAVAILABLE"` cùng cảnh báo rõ nguyên nhân; giữ `POST /api/telemetry` ACK `< 2048 B`.

## 6. Thẻ Cảnh báo Cỡ Lớn Dashboard (`#cardPersonalizedHealth`)
- Đặt toàn chiều rộng (`grid-column: 1 / -1`) ngay dưới `.telemetry-grid` và trên `.analytics-workspace` trong `pi/web/index.html`.
- Bố cục 2 cột desktop (xếp dọc trên mobile `<= 960px`, không tràn ngang ở `390x844`):
  - **Cột trái (Cảnh báo trực diện)**: huy hiệu mức rủi ro cỡ lớn (`LOW / MODERATE / HIGH / CRITICAL / UNAVAILABLE`), xác suất rủi ro cao + ngưỡng PM2.5 riêng của hồ sơ, thanh 4 mức xác suất, danh sách khuyến nghị cụ thể cho từng người, khung giờ an toàn/tránh ra ngoài 24h, tuyên bố miễn trừ y tế, và 3 nút phản hồi triệu chứng nhanh (`Không triệu chứng`, `Kích ứng nhẹ`, `Khó thở / Nặng`).
  - **Cột phải (Hồ sơ & Ngữ cảnh tiếp xúc)**: 5 chip chọn nhanh hồ sơ, tuổi, công tắc bệnh nền (dị ứng bụi mịn, hen suyễn/COPD, tim mạch, thai kỳ), thanh trượt giờ ngoài trời (`0.25–12.0h`), chọn mức vận động (`Nghỉ ngơi / Đi bộ / Chạy bộ`) và nút lưu hồ sơ.
