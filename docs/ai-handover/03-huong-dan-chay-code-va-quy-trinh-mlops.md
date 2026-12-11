# 03. Hướng dẫn chạy code và quy trình MLOps

Mốc bàn giao: 03/12/2026. Chạy lệnh từ `D:\AQ` bằng Windows PowerShell.
Số liệu dưới đây lấy từ `handover_facts_digest.json`; các lệnh là hướng dẫn tái chạy, chưa được chạy trong lần biên soạn này.

## 1. Code chạy chương trình ra sao?

ESP32-S3 thực hiện chu kỳ đo 15 phút, hiệu chỉnh tại biên rồi gửi dữ liệu lên Gateway.
Gateway lưu bản tin, cập nhật trạng thái suy luận và cung cấp dữ liệu cho Web UI qua REST API.
Dự báo một trạm và cảnh báo theo thời gian là luồng bàn giao chính; các nhánh nhiều trạm cần đọc giới hạn riêng.

```text
ESP32-S3: chu kỳ 15 phút, đo và hiệu chỉnh
  -> POST /api/telemetry; ACK phải < 2.048 byte (2048 byte)
  -> telemetry_store.py -> SQLite
  -> SingleStationEngine
  -> air_quality_advisory.py
  -> REST API -> Web UI
```

Giới hạn ACK áp dụng cho phản hồi nhận telemetry, không phải kích thước phản hồi dự báo.
Chu kỳ gửi 15 phút không đồng nghĩa mô hình tạo một bước dự báo mỗi 15 phút: đầu ra có 24 bước theo giờ.

| Vùng mã | Vai trò khi chạy | Điểm cần kiểm tra khi bàn giao |
|---|---|---|
| `esp/` | Firmware ESP32-S3, cảm biến, TinyML, truyền tin | Miền đầu vào, chế độ suy giảm, ACK và chu kỳ 15 phút |
| `pi/` | Gateway, SQLite, engine, advisory, REST và Web UI | Dữ liệu vào, lịch sử, trạng thái engine và phản hồi API |
| `mlops/scripts/` | Demo, huấn luyện, thí nghiệm, kiểm định artifact | Phân biệt kiểm tra chỉ đọc với lệnh có thể ghi artifact |
| `tests/` | Kiểm thử Python và C++ native | Giữ nguyên cổng chất lượng; đọc đúng nguyên nhân thất bại |

`telemetry_store.py` là điểm lưu SQLite; `SingleStationEngine` là điểm điều phối suy luận một trạm.
`air_quality_advisory.py` chuyển trạng thái hiện tại và dự báo thành khuyến nghị.
Digest không cung cấp toàn bộ đường dẫn con, schema HTTP hay tên tệp C++ nên tài liệu không tự điền các chi tiết đó.

## 2. Tạo môi trường Python 3.12

```powershell
Set-Location D:\AQ
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install -r requirements.txt
python -m pip install -r mlops/requirements-experiments.txt
```

`python --version` cần trả về Python 3.12.x; digest không ghi phiên bản vá cụ thể.
Nếu chính sách PowerShell chặn kích hoạt, gọi trực tiếp `.\.venv\Scripts\python.exe` thay cho `python`.
Giữ riêng môi trường thí nghiệm; không suy diễn phiên bản thư viện hiện cài từ kết quả cũ.
Thí nghiệm calibrator đã ghi nhận scikit-learn `1.9.1` và NumPy `2.5.4`.

## 3. Demo bàn giao bằng một lệnh

```powershell
python mlops/scripts/demo_ai_handover.py --mode full
```

Có thể chạy từng phần hoặc xuất báo cáo JSON ra thư mục tạm:

```powershell
python mlops/scripts/demo_ai_handover.py --mode edge
python mlops/scripts/demo_ai_handover.py --mode forecast
python mlops/scripts/demo_ai_handover.py --mode anomaly
python mlops/scripts/demo_ai_handover.py --mode health
python mlops/scripts/demo_ai_handover.py --mode summary
python mlops/scripts/demo_ai_handover.py --mode full --json-out "$env:TEMP\ai-handover-demo.json"
```

Các bảng sau là trích số liệu thật của `demo_handover_run`, đã làm tròn để đọc; không phải nguyên văn stdout.
Thời gian suy luận thay đổi theo máy và lần chạy, không dùng làm tiêu chí phải khớp tuyệt đối.

| Tình huống edge | PM2.5 raw | PM2.5 hiệu chỉnh | Hệ số c | Chế độ |
|---|---:|---:|---:|---|
| Khô bình thường | 35.5000 | 32.5463 | 0.257352 | `tinyml` |
| Nồm ẩm, RH 92% | 100.0000 | 39.7291 | 0.250000 | `tinyml` |
| SGP41 raw tick 30000 | 40.5000 | 40.5000 | null | `raw_degraded` |

Trường hợp cuối vi phạm `x[7]=30000` ngoài `[0, 1089]` và giữ PM raw.
Demo edge dùng checkpoint PyTorch float cùng cổng V1, không đo INT8 trên ESP.

| Horizon | PM2.5 dự báo | P10 | P90 | VN-AQI |
|---|---:|---:|---:|---:|
| +1h | 56.5869 | 52.9852 | 62.5297 | 111 |
| +3h | 58.0620 | 47.2555 | 71.6664 | 113 |
| +6h | 57.4453 | 44.0449 | 77.2528 | 112 |
| +12h | 41.3825 | 28.6851 | 65.4330 | 83 |
| +24h | 51.1914 | 35.6812 | 74.7297 | 102 |

CPU máy host: PyTorch `4.4561 ms`, ONNX `0.4451 ms`; sai khác cực đại `2.664327621459961e-5`.
Đây là lượt demo trên cửa sổ Hà Nội, chưa phải benchmark Raspberry Pi 5.

| Ca anomaly | `is_anomaly` | Điểm | Ngưỡng |
|---|---|---:|---:|
| normal | false | 3.443154 | 6.0 |
| spike | true | 12.067783 | 6.0 |

Phương pháp là `theil_sen_trend_mad`; PM2.5 kỳ vọng ở hai ca là `105.9525`.
`cause_status=UNDETERMINED_SINGLE_STATION`: không kết luận nguồn gây ô nhiễm từ một trạm.
`confidence_kind=uncalibrated_temporal_rule_score`: điểm quy tắc chưa phải xác suất đã hiệu chuẩn.
Advisory demo: VN-AQI hiện tại 120, đỉnh 24 giờ là 130 sau 19 giờ; `alert_level=advisory`.
Khuyến nghị mẫu là giảm thời gian, cường độ vận động ngoài trời và tránh khu vực nhiều bụi.

## 4. Khởi động Gateway và Web UI

Mở cửa sổ PowerShell thứ nhất, kích hoạt môi trường rồi chạy:

```powershell
Set-Location D:\AQ
python -m pi.web_server 8080
```

Dùng trình duyệt mở `http://localhost:8080`; giữ tiến trình Gateway chạy trong lúc thử API.
Cửa sổ PowerShell thứ hai dùng để gửi bản tin và đọc kết quả.
Digest không chứa schema telemetry; ví dụ dưới nhận nguyên JSON do firmware xuất, tránh bịa tên trường.
Dán một bản tin telemetry hợp lệ vào lời nhắc, không dán log bao quanh bản tin.

```powershell
$base = 'http://localhost:8080'
$payload = Read-Host 'Dan mot JSON telemetry hop le do firmware xuat'
$null = $payload | ConvertFrom-Json -ErrorAction Stop
$ack = Invoke-RestMethod -Uri "$base/api/telemetry" -Method Post `
  -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
$ack | ConvertTo-Json -Depth 10
Invoke-RestMethod "$base/api/status" | ConvertTo-Json -Depth 10
Invoke-RestMethod "$base/api/forecast" | ConvertTo-Json -Depth 20
Invoke-RestMethod "$base/api/advisory" | ConvertTo-Json -Depth 20
```

Không dùng độ dài JSON tái tuần tự hóa của `$ack` để khẳng định giới hạn byte ACK trên đường truyền.
Phải kiểm tra độ dài body HTTP thực tế khi nghiệm thu giới hạn `< 2048 byte`.

| Endpoint | Vai trò trong luồng bàn giao |
|---|---|
| `/api/status` | Đọc tình trạng Gateway và engine |
| `/api/telemetry` | Nhận bản tin; phục vụ truy cập telemetry theo hợp đồng triển khai |
| `/api/forecast` | Đọc dự báo và dải P10/P90 khi dữ liệu đủ |
| `/api/map` | Dữ liệu phục vụ lớp bản đồ Web UI |
| `/api/advisory` | Đọc khuyến nghị tổng hợp từ trạng thái và dự báo |
| `/api/health/profiles` | `GET`/`POST` danh sách và lưu hồ sơ y tế, ngữ cảnh vận động vào SQLite |
| `/api/health/assess` | `GET`/`POST` đánh giá rủi ro 4 bậc và ngưỡng PM2.5 riêng (`UNAVAILABLE` nếu thiếu/cũ dữ liệu) |
| `/api/health/feedback` | `POST` ghi nhận triệu chứng thực tế để hiệu chỉnh `personal_sensitivity_offset` |

Một bản tin mới không tự bảo đảm đã đủ cửa sổ lịch sử để tạo dự báo.
Nếu phản hồi thiếu dự báo, kiểm tra trạng thái engine, lịch sử SQLite và hợp đồng payload trước.
Digest không xác nhận đường dẫn SQLite, cơ chế xác thực hay tham số truy vấn; không coi ví dụ là đặc tả API đầy đủ.

## 5. Kiểm định toàn vẹn artifact

Lệnh sau là hướng dẫn vận hành; không chạy trong lần biên soạn tài liệu này:

```powershell
python mlops/scripts/artifact_release.py --all-models --report "$env:TEMP\verify.json"
```

Đọc báo cáo và mã thoát; kiểm tra toàn vẹn không thay thế đánh giá chất lượng hay nghiệm thu thực địa.
Mốc SHA-256 của forecaster một trạm để đối chiếu với báo cáo:

```text
checkpoint: 89413a19e7185c338054e3bc00ef542ee93b7d1673413fe8e76860d594fbad6f
onnx:       ed59ca245d70167f4a240c86840c34449ec5ed2e8c1f8c07290e61bc51fe309e
normalizer: 047e695f3d7987bc02ab775cb2bc6804515b6a3075feda2373fa5160399c5cbe
```

## 6. Huấn luyện và thí nghiệm

Các script có thể ghi mô hình, metadata hoặc báo cáo; chỉ chạy trong vùng thí nghiệm được phép.
Không ghi đè artifact được bảo vệ. Digest chưa cung cấp cờ chọn đầu ra hay cấu hình CLI đầy đủ.
Bắt đầu bằng lệnh trợ giúp, rồi truyền cấu hình và đường dẫn đầu ra theo hợp đồng của từng script:

```powershell
python mlops/scripts/train_single_station_forecaster.py --help
python mlops/scripts/train_all_lite.py --help
python mlops/scripts/retrain_verified_models.py --help
python mlops/scripts/compare_physical_calibrators.py --help
python mlops/scripts/evaluate_causal_calibrator.py --help
```

`train_single_station_forecaster.py` phục vụ dự báo một trạm; `train_all_lite.py` phục vụ nhánh lite.
`retrain_verified_models.py` là điểm vào tái huấn luyện; không mặc định kết quả mới đủ điều kiện phát hành.
Hai script calibrator phục vụ so sánh vật lý và đánh giá lịch sử nhân quả; kết quả hiện vẫn là thí nghiệm Python/Pi.
Giữ tách train/validation/calibration/test; không chọn ứng viên bằng cách liên tục tối ưu trên test đã mở.

## 7. C++17 native và pytest

Digest không có tên tệp nguồn C++, include path hay lệnh liên kết đã dùng.
Mẫu sau biên dịch một bộ test native khi người vận hành cung cấp đúng nguồn và include; không giả định mọi tệp C++ là một chương trình độc lập.

```powershell
$cppSource = Read-Host 'Duong dan tep test C++ native co ham main'
$cppInclude = Read-Host 'Thu muc include dung cho bo test'
$exe = Join-Path $env:TEMP 'aq-native-handover.exe'
g++ -std=c++17 -O2 "-I$cppInclude" "$cppSource" -o "$exe"
if ($LASTEXITCODE -ne 0) { throw 'Bien dich C++ that bai' }
& $exe
if ($LASTEXITCODE -ne 0) { throw 'Test C++ that bai' }
python -m pytest
```

Bổ sung nguồn liên kết hoặc include khác nếu bộ test yêu cầu; không xuất binary vào artifact được bảo vệ.
Kết quả đã xác minh lúc `2026-12-03T22:19:00.1077428+07:00`: `906 passed, 3 failed, 3 warnings` trong `106.37s`.
Pytest có mã thoát `1`; ba ca lỗi thuộc cổng chất lượng M1 và phải được giữ nguyên.
C++ chu kỳ 15 phút đạt `18/18`, mã thoát `0`; Challenger M1 có verdict `APPROVE`, mã thoát `0`.
Đọc [kết quả và giới hạn](04-ket-qua-thuc-nghiem-danh-gia-va-gioi-han.md) trước khi kết luận đủ điều kiện triển khai.
