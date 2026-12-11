# Tổng quan và lựa chọn mô hình AI

Ngày chốt: 03/12/2026. [Về trang chủ](README.md).
Số liệu đánh giá lấy từ `handover_facts_digest.json`.
Cấu hình phần cứng và trạng thái lắp đặt theo thông tin giao việc.
Các phương án chưa có phép đo trong digest được so sánh định tính.

## Bài toán và hai tầng triển khai

Hệ thống cần thu nhận số đo, hiệu chuẩn PM2.5, dự báo và phát hiện bất thường.
Kết quả được chuyển thành phân loại VN-AQI và khuyến nghị tiếng Việt.
Hai tầng có ngân sách bộ nhớ và trách nhiệm xử lý khác nhau.

| Tầng | Nền tảng | Phần việc AI | Ràng buộc |
|---|---|---|---|
| Biên | ESP32-S3 WROOM-1, 512 KB SRAM | Hiệu chuẩn M1, kiểm tra miền đầu vào | 0-heap trong inference kernel |
| Gateway | Raspberry Pi 5 | Dự báo GRU, dị thường, khuyến nghị | Lưu SQLite, phục vụ HTTP và giao diện Leaflet |

0-heap là yêu cầu của kernel suy luận, không phải tuyên bố toàn bộ firmware không cấp phát heap.
1.056 B là hằng số mô hình M1 trong C++, không phải tổng RAM chương trình.
Kích thước ONNX là dung lượng tệp, không đại diện cho RAM runtime.
Chưa có phép đo trực tiếp trên ESP32-S3 hoặc Pi 5 tại thực địa.
Độ trễ CPU host chỉ giúp kiểm tra khả năng chạy trong môi trường demo.

![Sơ đồ hệ sinh thái AI](../figures/fig_handover_ai_ecosystem_map.png)

Luồng chức năng: cảm biến → kiểm tra miền → hiệu chuẩn → gateway → dự báo và dị thường → khuyến nghị.
SQLite lưu dữ liệu phục vụ lịch sử; HTTP đưa kết quả đến giao diện Leaflet.
Digest không chứa route REST, phương thức HTTP hoặc schema SQLite đầy đủ.
Không suy đoán các chi tiết đó từ tên mô hình.

## Sáu thông số mục tiêu và cảm biến thực tế

| Thông số mục tiêu | Cảm biến theo cấu hình giao việc | Trạng thái `STATION_01` |
|---|---|---|
| PM2.5 | 2 × PMS7003 | Đang lắp; có hai số đo để đối chiếu |
| PM10 | PMS7003 | Đang lắp |
| CO₂ | SenseAir S8 | Driver tùy chọn; chưa xác nhận đang lắp |
| VOC | SGP41 | Driver tùy chọn; chưa xác nhận đang lắp |
| Nhiệt độ | SHT40 | Đang lắp |
| Độ ẩm tương đối | SHT40 | Đang lắp |

Hai PMS7003 không tạo thành hai trạm độc lập.
GRU mặc định dùng PM2.5, PM10, nhiệt độ và độ ẩm.
CO₂ và VOC không thuộc bốn kênh vật lý của GRU này.
SGP41 raw ticks khác VOC Index đã xử lý.
M1 chỉ chấp nhận đặc trưng gas trong miền huấn luyện từ 0 đến 1.089.
Raw ticks vượt 1.089 phải đi nhánh `raw_degraded`, giữ PM thô.
Không thay raw ticks bằng VOC Index để né cổng miền mà chưa tái xác nhận mô hình.

## Bài toán 1: hiệu chuẩn PM2.5 tại biên

Mục tiêu là hiệu chỉnh ảnh hưởng cảm biến và điều kiện môi trường với chi phí nhỏ.
Mô hình phải có đường suy luận C++ kiểm chứng được và trạng thái suy giảm rõ ràng.

| Phương án | Điểm phù hợp | Hạn chế và quyết định |
|---|---|---|
| Linear / Polynomial | Nhẹ, dễ triển khai và giải thích | Khả năng biểu diễn hạn chế; digest không có benchmark riêng |
| Decision Tree | Quy tắc phân nhánh trực tiếp | Cần kiểm soát kích thước và sai khác miền; chưa có số đo riêng |
| RF / CatBoost | Học phi tuyến trên dữ liệu bảng | RF thí nghiệm 162,31 MB, không phù hợp nhúng ESP; CatBoost chưa có benchmark nhúng |
| `StandardMLPLite` INT8 | 833 tham số, 1.056 B hằng số C++ | Chọn cho luồng biên; chưa đạt cổng chất lượng |
| `RobustResMLP` 19k | 19.297 tham số, tăng dung lượng mạng | Nhánh nghiên cứu; checkpoint 80.985 B, chưa có chứng cứ tốt hơn trên thiết bị |

M1 dùng kiến trúc `8->32->16->1` và lượng tử hóa INT8 đối xứng.
Chọn M1 dựa trên khả năng triển khai nhỏ gọn và parity đã có.
Lựa chọn đó không khẳng định M1 đạt mục tiêu R² 0,80.

| Miền M1 | Số mẫu test | R² | MAE |
|---|---:|---:|---:|
| Overall | 8.674 | 0,73884 | 7,09007 |
| Simulation | 5.674 | 0,63827 | 8,78948 |
| EPA | 3.000 | 0,07873 | 3,87592 |
| Mùa ẩm | 2.558 | 0,52484 | 10,62725 |

Mùa ẩm là một lát cắt dữ liệu, không cộng thêm vào overall.
Ngay phép đánh giá `gate_capacity_bound` có R² overall 0,77957, vẫn dưới 0,80.
Các thí nghiệm RF cải thiện EPA nhưng chưa giải quyết đồng thời overall và mùa ẩm.
RF 4 kênh có R² historical overall 0,30862 và mùa ẩm -0,11118.
Không chuyển mô hình lớn sang firmware chỉ vì điểm trên một miền tốt hơn.

## Bài toán 2: dự báo chuỗi thời gian 24 giờ

Đầu ra mặc định là 24 giá trị PM2.5 cho các giờ tiếp theo.
Đầu vào có 4 kênh vật lý, được mở rộng thành 9 đặc trưng.

| Phương án | Lý do xem xét | Bằng chứng và quyết định |
|---|---|---|
| Persistence | Mốc so sánh giữ nguyên giá trị gần nhất | MAE holdout 18,33347 |
| Damped Holt | Mốc so sánh xu hướng có giảm chấn | MAE holdout 23,95607 |
| ARIMA | Mô hình thống kê cho cấu trúc thời gian | Digest không có kết quả chạy; chưa kết luận hơn hoặc kém |
| LightGBM / CatBoost lag | Khai thác đặc trưng trễ trên dữ liệu bảng | Chưa có benchmark dự báo trong digest |
| TCN / CNN | Học mẫu cục bộ theo thời gian | Tên M2 không chứng minh đang thực thi TCN |
| LSTM / GRU | Trạng thái hồi quy cho chuỗi | Chọn GRU dư 1 tầng trong `SingleStationForecasterNet` |
| Transformer / PatchTST / DLinear | Các hướng đối chứng cho dự báo | Chưa có số đo so sánh trong digest |

Mô hình chọn có hidden size 32, 4.920 tham số và ONNX 22.285 B.
Theo đơn vị thập phân, tệp ONNX xấp xỉ 22,29 KB.
GRU holdout đạt MAE 14,31830, RMSE 22,02661 và R² 0,42835.
MAE +1 giờ là 4,04143; MAE +24 giờ là 16,64843.
Kết quả này ủng hộ GRU so với hai baseline đã đo trên cùng holdout.
Không suy rộng kết luận sang các họ mô hình chưa được đo.

P10/P50/P90 được hiệu chuẩn từ phần dư trên fold riêng.
Coverage calibration là 80,0117%; coverage test độc lập chỉ 69,4857%.
Khoảng P10/P90 chưa đạt 80% trên test và cần trình bày đúng giới hạn này.
Không gọi khoảng dự báo đó là bảo đảm xác suất cho địa điểm mới.

## Bài toán 3: phát hiện dị thường

| Phương án | Trường hợp sử dụng | Quyết định |
|---|---|---|
| Ngưỡng tĩnh | Giới hạn cố định dễ kiểm tra | Thiếu thích ứng với xu hướng; không phải bộ phát hiện mặc định |
| Theil-Sen / MAD | Biến động theo thời gian tại 1 trạm | Đang chạy mặc định; chịu ảnh hưởng điểm ngoại lai ít hơn hồi quy thường |
| M3 autoencoder + EMA 3σ | Tái dựng trạng thái 8 trạm, gắn dấu vết vật lý | Nhánh nghiên cứu; dữ liệu chưa đạt kiểm tra độc lập |

Theil-Sen/MAD có thể báo biến động PM theo thời gian.
Nhãn nguyên nhân demo là `UNDETERMINED_SINGLE_STATION`.
Điểm mang loại `uncalibrated_temporal_rule_score`, không phải xác suất đã hiệu chuẩn.
M3 có 4.224 tham số, nhận 48 chiều và nén xuống latent 16 chiều.
EMA 3σ tạo ngưỡng thích nghi cho sai số tái dựng trong nhánh nghiên cứu.
Bộ phân loại 4 lớp dấu vết vật lý không tự chứng minh quan hệ nhân quả.
Digest không nêu đủ tên của 4 lớp, nên tài liệu không đặt tên thay.
Tập fit M3 có 1.641 frame, 8 nhãn trạm nhưng chỉ 4 chuỗi phân biệt.
Nhóm `STATION_01/02/03/05/08` có dấu hiệu sao chép và quan hệ affine.
Không coi đây là kiểm chứng trên 8 cảm biến độc lập.

## Bài toán 4: VN-AQI và khuyến nghị sức khỏe

`pi/air_quality_advisory.py` phân loại VN-AQI theo QĐ 1459/QĐ-TCMT.
Hàm `classify_pm25` dùng chuyển đổi PM2.5 chung từ `pi.spatial_temporal_engine`.
Sáu bậc là Tốt, Trung bình, Kém, Xấu, Rất xấu và Nguy hại.
Đây là logic xác định, không phải một mạng học sâu bổ sung.
VN-AQI trong luồng này được suy từ PM2.5, không phải chỉ số tổng hợp đủ mọi chất ô nhiễm.

`build_health_advisory` kết hợp mức hiện tại và đỉnh dự báo đủ 24 giờ.
Các nhánh cảnh báo gồm `FORECAST_WORSENING`, `TEMPORAL_ANOMALY`, `CO2_*`, `VOC_*`.
CO₂ và VOC chỉ được dùng khi có đầu vào hợp lệ.
Khuyến nghị có nội dung chung và nội dung cho nhóm nhạy cảm.
Đầu ra không thay thế chẩn đoán bác sĩ.

### Bổ sung mô hình y tế cá nhân hóa `PersonalizedHealthRiskNet` (05/12/2026)

Để cảnh báo sát từng đối tượng sử dụng như người dị ứng bụi mịn, người mắc hen suyễn, COPD, bệnh tim mạch, trẻ nhỏ, người cao tuổi hay thai phụ, hệ thống bổ sung thêm mô hình mạng nơ-ron bảng `PersonalizedHealthRiskNet` (`14 -> 32 -> 16 -> 4`, 1.076 tham số, xuất ONNX Opset 17) trong `pi/personalized_health_model.py` và `pi/personalized_health.py`.

- Đầu vào 14 chiều kết hợp 6 kênh môi trường, tuổi chuẩn hóa, 4 cờ bệnh lý nền, thời gian ở ngoài trời (`0,25–12,0 giờ`), cường độ vận động (`rest`/`walk`/`run`) và `personal_sensitivity_offset`.
- Kết hợp tầng an toàn cứng (Hard Safety Floors) và hiệu chỉnh trực tuyến trong SQLite (`health_profiles`, `symptom_feedback`) khi người dùng phản hồi triệu chứng.
- Trên giao diện web `pi/web/index.html`, thẻ cảnh báo cỡ lớn `#cardPersonalizedHealth` cho phép chuyển đổi nhanh 5 hồ sơ mẫu, chỉnh bệnh nền, giờ ngoài trời và gửi phản hồi triệu chứng ngay tại màn hình chính.

![Mô hình y tế cá nhân hóa và hiệu chỉnh ngưỡng](../figures/fig_handover_personalized_health.png)

![Ma trận lựa chọn mô hình](../figures/fig_handover_model_selection_matrix.png)

## Phạm vi chứng minh và bước bàn giao

Suite Python cập nhật ngày 05/12/2026 đạt `912 passed` và giữ nguyên `3 failed` thuộc các cổng chất lượng M1; Chrome headless `158.0.8127.108` đạt `PASS` cho cả thẻ cảnh báo y tế `#cardPersonalizedHealth` và bố cục mobile `390x844`.
Các kết quả này tách biệt với nghiệm thu chất lượng mô hình và phép đo thực địa.
Xem [đặc tả mô hình và SHA-256](02-dac-ta-chi-tiet-cac-mo-hinh-ai.md) trước khi chọn artifact.
