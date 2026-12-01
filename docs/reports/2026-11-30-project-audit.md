# Rà soát tính toàn diện dự án AQ — 30/11/2026

**Kết luận: chưa sẵn sàng triển khai quan trắc thực địa.** Dự án đã có firmware, mô hình được huấn luyện, gateway, dashboard và nhiều kiểm thử. Tuy nhiên, đường đo → truyền → nhận → lưu lịch sử → suy luận còn các lỗi làm mất dữ liệu, báo cảm biến lỗi thành không khí sạch và diễn giải sai thời gian. Các kết quả kiểm thử thành phần chưa chứng minh được hệ thống hoạt động liền mạch trên thiết bị thật.

## Phạm vi và cách kiểm tra

- Kiểm tra toàn bộ kiến trúc hiện hành trên nhánh `main`, HEAD `31c72fee908cc21a1d01162e148d05a5651f4cc6`, không chỉ diff của commit cuối. Working tree sạch khi bắt đầu.
- Đọc cấu trúc, README, báo cáo 17/11 và các bản sửa liên quan; đối chiếu mã triển khai của ESP32-S3, gateway Python, dashboard, pipeline huấn luyện, metadata và bộ kiểm thử. Không mặc định rằng kết luận trong tài liệu cũ còn đúng.
- Dựng chỉ mục GitNexus có PDG cho đúng HEAD ở thư mục tạm: 139 file, 8.641 node, 28.047 edge, 106 luồng. Dùng context, truy vấn luồng và data dependence để hỗ trợ đọc mã; bằng chứng quyết định là source và probe thực thi. Chỉ mục cũ trong `.gitnexus` lỗi ownership nên không được sử dụng.
- Chạy pytest, kiểm thử C++ native và các probe HTTP/numerical. Probe firmware chạy mã nhánh Arduino/ESP32 với HAL mô phỏng; không phải phép đo trên board thật.
- Chỉ tạo báo cáo kiểm tra này; không sửa mã chạy, trọng số, header mô hình hay tài liệu báo cáo Word, không huấn luyện lại hoặc commit.

P1 là lỗi cần xử lý trước khi dùng dữ liệu để quan trắc thực tế. P2 là lỗi chức năng, độ tin cậy, kiểm chứng hoặc vận hành cần xử lý trước nghiệm thu triển khai.

## Phát hiện cần ưu tiên

### F01 — P1: Không có transport vẫn báo gửi MQTT thành công và xóa hàng đợi

Vị trí: `esp/src/display_mqtt_hal.cpp:153–168`, `esp/src/main_firmware.cpp:257`, `esp/src/power_scheduler.cpp:142–161`.

`mqtt_send_telemetry_packet()` trả `true` khi sender chưa được đăng ký. Mã khởi động cố định `mqtt_online=true`, không thiết lập kết nối hay đăng ký transport. Scheduler vì thế đánh dấu realtime đã gửi và xả các gói offline. Gateway có HTTP ingestion nhưng chưa có subscriber/adapter nối topic MQTT này tới ingestion.

**Đã tái hiện:** chạy nhánh phần cứng với sender rỗng và 3 gói đang chờ: `sends=0 queue=0`. Không có lần gọi truyền dữ liệu nào nhưng hàng đợi bị xóa. Đây vẫn là lỗ hổng tích hợp sau khi đã thêm callback transport trong bản sửa trước.

**Cần sửa/kiểm thử:** triển khai transport và adapter nhận thực tế; chưa có sender phải trả thất bại; chỉ xóa gói sau xác nhận theo hợp đồng giao nhận đã chọn. Test xuyên suốt ESP serializer → transport → gateway, gồm mất mạng và reconnect.

### F02 — P1: Cảm biến hỏng có thể được gửi thành PM2.5=0, AQI=0, mã bình thường

Vị trí: `esp/src/main_firmware.cpp:148–177`, `:259–261`; `esp/src/power_scheduler.cpp:313–319`, `:200–201`.

Khi burst không có mẫu hợp lệ, scheduler thay bằng mẫu toàn số 0 rồi vẫn suy luận, hiển thị và gửi. `setup()` chỉ gán `SENSOR_FAULT` sau khi scheduler đã hoàn tất publish và gọi deep sleep. Trên thiết bị, deep sleep không quay lại để thực hiện phép gán đó. PMS2 lỗi còn bị che bằng cách sao chép PMS1.

**Đã tái hiện:** ngắt PMS1 hoặc gây lỗi SHT40 trong HAL mô phỏng tạo gói `timestamp=0, pm25_calibrated=0, aqi=0, anomaly_code=0`. Probe native với NaN cũng tạo JSON chứa `nan` và không gắn lỗi cảm biến.

**Cần sửa/kiểm thử:** xác thực từng kênh trước suy luận; truyền validity và fault vào payload trước publish; không biến burst rỗng thành phép đo sạch. Test lỗi từng cảm biến, lỗi toàn bộ burst và giá trị không hữu hạn trên đường phần cứng.

### F03 — P1: CO₂ và VOC trong đường phần cứng là hằng số giả

Vị trí: `esp/src/main_firmware.cpp:175–176`, `esp/src/tinyml_edge_engine.cpp:138–166`.

Nhánh phần cứng luôn dùng CO₂=520 ppm và gas=110. Parser S8 có trong dự án nhưng chưa được gọi từ acquisition; chưa có đường đọc SGP41 tương ứng. Các đầu vào này điều khiển cả mô hình hiệu chỉnh PM và cổng bù ẩm.

**Đã tái hiện:** cùng PM thô 120 µg/m³, nhiệt độ khoảng 22°C, RH 95%, dùng hằng số trên cho PM hiệu chỉnh 52,79; thay CO₂=2000 và gas=800 cho 119,99. Đây là độ nhạy tính toán đối với đầu vào, không phải đánh giá độ chính xác ngoài thực địa.

**Cần sửa/kiểm thử:** đọc sensor thật, giữ trạng thái hợp lệ riêng và phân biệt dữ liệu thay thế với dữ liệu đo; thử chuỗi khói/ẩm với ground truth.

### F04 — P1: Lịch sử 15 phút bị diễn giải thành lịch sử theo giờ

Vị trí: `pi/web_server.py:73–75`, `:115–117`; `pi/central_engine.py:843–851`, `:922–926`.

Gateway chỉ giữ 24 mẫu và dịch một mẫu mỗi gói telemetry. Với chu kỳ 900 giây, 24 mẫu trải 5 giờ 45 phút, nhưng engine gán cho chúng pha giờ trải 23 giờ. Không có timestamp lịch sử hoặc resampling hourly trước khi đưa vào mô hình được huấn luyện trên chuỗi theo giờ. `dt_s` không sửa được các đặc trưng này.

**Đã tái hiện:** gửi 4 mẫu PM `[40,45,50,55]` với timestamp cách nhau 900 giây, hook đầu vào GRU nhận các bước pha giờ `[1,1,1]`; toàn cửa sổ được mã hóa thành khoảng 23 giờ.

**Cần sửa/kiểm thử:** lưu lịch sử có timestamp, gom 96 mẫu/ngày thành chuỗi hourly tương thích mô hình hoặc huấn luyện lại cho bước 15 phút. Kiểm thử cả khoảng thiếu dữ liệu, backfill và nhãn chân trời dự báo.

### F05 — P1: Backfill cũ ghi đè số đo mới; station ID và timestamp chưa được quản lý đúng

Vị trí: `pi/web_server.py:85–120`, `:147`; `esp/src/power_scheduler.cpp:148–160`.

Ingestion không dùng timestamp hay `is_backfill` để sắp thứ tự và chống trùng. Mọi gói đều trở thành hiện tại và được nối cuối lịch sử. Firmware lại gửi realtime trước rồi mới xả backfill. `station_id` chỉ thay chuỗi ID trên một state chung, không chọn một lịch sử trạm riêng.

**Đã tái hiện qua HTTP:** gửi PM=80 ở timestamp `1700000900`, sau đó backfill PM=10 ở `1700000000`; cả hai trả 200, PM hiện tại trở thành 10 và đuôi lịch sử là `[80,10]`. Timestamp API bị thay thành giờ máy chủ thay vì giữ giờ đo. Gửi lần lượt ID trạm 02 và 01 cũng dùng chung cửa sổ.

**Cần sửa/kiểm thử:** định danh trạm và event time bắt buộc, chống trùng theo khóa phù hợp, chèn backfill vào lịch sử và chỉ cập nhật hiện tại nếu mẫu mới hơn. Nếu sản phẩm chỉ hỗ trợ một trạm, từ chối ID khác thay vì trộn dữ liệu.

### F06 — P1: API nhận giá trị không hợp lệ và trả JSON không đọc được bởi trình duyệt

Vị trí: `pi/web_server.py:88–117`, `:316–328`.

Ép sang `float` không kiểm tra tính hữu hạn hoặc miền vật lý. Gói rỗng được bù bằng state cũ nhưng vẫn tạo thêm một bước lịch sử. JSON parser/serializer mặc định còn cho phép NaN.

**Đã tái hiện qua HTTP:** `{}` trả 200 và thay đổi lịch sử; PM=-20, RH=150 vẫn trả 200; POST `{"pm25":NaN}` trả 200, GET sau đó chứa `"pm25": NaN`. Parser JSON nghiêm ngặt từ chối payload này, trong khi dashboard dùng `res.json()`.

**Cần sửa/kiểm thử:** schema bắt buộc và kiểm tra `isfinite`/miền giá trị trước khi thay state; từ chối NaN/Infinity khi parse và serialize. Test gói rỗng, thiếu trường, sai kiểu, ngoài miền, trùng lặp và xác nhận request lỗi không làm thay đổi state.

### F07 — P1: Exporter MultiSensor cũ ghi đè header Lite bằng kiến trúc không tương thích

Vị trí: `mlops/scripts/quantize_multisensor_int8.py:56–60`, `:132–145`; `mlops/scripts/train_all.py:45–50`.

Exporter MultiSensor mặc định ghi `esp/include/model_data.h` bằng mạng 8→96→96→96→1, trong khi engine hiện tại cần 8→32→16→1 và các hằng `FC1_*`, `FC2_*`. Pipeline `train_all.py` cũ vẫn gọi exporter này rồi biên dịch chính engine Lite. Chạy đường huấn luyện/xuất Full này sẽ làm hỏng khả năng build firmware Lite.

**Đã tái hiện an toàn trong TEMP:** xuất từ checkpoint MultiSensor sẵn có rồi biên dịch bản sao engine hiện tại với header được tạo. Compiler báo thiếu `TINYML_HIDDEN1_DIM`/`FC1_WEIGHT`. Header Lite đang commit biên dịch được. Không thay header triển khai trong repo. Đã kiểm tra riêng `quantize_19k_int8.py:137`: lệnh CLI của script này hiện xuất `model_data_19k.h`, không ghi đè header Lite; README còn mô tả nhầm tên file, không được coi lệnh CLI đó là cùng lỗi ghi đè.

**Cần sửa/kiểm thử:** tách đường xuất và consumer Full/Lite hoặc ngừng các lệnh cũ trên bản Lite. Chỉ thay artifact triển khai sau smoke test xuất → biên dịch → parity; giữ artifact hợp lệ cũ nếu bước nào thất bại.

## Các lỗi chức năng và kiểm chứng khác

### F08 — P2: Burst còn dùng frame UART được thu trong lúc warmup

Vị trí: `esp/src/main_firmware.cpp:98–99`, `:125–139`, `:234–250`.

Đã có bước chờ 30 giây thực, nhưng UART được mở trước đó và không được tiêu thụ/loại frame cũ. Burst đọc frame hợp lệ đầu tiên trong FIFO và gán timestamp lúc đọc.

**Probe:** mô phỏng FIFO 256 byte, 1 frame/giây, PM=250 trong warmup rồi ổn định ở 120. Có 16 frame cũ được sử dụng trên hai UART; sau trimmed mean, PM thô vẫn là 170 thay vì 120, AQI thành 141 thay vì 105. Cần bắt đầu burst từ frame mới sau warmup và yêu cầu đủ mẫu hợp lệ; phải kiểm tra lại với cấu hình UART thật.

### F09 — P2: Thời gian ngủ trên thiết bị không theo một phép đo thời gian thực thống nhất

Vị trí: `esp/src/power_scheduler.cpp:183–201`, `esp/src/main_firmware.cpp:259–285`.

Scheduler tính thời gian ngủ động nhưng lập timer bằng hằng số 868 giây rồi ngủ ngay. Timer động và thao tác giữ backlight phía cuối `setup()` không được thực thi. Thời gian thức chỉ được ước lượng `warmup+2`, chưa tính thời gian burst/truyền dữ liệu thực.

**Probe:** tiêm warmup=45 giây để kiểm tra hai đường timer: native trả `853`, còn nhánh phần cứng lập timer `868000000 µs`. Đây là tình huống tiêm tham số, không phải warmup danh định của `setup()`. Ở warmup danh định khoảng 30 giây, hai giá trị đều là 868 nhưng vẫn bỏ qua thời gian đọc burst và xử lý. Chạy toàn bộ `setup()` với HAL mô phỏng UART 1 Hz cho một chu kỳ 909,38 giây. Cần một nơi duy nhất quyết định deep sleep, hoàn tất cập nhật trạng thái/GPIO trước đó và trừ thời gian thức thực đo từ 900 giây.

### F10 — P2: Dữ liệu khởi tạo và giao diện có thể tạo cảm giác đang đo thật

Vị trí: `pi/web_server.py:55–83`, `:147`; `pi/web/index.html:1911–1916`, `:2005–2010`.

Ngay cả `demo_mode=False`, server khởi tạo phép đo PM=38,5 và lịch sử 24 mẫu giống nhau rồi phục vụ dự báo. Nút tính lại cập nhật timestamp dù chưa nhận mẫu mới. Sparklines được dựng từ các hệ số cố định quanh giá trị hiện tại, không phải lịch sử; đồng hồ telemetry hiển thị `new Date()` thay vì giờ nhận mẫu.

**Probe:** không gửi cảm biến, chờ hơn một giây rồi trigger cycle: PM vẫn 38,5 nhưng timestamp tăng. Cần trạng thái `NO_DATA`/`STALE`, tách giờ đo/giờ nhận/giờ suy luận và chỉ vẽ lịch sử thật. Không được diễn giải lỗi mạng hoặc khởi động server thành trạm đang hoạt động bình thường.

### F11 — P2: README và báo cáo tổng hợp không khớp mô hình Lite đang có

Vị trí: `README.md:67`; `mlops/models/training_summary_report.json`; `mlops/models/standard_mlp_lite_params.json:13–45`.

README còn công bố R² khoảng 0,8182 và RMSE 11,23; báo cáo tổng hợp giữ số liệu cũ. Đã đo lại bằng C++ với header đang commit trên 8.674 mẫu test hợp lệ: R²=0,73884, RMSE=13,45309, MAE=7,09007; riêng 3.000 mẫu EPA có R²=0,07873, MAE=3,87592. Kết quả khớp metadata Lite hiện tại; metadata validation mô phỏng còn ghi R² âm. Những số này cần được trình bày theo đúng domain và artifact, không dùng kết quả tổng hợp để khẳng định khả năng tổng quát hóa thực địa.

784 byte là phần trọng số INT8, còn toàn bộ constants mô hình là 1.056 byte; activation và bias vẫn float32. Nhãn “Full INT8 Static Quantization” và mô tả phép nhân INT8 hoàn toàn không phản ánh đúng đường thực thi. Cần sinh báo cáo từ cùng checkpoint/scaler/header, kèm hash và kiểm thử độ trôi; không chỉ cập nhật con số thủ công.

### F12 — P2: Kiểm thử chưa tái lập độc lập và còn tham chiếu kiến trúc Full cũ

Vị trí: `tests/test_challenger_m1_deeplearning.py:32–46`, `:238–244`; `tests/test_challenger_m1_r2_adversarial.py`; `tests/test_deep_learning_upgrade_4phases.py:40–81`; `pytest.ini:3`.

Hai test parity lỗi trong bộ mặc định so sánh Python `MultiSensorResMLP` của bản Full với DLL C++ ở đường dẫn cố định. DLL bị Git ignore, không được build trong fixture; thiếu DLL thì skip. Vì thế checkout mới và môi trường phát triển có DLL cũ không kiểm tra cùng một thứ. Các lỗi này không tự chứng minh phép lượng tử hóa Lite hiện tại bị sai.

Probe số học đối chiếu đầu ra hệ số C không đơn vị của `tinyml_infer_c_factor_multisensor()` với công thức chuẩn hóa, các lớp dense/ReLU và sigmoid được tính lại bằng double từ đúng constants lượng tử trong header. Dùng 10.000 vector lấy theo bộ sinh LCG seed=43, từng chiều nằm trong `[TINYML_FEATURE_MIN,TINYML_X_MAX]`, sai số tuyệt đối C lớn nhất khoảng 1,683×10⁻⁶, không có đầu ra phi hữu hạn. Phép đo này chỉ kiểm tra phép tính với cùng constants đã lượng tử, không thay thế kiểm định chênh lệch checkpoint Lite float32 → header INT8. Ba executable test C++ khác vẫn có assertion fail về gate/ngưỡng; phải phân biệt yêu cầu cũ chưa cập nhật với regression thật trước khi sửa engine.

Hai quality gate EPA/overall trong `test_deep_learning_upgrade_4phases.py` tải ResMLP hoặc metadata ResMLP, nên vẫn đạt dù Lite đang triển khai chỉ có EPA R²≈0,079. Test Lite hiện tại chủ yếu kiểm tra cấu trúc/bounds/hàm chọn điểm, chưa áp ngưỡng chất lượng theo domain lên chính header phát hành.

`pytest.ini` bỏ toàn bộ test báo cáo Word. Khi chạy riêng, 4/5 test không đạt. Một số tiêu chí như số đoạn tối thiểu là yêu cầu lịch sử của báo cáo, không phải tiêu chuẩn chất lượng phần mềm; cần thống nhất lại hợp đồng tài liệu thay vì coi đây là lỗi chạy gateway.

**Cần sửa/kiểm thử:** tách Full/Lite rõ ràng; fixture tự build C++ từ source vào thư mục tạm, kiểm tra đúng checkpoint/header/hash; bổ sung integration test thực sự qua serializer và transport, timestamp, lỗi sensor và restart. README không nên tiếp tục ghi 46/46 Python hoặc 17/17 C++ như kết quả hiện hành.

### F13 — P2: Nhánh 8 trạm còn suy diễn khí tăng từ riêng PM rồi báo cháy

Vị trí: `pi/central_engine.py:570–580`, `:980`; `pi/anomaly_engine.py:152–165`.

Nhánh 8 trạm tự thêm `co2` và `voc` vào danh sách khí tăng khi có PM>120, dù các kênh khí đo bình thường. Thời lượng sự kiện cũng cố định 10 phút; nhánh động chỉ nhận tham số tùy chọn chứ gateway không theo dõi tuổi sự kiện, nên đường vận hành chưa tự phát hiện điều kiện drift kéo dài một ngày.

**Probe không ép kết quả detector:** 8 trạm PM=180, PM10=240, CO₂=420, VOC=100 được gán `Fire/Combustion`; trường xác suất của classifier trả hằng 0,88 khi rule khớp, không phải xác suất cháy đã được hiệu chuẩn. Score tái tạo khoảng 0,04993 vượt ngưỡng khoảng 0,01004. Cần dùng kênh khí đo thật ở mọi nhánh, theo dõi thời lượng theo trạm và test cùng tình huống cho N=1,2,8.

### F14 — P2: Thiếu checkpoint mặc định vẫn khởi động bằng trọng số ngẫu nhiên

Vị trí: `pi/central_engine.py:102–137`.

Đường dẫn đã được resolve theo repo nên lỗi phụ thuộc CWD trước đây đã được xử lý. Tuy nhiên, chỉ đường dẫn được caller truyền tường minh mới gây `FileNotFoundError`; thiếu file mặc định thì mạng mới khởi tạo vẫn được giữ và dùng để suy luận.

**Probe mô phỏng resolver không tìm được artifact:** `CentralAIEngine()` vẫn khởi tạo với cả ba weights là `None` và trả một chuỗi forecast hữu hạn. Cần fail rõ ràng hoặc báo degraded/disabled khi thiếu artifact bắt buộc; health check phải phản ánh model readiness và version. Probe này không đổi hoặc di chuyển checkpoint trên đĩa.

### F15 — P2: Nghiệm thu bộ nhớ dùng RSS tăng thêm thay cho giới hạn RSS đã công bố

Vị trí: `pi/benchmark_pi5.py:149–164`, `:175–178`, `:195–202`; `pi/benchmarks/pi5_benchmark_results.json`.

Hợp đồng benchmark ghi RAM RSS<100 MB, nhưng `memory_pass` dùng `peak_ram_mb` được tạo từ mức tăng RSS hoặc kích thước tensors. Đây cũng không phải phép đo peak liên tục. Báo cáo đã commit có process RSS=255,23 MB nhưng memory actual=1,23 MB và vẫn `ACCEPT`.

**Probe có kiểm soát đầu vào phép đo:** cung cấp đúng các giá trị trên cho hàm tổng hợp vẫn tạo `memory_pass=true, verdict=ACCEPT`. Cần thống nhất dùng tổng RSS hay incremental footprint, đo và đặt tên đúng, ghi phần cứng/OS/runtime thực tế. Chuỗi `hardware_target` cố định không phải bằng chứng phép đo đã chạy trên Pi 5.

### F16 — P2: Trainer Full dùng nhãn test để chọn checkpoint

Vị trí: `mlops/scripts/train_multisensor_resmlp.py:402–449`.

Mỗi 20 bước từ bước 500, trainer tính R²/MAE trên EPA test và toàn bộ test, dùng chúng trong `is_valid` và `composite_score` để chọn `best_state`, rồi báo lại kết quả trên chính các tập đó. Đây là đường Full/ResMLP còn tồn tại trong repo, không phải bằng chứng trainer Lite hiện tại có cùng lỗi.

**Probe không huấn luyện:** thực thi nhánh chọn checkpoint lấy từ AST với artifact và nhãn thật thì checkpoint hiện tại đủ điều kiện; giữ nguyên trọng số và đầu vào, chỉ cộng 10 vào nhãn test trong RAM thì quyết định chọn thay đổi. Cần validation riêng cho model selection và một test set chỉ mở sau khi khóa mô hình; bổ sung test cho tính độc lập của quyết định chọn checkpoint với nhãn test. Không nên dùng quality gate Full này để bảo chứng chất lượng Lite.

### F17 — P2: Khoảng P10–P90 bị thu hẹp tùy ý so với residual đã đo

Vị trí: `mlops/scripts/train_central_forecaster.py:218–219`; `pi/central_engine.py:239–244`, `:591–598`, `:996–1005`.

Trainer xuất RMSE validation theo horizon vào `horizon_std_pm25`. Runtime nhân mảng này với 0,15 nếu giá trị trung bình vượt 20 rồi tiếp tục giới hạn theo mức PM dự báo; nhánh động còn nhân hệ số tăng theo chân trời. Dữ liệu sai số của forecaster 14D cũng được tái dùng cho khoảng của unified 16D.

Artifact hiện tại có RMSE +1h=28,386 và +24h=40,026 nhưng sau bước co đầu tiên runtime dùng 4,258 và 6,004. Đánh giá MLOps áp dụng preprocessing và công thức khoảng của nhánh M2 lên 2.102 cửa sổ validation, tổng 50.448 điểm: coverage P10–P90 chỉ 25,53%, riêng +24h là 24,98%. Đây là phép kiểm tra offline của đường M2, chưa phải coverage thực địa hay coverage đã đo cho unified.

Cần hiệu chuẩn interval trên dữ liệu giữ riêng của đúng mô hình/đường hậu xử lý. Test thứ tự `P10≤P50≤P90` là cần thiết nhưng không xác nhận coverage 80%; cần thêm kiểm thử coverage theo horizon và domain.

### F18 — P2: Dataset M3 bỏ phép đo trạm 2–8 rồi tổng hợp lại từ trạm 1

Vị trí: `mlops/scripts/train_central_autoencoder.py:85–99`, `:147–162`.

`_get_val()` luôn ưu tiên `STATION_01`. Các chuỗi đầu vào nền lấy từ trạm này; vector 48 chiều sau đó được tạo bằng profile, nhiễu và mô phỏng đối lưu. Dù file nguồn có dữ liệu nhiều trạm, validation hiện tại không đo được khả năng học phân phối thực từ bảy trạm còn lại.

**Probe TEMP:** lấy 240 thời điểm, thay 1.680 dòng trạm 2–8 bằng các giá trị PM/nhiệt độ/RH/khí khác hẳn. `X_train`, `X_val`, `min_48`, `max_48` đều không đổi, sai lệch tối đa bằng 0. Cần ghép từng nhóm sáu kênh từ đúng trạm và timestamp; công khai proxy/augmentation, và kiểm thử thay dữ liệu một trạm phải thay đúng nhóm feature của trạm đó.

## Mức hoàn thiện theo lớp

| Lớp | Phần đã có và kiểm tra được | Phần còn thiếu để vận hành |
|---|---|---|
| ESP32-S3 | Parser có checksum/CRC, MLP Lite, lọc burst, scheduler, renderer glyph LCD, queue có RTC attribute | Transport thật, trạng thái cảm biến trước publish, acquisition khí, frame mới sau warmup, sleep đúng trên hardware |
| Gateway/API | Endpoint POST telemetry đã chạy, mặc định không jitter sau ingest, cache GET, engine nạp checkpoint theo repo | Xác thực payload/trạm, timestamp/backfill/dedup, freshness, lưu bền và phục hồi lịch sử |
| AI và dữ liệu | Checkpoint/scaler/header có thật, trainer có dùng dữ liệu, metadata theo domain, mô hình dự báo nhiều chân trời | Cadence train/runtime thống nhất, chất lượng thực địa, model readiness, quản lý artifact/report cùng phiên bản |
| Dashboard | Có bản đồ/forecast/telemetry, polling API, theme/responsive trong source | Sparklines từ dữ liệu thật, giờ đo và cảnh báo stale, kiểm thử trình duyệt thật |
| Kiểm thử/triển khai | Nhiều test toán học và mô phỏng, build C++ native được | Suite Full/Lite tái lập, test tích hợp phần cứng, CI, quy trình cài và vận hành service |

Các khoảng trống vận hành được ghi nhận thêm:

- State và lịch sử gateway chỉ ở RAM; chưa có đường ghi/khôi phục lịch sử trong server. Restart khởi tạo lại dữ liệu mẫu.
- HTTP server mặc định bind `0.0.0.0`, các POST ghi dữ liệu/kích hoạt AI không có xác thực và CORS cho mọi origin. Bất kỳ HTTP client nào truy cập được cổng đều có thể thay dữ liệu; cần giới hạn mạng và xác thực trạm/người vận hành trước khi mở dịch vụ. Chưa kiểm thử truy cập từ mạng ngoài hoặc khai thác qua trình duyệt.
- Chưa thấy workflow CI, service unit/container hoặc lockfile môi trường được Git theo dõi. `requirements.txt` chỉ đặt giới hạn phiên bản thấp nhất; cần môi trường tái lập và hướng dẫn vận hành trên Pi thực tế.
- Tài liệu còn trộn tên kiến trúc Full/Lite, Kriging/IDW và HTTP/FastAPI. README có lệnh native trỏ `test_edge_engine.cpp` không có trong cây hiện tại. Cần xác định một bộ hướng dẫn chuẩn theo sản phẩm đang bàn giao.

## Kết quả thực thi

### Python

`python -m pytest tests/ -q --tb=short`

- **390 passed, 2 failed, 1 warning**, 112,69 giây trên môi trường kiểm tra hiện tại.
- Hai lỗi: `TestPythonCppParity::test_grid_parity_python_vs_cpp` và `TestFirmwareCppParity::test_cpp_firmware_parity_and_bounds`.
- Đo ở test cũ: mean C delta=0,4384; mean PM delta=3,63 µg/m³; P95=17,59; max=45,35. Xem F12 về mô hình tham chiếu và DLL để diễn giải đúng.
- Warning fixture class-scoped kiểu instance method sẽ không còn tương thích với pytest 10.

`python -m pytest -o addopts= tests/test_docx_report_verification.py -q --tb=short`

- **1 passed, 4 failed**, 3,38 giây. Không gộp âm thầm vào số test mặc định.
- Các fail liên quan cấu trúc tài liệu (154 đoạn so với ngưỡng >400), caption, chuỗi bị cấm và thuật ngữ bắt buộc; chưa sửa tài liệu hoặc hạ assertion.

### C++ native và HAL mô phỏng

Đã biên dịch riêng 8/8 executable test bằng GCC 15.2.0, C++17, `-O3 -Wall -Wextra` theo dependency thực trong source:

| Test | Kết quả |
|---|---|
| `test_firmware_15min_cycle` | 18/18 trường hợp đạt |
| `test_challenger_m1_r2_firmware` | Đạt |
| `test_challenger_m1_2_firmware` | Đạt |
| `test_adversarial_firmware` | Assertion fail: PM ở RH=60,1% là 130,83, dưới ngưỡng 135 |
| `test_challenger_m1_firmware` | Assertion fail: kỳ vọng gate khác công thức hiện tại, sai lệch 74,2289 |
| `test_adversarial_physical_bounds_m4_2` | Assertion fail: bước thay đổi 0,2340 vượt ngưỡng 0,20 |
| `test_main` | Chạy được, chủ yếu in kết quả |
| `test_stack_depth_empirical` | Chạy được, chưa chứng minh stack trên Xtensa |

Probe đi sâu vào nhánh phần cứng đã xác nhận mất queue khi thiếu sender, payload cảm biến lỗi, đọc frame warmup cũ và timer sleep không bù thời gian thực. Các kết quả này chỉ ra chỗ test native chưa bao phủ điều khiển không quay lại của deep sleep.

### Artifact và MLOps

- Đã đối chiếu C++/header Lite trực tiếp trên 8.674 mẫu: số liệu khớp metadata hiện tại như F11; không thay checkpoint hoặc huấn luyện lại.
- Ba cặp `.pt`/`.onnx` trung tâm đều nạp và chạy được trên batch=3. Probe đầu vào float32 giả ngẫu nhiên, seed=31, miền `[0,1)`, cho sai lệch tuyệt đối lớn nhất khoảng 2,384×10⁻⁷ trên các tensor đầu ra. Đây là kiểm tra tính tương đương triển khai, không phải đánh giá chất lượng dự báo.
- Đã đọc đường gọi `train_all_lite.py`: nối đủ M1 → M3 → M2 → V5. Không chạy lại huấn luyện toàn chuỗi, nên chưa xác nhận một lần chạy mới hoàn tất hoặc cải thiện chất lượng.
- Đánh giá từ artifact/dataset hiện có tái lập được metric M2 và V5. V5 ghi validation R²=0,51346, +1h=0,92643, +24h=0,40028; cần trình bày theo horizon, không gọi chung là R²≈0,93 cho dự báo 24 giờ.

## Những cải thiện đã xác nhận so với báo cáo 17/11

- Có `POST /api/telemetry` và cập nhật được PM thật; jitter chỉ chạy khi chỉ định demo.
- Script quản lý checkpoint trung tâm không còn tự ghi đè bằng mạng chưa học; master pipeline gọi trainer thật và M1 không còn điền R²/MAE tốt mặc định.
- Đường dẫn checkpoint độc lập CWD; nhánh trạm động đưa PM10 hiện tại vào feature.
- Nhánh 8 trạm đã thống nhất forecast trên marker và `station_forecasts` theo test hiện tại.
- Queue và các chỉ số đã có RTC persistence attribute; renderer đã có font glyph; đã có chờ warmup thực tế.
- M1 trainer đã đưa gate và phép tính firmware vào mục tiêu/đánh giá. Những thay đổi này là tiến bộ có thật, nhưng không giải quyết các lỗi tích hợp F01–F09.

## Thứ tự hoàn thiện đề xuất

1. **Khóa tính trung thực của phép đo:** sensor validity, không phát mẫu sạch khi lỗi, bỏ hằng số khí khỏi đường thực tế, trạng thái không có dữ liệu/stale.
2. **Nối luồng truyền nhận thật:** transport ESP, broker/adapter gateway, ACK/retry/offline, định danh và timestamp theo trạm; kiểm thử xuyên suốt bằng payload do C++ thực sự tạo.
3. **Chuẩn hóa thời gian và lưu trữ:** cadence/resampling, dedup/backfill, lưu lịch sử bền và phục hồi sau restart; sửa warmup/frame UART và điểm gọi sleep.
4. **Khóa đúng hợp đồng mô hình:** tách Full/Lite, build parity từ source trong fixture, artifact manifest/hash, quality gate trên dữ liệu giữ riêng; báo cáo đúng metric của artifact bàn giao.
5. **Hoàn tất nghiệm thu vận hành:** xác thực API, giới hạn request, CI và môi trường cố định; test trên board ESP32-S3/Pi 5, broker thật, cảm biến lỗi, mất mạng và khởi động lại trong thời gian dài.

## Giới hạn kết luận

Chưa build/link firmware bằng PlatformIO/Xtensa vì chưa có toolchain đã được kiểm tra trong môi trường này; chưa thử board, sensor, broker, dòng điện deep sleep hay latency trên MCU/Pi 5 thật. Chưa chạy browser automation hoặc đo sai số với trạm tham chiếu thực địa. Không xác nhận mọi dataset tải từ ngoài có provenance đầy đủ chỉ bằng tên file.

GitNexus hỗ trợ định vị `do_POST → ingest_telemetry → execute_cycle` và data flow từ `packet`; kết quả taint cho `pi/web_server.py` không có finding không được coi là chứng minh an toàn. Resource đọc chi tiết một process không resolve được; đã đối chiếu luồng trực tiếp trong source và qua HTTP. Đã tham khảo `modern-web-guidance` về `sanitize-untrusted-html` và `security` khi đọc dashboard; chưa chứng minh được XSS và không sửa giao diện.

**Đánh giá bàn giao: NOT READY cho quan trắc thực địa; có thể dùng làm prototype nghiên cứu nếu công khai chế độ mô phỏng, giới hạn số liệu và các hạng mục chưa tích hợp.**
