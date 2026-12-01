# Phục hồi nguồn dữ liệu M1 và M3

Code có thể kiểm tra và giữ nguyên nguồn đo; không thể tạo thêm thiết bị hay nhãn đối chứng còn thiếu. Model đang triển khai chỉ được thay khi ứng viên đạt tất cả điều kiện phát hành.

Phạm vi trưng bày hiện tại là một trạm `STATION_01`. Gateway dùng `SingleStationEngine`, không cần nhập tám trạm hay nạp autoencoder 48D. Mục M3 dưới đây chỉ dành cho nghiên cứu mở rộng khi chủ động bật lại; không phải điều kiện để chạy bản trưng bày. Xem [báo cáo một trạm](reports/2026-11-30-single-station.md).

## M1: EPA có nguồn gốc và selection theo thời gian

`collocation_lineage.py` tái lập phép lấy mẫu của bộ sinh cũ, đối chiếu chính xác từng mẫu với `real_collocation_hourly.csv`, rồi phục hồi timestamp, `sensor_index` và `AQSID`. Nếu CSV đã thay đổi khiến số liệu không khớp, quá trình dừng thay vì đoán timestamp. Không mở CSV test để khôi phục nguồn train.

Trainer giữ riêng các timestamp EPA cuối làm selection, loại các mẫu fit cách selection không quá 48 giờ và fit scaler chỉ trên fit fold. Các mẫu cùng timestamp không bị chia sang hai fold. Simulation vẫn dùng selection ngẫu nhiên; không gọi toàn bộ selection là chia theo thời gian.

Chạy một ứng viên được kiểm định:

```powershell
python mlops/scripts/retrain_verified_models.py --models m1 --m1-epochs 80
```

Thư mục run chứa checkpoint, header, params, `epa_training_lineage.json`, source snapshot và `evaluation.json`. `selection_capacity_diagnostic` dùng nhãn selection để đo giới hạn lý tưởng của miền output; đó không phải dự đoán của model. Test lịch sử đã xuất hiện trong các lượt trước, nên không phải kiểm thử mù hoặc dữ liệu thực địa mới.

## M3: nhập tám nguồn đo — chỉ dành cho nghiên cứu mở rộng

Chuẩn bị CSV đo với các cột:

```text
time,station_id,pm25,pm10,temperature_c,relative_humidity,co2_ppm,gas_proxy
```

- `station_id`: `STATION_01` đến `STATION_08`; mỗi timestamp có đúng một dòng cho mỗi trạm.
- PM dùng µg/m³, nhiệt độ °C, độ ẩm %, CO₂ ppm; `gas_proxy` là chỉ số khí theo schema của thiết bị và model.
- Giữ nguyên timestamp cùng múi giờ và số đo nguồn. Không điền kênh thiếu bằng hằng số hoặc nhiễu. Không dùng CO thay CO₂ hoặc NO₂ thay chỉ số VOC.
- Cần đủ lịch sử cho fit, selection, test và hai khoảng đệm >48 giờ. Lượng dòng cần thiết phụ thuộc tần suất đo; bộ nhập sẽ từ chối nếu không đủ.

Manifest là JSON gồm `source_kind` bằng `physical_sensor_measurements`, `source_description` mô tả xuất xứ, và `stations` là danh sách tám đối tượng. Mỗi đối tượng có `station_id`, `device_id` của thiết bị thực, `latitude`, `longitude`. Tám `device_id` phải khác nhau. Khai báo này được lưu là thông tin của bên cung cấp, không phải chứng nhận độc lập.

Nhập vào một đích riêng:

```powershell
python mlops/scripts/station_sources.py --source collected.csv --manifest source_manifest.json --output mlops/data/accepted_station_measurements.csv
```

Bộ nhập kiểm tra đủ kênh đo, các fold thời gian, tám chuỗi khác nhau và không phải bản sao affine trước khi ghi. Nó giữ nguyên byte của CSV hợp lệ, ghi manifest có SHA-256 và khôi phục file trước đó nếu một bước thay file báo lỗi. Thay nhiều file không có tính nguyên tử khi mất điện; hash trong manifest giúp phát hiện bộ file không khớp.

Huấn luyện ứng viên từ file đã nhận:

```powershell
python mlops/scripts/retrain_verified_models.py --models m3 --m3-data mlops/data/accepted_station_measurements.csv
```

Loader kiểm tra lại hash của manifest. CSV nguồn đo không được tự chuyển sang gas proxy. Các kiểm tra parity, tái tạo và lỗi tổng hợp vẫn phải đạt trước khi phát hành; lỗi tổng hợp không thay cho kiểm thử dị thường có nhãn thực địa.

## Dữ liệu lưới bối cảnh

Hai script `fetch_real_hanoi_multistation.py` và `fetch_real_hanoi_multistation_extended.py` hiện xuất các file `*_grid_context.csv`. Nhãn trạm chỉ chỉ định tọa độ yêu cầu. Các script ghép AQ và thời tiết theo timestamp, từ chối kênh thiếu và dừng trước khi ghi nếu thiếu nhóm tọa độ. File kèm manifest ghi rõ không đủ điều kiện làm dữ liệu cảm biến M3; loader huấn luyện từ chối loại manifest này.

Các CSV cũ được giữ để kiểm toán. CSV M3 hiện tại có bốn chuỗi khác nhau cho tám nhãn; chưa có tám nguồn đo độc lập được nghiệm thu. Firmware hiện cũng chưa cung cấp CO₂/VOC vật lý cho đủ schema này.
