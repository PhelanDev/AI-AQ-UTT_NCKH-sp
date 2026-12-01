# Sửa nguồn dữ liệu và đường huấn luyện M1/M3

Ngày 30/11/2026, workspace `D:\AQ`.

**Đã sửa code, huấn luyện ứng viên và chạy lại kiểm thử. Chưa đạt mục tiêu hết lỗi chất lượng model.** Kết quả cuối: **651 test đạt, 5 chưa đạt, 0 skip**. Không đổi các ngưỡng nghiệm thu, không phát hành thêm trọng số và không thay CSV nguồn để làm test đạt.

## Những thay đổi đã thực hiện

### M1

- Khôi phục chính xác timestamp, mã cảm biến và mã site cho toàn bộ **15.000 mẫu EPA train** bằng cách tái lập lấy mẫu của bộ sinh cũ và đối chiếu số liệu từng dòng với file gốc. Có 12 mã cảm biến thuộc 7 site trong phần đã khôi phục. CSV không khớp sẽ báo lỗi thay vì được gán nguồn theo phỏng đoán.
- Chọn selection EPA theo timestamp nguồn, giữ cùng timestamp trong cùng fold và loại các mẫu fit cách selection không quá 48 giờ. Selection simulation vẫn ngẫu nhiên; không gọi toàn bộ selection là chia theo thời gian.
- Phần EPA có **13.442 mẫu fit, 1.501 mẫu selection, 57 mẫu bị loại do gap**. Fit kết thúc lúc `2022-11-22T18:00:00`; selection bắt đầu `2022-11-24T19:00:00`, cách nhau 49 giờ. Timestamp theo quy ước của CSV nguồn.
- Giữ normalizer trên fit fold và xuất đúng checkpoint đã chọn. Tổng fit là 93.087 mẫu; selection là 10.350 mẫu. Checkpoint được chọn ở epoch 10 trong ngân sách 80; early stopping ở epoch 35.
- Lưu `epa_training_lineage.json` và hash nguồn cùng metadata. Thêm chẩn đoán giới hạn output trên nhãn selection, ghi rõ đó không phải dự đoán của model.
- Sửa cả hai đường staging: `retrain_verified_models.py` và `artifact_release.train_staged_lite`. Thư mục tạm phải có module phục hồi nguồn và CSV đối chứng gốc. Kiểm thử subprocess đã xác nhận import được trong thư mục tạm khi bỏ `PYTHONPATH`.

### M3 và bộ tải dữ liệu

- Hai downloader Hà Nội ghép AQ/thời tiết theo timestamp, từ chối kênh thiếu, NaN/Inf, timestamp trùng và dữ liệu không đầy đủ. Không còn tự điền PM/nhiệt độ/độ ẩm bằng hằng số khi API thiếu giá trị.
- Downloader xuất riêng `*_grid_context.csv` cùng manifest nói rõ dữ liệu bối cảnh theo tọa độ; không ghi đè CSV huấn luyện M3. Thiếu một nhóm tọa độ sẽ dừng trước khi thay file.
- Thêm lệnh nhập CSV đo với manifest của tám thiết bị. Bộ nhập kiểm tra danh tính thiết bị, đủ sáu kênh đo, fold thời gian, tám chuỗi khác nhau và không phải bản sao affine; không dùng CO/NO₂ thay CO₂/VOC. CO₂ bằng 0 bị từ chối đối với nguồn khai báo là cảm biến vật lý.
- CSV hợp lệ được giữ nguyên byte, kèm manifest SHA-256. Loader kiểm tra hash lại trước khi đọc, từ chối file bối cảnh và phát hiện file đã đổi sau khi nhận. Khai báo nguồn của bên cung cấp không được gọi là chứng nhận thực địa độc lập.
- Thêm `--m3-data` cho đường retrain. Có kiểm thử khôi phục file cũ khi bước thay manifest báo lỗi. Thay nhiều file không có tính nguyên tử khi mất điện; hash giúp phát hiện bộ file không khớp.

Hướng dẫn sử dụng: `docs/model-data-recovery.md`.

## Kết quả huấn luyện và kiểm định

Ứng viên M1 với selection theo thời gian:

| Chỉ số | Kết quả |
|---|---:|
| Overall R² | 0,835194 |
| EPA R² | 0,650733 |
| EPA MAE, µg/m³ | 2,509310 |
| EPA RMSE, µg/m³ | 3,653717 |
| RH >75% R² | 0,873312 |
| Sai lệch hệ số native/Python tối đa | 2,3842 × 10⁻⁷ |
| Sai lệch PM native/Python tối đa | 3,8147 × 10⁻⁵ |

Parity, lượng tử và metadata khớp. EPA R² vẫn thấp hơn **0,795**, nên ứng viên bị từ chối phát hành. So với ứng viên trước có EPA R² 0,641457, R² EPA tăng nhẹ; MAE EPA lại kém hơn mức 2,475935 trước đó. Không phải cải thiện đồng đều mọi chỉ số.

Đã thử thêm **92.089 mẫu EPA có nhãn đối chứng từ giai đoạn fit**, loại các dòng đã có trong mẫu train và không lấy dữ liệu sau ranh giới thời gian fit. Tổng fit tăng lên **185.176 mẫu**, vẫn giữ selection cũ. Kiến trúc không đổi, 833 tham số; gas là proxy ngẫu nhiên theo phân phối bộ sinh cũ, không phải số đo CO₂/VOC. Chọn epoch 5 rồi khóa checkpoint/scaler trước khi mở CSV test. Kết quả EPA R² **0,645297**, MAE **2,451414**, overall R² **0,825407**, RH >75% R² **0,853674**. Thêm dữ liệu chưa giúp qua gate; đây là thử nghiệm chẩn đoán, không được xuất thành bản triển khai.

Hai thử nghiệm khác chỉ trên source train dùng mạng lớn hơn và input log đã được lưu: output bounded đạt selection R² khoảng 0,63833; output PM không bị chặn hệ số đạt khoảng 0,68747 trên fold riêng của thử nghiệm đó. Không so trực tiếp các fold khác nhau và không xem đây là bằng chứng rằng mọi mô hình đều không thể đạt yêu cầu.

M3 tiếp tục bị chặn **trước optimizer**, vì CSV có bốn chuỗi khác nhau cho tám nhãn. Nhóm trùng là `STATION_01`, `STATION_02`, `STATION_03`, `STATION_05`, `STATION_08`. Không tạo thêm trạm bằng nhiễu và không dùng dữ liệu thành phố khác thay cho các trạm Hà Nội.

## Kiểm chứng cuối

- Suite đầy đủ sau thay đổi code cuối: **651 passed, 5 failed, 4 warnings**, 88,11 giây. Có **27 test mới** trong `tests/test_source_remediation_contracts.py`; tất cả đạt. Không skip hoặc xfail các điều kiện chưa đạt.
- Ba lỗi M1 vẫn đo header V1 đang triển khai: EPA R² khoảng 0,078731; một test còn kiểm tra overall và RH cao. Không thay số đo của bản triển khai bằng metric ứng viên.
- Hai lỗi M3 vẫn phản ánh dữ liệu trùng chuỗi. Lệnh nhập mới đã được thử bằng fixture có khai báo rõ là dữ liệu kiểm thử; chưa có tám nguồn đo thực địa mới được nhận hoặc phát hành.
- Thử gọi API thật cho một tọa độ, `past_days=1`: ghép thành công 48 timestamp từ `2026-11-29T00:00` đến `2026-11-30T23:00`. Không ghi dataset và không coi đó là kiểm định tám cảm biến độc lập.
- So SHA-256: **24/24 file model/header/dữ liệu được bảo vệ giữ nguyên** so với baseline lượt cải tiến trước; inventory được loại khỏi phép đối chiếu này vì đã được cập nhật ở lượt trước. Các CSV train/test và CSV M3 trong baseline của lượt này cũng không đổi.
- `git diff --check` không phát hiện lỗi whitespace. Chưa commit, push hoặc nạp firmware; không có kiểm thử board/thực địa mới.

Các bài kiểm tra thất bại:

1. `TestEPACollocationEvaluation::test_out_of_time_epa_test_metrics`
2. `test_phase2_edge_real_epa_collocation_r2_above_080`
3. `test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080`
4. `TestM3Phase4EmpiricalAdversarial::test_distinct_station_sources_and_seed_invariant_clean_frames`
5. `test_phase4_autoencoder_distinct_station_sources_and_robust_anomaly_detection`

Để đóng ba điều kiện M1, cần ứng viên thực sự đạt các ngưỡng khi kiểm định native; những lượt huấn luyện hiện tại chưa làm được điều đó. Để đóng hai điều kiện M3, cần dữ liệu đủ tám nguồn đo phù hợp với schema và provenance được kiểm tra. Pipeline hiện đã có đường nhận dữ liệu đó. Firmware hiện chưa cung cấp đầy đủ CO₂/VOC vật lý, nên không thể dùng training để thay phần đo còn thiếu.

## Bằng chứng

Thư mục `mlops/runs/2026-11-30-source-remediation/` lưu:

- `verified-run/m1/`: source snapshot, training log, checkpoint/header/params và đánh giá ứng viên.
- `verified-run/m1/mlops/models/epa_training_lineage.json`: toàn bộ mapping đã khôi phục.
- `m1-final-verification.json`: kiểm định lại native của ứng viên.
- `final-guard-verification/m3/`: kết quả từ chối trước optimizer.
- `expanded-fit-diagnostic.json` và script/scaler/checkpoint tương ứng: thử mở rộng fit EPA.
- `source-diagnostic-True.json`, `source-diagnostic-False.json`: thử nghiệm chỉ trên source train.
- `full-pytest-final.log`, `full-pytest-final.xml`, `pytest-final-execution.json`: suite cuối, log UTF-8.
- `protected-artifacts.json`, `baseline-hashes.json`: đối chiếu artifact và dữ liệu.

`docs/reports/2026-11-30-source-remediation.json` chứa số liệu máy đọc được và hash các file bằng chứng. Test lịch sử đã được xem trong các lượt trước; không có tuyên bố kiểm thử mù hoặc nghiệm thu thực địa.
