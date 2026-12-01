# Kết quả huấn luyện lại mô hình AQ

**Cập nhật sau lượt này:** kiểm tra nguồn phát hiện M3 chỉ có bốn chuỗi khác nhau cho tám nhãn trạm; các lượt train/phát hành mới hiện bị chặn. Ứng viên M1 tiếp theo cải thiện EPA R² lên 0,641457 nhưng vẫn chưa đạt. Xem [báo cáo cải tiến tiếp theo](2026-11-30-model-improvements.md). Các số liệu bên dưới giữ nguyên theo lượt thực thi lịch sử.

Ngày 30/11/2026, workspace `D:\AQ`. Đây là phần tiếp theo của `2026-11-30-fix-verification.md`. Đã chạy huấn luyện thật trên CPU bằng PyTorch 2.15.0, seed 42, hai thread. Chưa commit, push hoặc nạp firmware lên board.

**Chỉ M3 được thay bằng checkpoint mới.** M1, M2 và V5 có checkpoint ứng viên đã huấn luyện, nhưng bị chặn phát hành do chưa qua đủ tiêu chí. Không hạ ngưỡng hoặc dùng số liệu ứng viên để mô tả bản đang chạy.

## Kết quả và quyết định phát hành

| Mô hình | Kết quả ứng viên | Quyết định |
|---|---|---|
| M1 Lite, hiệu chỉnh trực tiếp V2 | Native C++: overall R² **0,862856**, EPA R² **0,589768**, EPA MAE **2,752230 µg/m³**, RH > 75% R² **0,885582**. Parity, sai số INT8 và đối chiếu metadata đạt. EPA R² chưa đạt **0,795**. | Giữ checkpoint/header V1 đang dùng. Lưu đủ checkpoint, params, header và báo cáo ứng viên. |
| M3 autoencoder tám trạm | Trên 180 frame test của lượt này: MAE tái tạo PM2.5 **19,682045 → 2,850109 µg/m³**; MSE chuẩn hóa **0,00743077 → 0,00038289**. AUROC cho lỗi PM2.5 được chèn có kiểm soát **0,88997 → 1,0**. | Cập nhật `.pt`, `.onnx`, params sau kiểm định; bản cũ được sao lưu. |
| M2 forecaster | Trên cùng 784 cửa sổ test: RMSE gộp 24 horizon **29,032507 → 29,975859 µg/m³**; R² ứng viên **−0,170524**. | Giữ bản cũ. Bản cũ cũng có R² âm trên kỳ test này, nên không coi việc giữ lại là nghiệm thu chất lượng dự báo. |
| V5, sau sửa khởi tạo và khớp runtime | Trên 5.523 cửa sổ test: RMSE gộp **39,510043 → 39,998815 µg/m³**. Riêng +24h cải thiện **41,511386 → 41,181227**, nhưng +6h kém hơn. R² gộp ứng viên **0,439722**. | Giữ bản cũ vì sai số gộp tăng. |

Các mũi tên so sánh bản cũ và ứng viên trên cùng dữ liệu và cùng đường hậu xử lý của từng phép đo. MAE tái tạo M3 không phải độ chính xác dự báo. AUROC M3 chỉ đo lỗi tổng hợp **+100 µg/m³** ở một trạm, không phải đánh giá trên nhãn sự cố thực địa.

## Các sửa đổi phục vụ huấn luyện

- M1 có phiên bản hiệu chỉnh V2: mạng học toàn bộ hệ số trong `[0.25, 1.05]`, không nhân thêm cổng RH/CO2 lần thứ hai. Header và metadata phải khai báo cùng phiên bản. Firmware vẫn giữ nguyên ngữ nghĩa V1 nếu chưa phát hành header V2.
- M1 tính lại điểm sương theo firmware, giữ đúng nhãn domain sau lọc mẫu và dùng phần EPA cuối tập train làm validation theo thứ tự. Nhãn test chỉ được dùng sau khi khóa công thức/lượt fit. Epoch được chọn là 19; có 103.494 mẫu train và 10.349 mẫu dùng cho lựa chọn epoch trước khi refit.
- M3 dùng các nhóm sáu kênh của đủ tám trạm trong CSV, ghép theo timestamp. Corruption chỉ áp dụng khi train. Không thêm nhiễu vào dữ liệu sạch để làm giảm tỷ lệ SVD.
- M2 và V5 dành riêng phần cuối chuỗi cho test; fit scaler trên train; tách các phần chọn checkpoint và hiệu chuẩn với khoảng cách thời gian. Cửa sổ có bước thời gian khác một giờ bị loại, kể cả trường hợp tổng khoảng cách đầu-cuối vẫn bằng 47 giờ.
- V5 sửa lỗi đầu ra ReLU bị chết: nhánh +3h trong lượt đầu luôn bằng 0 và có R² validation khoảng −2,7232. Các lượt mới khởi tạo bias từ trung bình target của **train**, không dùng validation/test. Test gradient bao phủ mọi horizon và cả cấu hình hidden/horizon khác mặc định.
- V5 đặt PM delta đầu mỗi cửa sổ bằng 0 như runtime và báo R² thực, không kẹp số âm về 0.
- Entrypoint mới `mlops/scripts/retrain_verified_models.py` giữ ứng viên trong thư mục riêng, kiểm tra PyTorch/ONNX ở batch 1 và 3, so với bản cũ và persistence, sao lưu trước khi thay artifact và rollback khi ghi lỗi. Model bị từ chối không chặn việc đánh giá các model còn lại, nhưng lệnh tổng trả mã lỗi nếu có model chưa được phát hành.
- M3 có `central_autoencoder_retraining_receipt.json`, gắn SHA-256 của checkpoint, ONNX, params và báo cáo thực thi. Inventory kiểm tra các hash này trước khi ghi nhận một lượt retrain.

## Phân chia dữ liệu của lượt mới

| Mô hình | Train | Chọn checkpoint | Hiệu chuẩn interval | Test |
|---|---:|---:|---:|---:|
| M3 | 1.641 frame | 363 frame | Không áp dụng | 180 frame |
| M2 | 5.882 cửa sổ | 893 cửa sổ | 894 cửa sổ | 784 cửa sổ |
| V5 | 41.522 cửa sổ | 4.948 cửa sổ | 4.948 cửa sổ | 5.523 cửa sổ |

M3 train kết thúc `2026-10-10T08:00`, validation bắt đầu `2026-10-12T09:00` và kết thúc `2026-10-27T11:00`; test từ `2026-10-29T12:00` đến `2026-11-05T23:00`. M2/V5 dùng phần cuối 10% mỗi chuỗi cho test; V5 chia theo từng trạm, không phải một ngày cắt chung cho mọi trạm.

Đây là các CSV lịch sử đã được dùng trong thí nghiệm/kiểm toán trước đó. Phần test được giữ ngoài fit/chọn checkpoint của lượt mới, nhưng **không phải dữ liệu thực địa mới hoàn toàn chưa từng được xem**. Các lần sửa V5 đã đánh giá lặp trên cùng kỳ lịch sử; không dùng các kết quả đó để tuyên bố kiểm thử mù hoặc hiệu quả tổng quát ngoài thực địa.

Coverage interval trên test của ứng viên M2 là **78,53%**, V5 **65,47%**, so với mức danh nghĩa 80%. Coverage calibration không được dùng thay cho coverage test. Do không phát hành M2/V5, sidecar hiệu chuẩn ứng viên không thay thế sidecar của checkpoint đang dùng.

Sidecar của **checkpoint V5 đang dùng** được hiệu chuẩn lại sau khi khớp PM delta đầu cửa sổ với runtime, không đổi trọng số. Nó vẫn công khai phạm vi validation lịch sử đã dùng để chọn checkpoint: 11.301 cửa sổ, coverage calibration khoảng 80%, không phải coverage test độc lập.

Các kênh CO2/VOC trong dữ liệu trung tâm vẫn là proxy từ CO/NO2 hoặc giá trị thay thế được ghi trong loader. Lượt M3 đầu chưa có snapshot source trước khi chạy; log, hash nguồn dữ liệu và hash artifact được giữ lại. Lượt V5 cuối có snapshot mã nguồn trước khi train.

## Kiểm chứng cuối

- `python -m pytest -q`: **592 passed, 5 failed, 2 warnings**, 73,07 giây. Cả 26 test retraining mới đều đạt.
- Sau khi cập nhật sidecar, chạy lại các hợp đồng runtime/dữ liệu/retraining: **67 passed**, 5,30 giây. Smoke với đầu vào tổng hợp một trạm và tám trạm đều nạp đủ ba session ONNX, nạp hiệu chuẩn không lỗi và trả 24 bước dự báo hữu hạn.
- Năm lỗi còn lại đúng các nhóm đã tồn tại trước retrain: ba kiểm tra chất lượng M1 đang triển khai và hai kiểm tra SVD top-6 < 90%. SVD dữ liệu vẫn khoảng 98,17%; retrain trọng số không làm thay đổi SVD đầu vào. Không sửa/ngắt các assertion này để báo suite đạt.
- Build chéo cấu hình WiFi/HTTP bằng PlatformIO 6.2.0, Espressif32 8.0.0, Arduino ESP32 3.3.12 và Xtensa GCC 14.2.0: **thành công**, 35,75 giây; RAM tĩnh 48.444 byte, flash 1.012.783 byte. Không upload firmware. Lần gọi đầu thiếu `PYTHONPATH` cho subprocess của PlatformIO; đã sửa môi trường và build lại thành công.
- Header/weights M1, M2, V5 và các checkpoint Full nghiên cứu giữ nguyên. Chỉ nhóm artifact M3 được thay; bản cũ ở `mlops/runs/2026-11-30-retraining/m3/previous-deployment/`.
- Inventory mới: `mlops/models/training_summary_report.json`. Kết quả tổng hợp bằng máy: `docs/reports/2026-11-30-retraining-results.json`.

Các log và artifact chính:

- M1, M3, M2: `mlops/runs/2026-11-30-retraining/<model>/`.
- V5 cuối: `mlops/runs/2026-11-30-retraining-v5-runtime-aligned/v5/`.
- Các lượt V5 chẩn đoán trước đó: `mlops/runs/2026-11-30-retraining/v5/` và `mlops/runs/2026-11-30-retraining-v5-fixed/v5/`.

## Chạy các lượt sau

```powershell
python mlops/scripts/retrain_verified_models.py
python mlops/scripts/retrain_verified_models.py --models m3
python mlops/scripts/artifact_release.py --all-models --report mlops/models/training_summary_report.json
```

Entrypoint mới mặc định tạo thư mục run có thời gian UTC; không ghi đè một thư mục run đã tồn tại. Các trainer riêng vẫn giữ API cũ; dùng entrypoint mới để kiểm định ứng viên trước khi cập nhật artifact triển khai.

Phần cứng hiện vẫn thiếu đường thu CO2/VOC thật. Giữ hợp đồng chỉ dùng phép đo hợp lệ: thiếu khí thì PM ở `raw_degraded`, không bịa đủ sáu kênh để bật dự báo. Cần dữ liệu đối chứng đúng cảm biến triển khai và kỳ test mới để tiếp tục nâng chất lượng M1/M2/V5; các kết quả trên chưa phải nghiệm thu toàn hệ thống ngoài thực địa.
