# Cải tiến huấn luyện M1 và kiểm định dữ liệu M3

Ngày 30/11/2026, workspace `D:\AQ`. Đây là lượt tiếp theo sau `2026-11-30-model-retraining.md`.

**Đã cải tiến code và chạy huấn luyện/kiểm thử thật. Chưa phát hành thêm trọng số.** Ứng viên M1 mới cải thiện EPA nhưng vẫn chưa đạt ngưỡng. M3 được phát hiện có nguồn đầu vào trùng, nên lượt huấn luyện mới bị chặn trước optimizer. Model M3 phát hành ở lượt trước vẫn giữ nguyên file; kết quả tái tạo của lượt đó không chứng minh có tám nguồn đo độc lập.

## 1. Thay đổi M1

- Cân bằng đóng góp hai domain theo số mẫu và phương sai target của **fit fold**. Loss PM dùng MSE chuẩn hóa theo domain, cộng 0,1 lần loss hệ số C cân bằng. Mục tiêu cũ dễ bị nhóm mô phỏng có nhiều mẫu và nồng độ lớn chi phối.
- Chọn checkpoint theo R² thấp nhất trong ba nhóm selection: mô phỏng, EPA và RH > 75%. Một nhóm tốt không còn che được nhóm yếu qua trung bình có trọng số.
- Giữ đúng checkpoint và scaler đã được đánh giá. Bỏ lượt refit bằng seed/scaler khác sau khi chọn epoch. Scaler chỉ fit trên 93.145 mẫu fit; 10.349 mẫu selection không tham gia tối ưu hoặc fit scaler.
- Sửa mô tả provenance: bộ sinh dùng `random.sample` trong phần EPA train trước khi ghi CSV. Thứ tự 1.500 dòng EPA selection cuối **không phải thứ tự thời gian**. CSV hợp nhất không còn timestamp/site ID, nên lượt này chỉ có selection phân tầng theo domain; không tuyên bố validation theo thời gian.
- Giữ kiến trúc 8 → 32 → 16 → 1, 833 tham số và semantics hiệu chỉnh V2 đã có. Không thay C++ engine, header đang triển khai hoặc giới hạn hệ số `[0,25; 1,05]`.

### Kết quả trên cùng bộ test lịch sử

| Chỉ số | M1 V1 đang dùng | Ứng viên V2 lượt trước | Ứng viên V2 lượt này |
|---|---:|---:|---:|
| R² toàn bộ | 0,738837 | 0,862856 | 0,837650 |
| R² EPA | 0,078731 | 0,589768 | **0,641457** |
| MAE EPA, µg/m³ | 3,875923 | 2,752230 | **2,475935** |
| RMSE EPA, µg/m³ | 5,934022 | 3,959775 | **3,701915** |
| R² mô phỏng | 0,638269 | 0,807961 | 0,769066 |
| R² nhóm RH > 75% | 0,524836 | 0,885582 | 0,872702 |

EPA cải thiện so với ứng viên trước, nhưng có đánh đổi: R² tổng thể, mô phỏng và nhóm RH cao giảm. Không mô tả đây là cải thiện đồng đều trên mọi domain. EPA R² vẫn dưới **0,795**, nên quality gate từ chối phát hành. Các ngưỡng EPA/overall/RH và MAE không bị hạ.

Lượt mới dùng seed 42, hai thread CPU, AdamW `lr=0.002`, `weight_decay=1e-5`, batch 512, ngân sách 80 epoch. Early stopping ở epoch 37; khôi phục epoch 12. Có 79.645 mẫu mô phỏng và 13.500 mẫu EPA trong fit; selection gồm 8.849 mẫu mô phỏng và 1.500 mẫu EPA.

Checkpoint xuất ra đã được nạp lại và tái tạo đúng metric selection, với EPA R² khoảng 0,432982; kiểm tra scaler khớp chính xác min/max của fit fold. Kiểm định native C++ của ứng viên đo sai lệch hệ số tối đa khoảng `2,98e-7`, sai lệch PM tối đa `2,29e-5`; parity, tổn thất lượng tử và đối chiếu metadata đều đạt. Tổng constants vẫn 1.056 byte, gồm 784 byte trọng số INT8.

Các thử nghiệm chẩn đoán chỉ mở train CSV: loss cân bằng với input hiện tại, input log và một mạng EPA riêng lớn hơn. Input log không tốt hơn lựa chọn cuối nên không thêm transform hay phiên bản firmware mới. Công thức cuối được chọn từ fit/selection trước khi mở test. Bộ test lịch sử đã được dùng ở các lượt trước; đây **không phải kiểm thử mù hay dữ liệu thực địa mới**.

## 2. Phát hiện và sửa kiểm định M3

Kiểm tra toàn bộ CSV có 2.280 timestamp cho mỗi nhãn trạm. Sau khi sắp xếp theo timestamp, nhóm **STATION_01, STATION_02, STATION_03, STATION_05, STATION_08** giống hệt nhau trên PM2.5, PM10, nhiệt độ, độ ẩm, CO và NO₂. Hash chuỗi của năm nhãn trạm giống nhau; cả tám nhãn chỉ có **bốn chuỗi khác nhau**. Bốn chuỗi khác nhau cũng chưa tự chứng minh bốn thiết bị đo độc lập.

- Thêm kiểm tra bản sao chính xác và bản sao affine theo từng kênh của cả nhóm sáu kênh. Một lượng nhiễu cỡ một ULP float32 không giúp bản sao vượt kiểm tra.
- Phân biệt thời tiết dùng chung với bản sao toàn bộ trạm: hai kênh nhiệt độ/độ ẩm giống nhau không tự làm trạm bị kết luận là bản sao nếu các kênh còn lại có biến thiên riêng.
- Tính quality trên fit fold, không thêm nhiễu vào dữ liệu sạch. Ghi hash CSV, số chuỗi khác nhau, các nhóm trùng và phạm vi provenance vào metadata.
- Chặn cả entrypoint retrain có kiểm định và trainer autoencoder cũ trước optimizer/ghi artifact. Quality được tính lại từ array thực tế, không tin cờ `passed` trong metadata do caller cung cấp.
- Đổi hai test M3 sang yêu cầu tám chuỗi trạm khác nhau và không là bản sao affine, đồng thời giữ kiểm tra đầu vào sạch không thay đổi theo seed. SVD được lưu làm chẩn đoán; bỏ cách suy luận độc lập nguồn đo chỉ từ ngưỡng phương sai tùy ý. **Hai test này vẫn thất bại trên CSV hiện tại**, với thông báo trực tiếp bốn chuỗi / tám yêu cầu.
- Inventory hiện tại có `current_training_data_check.eight_distinct_series_requirement_met=false`. Receipt của lượt M3 trước vẫn xác nhận thực thi và hash artifact lịch sử, không được diễn giải thành nghiệm thu độc lập nguồn đo.

SVD top-6 ở hai test dùng loader mặc định vẫn khoảng 98,1739%; fit fold của lượt retrain có holdout riêng là 98,1133%. Hai tỷ lệ khác nhau do phạm vi fit khác nhau, không phải trọng số model làm thay đổi dữ liệu.

Lượt xác nhận guard cuối trả `release_decision=rejected`, `optimizer_started=false`, giữ nguyên model đang dùng. Không tải lại hoặc ghi đè CSV; không tạo thêm trạm bằng nhiễu, không phát hành lại M3 từ dữ liệu trùng nguồn.

## 3. Kiểm chứng cuối

- `python -m pytest -q --tb=short`: **624 passed, 5 failed, 4 warnings**, 80,67 giây. Có 32 test hợp đồng mới đạt; không skip/xfail các tiêu chí chất lượng chưa đạt.
- Ba lỗi M1 tiếp tục đo model V1 đang triển khai, không lấy metric ứng viên để thay thế. Hai lỗi M3 hiện nêu đúng nhóm nguồn bị trùng, thay vì chỉ báo SVD cao.
- So sánh SHA-256 với baseline của lượt này: 24 file model/header/dữ liệu được bảo vệ giữ nguyên. Một file inventory được cập nhật có chủ đích. Không đổi checkpoint, ONNX, params, sidecar của model đang triển khai hay dữ liệu nguồn.
- `git diff --check` không phát hiện lỗi whitespace. Chưa commit, push, nạp firmware hoặc kiểm thử board trong lượt này.
- Lượt pytest toàn bộ đầu tiên dừng ở collection vì bản sao file test trong thư mục lưu baseline. Đã đổi đuôi bản lưu sang `.py.snapshot`, giữ bằng chứng lỗi và chạy lại suite; kết quả cuối ở trên là lượt sau khi sửa collection và cập nhật các contract.

Các file bằng chứng:

- `mlops/runs/2026-11-30-m1-m3-improvement/verified-run/m1/`: source snapshot, log, checkpoint/header/params ứng viên và đánh giá thực thi.
- `mlops/runs/2026-11-30-m1-m3-improvement/m1-current-verification.json`: kiểm định lại ứng viên bằng verifier hiện tại.
- `mlops/runs/2026-11-30-m1-m3-improvement/selected-checkpoint-round-trip.json`: khớp checkpoint/scaler/metric selection sau xuất file.
- `mlops/runs/2026-11-30-m1-m3-improvement/complete-source-station-audit.json`: fingerprint chuỗi toàn CSV.
- `mlops/runs/2026-11-30-m1-m3-improvement/final-guard-verification/m3/`: source snapshot và kết quả chặn trước optimizer.
- `mlops/runs/2026-11-30-m1-m3-improvement/full-pytest.log`: kết quả suite cuối.
- `mlops/runs/2026-11-30-m1-m3-improvement/protected-hashes.json`: đối chiếu file được bảo vệ.
- `docs/reports/2026-11-30-model-improvements.json`: tổng hợp bằng máy và hash bằng chứng.

## 4. Phần còn thiếu

Để qua ba tiêu chí M1 cần tiếp tục cải thiện EPA mà không làm hỏng các nhóm còn lại; cần phục hồi timestamp/site ID từ dữ liệu đối chứng và kiểm tra trên kỳ dữ liệu mới. Kết quả hiện tại chưa cho phép phát hành ứng viên.

Để nghiệm thu M3 theo yêu cầu tám nguồn đo, cần dữ liệu có provenance của tám nguồn cảm biến độc lập. Đổi nhãn trạm hoặc bổ sung nhiễu vào bốn chuỗi không đáp ứng yêu cầu này. CO₂/VOC vật lý chưa được tích hợp ở firmware; proxy CO/NO₂ trong dữ liệu huấn luyện không thay thế phần cứng đó.
