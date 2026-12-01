# Bản trưng bày một trạm và thử thuật toán hiệu chỉnh mới — 30/11/2026

## Kết quả hiện tại

Gateway mặc định phục vụ đúng một trạm vật lý `STATION_01`. Không cần tám nguồn đo, autoencoder 48D, checkpoint dự báo đa trạm hoặc cảm biến khí để khởi động luồng trưng bày. Chạy từ thư mục gốc:

```powershell
python pi/web_server.py
```

Chưa thể xác nhận đã sửa hết năm kiểm tra cũ: bộ kiểm thử đầy đủ hiện có **687 passed, 3 failed, 0 skipped**, tổng 690 bài, 3 cảnh báo, khoảng 90,39 giây. Ba bài còn lỗi đều kiểm tra chất lượng hiệu chỉnh PM của **M1 đang nằm trong header ESP**. Model ESP và các ngưỡng nghiệm thu vẫn giữ nguyên.

## Thay đổi cho một trạm

- `pi/single_station_engine.py`: runtime mới không khởi tạo hay nạp mạng tám trạm. Đầu vào là PM2.5, PM10, nhiệt độ và độ ẩm của trạm đang lắp.
- Dự báo dùng **Holt với xu thế giảm dần**. Chọn hệ số theo sai số dự báo một bước trên phần cuối lịch sử quan sát; không dùng dữ liệu tương lai. Cần đủ 24 ô giờ có dữ liệu thật, không điền giờ trống. Đây là đường cơ sở thống kê, chưa có kiểm định độc lập cho dự báo 24 giờ; không xuất dải P10/P90 giả định.
- Cảnh báo dùng **xu thế Theil–Sen và độ lệch tuyệt đối trung vị (MAD)**. Không đưa ô giờ hiện tại vào đường cơ sở; điểm bất thường là độ lệch so với xu thế chia cho thang nhiễu, có sàn 5 µg/m³ và ngưỡng lớn hơn 6. Cảnh báo là biến động PM theo thời gian, chưa xác định nguyên nhân ô nhiễm hay trôi cảm biến.
- Gateway chọn tập kênh theo hợp đồng của engine. Luồng bốn kênh chạy được khi CO₂/VOC là null; engine nghiên cứu sáu kênh được truyền vào rõ ràng vẫn phải có đủ sáu kênh.
- `ACTIVE_STATIONS` chỉ gồm `STATION_01`. Danh mục tám tọa độ cũ vẫn được giữ cho nghiên cứu; không phải danh sách các thiết bị đang chạy.
- `/api/status` khai báo `deployment_mode=single_station`, `configured_stations=1`. Bản đồ chỉ có một marker; vùng màu quanh trạm là minh họa, không phải vùng đã đo hay hướng gió thực đo.
- Giao diện ghi rõ phương pháp dự báo, cảm biến khí chưa lắp và phạm vi minh họa. Bỏ nhãn độ trễ TinyML cố định chưa được đo trên phần cứng. Mô tả phương pháp được liên kết với biểu đồ qua `aria-describedby` theo guide `accessibility` của Modern Web Guidance.

Hai yêu cầu tám trạm trước đây không còn là điều kiện nghiệm thu bản trưng bày. Kiểm tra Phase 4 nay dùng một trạm, kiểm tra biến động bình thường và bước nhảy 42→260 µg/m³. Nhánh nghiên cứu vẫn có regression bắt buộc từ chối dữ liệu tám ID bị sao chép/affine và kiểm tra dữ liệu sạch không phụ thuộc seed; không tạo thêm trạm hoặc thêm nhiễu để vượt kiểm tra.

`train_all_lite.py` mặc định bỏ autoencoder tám trạm; muốn chạy nghiên cứu phải dùng `--include-research-multistation`. Bộ `retrain_verified_models.py` mặc định cũng không chọn M3; có thể yêu cầu riêng `--models m3`. Các lệnh huấn luyện neural này không cần thiết để khởi động gateway trưng bày thống kê.

## Thử thuật toán hiệu chỉnh PM mới

Công cụ mới `mlops/scripts/compare_physical_calibrators.py` so sánh histogram gradient boosting, Extra Trees và Random Forest. Chỉ dùng bốn đầu vào vật lý: PM sau lọc hai cảm biến, chênh lệch PM tuyệt đối, nhiệt độ, RH. Không dùng timestamp, ID cảm biến/trạm, tỷ số PM tổng hợp hoặc khí proxy làm feature của thí nghiệm này.

Nguồn EPA gốc được chia theo thời gian trong miền train cũ: **106.093 mẫu fit**, **11.832 mẫu selection**. Fit kết thúc `2022-11-25T12:00:00`; selection bắt đầu `2022-11-27T13:00:00`, cách nhau hơn 48 giờ. Selection và quá trình chọn thuật toán được lưu cùng hash model trước khi mở CSV test lịch sử.

| Thuật toán | R² EPA selection | MAE selection (µg/m³) |
|---|---:|---:|
| Histogram gradient boosting, 63 lá | 0,679090 | 1,672632 |
| Histogram gradient boosting, 127 lá | 0,670796 | 1,703616 |
| Extra Trees | 0,668761 | 1,659229 |
| Random Forest | **0,684945** | 1,696194 |

Random Forest được chọn theo selection. Trên tập test lịch sử, ứng viên này đạt EPA **R²=0,761846**, **MAE=1,965869 µg/m³**, nhưng R² toàn bộ chỉ **0,308617**, R² RH>75% là **−0,111183**. So với ứng viên MLP V2 trước đạt EPA R²=0,650733, nó tốt hơn trên EPA nhưng giảm mạnh ở miền mô phỏng. **Ứng viên không đạt điều kiện phát hành và không được triển khai.** Đây là model Python/Pi thử nghiệm, không phải model đã xuất sang ESP; artifact Random Forest khoảng 162 MB.

Thử gradient boosting trực tiếp trên dữ liệu trộn và trên hợp đồng tám feature cũ cũng không đạt chất lượng selection. Kết quả được lưu riêng trong thư mục run. Không hạ ngưỡng, không bỏ qua ba bài M1, không lấy chỉ số model Python để thay cho kết quả của C++ đang triển khai.

Tái lập thí nghiệm bằng thư mục output mới:

```powershell
pip install -r mlops/requirements-experiments.txt
python mlops/scripts/compare_physical_calibrators.py --output mlops/runs/physical-candidates --historical-test mlops/data/multisensor_test_set.csv
```

Tập test và những giai đoạn lịch sử này đã được xem ở các lượt trước. Việc đóng băng model trước lần đánh giá này không biến chúng thành kiểm thử mù hay nghiệm thu thực địa mới. Không có dữ liệu đối chuẩn mới của chính trạm UTT trong lần sửa này.

## Kiểm chứng

- Bộ kiểm thử mới bắt lỗi trước khi sửa: runtime cũ vẫn khởi tạo `CentralAIEngine`, thiếu khí khóa dự báo, cấu hình một trạm và cơ chế opt-in M3 chưa tồn tại.
- 100 kiểm tra tập trung cho gateway, web, hợp đồng phát hành và một trạm đạt; 18 kiểm tra đầu vào/tách thời gian/bảo vệ artifact của công cụ thuật toán mới đạt.
- Chrome headless `158.0.8127.88`: qua luồng HTTP→SQLite→API→giao diện, startup không có số đo giả, khí null, lịch sử/backfill, dự báo bốn kênh đủ 24 giờ, mô tả phương pháp, token API và màn hình rộng 390 px. Không có lỗi JavaScript; kiểm tra này chặn CDN bên ngoài, nên chưa nghiệm thu việc tải tile bản đồ hay render Chart.js từ CDN.
- Full suite: **687 passed, 3 failed, 0 skipped, 3 warnings**. Các cảnh báo thuộc dữ liệu khí proxy trong nhánh nghiên cứu tám trạm.
- Ba lỗi còn lại: `TestEPACollocationEvaluation::test_out_of_time_epa_test_metrics`, `test_phase2_edge_real_epa_collocation_r2_above_080`, `test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080`. Header M1 hiện tại vẫn cho EPA R²≈0,078731; R² toàn bộ≈0,738837; RH>75%≈0,524836.
- Chưa flash ESP, chưa đo latency trên board, chưa xác nhận cảm biến vật lý hoặc chất lượng dự báo ngoài thực địa. Các checkpoint/header đang dùng và ba CSV được bảo vệ vẫn giữ nguyên theo hash của lượt trước.

Bằng chứng có hash trong `2026-11-30-single-station.json`. Log/XML đầy đủ và ứng viên nằm tại `mlops/runs/2026-11-30-single-station/`.
