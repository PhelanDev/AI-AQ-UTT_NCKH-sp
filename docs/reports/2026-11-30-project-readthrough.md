# Đối chiếu kiến trúc và hiện trạng dự án AQ

Ngày kiểm tra: 30/11/2026, múi giờ Asia/Saigon. Workspace thực tế: `D:\AQ`.
HEAD: `31c72fee908cc21a1d01162e148d05a5651f4cc6`, có nhiều thay đổi chưa commit từ trước lượt đọc này.

## 1. Kết luận và yêu cầu phải giữ

Dự án là hệ thống quan trắc chất lượng không khí có thiết bị ESP32-S3 và máy chủ Raspberry Pi. Hai bài toán khác nhau phải được phân biệt:

- **Hiệu chuẩn tại thời điểm đo:** M1/TinyML trên ESP điều chỉnh PM từ cảm biến; không dự báo tương lai.
- **Dự báo tương lai:** mô hình chuỗi thời gian trên Pi nhận lịch sử để dự báo PM2.5/AQI trong 24 giờ tới.

Yêu cầu triển lãm hiện tại là **một trạm vật lý `STATION_01`, mô hình dự báo chạy trên Pi**. Việc bỏ triển khai tám trạm không đồng nghĩa với bỏ mạng neural dự báo. Đổi luồng mặc định sang Holt trong lần sửa trước đã làm lệch yêu cầu này.

Code đang có đường neural cho một trạm, nhưng gateway mặc định không dùng đường đó. Chưa đủ căn cứ kết luận hệ thống đã hoàn thiện hoặc đạt chất lượng dự báo thực địa.

## 2. Phạm vi đọc và giới hạn

Kiểm kê ban đầu gồm **2.776 tệp, 817.216.218 byte**, không tính `.git`, thư mục cache, dependency và build đã loại trong bước kiểm kê. Đây là số tệp được kiểm kê, không phải số tệp được đọc thủ công từng dòng.

| Nhóm | Mức kiểm tra trong lượt đọc |
| --- | --- |
| Mã nghiệp vụ và kiểm thử, 134 tệp | Đọc thân mã thực thi: 14 Python trong `pi/`, dashboard HTML, 7 C++ trong `esp/src/`, 9 header, 9 test C++ và 12 header hỗ trợ; 29 Python và một BAT trong `mlops/scripts/`; 50 Python dưới `tests/`; hai Python dưới `mlops/data/`. Khi đọc Python, công cụ lược dòng chỉ chứa comment và docstring. |
| README, cấu hình và báo cáo Markdown hiện hành | Đọc và đối chiếu với source; không lấy tuyên bố trong báo cáo làm bằng chứng chạy thật. |
| 20 CSV dưới `mlops/data/` | Quét toàn bộ hàng để kiểm tra schema, ô thiếu, giá trị không hữu hạn và hàng lỗi. Hai tệp `multisensor_train_set.csv` và `multisensor_training_set.csv` trùng hoàn toàn về byte. |
| 21 tệp dưới `mlops/models/` | Parse metadata JSON, kiểm tra tensor của sáu checkpoint bằng `weights_only=True`, kiểm tra ba ONNX bằng ONNX checker và đọc chữ ký đầu vào/đầu ra. Không huấn luyện lại. |
| Tám script sinh tài liệu/hình | Hai script được đọc toàn bộ thân mã; sáu script còn lại được kiểm tra cấu trúc AST, lời gọi, helper trùng, đường dẫn đầu ra và các tuyên bố tĩnh. Không coi đây là đọc nguyên văn toàn bộ prose literal. |
| Bảy DOCX, một XLSX, ảnh và ZIP dữ liệu | Trích xuất nội dung DOCX/bảng để đối chiếu chủ đề và tuyên bố; đọc các dòng BOM; kiểm tra metadata ảnh; kiểm tra CRC và danh mục thành viên ZIP. Không kiểm tra trực quan toàn bộ trang DOCX/ảnh. |
| 226 tệp thí nghiệm trong `mlops/runs/` | Đọc script chẩn đoán riêng, các kết quả chính và log kiểm thử; so sánh snapshot với source hiện tại, nhận diện bản sao. Không coi model thử nghiệm là model đã triển khai. |
| 20 tệp kế hoạch và 638 tệp lịch sử điều phối | Lập chỉ mục và đối chiếu yêu cầu/lịch sử có liên quan; không đọc nguyên văn mọi tệp. Ba tệp kế hoạch/spec dưới `docs/superpowers/` cũng chỉ được kiểm tra theo cấu trúc và yêu cầu. |
| 1.644 tệp trong `external_refs/` | Xác định ranh giới dependency, đọc README/entrypoint/build liên quan của dự án tham khảo; không đọc toàn bộ thư viện bên thứ ba hoặc nghe 597 tệp OGG. |

Danh mục, mức kiểm tra, kết quả probe và kết quả test được lưu trong `2026-11-30-project-readthrough.json`. Không diễn giải việc parse hoặc băm một tệp thành đã hiểu toàn bộ nội dung tệp đó.

## 3. Luồng thực sự được nối mặc định

```text
Dual PMS7003 + SHT40
  -> firmware ESP32-S3: warm-up, burst, lọc, kiểm tra kênh
  -> JSON qua Wi-Fi / HTTP POST + ACK
  -> Pi: kiểm tra telemetry, thời gian và station_id
  -> SQLite: lưu mẫu theo thời điểm đo, chống trùng
  -> gom thành 24 khung giờ liên tiếp có mẫu
  -> SingleStationEngine: dự báo Holt + cảnh báo biến động theo thời gian
  -> REST API và dashboard Leaflet/Chart.js
```

- `pi/web_server.py:58` khởi tạo `SingleStationEngine` khi không truyền engine khác.
- Chu kỳ trạm là 900 giây. Dashboard thăm dò API mỗi 15 giây; đây không phải chu kỳ đo cảm biến.
- `pi/telemetry_store.py` lưu theo event time, hỗ trợ dữ liệu gửi bù và chống trùng. ACK xác nhận lưu dữ liệu; suy luận thất bại không được biến thành mất mẫu đo đã nhận.
- Gateway yêu cầu lịch sử giờ liên tiếp có dữ liệu; không tự điền các giờ trống. Các trạng thái chưa có dữ liệu, dữ liệu cũ, thiếu kênh, thiếu lịch sử và lỗi suy luận được tách ra.
- CSDL mặc định là `pi/data/telemetry.sqlite3`. Probe trong lượt đọc dùng SQLite trong bộ nhớ, không ghi vào CSDL triển khai.
- Các tên hàm có chữ MQTT trong firmware không chứng minh đang sử dụng MQTT. Transport đang nối là HTTP với ACK.
- Với một trạm, bản đồ vùng xung quanh là minh họa từ một điểm đo, không phải trường ô nhiễm đã đo trên cả khu vực. Luồng hiện tại ghi rõ không có dữ liệu gió.

## 4. Phân vai các thuật toán và model đang có

| Thành phần | Chạy ở đâu | Bài toán và kích thước thực tế | Tình trạng nối vào gateway mặc định |
| --- | --- | --- | --- |
| `StandardMLPLite` / M1 | ESP32-S3 | `8 -> 32 -> 16 -> 1`, 833 tham số; hiệu chuẩn PM hiện tại | Có engine và header, nhưng đường thu cảm biến thật thiếu kênh khí nên đi chế độ giảm cấp |
| `SingleStationEngine` | Python trên máy chạy gateway, dự kiến Pi | Holt giảm chấn từ lịch sử PM; Theil–Sen/MAD cho cảnh báo biến động | **Đang là mặc định**; không nạp checkpoint neural |
| `DilatedTCNBiGRUForecaster` / M2 | Pi | Tên lớp cũ; code/model thực tế là GRU một lớp, hidden 32, 14 đầu vào, 6.192 tham số; đầu ra `24 x 2` | Có model và đường thực thi khác, không phải mặc định HTTP gateway |
| `HierarchicalCentralAI` / V5 | Pi | GRU hidden 32, 16 đầu vào, hai đầu dự báo/tái tạo; 6.912 tham số | Có nhánh một trạm trong `CentralAIEngine`; chưa tương thích trực tiếp với đầu vào bốn kênh của gateway |
| `MultiStationDeepAutoencoder` / M3 | Pi, nhánh nghiên cứu | `48 -> 32 -> 16 -> 32 -> 48`, 4.224 tham số; cấu trúc tám trạm | Không cần cho triển lãm một trạm; không được tạo thêm trạm giả để đáp ứng shape |
| ResMLP 19k và các CatBoost/XGBoost/ensemble thử nghiệm | Pipeline nghiên cứu/host | Các phương án hiệu chuẩn PM, không tự biến thành dự báo tương lai | Không phải model dự báo đã triển khai |

M1 có **784 byte trọng số INT8**, nhưng còn bias, scaler và scale: tổng hằng số model là **1.056 byte**. Bias và activation vẫn là float32; gọi đây là toàn bộ phép tính INT8 là sai.

Các giá trị chất lượng M2/V5 trong metadata là kết quả lịch sử được báo cáo. ONNX đúng cấu trúc hoặc PyTorch/ONNX khớp số học không chứng minh chất lượng dự báo hiện tại trên trạm thật.

## 5. Các vấn đề đã xác nhận

### R1 — Luồng dự báo mặc định lệch yêu cầu neural trên Pi

`pi/single_station_engine.py:49` chọn tham số Holt theo sai số một bước trên các giờ đã quan sát; chỉ chuỗi PM được dùng để ngoại suy. Nhiệt độ, độ ẩm và PM10 được kiểm tra tính hợp lệ nhưng không làm covariate dự báo.

Probe đưa đủ 24 khung giờ, bốn kênh đo và khí để `null`: gateway trả `COMPLETED`, `method=damped_holt_single_station`, 24 điểm dự báo. Điều này xác nhận luồng đang chạy, không xác nhận độ chính xác 24 giờ. Khoảng dự báo P10/P90 đang để trống và ghi chưa có calibration.

### R2 — Không thể chỉ thay một dòng khởi tạo sang engine neural cũ

Tái hiện trực tiếp bằng:

```python
current = np.array([50., 70., 25., 65.], dtype=np.float32)
history = np.tile(current, (24, 1, 1))  # (24, 1, 4)
engine = CentralAIEngine()
engine.process_telemetry_frame(history, current, dt_s=3600.)
```

Nhánh `pi/central_engine.py:894–903` diễn giải vector bốn phần tử thành bốn trạm PM-only. Khi duyệt đến trạm thứ hai, `pi/central_engine.py:1006` truy cập `hist_24xN[:, i]` và phát sinh `IndexError: index 1 is out of bounds for axis 1 with size 1`.

Đây là lỗi hợp đồng đầu vào khi nối lại neural, không phải tuyên bố gateway Holt hiện tại luôn bị crash. Đầu vào sáu kênh tổng hợp chạy được một trạm/24 horizon, nhưng không chứng minh trạm thật đã cung cấp được hai kênh khí.

### R3 — AQI hiện tại, lịch sử, firmware và nhãn huấn luyện chưa thống nhất

- `pi/telemetry_store.py:136` gọi `calc_vn_aqi_pm25` không chỉ định chuẩn.
- Hàm ở `pi/data_pipeline.py:100–103` mặc định `standard="EPA"`.
- `pi/web_server.py:98–99` ghi AQI hiện tại bằng hàm vector hóa khác, còn lịch sử giữ giá trị theo hàm mặc định.
- Cùng mẫu **PM2.5 = 50**, probe nhận **AQI hiện tại = 100**, **AQI trong lịch sử = 136,5**.
- Ở **PM2.5 = 375**, nhánh `VN_QCVN` trong data pipeline cho **400**, trong khi bản đồ và hàm tạo nhãn dự báo cho **425**. Firmware có đoạn nội suy dải cao cùng hệ số với nhánh cho 400.

Đây là bất nhất nội bộ đã xác nhận bằng cùng đầu vào. Báo cáo này không thay thế việc đối chiếu một đặc tả AQI chính thức trước khi chốt công thức dùng chung, đơn vị và quy tắc làm tròn.

### R4 — Firmware thu cảm biến thật chưa đáp ứng đầu vào M1 tám đặc trưng

`esp/src/main_firmware.cpp:154–175` chỉ thu hai PMS7003 và SHT40. SenseAir S8 có parser nhưng chưa nối vào acquisition; SGP41 chưa có acquisition trên đường này. Hai kênh khí được giữ thiếu, không lấy số mock của host làm số đo thật.

`esp/src/power_scheduler.cpp:101` chỉ chạy TinyML khi đủ điều kiện; đường thiếu khí xuất PM giảm cấp với `raw_degraded`. Vì vậy tồn tại checkpoint M1 không có nghĩa trạm thật đang dùng M1 để bù PM. Đây là nhận xét về firmware, không phải kết luận các cảm biến đó có hay không có trên phần cứng của người dùng.

### R5 — Chất lượng hiệu chuẩn M1 vẫn chưa qua ngưỡng

Báo cáo native hiện có, gắn với header/checkpoint đang lưu:

| Tập đánh giá | R² | MAE PM2.5 |
| --- | --- | --- |
| Toàn bộ | 0,738837 | 7,090072 |
| EPA | 0,078731 | 3,875923 |
| Nồm ẩm | 0,524836 | 10,627246 |

Nguồn: `mlops/models/training_summary_report.json`, được đối chiếu với `mlops/runs/2026-11-30-threshold-push/active-native-verification.json`. Đây là bằng chứng đã lưu, không phải chạy lại phép đánh giá độ chính xác trong lượt đọc này.

Ba test thất bại trong log toàn bộ gần nhất đều kiểm tra bài toán M1:

1. `tests/test_challenger_m1_r2_adversarial.py::TestEPACollocationEvaluation::test_out_of_time_epa_test_metrics`.
2. `tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_collocation_r2_above_080`.
3. `tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080`.

Không được gọi đây là ba lỗi của mô hình dự báo trên Pi. Các thử nghiệm causal calibration từng đạt EPA R² khoảng 0,819 vẫn làm giảm chất lượng miền khác; chúng dự đoán PM hiệu chuẩn ở hiện tại và chưa được phát hành. Việc lặp lại thử nghiệm trên các giai đoạn test đã xem không tạo ra một bộ kiểm định thực địa độc lập mới.

### R6 — Tài liệu và kiểm thử chứa nhiều lớp lịch sử

- Tài liệu Full/19k/TCN-BiGRU-Attention/MQTT/4G/InfluxDB không mô tả đồng thời được code Lite/HTTP/SQLite hiện tại. Nhiều chỉ số và bảng nghiệm thu trong generator là chuỗi ghi cứng, không được lấy từ lần đo mới.
- Sơ đồ GPIO trong `Bao_Cao_Tong_Hop_Du_An_Va_GPIO_AirGradient_OpenAir.docx` khác `esp/include/board_pins.h`: ví dụ PMS1 dùng RX40/TX39 trong DOCX, còn source dùng RX17/TX18; I2C là 8/9 trong DOCX nhưng 4/5 trong source. Cần chốt đúng một pinout theo bo thực tế trước khi nạp firmware.
- `.vscode/settings.json` đang trỏ CMake sang dự án chatbot XiaoZhi bên trong `external_refs/`, còn firmware AQ dùng `esp/platformio.ini`. Đây có thể khiến IDE mở/build nhầm dự án.
- Một số test E2E cũ kiểm tra giá trị tự tạo, công thức hoặc metadata; một test dùng latency/RAM hằng số. Không xem chúng là benchmark trên Pi hay kiểm thử phần cứng liên thông.
- `pytest.ini` loại `tests/test_docx_report_verification.py` khỏi lượt chạy mặc định. Vì vậy số test đạt của suite mặc định không bao gồm kiểm định báo cáo đó.

## 6. Dữ liệu, nhịp đo và khả năng tái lập

- 20 CSV đã quét không có hàng sai số cột hoặc giá trị số không hữu hạn theo bộ quét. Một số nguồn có nhiều ô thiếu; điều này vẫn cần xử lý theo schema từng nguồn, không thể kết luận toàn bộ dữ liệu đã sạch.
- Dữ liệu hợp nhất M1 có phần mô phỏng/nhiễu, proxy khí và phần EPA. Không được gọi toàn bộ là mẫu đo độc lập của chính trạm triển lãm.
- Dữ liệu tám ID trạm trong nguồn Thanh Xuân chỉ có bốn chuỗi khác biệt; guard hiện tại chặn nguồn sao chép/biến đổi affine cho huấn luyện M3. Tọa độ khác nhau khi tải dữ liệu lưới không tự chứng minh có tám trạm vật lý đo độc lập.
- Firmware parser dùng PM atmospheric của PMS (`esp/src/sensor_drivers.cpp:32–43`), trong khi phần đối chuẩn PurpleAir sử dụng trường CF1. Đây là chênh miền đầu vào cần đánh giá, chưa phải bằng chứng hai miền có thể thay thế trực tiếp.
- `mlops/data/align_field_co_location.py` mặc định đòi tối thiểu 90 mẫu/giờ, còn telemetry hiện tại gửi 15 phút/lần. Không thể áp dụng nguyên mặc định đó để ghép dữ liệu của chế độ hiện tại.
- Metadata M2 có `metrics.r2` là R² +1h; `r2_24h` được tính gộp các bước của cửa sổ dự báo, không phải riêng điểm +24h. Cần ghi rõ cách tính khi báo cáo.
- Hai sidecar khoảng dự báo ghi rõ calibration fold từng được dùng chọn checkpoint; coverage calibration không phải coverage trên bộ test/field độc lập.
- `train_all_lite.py` kiểm tra M1 trước rồi mới đến các phần sau. M1 không qua gate có thể dừng cả pipeline; điều này không chứng minh model Pi lỗi hoặc cần đổi kiến trúc. `retrain_verified_models.py` có thể chọn riêng `m2 v5`.
- Hai lỗi tĩnh còn trong script Full cũ: `train_multisensor_resmlp.py` dùng `X_test_raw`/`X_epa_te` trước khi gán; `train_and_plot_multinoise.py:61` unpack bốn kết quả từ hàm trả năm. Chưa thực thi lại hai pipeline đó trong lượt đọc.

## 7. Kiểm chứng đã thực hiện

**Chạy mới trong lượt đọc:**

```powershell
python -B -m pytest -p no:cacheprovider -q tests/test_single_station_exhibition.py tests/test_gateway_event_contracts.py tests/test_web_server.py tests/test_central_runtime_contracts.py
```

Kết quả: **91 passed**, thời gian pytest in ra **10,70 giây**. Lượt chạy thật có thêm `--junitxml` trỏ vào thư mục tạm ngoài repo. Đây là 91 test có chọn lọc, không phải toàn bộ suite và không phải chạy trên Pi thật.

Probe bổ sung dùng dữ liệu tổng hợp, SQLite trong bộ nhớ và không mở dịch vụ lâu dài: xác nhận default engine, 24 horizon Holt, bất nhất AQI, lỗi đầu vào neural bốn kênh và trường hợp sáu kênh chạy được. Probe chỉ xác nhận hành vi phần mềm, không đo độ chính xác dự báo.

**Bằng chứng lịch sử đã đọc, không chạy lại ở lượt này:**

`mlops/runs/2026-11-30-threshold-push/full-pytest.xml` ghi **762 test: 759 đạt, 3 lỗi, 0 skip**, timestamp `2026-11-30T17:02:56.289209+07:00`. Ba lỗi được liệt kê ở R5. Không dùng con số lịch sử này để tuyên bố vừa chạy toàn bộ test.

Chưa nạp firmware, chưa chạy benchmark hoặc thu dữ liệu trên Pi/ESP thật. Các tệp binary host có sẵn không được xem là bằng chứng phần cứng.

## 8. Thứ tự xử lý phù hợp sau lượt đọc

1. Nối lại đường **neural dự báo một trạm trên Pi**, với schema feature rõ ràng giữa gateway, preprocessing, model và dữ liệu huấn luyện. Không đưa dữ liệu khí giả vào chỉ để đủ kích thước tensor.
2. Chốt cách xử lý kênh không có và pinout theo phần cứng thật. Nếu dùng model chỉ từ các kênh thực sự có, phải huấn luyện/đánh giá đúng tập feature đó; không chỉ cắt cột của model cũ.
3. Thống nhất AQI cho firmware, storage, API, bản đồ và nhãn huấn luyện; khóa bằng test cùng đầu vào qua các lớp.
4. Đánh giá forecast theo từng horizon trên cùng bộ holdout theo thời gian, so với persistence và Holt. Đo latency/RSS bằng công cụ hiện hành trên đúng Pi, ghi cấu hình và hash model.
5. Xử lý chất lượng hiệu chuẩn M1 như một bài toán riêng, chỉ phát hành khi qua đồng thời các miền cần giữ. Sau đó cập nhật các tài liệu dùng để trình bày theo phiên bản thật.

Lượt đọc này chỉ bổ sung báo cáo và bằng chứng đọc/kiểm tra. Không sửa source nghiệp vụ, không thay trọng số, không đổi ngưỡng test, không commit hoặc đẩy mã.
