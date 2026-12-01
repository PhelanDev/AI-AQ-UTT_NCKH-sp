# Thử nghiệm đạt ngưỡng hiệu chỉnh PM — 30/11/2026

Đã có ứng viên vượt ngưỡng trên **3.000 mẫu EPA lịch sử**: R² **0,819323**, MAE **1,775095 µg/m³**. Riêng 350 mẫu EPA có RH >75%, R² đạt **0,819890**. Đây là kết quả của mô hình dùng lịch sử cảm biến quá khứ, không phải trọng số ESP đang chạy.

**Chưa đạt toàn bộ điều kiện phát hành.** Cả hai ứng viên đã khóa và đánh giá đều không đạt overall và nhóm RH cao của benchmark hỗn hợp. Không thay trọng số firmware, không hạ ngưỡng và không bỏ ba test chất lượng còn lỗi. Chế độ trưng bày một trạm được giữ nguyên.

## Kết quả test lịch sử

| Mô hình | EPA R² | EPA MAE, µg/m³ | Overall R² | RH >75% R² |
|---|---:|---:|---:|---:|
| ESP V1 đang dùng, đo native | 0,078731 | 3,875923 | 0,738837 | 0,524836 |
| Random Forest ở lượt trước | 0,761846 | 1,965869 | 0,308617 | −0,111183 |
| Tổ hợp vật lý + lịch sử, chọn theo EPA | **0,819323** | **1,775095** | 0,354182 | −0,104648 |
| CatBoost lịch sử, chọn đồng thời các miền | **0,812563** | **1,838534** | 0,571162 | −0,001642 |
| Ngưỡng giữ nguyên | ≥0,795 | ≤3 | ≥0,80 | ≥0,80 |

Benchmark có 8.674 mẫu dùng được: 3.000 EPA và 5.674 mô phỏng. Nhóm RH >75% có 2.558 mẫu, gồm 350 EPA và 2.208 mô phỏng; không được nhầm chỉ số RH cao tổng hợp với riêng EPA RH cao.

Tổ hợp chọn theo EPA sử dụng lịch sử thật của các dòng EPA; các dòng mô phỏng của lần đánh giá đó được coi là cold start vì CSV đã xáo trộn không có danh tính luồng. Lượt CatBoost chung sau đó đã khôi phục lịch sử ở cả các nguồn mô phỏng. Hai lượt có phạm vi đầu vào khác nhau, không phải phép so sánh chỉ thay thuật toán.

Các giai đoạn test lịch sử này đã từng được xem ở các lượt trước. Kết quả không phải kiểm thử mù hoặc nghiệm thu thực địa mới, và dữ liệu EPA không xác nhận hiệu năng trên thiết bị PMS7003 đang trưng bày.

## Hướng mới đã thực hiện

Đã chạy thêm **22 cấu hình** và các tổ hợp validation:

- Bảy cấu hình học sai số sau hồi quy tuyến tính vật lý: CatBoost depth 5/7/9, XGBoost depth 3/5/7 và Random Forest residual.
- Sáu cấu hình hồi quy affine cục bộ với 32/128/512 láng giềng và hai thang đo độ lệch PM.
- Ba CatBoost dùng lịch sử vật lý với depth 5/7/9.
- Ba mức cân bằng giữa hai miền với đầu vào vật lý tức thời.
- Ba mức cân bằng giữa hai miền với lịch sử vật lý đã khôi phục cho cả mô phỏng.

Các mô hình mới không dùng CO₂/VOC giả lập, công thức PM ratio của bộ sinh EPA, mã trạm, mã site hoặc ngày tuyệt đối làm đặc trưng. Mã cảm biến chỉ dùng để tách trạng thái lịch sử.

Mô hình lịch sử có 19 đặc trưng: bốn giá trị hiện tại `[PM đã lọc đôi, chênh lệch PM, nhiệt độ, RH]`, EWMA của bốn giá trị này ở thang 2/6/24 giờ và ba độ lệch PM hiện tại so với EWMA. Khoảng cách thời gian điều khiển suy giảm EWMA; gap >24 giờ reset trạng thái, không điền khoảng trống. Không dùng nhãn chuẩn quá khứ hoặc mẫu cảm biến tương lai làm đầu vào.

## Chọn mô hình và khóa artifact

EPA dùng 106.093 mẫu fit và 11.832 mẫu selection, giữ gap >48 giờ. Fit kết thúc `2022-11-25T12:00:00`; selection bắt đầu `2022-11-27T13:00:00`. Timestamp giữ quy ước của CSV nguồn.

Trên cùng fold này, Random Forest cũ đạt R² 0,684945; tổ hợp mới đạt R² **0,728363**, MAE **1,480389**. Tổ hợp được chọn bằng validation, gồm khoảng 45,87% Random Forest, 3,61% CatBoost lịch sử depth 5 và 50,51% CatBoost lịch sử depth 9. Các thành phần có trọng số bằng hoặc gần 0 vẫn được ghi trong manifest để giữ dấu vết lựa chọn.

Manifest và hash model được ghi trước dự đoán test. Lần replay đầu dừng vì hai trường hợp cùng cảm biến và timestamp có PM/RH giống nhau nhưng T lệch dưới 0,001°C. Đã thêm chế độ dung sai nhiệt độ được khai báo rõ: không cập nhật EWMA hai lần, giữ nguyên từng đầu vào hiện tại và vẫn từ chối xung đột PM/RH hoặc sai khác T lớn hơn dung sai. Không đổi CSV nguồn hoặc nhãn.

Manifest v2 ghi thay đổi chính sách và hash encoder mới. Đã đối chiếu **117.925 hàng đặc trưng fit/selection** và xác nhận không đổi từng giá trị so với trước sửa; trọng số các model không đổi. Lần dừng đầu không tạo dự đoán test.

Đối với mô phỏng, đã tái lập bộ sinh và đối chiếu đúng toàn bộ số liệu của **88.541 dòng train** và **5.688 dòng test** trước khi dùng danh tính/thời gian nguồn. Có 88.494 dòng train mô phỏng dùng được theo đúng điều kiện PM cũ; không đưa các dòng PM không hợp lệ vào trạng thái. Không dùng phép ghép gần đúng hoặc tự tạo chuỗi lịch sử. Selection mô phỏng vẫn là ngẫu nhiên 10%; không gọi toàn bộ phép chia là holdout theo thời gian.

CatBoost chung được chọn bằng khoảng cách xấu nhất tới cả bốn ngưỡng. Cấu hình được chọn có exponent 0,5, 2.200 cây; validation EPA R² 0,725045, overall R² 0,829303, RH cao R² 0,718878. Sau khi khóa, test xác nhận EPA qua ngưỡng nhưng hai gate còn lại chưa qua.

## Điểm còn lỗi

Chẩn đoán sau khi khóa cho thấy tổ hợp EPA đạt R² 0,819890 trên EPA RH cao, trong khi mô phỏng RH cao có R² −0,604204. CatBoost chung cải thiện miền mô phỏng khô lên 0,747695 nhưng mô phỏng RH cao vẫn −0,453596; riêng EPA RH cao của ứng viên chung giảm còn 0,667446. Vì vậy không được coi cải thiện EPA tổng thể là đã giải quyết mọi điều kiện.

Các nhãn mô phỏng hiện phụ thuộc những yếu tố thành phần hạt/khí mà mô hình bốn kênh vật lý không nhận trực tiếp. Các thử nghiệm này chưa giải quyết được sự khác biệt đó. Không kết luận đây là giới hạn toán học của mọi thuật toán.

Model hiện hành còn có gate RH/CO₂ V1; kiểm định native riêng trong lượt này vẫn ghi EPA R² 0,078731. Không thay metric của ứng viên vào báo cáo model đang triển khai. Các ứng viên mới là hồi quy PM không âm trên Python/Pi, chưa được xuất và kiểm định native ESP, cũng không phải mạng 833 tham số cũ.

## Mã và kiểm thử

- `mlops/scripts/causal_calibration.py`: encoder vật lý, trạng thái EWMA một luồng, replay tách cảm biến và bốn gate không làm tròn metric.
- `mlops/scripts/evaluate_causal_calibrator.py`: kiểm tra hash recipe/model/nguồn/encoder, khôi phục chính xác lineage EPA và đánh giá recipe đã khóa; từ chối ghi vào thư mục triển khai/dữ liệu.
- `tests/test_causal_calibration.py`, `tests/test_causal_calibrator_evaluation.py`: **72 test mới đạt**, gồm nextafter tại ngưỡng, dtype, scalar/batch, số cửa sổ khác mặc định, dữ liệu sai, thứ tự thời gian, ảnh hưởng mẫu tương lai, tách luồng, duplicate và artifact bị sửa.
- Probe model joblib thật: chia batch/đảo thứ tự trên năm mẫu, sai khác tối đa **1,78 × 10⁻¹⁵ µg/m³**. Đây là probe Python, không phải native ESP hoặc đo bo mạch.
- Suite đầy đủ: **759 passed, 3 failed, 0 skipped, 3 warnings**. Ba lỗi vẫn là các gate chất lượng M1 đo header V1 đang dùng. Không skip/xfail hoặc sửa ba bài kiểm tra này.
- **24/24** file checkpoint/header/dữ liệu được bảo vệ giữ nguyên so với baseline cải tiến trước, loại trừ inventory vốn đã đổi ở lượt trước. CSV EPA cũng giữ nguyên hash đã khóa. Không commit, push hoặc nạp firmware.

Đánh giá lại một recipe có sẵn bằng thư mục đầu ra mới:

```powershell
python mlops/scripts/evaluate_causal_calibrator.py --manifest mlops/runs/2026-11-30-threshold-push/frozen-ensemble-v2.json --historical-test mlops/data/multisensor_test_set.csv --output mlops/runs/2026-11-30-threshold-push/recheck-new-directory
```

Các thư viện CatBoost/XGBoost được ghim trong `mlops/requirements-experiments.txt`; runtime trưng bày không import chúng. Các script nghiên cứu và artifact được giữ trong `mlops/runs/2026-11-30-threshold-push/`.

## Bằng chứng chính

- `historical-evaluation-v2/evaluation.json`: tổ hợp đạt EPA R² 0,819323.
- `joint-historical-evaluation/evaluation.json`: CatBoost chung có lịch sử ở mọi miền.
- `domain-diagnostics.json`: tách EPA/mô phỏng và RH cao/thấp.
- `frozen-ensemble-v2.json`, `joint-historical-evaluation/frozen-joint.json`: lựa chọn và hash trước dự đoán test.
- `active-native-verification.json`: checkpoint/header hiện hành được kiểm định riêng, đường dẫn thuộc `mlops/models` và `esp/include`.
- `full-pytest.log`, `full-pytest.xml`, `pytest-execution.json`: suite thực chạy.
- `protected-artifacts.json`, `loaded-artifact-probe.json`: bảo toàn model/dữ liệu và probe artifact thật.
- `docs/reports/2026-11-30-threshold-push.json`: chỉ số máy đọc và hash bằng chứng.
