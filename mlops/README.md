# MLOps Pipeline: Huấn Luyện Ngoại Tuyến & Dữ Liệu Nghiên Cứu

Bản trưng bày hiện dùng một trạm `STATION_01`, dự báo Holt giảm dần và cảnh báo biến động Theil–Sen/MAD trên gateway. Không cần train hay nạp autoencoder tám trạm để khởi động web. `train_all_lite.py` và bộ retrain mặc định bỏ M3 tám trạm; chỉ chạy lại nhánh đó khi chỉ định rõ. Công cụ `scripts/compare_physical_calibrators.py` thử cây tăng cường, Extra Trees và Random Forest trên bốn đầu vào vật lý, ghi riêng ứng viên và không thay model ESP. Xem [báo cáo một trạm](../docs/reports/2026-11-30-single-station.md).

Thư mục này quản lý toàn bộ chu trình **MLOps nghiên cứu khoa học** của hệ thống quan trắc chất lượng không khí: từ thu thập và hợp nhất đa miền dữ liệu, kỹ nghệ đặc trưng vi khí hậu nồm ẩm, huấn luyện mạng học sâu (PyTorch), lượng tử hóa INT8 PTQ cho ESP32-S3, đến xuất các mô hình ONNX cho Raspberry Pi 5.

Các tên dataset và mô hình Robust ResMLP bên dưới thuộc nhánh nghiên cứu lịch sử. Số dòng, nguồn dữ liệu và kết quả lịch sử không chứng minh chất lượng bản Lite đang triển khai. Báo cáo artifact hiện hành là `models/training_summary_report.json`; hướng dẫn khởi chạy và các giới hạn phần cứng nằm trong README ở thư mục gốc.

---

## 📂 1. Cấu Trúc Thư Mục
```
mlops/
├── data/                        # Dữ liệu thực nghiệm đa miền (112.117 mẫu đối chuẩn)
│   ├── unified_megaset.csv      # Bộ dữ liệu hợp nhất 5 nguồn khí hậu (BAM-1020 ground truth)
│   ├── real_collocation_hourly.csv  # 159.660 dòng đo đối chứng thực tế US EPA AQS
│   ├── real_collocation_daily.csv   # Dữ liệu đối chuẩn 24-hr US EPA
│   ├── indonesia_tropical_colocation.csv # Dữ liệu khí hậu nhiệt đới xích đạo Đông Nam Á
│   ├── chamber_calibration_purpleair.csv # Dữ liệu buồng thử nghiệm nồm ẩm cực đoan (RH > 90%)
│   ├── epa_national_50pairs.zip # Dữ liệu nén 50 cặp trạm tham chiếu
│   ├── data_fusion_megaset.py   # Script hợp nhất và tiền xử lý dữ liệu
│   └── align_field_co_location.py # Script gióng hàng tọa độ trạm thực địa
├── models/                      # Trọng số mô hình và siêu tham số
│   ├── robust_resmlp_19k.pt     # Trọng số PyTorch mô hình Robust ResMLP (19.297 tham số)
│   ├── robust_resmlp_19k_params.json # Siêu tham số Min-Max Scaler và kết quả 5-Fold CV
│   ├── central_forecaster.onnx  # Mô hình dự báo Dilated TCN + Bi-GRU định dạng ONNX
│   └── central_autoencoder.onnx # Mô hình Multi-Station Deep Autoencoder định dạng ONNX
└── scripts/                     # Mã nguồn huấn luyện & công cụ đồ thị xuất bản
    ├── train_robust_resmlp_19k.py # Huấn luyện mô hình biên Robust ResMLP 19k (5-Fold CV)
    ├── quantize_19k_int8.py     # PTQ nghiên cứu, xuất riêng model_data_19k.h
    ├── generate_publication_figures.py # Sinh biểu đồ nghiên cứu học thuật chuẩn IEEE/Nature (300 DPI)
    └── run_training.bat         # Script tự động hóa toàn bộ pipeline huấn luyện
```

---

## 🚀 2. Hướng Dẫn Thực Hiện Pipeline MLOps

### Bước 1: Huấn luyện Mạng Biên Robust ResMLP 19k (ESP32-S3)
```bash
python mlops/scripts/train_robust_resmlp_19k.py
```
- Sử dụng hàm mất mát HuberLoss kết hợp kỹ thuật Data Jittering chống hiện tượng overfitting.
- Tài liệu nghiên cứu cũ ghi $R^2 \ge 0.9685$ và giảm $95.0\%$ RMSE ở dải nồm ẩm. Lần sửa này không tái lập các số liệu đó; chúng không phải kết quả của header Lite hiện tại.

### Bước 2: Lượng Tử Hóa INT8 & Xuất Header C++ Cho Vi Điều Khiển
```bash
python mlops/scripts/quantize_19k_int8.py
```
- CLI hiện xuất riêng `esp/include/model_data_19k.h`. Đây là artifact nghiên cứu, không phải header Lite mà `tinyml_edge_engine.cpp` đang dùng. Không đổi tên hoặc chép đè lên `model_data.h`.

### Kiểm định và phát hành bản Lite hiện tại

Lượt retrain ngày 30/11/2026 đã hoàn tất: chỉ M3 đủ điều kiện cập nhật. MAE tái tạo PM2.5 trên phần test của lượt đó giảm từ 19,6820 xuống 2,8501 µg/m³. M1 V2 đạt overall R²=0,86286 nhưng EPA R²=0,58977, chưa đạt 0,795; M2/V5 bị giữ lại do sai số test gộp kém hơn bản cũ. Xem `../docs/reports/2026-11-30-model-retraining.md` để phân biệt artifact đang dùng với ứng viên và các giới hạn dữ liệu.

Lượt cải tiến tiếp theo phát hiện CSV M3 chỉ có bốn chuỗi khác nhau cho tám nhãn trạm. Trainer và luồng phát hành mới chặn bản sao chính xác/affine trước optimizer; SVD chỉ còn là chẩn đoán. M1 đã cân bằng loss theo domain, bảo vệ nhóm selection yếu nhất và xuất đúng checkpoint/scaler đã chọn: EPA R² lên 0,64146, MAE xuống 2,47594 µg/m³, nhưng R² tổng thể giảm so với ứng viên trước và EPA vẫn thiếu ngưỡng. Không thay thêm model đang dùng. Chi tiết và kết quả 624 test đạt / 5 chưa đạt ở `../docs/reports/2026-11-30-model-improvements.md`.

Entrypoint được khuyến nghị cho các lượt sau là `python mlops/scripts/retrain_verified_models.py`: tách train/chọn checkpoint/calibration/test, lưu ứng viên và log trong `mlops/runs/`, kiểm định từng nhóm trước khi thay, sao lưu/rollback và trả mã lỗi nếu có ứng viên chưa đạt. Có thể chọn riêng bằng `--models m3`. Lượt V5 mới sửa khởi tạo để tránh horizon ReLU chết và khớp PM delta đầu cửa sổ với runtime.

Đã khôi phục chính xác timestamp, mã cảm biến và mã site cho 15.000 mẫu EPA train từ file đối chứng gốc; M1 dùng selection EPA theo thời gian với gap >48 giờ, còn simulation giữ selection ngẫu nhiên. Ứng viên tiếp theo đạt EPA R²=0,65073, vẫn bị từ chối phát hành. Hai downloader Hà Nội hiện chỉ xuất `*_grid_context.csv`, ghép AQ/thời tiết theo timestamp và dừng khi thiếu dữ liệu; không ghi đè CSV M3. Lệnh nhập dữ liệu đo và tùy chọn `--m3-data` được mô tả ở [hướng dẫn phục hồi dữ liệu](../docs/model-data-recovery.md).

[Báo cáo phục hồi nguồn mới nhất](../docs/reports/2026-11-30-source-remediation.md) ghi nhận 651 test đạt, 5 điều kiện chất lượng model còn chưa đạt và thử nghiệm bổ sung 92.089 mẫu EPA fit vẫn không qua gate. Trọng số đang dùng giữ nguyên.

`python mlops/scripts/artifact_release.py --all-models --report mlops/models/training_summary_report.json` chỉ kiểm định artifact sẵn có, không huấn luyện. Báo cáo đo lại C++ từ đúng checkpoint/scaler/header Lite, ghi SHA-256 và tách parity khỏi chất lượng theo domain. Với mô hình Pi, báo cáo kiểm tra `.pt`/ONNX ở batch 1 và 3; metric chất lượng từ metadata được ghi rõ là chưa tái đánh giá trên dataset.

`python mlops/scripts/train_all_lite.py` chạy M1 trong TEMP rồi yêu cầu compile, parity và chất lượng đạt trước khi thay ba file triển khai. Sau đó mới chạy M3, M2 và V5; các trainer trung tâm giữ cơ chế xuất file riêng. `train_all.py` và `run_training.bat` đều chuyển sang chuỗi Lite này. Exporter MultiSensor Full mặc định xuất `model_data_multisensor_full.h` và từ chối đích `model_data.h`.

Header Lite hiện có 784 byte trọng số INT8, tổng constants 1.056 byte; bias và activation là float32. Kết quả native hiện tại: overall R²=0,73884/MAE=7,09007/RMSE=13,45309 trên 8.674 mẫu hợp lệ; EPA-tail R²=0,07873/MAE=3,87592 trên 3.000 mẫu. Nhãn EPA dựa trên quy ước 3.000 dòng cuối của bộ sinh CSV, không thay cho kiểm chứng nguồn dữ liệu độc lập. Các ngưỡng chất lượng hiện chưa đạt; `--require-quality` trả mã lỗi để chặn release.

`calibrate_prediction_intervals.py` xuất thêm sidecar cho checkpoint trung tâm đã khóa, không sửa trọng số. Runtime kiểm tra SHA-256 của checkpoint và normalizer, phương pháp hậu xử lý, đơn vị và 24 horizon trước khi dùng quantile residual có dấu. Coverage trên fold hiệu chuẩn cũ được công bố là coverage thực nghiệm, không phải kiểm thử độc lập: fold này đã từng tham gia chọn checkpoint. Trainer mới tách riêng fold chọn mô hình và fold hiệu chuẩn theo thời gian.

Loader M3 ghép đủ 8 nhóm trạm theo timestamp, từ chối dữ liệu thiếu/trùng/không hữu hạn và công khai CO2/VOC proxy của CSV cũ. Receipt của checkpoint hiện tại ràng buộc hash artifact và báo cáo thực thi lịch sử; không chứng minh tám thiết bị độc lập. Các lượt train mới bị chặn vì CSV chỉ có bốn chuỗi khác nhau. SVD chỉ là chẩn đoán, không còn là tiêu chí nghiệm thu độc lập nguồn. Dữ liệu nhập qua manifest nguồn đo phải có đủ kênh đo, không dùng CO/NO₂ thay CO₂/VOC; loader kiểm tra lại hash trước khi đọc.

### Bước 3: Sinh Đồ Thị & Biểu Đồ Báo Cáo Khoa Học (300 DPI)
```bash
python mlops/scripts/generate_publication_figures.py
```
- Các hình ảnh xuất bản được lưu trực tiếp vào thư mục `docs/figures/`.
