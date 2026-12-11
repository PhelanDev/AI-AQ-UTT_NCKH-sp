# Tài Liệu & Báo Cáo Nghiên Cứu Khoa Học (NCKH)

Thư mục này quản lý toàn bộ báo cáo khoa học, bản vẽ kỹ thuật phần cứng, biểu đồ trực quan hóa và bộ công cụ tự động tạo lập tài liệu nghiệm thu.

---

## 📂 1. Cấu Trúc Thư Mục
```
docs/
├── reports/                     # Các tài liệu tổng hợp và báo cáo khoa học chính thức
│   ├── Bao_Cao_Ban_Dau_NCKH_Edge_AI.docx # Báo cáo khoa học ban đầu (Đầy đủ biểu đồ 300 DPI)
│   ├── Bao_Cao_Huong_Di_Quy_Trinh_Edge_AI.docx
│   ├── Bao_Cao_Tong_Hop_Du_An_Va_GPIO_AirGradient_OpenAir.docx
│   ├── Tai_Lieu_Ky_Thuat_Huong_Di_Quy_Trinh_Edge_AI_Hop_Quan_Trac.docx
│   ├── Tong_Quan_Du_An_AirGradient_OpenAir_Pi5_AI.docx
│   ├── [nckh-air-quality-esp32s3-edge-ai-architecture.md](./reports/nckh-air-quality-esp32s3-edge-ai-architecture.md) # Living Architecture (ESP32-S3, Pinout & FSM 15p)
│   ├── [nckh-ai-tinyml-architecture-and-training.md](./reports/nckh-ai-tinyml-architecture-and-training.md)      # Living AI & Training Specs (TinyML INT8 & Central DL)
│   └── [nckh-ke-hoach-firmware-esp32s3-va-chu-ky-15p-pi5.md](./reports/nckh-ke-hoach-firmware-esp32s3-va-chu-ky-15p-pi5.md) # Kế hoạch Firmware ESP32-S3 & Chu kỳ 15 phút (Deep Sleep / Pi 5 Kriging)
├── hardware/                    # Bản thiết kế phần cứng và danh mục linh kiện
│   └── AirGradient_OpenAir_Final_CustomBOM.xlsx # Bảng BOM chi tiết từng linh kiện, chi phí, footprint
├── figures/                     # Hình vẽ kiến trúc & biểu đồ mô hình hóa (chuẩn xuất bản 300 DPI)
│   ├── fig1_robust_resmlp_architecture.png
│   ├── fig2_residual_block_skip_connection.png
│   ├── fig3_adaptive_humidity_gating.png
│   └── fig4_bounded_output_activation.png
└── generators/                  # Bộ script Python tự động kết xuất văn bản Word (.docx)
    ├── build_clean_accessible_report.py
    ├── build_academic_report_docx.py
    ├── build_human_scientific_report.py
    ├── build_practical_edge_ai_doc.py
    ├── generate_bulletproof_edge_ai_doc.py
    └── generate_focused_edge_ai_doc.py
```

---

## 🛠️ 2. Hướng Dẫn Tái Tạo Báo Cáo Word
Để sinh lại văn bản báo cáo khoa học hoàn chỉnh nhất từ mã nguồn:
```bash
python docs/generators/build_clean_accessible_report.py
```
File xuất ra sẽ được cập nhật trực tiếp tại `docs/reports/Bao_Cao_Ban_Dau_NCKH_Edge_AI.docx`.

---

## 3. Bộ tài liệu bàn giao AI — 03/12/2026

Điểm vào là [mục lục bàn giao AI](./ai-handover/README.md); thư mục [ai-handover/](./ai-handover/) tập hợp tài liệu chi tiết.

| Nội dung | Đường dẫn |
|---|---|
| Cách chạy code, Gateway, demo và MLOps | [03 — Hướng dẫn chạy code và quy trình MLOps](./ai-handover/03-huong-dan-chay-code-va-quy-trinh-mlops.md) |
| Kết quả, kiểm thử và giới hạn | [04 — Kết quả thực nghiệm, đánh giá và giới hạn](./ai-handover/04-ket-qua-thuc-nghiem-danh-gia-va-gioi-han.md) |
| Tài liệu bàn giao Word | [Tai_Lieu_Ban_Giao_Mo_Hinh_AI_AQ_2026-12-03.docx](./reports/Tai_Lieu_Ban_Giao_Mo_Hinh_AI_AQ_2026-12-03.docx) |
| Script tạo hình bàn giao | [generate_ai_handover_figures.py](./generators/generate_ai_handover_figures.py) |
| Script dựng tài liệu Word bàn giao | [build_ai_handover_docx.py](./generators/build_ai_handover_docx.py) |

Chạy demo bàn giao từ thư mục gốc `D:\AQ` sau khi cài môi trường Python 3.12:

```powershell
python mlops/scripts/demo_ai_handover.py --mode full
```

Các mode riêng là `edge`, `forecast`, `anomaly`, `summary`; dùng `--json-out` để ghi báo cáo JSON.
Đọc giới hạn và trạng thái kiểm thử trong tệp 04 trước khi dùng số liệu làm căn cứ nghiệm thu.
