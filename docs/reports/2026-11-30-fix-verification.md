# Kiểm chứng bản sửa sau kiểm toán dự án AQ

Ngày thực hiện: 30/11/2026 (Asia/Saigon). Workspace: `D:\AQ`. Mốc đối chiếu: `31c72fee908cc21a1d01162e148d05a5651f4cc6`. Chưa commit hoặc push.

Cập nhật tiếp theo: `2026-11-30-model-retraining.md` ghi các lượt huấn luyện đã chạy và việc thay riêng artifact M3. Các đoạn “chưa huấn luyện” và số liệu kiểm thử bên dưới mô tả thời điểm kết thúc bản sửa phần mềm, trước lượt retrain này.

Báo cáo này cập nhật trạng thái sau khi sửa mã. `2026-11-30-project-audit.md` được giữ làm bằng chứng trước sửa. Kết luận hiện tại: đã sửa các lỗi tích hợp được kiểm chứng, nhưng **chưa đạt nghiệm thu mô hình và phần cứng ngoài thực địa**.

## Phạm vi và trạng thái phát hiện

| Mã | Thay đổi đã thực hiện | Giới hạn còn lại |
|---|---|---|
| F01 | Transport WiFi/LAN HTTP thực; ACK JSON được kiểm tra đầy đủ và giới hạn 2.048 byte. Queue chỉ bỏ phần tử đã ACK, gửi lại theo FIFO. Thiếu cấu hình/sender không báo thành công. | Chưa thử mất mạng và ACK trên board thật; RTC không thay thế lưu trữ khi mất nguồn. |
| F02 | Kiểm tra giá trị hữu hạn/miền đo, giữ fault mask. Lỗi PM trả null và AQI không khả dụng; không gửi lỗi thành không khí sạch. | Cần xác minh các kiểu hỏng sensor thực tế. |
| F03 | Bỏ CO2/VOC giả trong nhánh phần cứng; kênh chưa đo trả null. PM còn dùng được thì báo `raw_degraded`, giao diện ghi rõ suy giảm. | Driver S8/SGP41 chưa nối vào đường thu thập hiện tại; chưa có dự báo đa cảm biến từ board này. |
| F04 | Gateway gom dữ liệu theo 24 giờ đồng hồ liên tiếp, lấy trung bình các phép đo thực trong mỗi giờ. Calendar dùng timestamp đo tại UTC+7. Thiếu giờ không tự đệm. | Phải có đủ lịch sử và đủ sáu kênh trước khi suy luận. |
| F05 | SQLite lưu bền theo station/timestamp, thứ tự event time, khôi phục sau restart; backfill không ghi đè hiện tại. Retry đổi cờ giao nhận vẫn idempotent; payload đo xung đột bị từ chối. | Gateway hiện phục vụ một station vật lý `STATION_01`. |
| F06 | Kiểm tra schema trước thay đổi trạng thái; từ chối NaN/Inf, bool giả số, số quá lớn, timestamp sai, station lạ và JSON không phải object. Giới hạn request 16 KiB, JSON output nghiêm ngặt. | Chưa có kiểm thử tải lớn hoặc vận hành Internet công khai. |
| F07 | Exporter Full có đích riêng và bảo vệ header Lite; entrypoint cũ chuyển sang pipeline Lite. M1 huấn luyện trong TEMP, phải qua compile/parity/quality trước xuất bản, có rollback khi ghi lỗi. | Chưa chạy huấn luyện mới; việc xuất cả bốn mô hình không phải một giao dịch nguyên tử. |
| F08 | Xả frame UART trong/sau warmup, dùng frame hợp lệ mới; thời gian thu thập có chặn trên. | Native mock kiểm chứng thứ tự đọc; chưa đo UART trên sensor thật. |
| F09 | Chỉ `setup()` gọi deep sleep; thời gian ngủ bù toàn bộ thời gian thức đã đo, xử lý millis wrap và quá thời gian chu kỳ. | Chưa đo dòng điện hoặc lịch thức/ngủ trên board. |
| F10 | Startup không dựng phép đo/lịch sử giả. Dashboard dùng lịch sử thực, timestamp phép đo và trạng thái no-data/stale/fault/degraded; hoạt động khi CDN không tải được. | Bản đồ và biểu đồ cần thư viện ngoài cho các chức năng tương ứng. |
| F11 | README, hướng dẫn MLOps và báo cáo artifact đã ghi metric/kiến trúc/hash thực, phân biệt parity với chất lượng và benchmark host với Pi. | Các tài liệu DOCX lịch sử chưa được biên tập lại; suite kiểm tra riêng của chúng vẫn lỗi. |
| F12 | Fixture biên dịch source/header hiện tại trong TEMP; parity so với đúng Lite checkpoint/scaler. Không tái sử dụng DLL bị ignore. | Các tiêu chí chất lượng mô hình vẫn được giữ và vẫn có lỗi thật. |
| F13 | Chữ ký khí dùng khí đã đo, không suy từ PM; thời lượng sự kiện theo timestamp/đoạn liên tục. Điểm luật được gắn nhãn chưa hiệu chuẩn. | Đây chưa phải bộ phân loại cháy đã được kiểm định xác suất. |
| F14 | Thiếu checkpoint bắt buộc thì dừng rõ ràng; chế độ thử untrained không cho chạy dự báo. | Chưa chứng minh mọi cấu hình checkpoint tùy biến hoặc môi trường triển khai. |
| F15 | Nghiệm thu theo RSS tuyệt đối lấy mẫu, bao gồm nạp model/warmup/inference; delta được báo riêng. Có provenance host, không tự xuất ONNX khi benchmark. | Host Windows hiện vượt ngưỡng 100 MiB; chưa có số đo Pi 5 thật. |
| F16 | Chọn checkpoint Full bằng validation, chỉ mở nhãn test sau khi khóa lựa chọn. Có kiểm thử thay đổi nhãn test không ảnh hưởng lựa chọn. | Checkpoint cũ không được huấn luyện lại, nên thay đổi không sửa ngược lịch sử chọn mô hình. |
| F17 | Dùng residual quantile có dấu, riêng từng model, kiểm tra checkpoint/normalizer hash, đơn vị, hậu xử lý và 24 horizon. Bỏ thu hẹp hoặc mở rộng theo hệ số tùy ý. API công khai phạm vi coverage. | Sidecar hiện hiệu chuẩn trên fold validation lịch sử đã tham gia chọn checkpoint; không phải coverage test độc lập. |
| F18 | M3 ghép đủ tám trạm theo timestamp, từ chối thiếu/trùng/không hữu hạn, công khai khí proxy và có thể cấm proxy. Test perturb từng trạm chứng minh dữ liệu được dùng. | Chưa huấn luyện lại M3; dữ liệu thật vẫn không đạt tiêu chí SVD cũ. |

## Kiểm chứng tích hợp và bảo toàn dữ liệu

- Native harness biên dịch nhánh Arduino/ESP32 với mock UART/I2C/WiFi/HTTP/deep-sleep. Test đưa nguyên JSON do C++ serializer phát ra qua HTTP vào SQLite, gồm thiếu khí, hỏng từng PMS, hỏng SHT40, mất cả hai PM và khôi phục clock. Kiểm tra cả ACK nhỏ hơn giới hạn, retry đổi cờ và đọc lại sau đóng/mở database.
- Nhận dữ liệu và suy luận có kết quả riêng: dữ liệu đã commit vẫn được ACK khi model ném lỗi hoặc phát output không hợp lệ. Forecast/map cũ bị xóa, trạng thái là `INFERENCE_ERROR`; kích hoạt suy luận thủ công lỗi trả HTTP 503.
- Gateway mặc định bind loopback. Bind LAN yêu cầu `AQ_API_KEY`; POST thiếu/sai Bearer token hoặc khác Origin bị chặn trước ghi dữ liệu. Firmware có header Bearer tương ứng. Transport hiện chỉ hỗ trợ HTTP trong LAN, chưa có TLS.
- Chrome headless thật phiên bản `158.0.8127.88`: đạt kiểm tra desktop 1.280 px, mobile 390 px, chặn toàn bộ CDN, no-data, null khí, cảnh báo suy giảm, lịch sử/backfill, đồng hồ phép đo không tự tiến và thông báo thiếu quyền kích hoạt suy luận; không có lỗi JavaScript trên trang.
- Đối chiếu 16 artifact đã theo dõi (`.pt`, `.onnx`, params và header Lite) với HEAD: không đổi nội dung; đối chiếu text có chuẩn hóa CRLF/LF theo Git. Không huấn luyện hoặc phát hành trọng số mới. Hai sidecar hiệu chuẩn là file bổ sung riêng.

## Chất lượng mô hình còn chưa đạt

Lần chạy đầy đủ cuối của `python -m pytest -q`: **566 đạt, 5 lỗi, 2 cảnh báo**, 79,98 giây. Ba lỗi kiểm tra chất lượng Lite (hai test trùng ngưỡng EPA và một test tổng hợp domain); hai lỗi kiểm tra tiêu chí SVD M3. Không xfail/skip các lỗi này hoặc hạ ngưỡng. Các cảnh báo công khai việc dùng proxy khí trong dữ liệu huấn luyện M3.

Sau sửa cảnh báo định dạng printf trên Xtensa, chạy lại toàn bộ `tests/test_firmware_audit_contracts.py`: **37/37 đạt**, 20,60 giây, gồm các test C++/HTTP/SQLite. Bộ native `test_firmware_15min_cycle` đã được cập nhật theo hợp đồng mới: lỗi AQI không biến thành zero, có sender ACK rõ ràng và scheduler trả về trước khi `setup()` ngủ; **18/18 trường hợp đạt**.

Tám executable native cũ đều compile được; năm executable đạt. Ba executable còn lỗi được giữ nguyên tiêu chí:

| Executable | Kết quả còn lại |
|---|---|
| `test_adversarial_firmware` | PM ở RH=60,1% khoảng 130,83, dưới ngưỡng 135. |
| `test_adversarial_physical_bounds_m4_2` | Bước thay đổi khoảng 0,2340, vượt ngưỡng 0,20. |
| `test_challenger_m1_firmware` | Kỳ vọng cũ gate mở hoàn toàn tại CO2=800/RH=40 khác công thức gate hai sigmoid hiện hành. |

Các test host về latency/stack không chứng minh các giới hạn đó trên MCU.

Đánh giá bằng C++ mới biên dịch từ header đang triển khai, không dùng metric Full thay cho Lite:

| Miền | Số mẫu hợp lệ | R² | MAE | RMSE |
|---|---:|---:|---:|---:|
| Toàn bộ | 8.674 | 0,738837 | 7,090072 | 13,453088 |
| EPA-tail theo quy ước bộ sinh CSV | 3.000 | 0,078731 | 3,875923 | 5,934022 |
| RH > 75% | 2.558 | 0,524836 | 10,627246 | 19,523115 |

Parity C++/header đạt: sai số hệ số tối đa khoảng `7,15e-7`, sai số PM tối đa `2,29e-5`. Điều này chứng minh tính tương đương thực thi, không chứng minh hiệu chuẩn chính xác. Cả bốn gate chất lượng hiện tại vẫn thất bại; `artifact_release.py --require-quality` đã trả exit 1 đúng thiết kế.

Probe oracle chặn nhãn test trong miền đầu ra mà gate hiện tại cho phép cho trần R² khoảng 0,77957 toàn bộ và 0,12619 EPA. Probe có dùng nhãn test, chỉ là giới hạn khả năng biểu diễn của gate, không phải metric một model có thể triển khai. Do đó chỉ huấn luyện lại cùng miền gate không đủ để đạt các ngưỡng hiện tại. Cần thiết kế/kiểm định lại gate và dữ liệu bằng validation trước khi đánh giá test giữ riêng; không hạ ngưỡng để làm xanh suite.

M3 hiện đọc 2.280 frame đủ tám trạm. Tỷ lệ phương sai top-6 SVD là khoảng 98,17%, vượt tiêu chí <90% trong hai test cũ. Các kiểm thử hợp đồng xác nhận mỗi trạm thực sự đi vào nhóm sáu kênh của nó; SVD cao không tự chứng minh các trạm là bản sao. Không thêm nhiễu giả để ép tỷ lệ này giảm.

Hiệu chuẩn hiện có: forecaster 2.102 cửa sổ, coverage thực nghiệm khoảng 79,92%; unified 11.301 cửa sổ, khoảng 80,00%. Trainer mới có fold hiệu chuẩn tách theo thời gian. Các sidecar cho checkpoint hiện hữu công khai rằng validation từng dùng để chọn checkpoint, nên không suy diễn thành đảm bảo 80% trên dữ liệu mới hoặc ngoài thực địa.

## Bộ nhớ và phần cứng

Benchmark lại trên **Windows 11 AMD64**, không phải Pi 5: RSS đỉnh lấy mẫu **229,40 MiB**, vượt ngưỡng 100 MiB, verdict **REJECT**. Độ trễ host không được dùng để chứng minh độ trễ MCU/Pi. Báo cáo benchmark cũ được giữ nhưng `pi/benchmarks/README.md` ghi rõ phép nghiệm thu cũ không hợp lệ.

Chưa thử board, cảm biến, mất nguồn, flash thực tế hoặc dòng điện sleep. Build chéo chỉ chứng minh source/link/image, không chứng minh pinout, RAM thực tế, độ chính xác sensor hoặc điều kiện triển khai.

Build chéo **đã thành công** bằng PlatformIO 6.2.0, Espressif32 8.0.0, Arduino ESP32 3.3.12 và Xtensa GCC 14.2.0. `esp/platformio.ini` khóa platform 8.0.0. Đã build cấu hình mặc định không có credentials và cấu hình transport mẫu trong file INI tại TEMP; không lưu credentials thật vào repo, không upload firmware.

Ở bản có cấu hình transport mẫu: link thành công, tạo `firmware.elf`/`firmware.bin`; size report ghi **48.444 byte RAM tĩnh** và **1.012.783 byte flash**, không có cảnh báo compiler trong log cuối. Đây là dung lượng link, không phải RSS, heap hoặc mức sử dụng RAM đỉnh lúc chạy. Bản mặc định không có cấu hình có thể được compiler loại bỏ code không dùng nên không được dùng thay số liệu bản đã bật transport.

## Lệnh tái kiểm tra

Chạy từ thư mục gốc repository:

```powershell
python -m pytest -q
python -m pytest -q tests/test_gateway_event_contracts.py tests/test_central_runtime_contracts.py tests/test_firmware_audit_contracts.py tests/test_artifact_release_contracts.py
python mlops/scripts/artifact_release.py --all-models --report mlops/models/training_summary_report.json
python mlops/scripts/artifact_release.py --require-quality
python -m pi.benchmark_pi5
python -m pytest -o addopts= tests/test_docx_report_verification.py -q
```

Browser smoke tùy chọn: cài Playwright trong môi trường thử và chạy `python tests/dashboard_browser_smoke.py`; cần Chrome cục bộ, không tải browser hoặc mở cửa sổ tương tác. Build firmware dùng `platformio run --project-dir esp` với toolchain tương ứng trong `esp/platformio.ini`.

Các test DOCX được cấu hình bỏ qua sẵn trong `pytest.ini`, không phải được bỏ qua trong lần sửa này. Chạy riêng vẫn có **1 đạt, 4 lỗi** về cấu trúc, hình, nội dung và chuỗi cấm của tài liệu lịch sử. Chưa sửa tài liệu Word hoặc chèn số liệu/hình để thỏa các yêu cầu lịch sử đó.

Đã áp dụng `probing-and-contract-testing` cho luồng producer/consumer và `modern-web-guidance` (JavaScript/security) cho DOM SVG, `textContent`/`replaceChildren`, same-origin và lỗi mạng. Index GitNexus cũ không được coi là xác nhận đồ thị hiện hành sau khi workspace được chuyển và source thay đổi.
