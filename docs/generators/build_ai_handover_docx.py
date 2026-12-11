"""Build the publication-ready Vietnamese AI handover Word document for D:/AQ."""
from __future__ import annotations

import hashlib
import json
import sys
import unicodedata
from pathlib import Path

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt

from build_progress_roadmap_docx import (
    BLUE,
    INK,
    MUTED,
    NAVY,
    _add_bullet,
    _add_callout,
    _add_figure,
    _add_h1,
    _add_h2,
    _add_p,
    _add_table,
    _mark_row_header_and_nosplit,
    _set_cell_margins,
    _set_cell_shading,
    _set_run_font,
)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from pi.personalized_health import demo_personalized_health

MODELS = ROOT / "mlops/models"
OUT = ROOT / "docs/reports/Tai_Lieu_Ban_Giao_Mo_Hinh_AI_AQ_2026-12-03.docx"
REPORT_DATE = "03/12/2026 (cập nhật 05/12/2026)"

# Recorded verification snapshot from 03/12-05/12/2026 repository checks and demo run.
RECORDED_TESTS = {
    "pytest_summary": "912 passed, 3 failed, 3 warnings (142,20 giây)",
    "pytest_failed_names": [
        "tests/test_challenger_m1_r2_adversarial.py::TestEPACollocationEvaluation::test_out_of_time_epa_test_metrics",
        "tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_collocation_r2_above_080",
        "tests/test_deep_learning_upgrade_4phases.py::test_phase2_edge_real_epa_and_overall_multinoise_r2_above_080",
    ],
    "cpp_15min": "18/18 đạt (biên dịch g++ C++17 trên Windows)",
    "cpp_m1": "APPROVE (tất cả hợp đồng parity và giới hạn bộ nhớ đạt)",
    "chrome_smoke": "PASS (Chrome 158.0.8127.108, viewport 390 px, gồm thẻ #cardPersonalizedHealth, 0 lỗi JS)",
}

RECORDED_DEMO = {
    "edge": [
        ("Khô bình thường (RH = 55%, CO₂ = 420 ppm)", "35,50", "32,55", "0,2574", "tinyml"),
        ("Nồm ẩm (RH = 92%, CO₂ = 420 ppm)", "100,00", "39,73", "0,2500", "tinyml"),
        ("SGP41 raw tick = 30.000 (> 1.089)", "40,50", "40,50", "null", "raw_degraded"),
    ],
    "horizons": [
        ("+1h", "56,59", "52,99", "62,53", "111"),
        ("+3h", "58,06", "47,26", "71,67", "113"),
        ("+6h", "57,45", "44,04", "77,25", "112"),
        ("+12h", "41,38", "28,69", "65,43", "83"),
        ("+24h", "51,19", "35,68", "74,73", "102"),
    ],
    "anomaly": {
        "normal_score": "3,4432",
        "spike_score": "12,0678",
        "threshold": "6,0",
        "expected": "105,95",
    },
    "host_cpu_ms": ("1,31 ms", "0,31 ms"),
    "pt_onnx_diff": "2,6643e-5 µg/m³",
    "advisory_summary": (
        "VN-AQI hiện tại 120 (Kém); đỉnh dự báo 24h là AQI 130 sau 19 giờ. "
        "Giảm thời gian và cường độ vận động ngoài trời, tránh khu vực nhiều bụi."
    ),
}


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _add_table_safe(doc, headers, rows, widths, right_align_cols=None):
    _add_table(doc, headers, [[str(v) for v in r] for r in rows], widths, right_align_cols=right_align_cols)


def _add_code_box(doc, title: str, lines: list[str]):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.52)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    _set_cell_shading(cell, "F8FAFC")
    _set_cell_margins(cell, top=95, bottom=95, left=150, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'  <w:left w:val="single" w:sz="12" w:space="0" w:color="2B4C7E"/>'
            f'  <w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f'  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f'  <w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f"</w:tcBorders>"
        )
    )
    _mark_row_header_and_nosplit(tbl.rows[0])

    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(4)
    _set_run_font(p0.add_run(title), size=9.8, bold=True, color=BLUE)

    for idx, line in enumerate(lines):
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.5 if idx < len(lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.12
        _set_run_font(p.add_run(line), name="Consolas", size=8.8, color=INK)

    _add_p(doc, "", space_before=0, space_after=4)


def _page(doc, heading: str):
    doc.add_page_break()
    _add_h1(doc, heading)


def _audit(doc):
    paragraphs = list(doc.paragraphs)

    def walk_tables(tables):
        for tbl in tables:
            for row in tbl.rows:
                for cell in row.cells:
                    yield from cell.paragraphs
                    yield from walk_tables(cell.tables)

    paragraphs.extend(walk_tables(doc.tables))
    for section in doc.sections:
        for container in (
            section.header,
            section.footer,
            section.first_page_header,
            section.first_page_footer,
        ):
            paragraphs.extend(container.paragraphs)
            paragraphs.extend(walk_tables(container.tables))

    for para in paragraphs:
        txt = para.text
        if any(tok in txt for tok in ("**", "###", "```")):
            raise ValueError(f"Con sot cu phap Markdown tho: {txt[:120]}")
        if any(tok in txt.lower() for tok in (".gemini", "\\brain\\", "\\scratch\\", "scratch\\")):
            raise ValueError(f"Lo duong dan noi bo trong bao cao: {txt[:120]}")
        if any(unicodedata.category(ch) == "Cf" for ch in txt):
            raise ValueError("Phat hien ky tu Unicode an (Cf)")
    if len(doc.inline_shapes) != 5:
        raise ValueError(f"Can dung 5 hinh anh nhung, hien co {len(doc.inline_shapes)}")


def build_report() -> Path:
    params = {p.stem: _read_json(p) for p in sorted(MODELS.glob("*_params.json"))}
    single = params["single_station_forecaster_params"]
    lite = params["standard_mlp_lite_params"]
    health_p = params["personalized_health_risk_params"]
    m2 = params["central_forecaster_params"]
    m3 = params["central_autoencoder_params"]
    v5 = params["central_unified_ai_params"]
    res19k = params["robust_resmlp_19k_params"]
    ms_res = params["multisensor_resmlp_params"]

    summary = _read_json(MODELS / "training_summary_report.json")
    interval = _read_json(MODELS / "single_station_forecaster_interval_calibration.json")["interval_calibration"]
    threshold = _read_json(ROOT / "docs/reports/2026-11-30-threshold-push.json")
    physical = _read_json(ROOT / "docs/reports/2026-11-30-single-station.json")

    models = summary["models"]
    m1 = models["M1_Edge_TinyML_ESP32S3"]
    m2_sum = models["M2_Forecaster_Pi5"]
    m3_sum = models["M3_Autoencoder_Pi5"]
    v5_sum = models["V5_Hierarchical_Central_AI"]

    doc = docx.Document()
    doc.core_properties.title = "Tài liệu bàn giao mô hình AI AQ_Lite"
    doc.core_properties.subject = "Nghiên cứu mô hình AI, đặc tả kỹ thuật, hướng dẫn chạy mã nguồn và kết quả kiểm chứng"
    doc.core_properties.author = "Nhóm nghiên cứu AI-AQ-UTT"

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    sec.top_margin, sec.bottom_margin = Inches(0.8), Inches(0.8)
    sec.left_margin, sec.right_margin = Inches(0.95), Inches(0.8)
    sec.header_distance = sec.footer_distance = Inches(0.35)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size, normal.font.color.rgb = "Times New Roman", Pt(11.5), INK
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Times New Roman")

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _set_run_font(hp.add_run(f"AI-AQ-UTT • Tài liệu bàn giao mô hình AI • {REPORT_DATE}"), size=8.5, italic=True, color=MUTED)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for label, instr in (("Trang ", "PAGE"), (" / ", "NUMPAGES")):
        _set_run_font(fp.add_run(label), size=9.0, color=MUTED)
        node = parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="{instr}"/>')
        r = OxmlElement("w:r")
        t = OxmlElement("w:t")
        t.text = "1"
        r.append(t)
        node.append(r)
        fp._p.append(node)
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    doc.settings.element.append(upd)

    # Cover Page
    _add_p(doc, "TRƯỜNG ĐẠI HỌC CÔNG NGHỆ GIAO THÔNG VẬN TẢI (UTT)", bold=True, size=13.0, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=24, space_after=6)
    _add_p(doc, "Trạm quan trắc thử nghiệm 54 Triều Khúc, Thanh Xuân, Hà Nội", size=11.0, color=BLUE, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=40)
    _add_p(doc, "TÀI LIỆU BÀN GIAO HỆ SINH THÁI MÔ HÌNH AI", bold=True, size=21.0, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    _add_p(doc, "VÀ HƯỚNG DẪN CHẠY CHƯƠNG TRÌNH", bold=True, size=19.0, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
    _add_p(
        doc,
        "Đề tài: Nghiên cứu và phát triển hệ thống giám sát chất lượng không khí thông minh tích hợp AI và IoT",
        bold=True, size=13.5, color=BLUE, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=30,
    )
    _add_callout(
        doc,
        f"Thông tin phiên bản bàn giao • Ngày {REPORT_DATE}",
        [
            "Phạm vi báo cáo: Nghiên cứu lựa chọn mô hình học máy và học sâu, đặc tả kiến trúc toàn bộ mô hình trong kho mã nguồn, hướng dẫn chạy chương trình, kết quả thực nghiệm và giới hạn trung thực.",
            "Nhiệm vụ báo cáo Thứ 7 (05/12/2026) — Phụ trách phần AI (Chất): Trả lời rõ hệ thống dùng mô hình gì, vì sao chọn, mã nguồn tổ chức ra sao và cách chạy kiểm chứng chương trình.",
            "Cấu hình triển khai mặc định: Trạm đơn STATION_01 (2 × PMS7003 + SHT40 trên ESP32-S3; Gateway Raspberry Pi 5 chạy GRU 4 kênh, Theil-Sen/MAD và phân loại VN-AQI QĐ 1459/QĐ-TCMT).",
            f"Trạng thái kiểm chứng gần nhất: {RECORDED_TESTS['pytest_summary']}; {RECORDED_TESTS['cpp_15min']}; {RECORDED_TESTS['chrome_smoke']}.",
            "Lưu ý trung thực: Mô hình hiệu chuẩn tại biên M1 chưa đạt ngưỡng R² 0,80 ở 3 bài kiểm tra cổng chất lượng; chưa thực hiện nạp firmware và đo hiệu năng trực tiếp trên mạch ESP32-S3 và Raspberry Pi 5 ngoài thực địa.",
        ],
    )
    _add_p(doc, "Hà Nội, tháng 12 năm 2026", italic=True, size=11.0, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=28)

    # Page 2: Executive Summary & 6-goal mapping
    _page(doc, "Tóm tắt điều hành và đối chiếu 6 mục tiêu đề tài")
    _add_p(
        doc,
        "Tài liệu này tổng hợp đầy đủ phần AI của dự án AQ_Lite phục vụ bàn giao kỹ thuật và báo cáo tiến độ ngày Thứ 7. Hệ thống tách biệt rõ luồng đang vận hành mặc định cho một trạm thực tế (Active) với các mô hình nghiên cứu đa trạm (Research) và nhóm thử nghiệm hiệu chuẩn (Experimental), tránh gán nhầm chỉ số nghiên cứu cho phần mềm đang chạy.",
    )
    _add_table_safe(
        doc,
        ["Mục tiêu đề tài theo bảng phân công", "Thành phần AI & mã nguồn đảm nhiệm", "API & kết quả kiểm chứng"],
        [
            (
                "1. Nghiên cứu cảm biến và phương pháp đo PM2.5, PM10, CO₂, VOC, nhiệt độ, độ ẩm",
                "Khai thác 4 kênh vật lý thực lắp (2 × PMS7003, SHT40); SenseAir S8 và SGP41 ở chế độ tùy chọn. Kiểm tra miền đầu vào 8 chiều trong esp/src/tinyml_edge_engine.cpp.",
                "POST /api/telemetry; thiếu kênh khí giữ null và chuyển raw_degraded; test chu kỳ C++17 đạt 18/18.",
            ),
            (
                "2. Thiết kế, chế tạo hệ thống đo và xử lý dữ liệu trên nền tảng ESP32/IoT",
                "Firmware chu kỳ 15 phút (làm ấm 30 giây, đo 30 mẫu lọc trimmed mean 20%, ngủ sâu 868 giây) và kernel M1 StandardMLPLite INT8 0-heap tại esp/src/main_firmware.cpp và esp/include/model_data.h.",
                "Challenger M1 C++ đạt APPROVE; parity số học đạt 2,29e-5 µg/m³; chất lượng R² M1 hiện dưới 0,80.",
            ),
            (
                "3. Xây dựng hệ thống thu thập, truyền và giám sát dữ liệu thời gian thực",
                "Hàng đợi RTC offline gửi bù theo ACK (< 2.048 B), lưu bền vững SQLite theo sự kiện thời gian đo tại pi/telemetry_store.py và phục vụ HTTP/Leaflet tại pi/web_server.py.",
                "GET /api/status, /api/telemetry, /api/map; Chrome 158.0.8127.91 smoke test đạt PASS.",
            ),
            (
                "4. Nghiên cứu, xây dựng mô hình AI phân loại / dự báo chất lượng không khí",
                "Mô hình mặc định SingleStationForecasterNet (GRU dư 1 tầng, 9 đặc trưng từ 4 kênh, 4.920 tham số) tại pi/single_station_model.py và pi/single_station_engine.py; phân loại VN-AQI QĐ 1459.",
                "GET /api/forecast; Holdout VN MAE 14,32 µg/m³ (R² +1h = 0,907), vượt Persistence và Damped Holt; parity ONNX 1,19e-7.",
            ),
            (
                "5. Xây dựng chức năng cảnh báo và khuyến nghị sức khỏe dựa trên kết quả đo và phân tích AI",
                "Phát hiện biến động Theil-Sen/MAD, khuyến nghị VN-AQI chung (pi/air_quality_advisory.py) và mô hình AI y tế cá nhân hóa PersonalizedHealthRiskNet (14->32->16->4, ONNX) kèm hiệu chỉnh phản hồi SQLite và thẻ cảnh báo cỡ lớn #cardPersonalizedHealth.",
                "GET /api/advisory; GET/POST /api/health/profiles, /api/health/assess, /api/health/feedback; kiểm thử Chrome PASS.",
            ),
            (
                "6. Thực nghiệm, đánh giá độ ổn định, chính xác của hệ thống và hiệu quả mô hình AI",
                "Pipeline kiểm định artifact_release.py, demo một lệnh mlops/scripts/demo_ai_handover.py (--mode full/health), bộ 915 ca pytest và 22 cấu hình thí nghiệm hiệu chuẩn.",
                "912 passed, 3 failed (thuộc 3 cổng chất lượng M1 cố ý giữ nguyên); 51 hiện vật khóa SHA-256 nguyên vẹn.",
            ),
        ],
        [2.00, 2.52, 2.00],
    )
    _add_callout(
        doc,
        "Điểm cốt lõi cần báo cáo vào Thứ 7",
        [
            "1. Dùng mô hình gì: Tầng biên ESP32-S3 dùng StandardMLPLite INT8 (833 tham số, 1.056 B hằng số); tầng Gateway Raspberry Pi 5 chạy mặc định SingleStationForecasterNet (GRU dư 1 tầng 4 kênh, 4.920 tham số, ONNX 22,29 KB), PersonalizedHealthRiskNet (MLP 14->32->16->4, 1.076 tham số, ONNX) cho cảnh báo y tế từng người dùng, Theil-Sen/MAD và VN-AQI QĐ 1459. Nhánh nghiên cứu 8 trạm (M2, M3, V5) tắt mặc định ở cấu hình 1 trạm.",
            "2. Code chạy ra sao: Chạy trọn luồng bằng một lệnh duy nhất `python mlops/scripts/demo_ai_handover.py --mode full` hoặc khởi chạy máy chủ Gateway thực tế bằng `python -m pi.web_server 8080`.",
        ],
    )

    # Section 1
    _page(doc, "1. Cơ sở nghiên cứu và ma trận lựa chọn mô hình AI")
    _add_p(
        doc,
        "Kiến trúc phần mềm được phân tầng theo đúng năng lực tính toán và ràng buộc bộ nhớ của hai thiết bị đích. Thiết bị biên ESP32-S3 WROOM-1 chỉ có 512 KB SRAM và phải thức dậy định kỳ từ chế độ ngủ sâu, do đó phần suy luận tại biên yêu cầu mô hình cực nhỏ, không cấp phát bộ nhớ động (0-heap) trong kernel suy luận và có cơ chế hạ cấp an toàn khi thiếu kênh đo. Máy chủ Raspberry Pi 5 đảm nhiệm lưu trữ chuỗi thời gian, gom mẫu 15 phút thành chuỗi theo giờ, chạy dự báo đa bước qua ONNX Runtime hoặc PyTorch và cung cấp giao diện giám sát.",
    )
    _add_table_safe(
        doc,
        ["Thông số mục tiêu", "Cảm biến thiết kế", "Trạng thái tại STATION_01", "Vai trò trong pipeline AI đang chạy"],
        [
            ("PM2.5 (µg/m³)", "2 × Plantower PMS7003", "Đang lắp đặt", "Kênh chính cho M1, GRU 4 kênh, Theil-Sen/MAD và VN-AQI"),
            ("PM10 (µg/m³)", "2 × Plantower PMS7003", "Đang lắp đặt", "Tạo tỷ lệ PM2.5/PM10 cho M1 và đặc trưng đầu vào GRU"),
            ("Nhiệt độ (°C)", "Sensirion SHT40 (I2C)", "Đang lắp đặt", "Tính điểm sương cho M1 và kênh khí hậu đầu vào GRU"),
            ("Độ ẩm tương đối (%)", "Sensirion SHT40 (I2C)", "Đang lắp đặt", "Đầu vào cổng bù ẩm V1 của M1 và đầu vào GRU"),
            ("CO₂ (ppm)", "SenseAir S8 (UART)", "Driver tùy chọn", "Nếu vắng mặt giữ null; M1 chuyển raw_degraded; GRU không dùng"),
            ("VOC / NOx", "Sensirion SGP41 (I2C)", "Driver tùy chọn", "Raw ticks vượt 1.089 buộc M1 hạ cấp raw_degraded; GRU không dùng"),
        ],
        [1.25, 1.45, 1.25, 2.57],
    )
    _add_h2(doc, "1.1. Ma trận so sánh và cơ sở lựa chọn thuật toán")
    _add_p(
        doc,
        "Với mỗi bài toán con, nhóm nghiên cứu đối chiếu các họ thuật toán theo bốn tiêu chí: dữ liệu đầu vào thực sự có trên phần cứng, sai số thực nghiệm trên tập tách theo thời gian, chi phí lưu trữ và khả năng kiểm chứng parity giữa mô hình huấn luyện với mã nguồn nhúng.",
    )
    _add_table_safe(
        doc,
        ["Bài toán / Họ mô hình", "Ưu điểm chính", "Hạn chế trên phần cứng & dữ liệu", "Quyết định hiện hành"],
        [
            (
                "Hiệu chuẩn biên: Tuyến tính / Đa thức / Cây đơn",
                "Đơn giản, suy luận tức thì, dễ diễn giải quy tắc",
                "Khó mô hình hóa tương tác phi tuyến đa biến giữa độ ẩm cao và bụi mịn",
                "Không chọn làm mô hình chính; thiếu benchmark đồng nhất",
            ),
            (
                "Hiệu chuẩn biên: RF / CatBoost / HGB (Thí nghiệm)",
                "Đạt EPA R² tới 0,8193 (tổ hợp RF+CatBoost 19 đặc trưng)",
                "RF nặng 162,31 MB không nhúng được ESP32-S3; tụt mạnh ở miền RH > 75% mô phỏng",
                "Giữ ở nhánh Experimental trên Python/Pi; không phát hành",
            ),
            (
                "Hiệu chuẩn biên: StandardMLPLite INT8",
                "Chỉ 833 tham số (1.056 B hằng số C++), parity C++/Python 2,29e-5 µg/m³",
                "Chất lượng hiện tại chưa đạt ngưỡng R² 0,80 ở cả overall, EPA và mùa ẩm",
                "Active tại biên với khóa an toàn raw_degraded khi thiếu kênh",
            ),
            (
                "Hiệu chuẩn biên: RobustResMLP 19k",
                "19.297 tham số, dung lượng biểu diễn cao hơn MLP nhỏ",
                "Kích thước gấp 23 lần M1; chưa có kiểm định parity trên đường ống firmware hiện hành",
                "Lưu tại nhánh Research; không dùng thay M1 Lite",
            ),
            (
                "Dự báo 24h: Persistence / Damped Holt",
                "Không cần huấn luyện, chi phí bằng 0, dễ làm đường cơ sở",
                "Sai số tăng nhanh sau +3 giờ; R² giảm xuống 0,061 và -0,640 trên holdout VN",
                "Dùng làm baseline đối chiếu bắt buộc cho GRU",
            ),
            (
                "Dự báo 24h: ARIMA / LightGBM / Transformer / PatchTST",
                "Có thế mạnh ở từng cấu trúc chuỗi dài hoặc dữ liệu bảng nhiều đặc trưng",
                "Chưa có kết quả đo chuẩn hóa trên cùng bộ chia gộp 48 giờ; Transformer quá nặng cho Pi biên",
                "Hướng mở rộng đối chứng khi có dữ liệu thực địa dày hơn",
            ),
            (
                "Dự báo 24h: SingleStationForecasterNet (GRU dư)",
                "4.920 tham số, ONNX 22,29 KB, dự báo 24 bước một lần, MAE thấp nhất trên holdout",
                "Độ phủ P10/P90 trên tập test độc lập đạt 69,49% so với mức danh định 80%",
                "Active mặc định trên Gateway Raspberry Pi 5",
            ),
            (
                "Dị thường: Theil-Sen / MAD vs Autoencoder M3",
                "Theil-Sen bền vững ngoại lai cho 1 trạm; M3 nén 48D phân loại 4 dấu vết đa trạm",
                "M3 cần 8 trạm độc lập nhưng CSV Thanh Xuân hiện chỉ có 4 chuỗi phân biệt",
                "Active: Theil-Sen/MAD cho 1 trạm; M3 giữ ở nhánh Research",
            ),
            (
                "Cảnh báo y tế cá nhân: PersonalizedHealthRiskNet (MLP + ONNX)",
                "Kết hợp 6 thông số môi trường với bệnh nền, giờ ngoài trời, vận động và hiệu chỉnh SQLite",
                "Dữ liệu y tế gốc là nhãn dịch tễ (WHO/VN-AQI), không thay thế chẩn đoán lâm sàng bác sĩ",
                "Active trên Gateway Pi 5 kèm Hard Safety Floors & thẻ #cardPersonalizedHealth",
            ),
        ],
        [1.55, 1.55, 1.95, 1.47],
    )
    _add_figure(doc, "fig_handover_ai_ecosystem_map.png", "Hình 1. Kiến trúc hệ sinh thái AI hai tầng và ranh giới phân tách Active, Research, Experimental.")
    _add_figure(doc, "fig_handover_model_selection_matrix.png", "Hình 2. So sánh quy mô tham số học được và dung lượng artifact thực tế của các mô hình trong kho mã nguồn.")

    # Section 2
    _page(doc, "2. Đặc tả kỹ thuật toàn bộ các mô hình AI")
    _add_h2(doc, "2.1. Nhóm đang vận hành mặc định (Active Production)")
    _add_p(
        doc,
        "Luồng Active là cấu hình khởi động mặc định của firmware ESP32-S3 và máy chủ pi/web_server.py. Toàn bộ đường suy luận được thiết kế chỉ dựa vào 4 kênh vật lý thực lắp để tránh phụ thuộc dữ liệu giả lập.",
    )
    _add_bullet(
        doc,
        "SingleStationForecasterNet (Dự báo 24 giờ trên Pi 5): ",
        f"Kiến trúc gồm 1 tầng GRU(in_features=9, hidden_size=32) nối lớp tuyến tính Linear(32 -> 24), tổng cộng {single['total_params']:,} tham số (checkpoint 22.957 B, ONNX 22.285 B). Đầu ra dự báo phần tăng thêm delta cộng neo vào nồng độ PM2.5 cuối cửa sổ qua hàm kích hoạt ReLU(x[:, -1, 0:1] + delta) nhằm giữ tính liên tục vật lý.",
    )
    _add_bullet(
        doc,
        "Đặc trưng đầu vào & hàm mất mát: ",
        "9 đặc trưng gồm pm25, pm10, temp_c, rh_percent, diff_1h (biến thiên 1 giờ), hour_sin, hour_cos, month_sin, month_cos tính theo múi giờ Hà Nội (UTC+7). Huấn luyện bằng hàm mất mát SmoothL1Loss(beta=0,05) kèm trọng số suy giảm theo chân trời 0,985^h (h = 0..23), dừng sớm tại epoch 9 với best validation loss = 0,01266598.",
    )
    _add_bullet(
        doc,
        "Chống rò rỉ dữ liệu & hiệu chuẩn khoảng tin cậy: ",
        "Script train_single_station_forecaster.py băm SHA-256 chuỗi PM2.5 để tự động loại 2 trạm sao chép giống hệt HN_HOANKIEM (HN_DONGANH và BN_YENPHONG), chỉ giữ 4 chuỗi phân biệt (HANOI_GROUND, HN_HOANKIEM, HN_THANHXUAN, HP_DINHVU). Dữ liệu được chia gộp theo mốc thời gian chung với khoảng cách tối thiểu 48 giờ giữa Train (46.739 cửa sổ), Validation (2.073), Calibration (1.711) và Test (2.254; trong đó Hà Nội có 1.590 cửa sổ). Khoảng P10/P50/P90 lấy từ phân vị phần dư (observed - prediction) trên tập Calibration và khóa chặt vào model_sha256 cùng normalizer_sha256.",
    )
    _add_bullet(
        doc,
        "StandardMLPLite M1 (Hiệu chuẩn tại biên ESP32-S3): ",
        f"Mạng MLP 8 -> 32 -> 16 -> 1 dùng hàm kích hoạt ReLU, tổng cộng {m1['parameters']:,} tham số. Trọng số được lượng tử hóa đối xứng theo từng tầng sang INT8 (S = max(|W|)/127), trong khi bias, đầu vào chuẩn hóa Min-Max, phép cộng dồn và kích hoạt giữ ở float32. Tổng dung lượng hằng số nhúng trong esp/include/model_data.h là 1.056 B (784 B weights, 196 B biases, 64 B bounds, 12 B scales).",
    )
    _add_bullet(
        doc,
        "Cơ chế an toàn đa tầng của M1: ",
        "Đầu ra mạng được nén qua cổng vật lý C = 0,25 + 0,80 * sigmoid(raw_out) và phối hợp với cổng V1 dựa trên độ ẩm RH (ngưỡng chuyển tiếp 68%) và CO₂ (800 ppm). Trước khi suy luận, tinyml_inputs_in_trained_domain kiểm tra đủ 8 đặc trưng nằm trong [x_min, x_max]; đặc biệt kênh x[7] có cận trên 1.089, nên giá trị raw tick SGP41 (thường 25.000–35.000) hoặc tình huống vắng cảm biến khí sẽ tự động fail-closed về raw_degraded để giữ nguyên PM thô.",
    )
    _add_bullet(
        doc,
        "Theil-Sen / MAD (Phát hiện dị thường 1 trạm): ",
        "Sử dụng 12 giá trị giờ liền trước (loại trừ mốc hiện tại để không làm nhiễm đường nền), tính độ dốc trung vị từng cặp điểm (Theil-Sen) và thang nhiễu sigma = max(5, 1,4826 * MAD). Điểm bất thường score = |current - expected| / sigma; kích hoạt cảnh báo khi score > 6,0 với cause_status = UNDETERMINED_SINGLE_STATION.",
    )

    _add_table_safe(
        doc,
        ["Nhóm / Mô hình", "Tệp mã nguồn chính", "Kiến trúc & đầu vào", "Tham số", "Trạng thái"],
        [
            ("Active: SingleStationForecasterNet", "pi/single_station_model.py", "GRU(9→32) + Linear(32→24) dư", f"{single['total_params']:,}", "Mặc định trên Pi 5"),
            ("Active: StandardMLPLite M1", "esp/src/tinyml_edge_engine.cpp", "MLP 8→32→16→1 (ReLU, INT8)", f"{m1['parameters']:,}", "Mặc định trên ESP32-S3"),
            ("Active: Theil-Sen / MAD", "pi/single_station_engine.py", "Hồi quy bền vững 12 giờ + MAD", "Không học tham số", "Mặc định trên Pi 5"),
            ("Active: PersonalizedHealthRiskNet", "pi/personalized_health.py", "MLP 14→32→16→4 + hiệu chỉnh SQLite", "1.076", "Mặc định trên Pi 5 / Web UI"),
            ("Research: M2 Forecaster", "pi/forecasting_engine.py", "GRU 1 tầng 14→32→48 (tên lớp cũ)", f"{m2_sum['parameter_count']:,}", "Nghiên cứu (tắt mặc định)"),
            ("Research: M3 Autoencoder", "pi/anomaly_engine.py", "AE 48→32→16→32→48 + EMA 3σ", f"{m3_sum['parameter_count']:,}", "Nghiên cứu 8 trạm"),
            ("Research: V5 HierarchicalCentralAI", "pi/unified_model.py", "GRU 16→32 + 2 đầu ra (24×2 & 16)", f"{v5_sum['parameter_count']:,}", "Nghiên cứu đa nhiệm"),
            ("Research: RobustResMLP 19k", "mlops/scripts/train_robust_resmlp_19k.py", "ResMLP 5→96→96→96→1 (2 blocks)", f"{res19k['total_params']:,}", "Bản Full lịch sử"),
            ("Research: MultiSensorResMLP", "mlops/scripts/train_multisensor_resmlp.py", "ResMLP 8 đặc trưng, hidden 96", f"{ms_res['num_params']:,}", "Bản Full đa cảm biến"),
        ],
        [1.55, 1.55, 1.65, 0.72, 1.05],
        right_align_cols={3},
    )

    _add_h2(doc, "2.2. Nhóm nghiên cứu (Research) và nhóm thí nghiệm (Experimental)")
    _add_p(
        doc,
        "Nhánh Research lưu trữ các kiến trúc phục vụ kịch bản nhiều trạm hoặc dung lượng lớn khi triển khai trên mạng lưới rộng hơn. Lưu ý rằng lớp DilatedTCNBiGRUForecaster (M2) vẫn giữ tên lớp cũ để tương thích ngược, nhưng phần thân thực thi đã tinh giản thành 1 tầng GRU và đầu tuyến tính. Nhánh Experimental gồm compare_physical_calibrators.py (so sánh HistGradientBoosting 63/127 lá, ExtraTrees và Random Forest chỉ dùng 4 kênh vật lý) và causal_calibration.py (22 cấu hình RF, CatBoost, XGBoost sử dụng 19 đặc trưng lịch sử nhân quả EWMA 2/6/24 giờ). Tất cả các mô hình nhánh Research và Experimental đều không được tự động tải ở chế độ trạm đơn.",
    )

    _add_h2(doc, "2.3. Bảng kiểm soát toàn vẹn artifact và chữ ký SHA-256")
    _add_p(
        doc,
        "Toàn bộ chữ ký SHA-256 dưới đây được tính trực tiếp từ các tệp hiện hành trong kho mã nguồn tại thời điểm xuất tài liệu, phục vụ đối chiếu toàn vẹn khi bàn giao.",
    )
    hash_paths = [
        MODELS / "single_station_forecaster.pt",
        MODELS / "single_station_forecaster.onnx",
        MODELS / "single_station_forecaster_params.json",
        MODELS / "single_station_forecaster_interval_calibration.json",
        MODELS / "standard_mlp_lite.pt",
        MODELS / "standard_mlp_lite_params.json",
        ROOT / "esp/include/model_data.h",
        ROOT / "esp/src/tinyml_edge_engine.cpp",
        ROOT / "esp/include/tinyml_edge_engine.h",
        MODELS / "central_forecaster.pt",
        MODELS / "central_forecaster.onnx",
        MODELS / "central_autoencoder.pt",
        MODELS / "central_autoencoder.onnx",
        MODELS / "central_unified_ai.pt",
        MODELS / "central_unified_ai.onnx",
        MODELS / "robust_resmlp_19k.pt",
        MODELS / "personalized_health_risk.pt",
        MODELS / "personalized_health_risk.onnx",
        MODELS / "personalized_health_risk_params.json",
        MODELS / "training_summary_report.json",
    ]
    hash_rows = [(str(p.relative_to(ROOT)).replace("\\", "/"), _sha256(p)) for p in hash_paths if p.is_file()]
    hash_rows.append(("Normalizer GRU (digest logic trong metadata)", single["normalizer_sha256"]))
    _add_table_safe(doc, ["Đường dẫn tệp / Định danh", "Mã băm SHA-256"], hash_rows, [2.75, 3.77])
    for row in doc.tables[-1].rows[1:]:
        for idx, cell in enumerate(row.cells):
            for p in cell.paragraphs:
                for r in p.runs:
                    _set_run_font(r, name="Consolas" if idx == 1 else "Times New Roman", size=7.4 if idx == 1 else 8.6, bold=False)

    # Section 3
    _page(doc, "3. Phân loại VN-AQI QĐ 1459, phát hiện dị thường và khuyến nghị sức khỏe")
    _add_p(
        doc,
        "Để đáp ứng trực tiếp mục tiêu 4 và mục tiêu 5 của đề tài, module pi/air_quality_advisory.py cung cấp lớp phân loại chất lượng không khí theo Quyết định 1459/QĐ-TCMT và bộ suy diễn cảnh báo, khuyến nghị sức khỏe bằng tiếng Việt. Công thức quy đổi PM2.5 sang VN-AQI dùng chung giữa firmware C++ (display_mqtt_hal.cpp), cơ sở dữ liệu SQLite (telemetry_store.py) và động cơ suy luận trên Pi (spatial_temporal_engine.py), làm tròn half-up và kẹp trong khoảng [0, 500].",
    )
    _add_table_safe(
        doc,
        ["Khoảng VN-AQI", "Khoảng PM2.5 (µg/m³)", "Phân loại", "Mức API / Cảnh báo", "Khuyến nghị chính (cộng đồng & nhóm nhạy cảm)"],
        [
            ("0 – 50", "0 – 25", "Tốt (GOOD)", "#10B981 / none", "Duy trì hoạt động ngoài trời bình thường; nhóm nhạy cảm theo dõi cá nhân."),
            ("51 – 100", "> 25 – 50", "Trung bình (MODERATE)", "#F59E0B / info", "Giảm gắng sức nếu khó chịu; trẻ em và người bệnh tim phổi giảm vận động dài."),
            ("101 – 150", "> 50 – 80", "Kém (POOR)", "#F97316 / advisory", "Giảm thời gian hoạt động ngoài trời; nhóm nhạy cảm ưu tiên ở trong nhà."),
            ("151 – 200", "> 80 – 150", "Xấu (BAD)", "#EF4444 / warning", "Hạn chế ra ngoài, dùng khẩu trang lọc bụi vừa khít; nhóm nhạy cảm tránh vận động ngoài trời."),
            ("201 – 300", "> 150 – 250", "Rất xấu (VERY_BAD)", "#A855F7 / high", "Tránh hoạt động ngoài trời, chuyển sinh hoạt vào nơi có không khí sạch."),
            ("301 – 500", "> 250 – 500+", "Nguy hại (HAZARDOUS)", "#7F1D1D / critical", "Ở trong nhà lọc khí, tránh ra ngoài; tìm hỗ trợ y tế nếu khó thở hoặc đau ngực."),
        ],
        [0.85, 1.05, 1.05, 1.15, 2.42],
    )
    _add_h2(doc, "3.1. Quy tắc tổng hợp cảnh báo thông minh từ đo đạc và dự báo AI")
    _add_bullet(doc, "Fail-closed khi thiếu dữ liệu tươi: ", "Khi trạng thái trạm là NO_DATA, STALE (quá 30 phút) hoặc SENSOR_FAULT, build_health_advisory trả về status = UNAVAILABLE và không phát khuyến nghị dựa trên số đo cũ.")
    _add_bullet(doc, "Cảnh báo sớm theo đỉnh dự báo 24 giờ (FORECAST_WORSENING): ", "Khi GRU trả về đủ 24 giá trị hữu hạn và AQI tại giờ đỉnh > 100 đồng thời tăng bậc hoặc tăng tối thiểu 25 điểm so với hiện tại, hệ thống phát cảnh báo sớm kèm mốc giờ đỉnh (+1h..+24h) để người dùng chủ động điều chỉnh lịch sinh hoạt.")
    _add_bullet(doc, "Cảnh báo biến động đột ngột (TEMPORAL_ANOMALY): ", "Khi Theil-Sen/MAD vượt ngưỡng 6,0, mức cảnh báo nâng tối thiểu lên advisory nhưng ghi rõ mới xác định biến động bất thường theo thời gian trên 1 trạm, chưa quy kết nguyên nhân vật lý.")
    _add_bullet(doc, "Kênh khí tùy chọn CO₂ và VOC Index: ", "Chỉ kích hoạt CO2_ELEVATED (>= 1.000 ppm), CO2_HIGH (>= 2.000 ppm), VOC_ELEVATED (>= 150) hoặc VOC_HIGH (>= 250 trong miền 1..500) khi thiết bị thực sự gửi số đo hợp lệ; tuyệt đối không suy diễn khi giá trị là null.")
    _add_callout(
        doc,
        "Ví dụ kết quả phân tích từ GET /api/advisory (trích từ lần chạy demo thực tế)",
        [
            RECORDED_DEMO["advisory_summary"],
            "Tích hợp API: GET /api/advisory trả JSON đầy đủ phục vụ Dashboard và ứng dụng ngoài; phản hồi POST /api/telemetry giữ nguyên dưới 2.048 B để phù hợp bộ đệm nhận ACK của ESP32-S3.",
        ],
    )

    _add_h2(doc, "3.2. Mô hình AI cảnh báo y tế cá nhân hóa và thẻ cảnh báo Dashboard")
    health_demo = demo_personalized_health(58.0)
    bm = health_p["benchmarks"]
    _add_p(
        doc,
        f"Để khắc phục giới hạn của khuyến nghị chung một ngưỡng cho mọi người, hệ thống bổ sung mô hình học máy PersonalizedHealthRiskNet (MLP 14 -> 32 -> 16 -> 4, tổng cộng 1.076 tham số, xuất ONNX Opset 17 với parity {health_p['onnx_parity_max_diff']:.2e}). Mô hình kết hợp 6 kênh cảm biến môi trường với hồ sơ bệnh nền (dị ứng bụi mịn, hen suyễn/COPD, tim mạch, thai kỳ), độ tuổi, số giờ ở ngoài trời (0,25–12,0 giờ), cường độ vận động (rest/walk/run) và hệ số hiệu chỉnh nhạy cảm cá nhân lưu trong SQLite (health_profiles và symptom_feedback).",
    )
    _add_table_safe(
        doc,
        ["Thuật toán đối chuẩn trên tập test (n=4.928, gap 48h)", "Accuracy", "Macro-F1", "Recall nhóm High+Critical", "Nhận xét triển khai"],
        [
            ("Logistic Regression (baseline tuyến tính)", f"{bm['logistic_regression']['accuracy']:.4f}", f"{bm['logistic_regression']['macro_f1']:.4f}", f"{bm['logistic_regression']['high_critical_recall']:.4f}", "Đơn giản nhưng tách phi tuyến yếu hơn"),
            ("PersonalizedHealthRiskNet (MLP ONNX - Chọn)", f"{bm['personalized_health_mlp']['accuracy']:.4f}", f"{bm['personalized_health_mlp']['macro_f1']:.4f}", f"{bm['personalized_health_mlp']['high_critical_recall']:.4f}", "Nhẹ, xuất ONNX/PT parity < 1e-4, dễ hiệu chỉnh trực tuyến"),
            ("HistGradientBoostingClassifier", f"{bm['hist_gradient_boosting']['accuracy']:.4f}", f"{bm['hist_gradient_boosting']['macro_f1']:.4f}", f"{bm['hist_gradient_boosting']['high_critical_recall']:.4f}", "Độ chính xác cao nhất trên cây quyết định đối chứng"),
        ],
        [2.00, 0.78, 0.78, 1.15, 1.81],
        right_align_cols={1, 2, 3},
    )
    _add_table_safe(
        doc,
        ["Hồ sơ minh họa tại PM2.5 = 58,0 µg/m³", "Offset nhạy cảm", "Ngưỡng PM2.5 riêng", "Điểm rủi ro AI", "Mức cảnh báo cuối"],
        [
            ("Người trưởng thành khỏe mạnh", f"{health_demo['comparisons'][0]['profile']['personal_sensitivity_offset']:+.2f}", f"{health_demo['comparisons'][0]['personal_pm25_threshold']:.1f} µg/m³", f"{health_demo['comparisons'][0]['risk_score']:.4f}", health_demo['comparisons'][0]['risk_tier']),
            ("Dị ứng bụi mịn / Viêm mũi dị ứng", f"{health_demo['comparisons'][1]['profile']['personal_sensitivity_offset']:+.2f}", f"{health_demo['comparisons'][1]['personal_pm25_threshold']:.1f} µg/m³", f"{health_demo['comparisons'][1]['risk_score']:.4f}", health_demo['comparisons'][1]['risk_tier']),
            ("Dị ứng sau phản hồi triệu chứng nặng ở 32 µg/m³", f"{health_demo['after_severe_feedback_32ug']['profile']['personal_sensitivity_offset']:+.2f}", f"{health_demo['after_severe_feedback_32ug']['personal_pm25_threshold']:.1f} µg/m³", f"{health_demo['after_severe_feedback_32ug']['risk_score']:.4f}", health_demo['after_severe_feedback_32ug']['risk_tier']),
            ("Hen suyễn + Chạy bộ ngoài trời (2,5h)", f"{health_demo['comparisons'][2]['profile']['personal_sensitivity_offset']:+.2f}", f"{health_demo['comparisons'][2]['personal_pm25_threshold']:.1f} µg/m³", f"{health_demo['comparisons'][2]['risk_score']:.4f}", health_demo['comparisons'][2]['risk_tier']),
        ],
        [2.32, 0.95, 1.15, 0.95, 1.15],
        right_align_cols={1, 2, 3},
    )
    _add_figure(doc, "fig_handover_personalized_health.png", "Hình 5. Đối chuẩn phân loại 4 mức rủi ro của PersonalizedHealthRiskNet và sự dịch chuyển ngưỡng PM2.5 riêng theo hồ sơ cùng phản hồi triệu chứng.")
    _add_callout(
        doc,
        "Thẻ cảnh báo cỡ lớn (#cardPersonalizedHealth) & ranh giới lâm sàng",
        [
            "Giao diện Dashboard đặt thẻ cảnh báo toàn chiều rộng ngay dưới lưới thông số đo, hiển thị rõ mức rủi ro 4 bậc, ngưỡng PM2.5 riêng, thanh phân bố xác suất, khung giờ an toàn trong 24h tới, 5 chip hồ sơ mẫu, công tắc bệnh nền và 3 nút phản hồi triệu chứng thực tế.",
            "Ranh giới sử dụng (EPIDEMIOLOGICAL_GUIDELINE_PRIOR_NOT_CLINICAL_DIAGNOSIS): Mọi cảnh báo là hỗ trợ dự phòng theo hướng dẫn dịch tễ WHO/VN-AQI kết hợp hiệu chỉnh cá nhân, luôn giữ tầng khóa cứng CRITICAL khi PM2.5 >= 150 µg/m³ và fail-closed về UNAVAILABLE khi thiếu hoặc cũ dữ liệu đo; không thay thế chẩn đoán bác sĩ.",
        ],
    )
    _add_h2(doc, "Nguồn dữ liệu nền ban đầu (base) và trạng thái khi khởi chạy")
    _add_p(
        doc,
        "Hệ thống tách biệt rõ phần tri thức/hồ sơ đã có sẵn (pre-trained & preset base) với phần số đo môi trường thời gian thực để tránh bịa số đo giả khi mới khởi động trạm chưa nhận gói tin từ ESP32-S3:",
    )
    _add_table_safe(
        doc,
        ["Thành phần dữ liệu", "Trạng thái base ban đầu", "Nguồn cung cấp trong mã nguồn", "Hành vi hiển thị trên Dashboard"],
        [
            (
                "Trọng số mô hình AI y tế cá nhân",
                "Đã có base sẵn (không cần huấn luyện lại)",
                "mlops/models/personalized_health_risk.onnx & .pt (huấn luyện từ mlops/data/hanoi_hourly_aqi_weather.csv và chuẩn WHO AQG 2021, VN-AQI QĐ 1459, US-EPA)",
                "Tải ngay khi khởi động PersonalizedHealthEngine trên Gateway",
            ),
            (
                "Hồ sơ sức khỏe & ngưỡng cá nhân",
                "Đã có base sẵn (5 hồ sơ mặc định)",
                "DEFAULT_PRESETS trong pi/personalized_health_model.py (default_allergy, healthy_adult, asthma_runner, elderly_cardio, child_sensitive), tự chèn vào SQLite (health_profiles)",
                "Mở web có ngay 5 chip hồ sơ và ngưỡng PM2.5 riêng (30,5; 44,8; 17,1 µg/m³...); phản hồi lưu bền vững trong symptom_feedback",
            ),
            (
                "Số đo không khí hiện tại (PM2.5, PM10, T, RH, CO₂, VOC)",
                "Không nạp base giả mặc định (Fail-closed)",
                "SQLite pi/data/telemetry.sqlite3 nhận từ ESP32-S3 qua POST /api/telemetry (ràng buộc bởi test_real_startup_has_no_fabricated_reading_or_forecast)",
                "Khi chưa có tin hoặc dữ liệu cũ quá 30 phút (NO_DATA/STALE), thẻ hiện CHƯA ĐỦ DỮ LIỆU ĐO (UNAVAILABLE); nhận gói hợp lệ đầu tiên sẽ chấm điểm ngay; cửa sổ 24h bật khi đủ 24 giờ",
            ),
            (
                "Chế độ dữ liệu mẫu phục vụ trình chiếu",
                "Tùy chọn tường minh (tắt mặc định)",
                "AQServerState(demo_mode=True) (96 mẫu 38,5 µg/m³) hoặc CLI demo_ai_handover.py --mode health (kịch bản 58,0 µg/m³)",
                "Chỉ dùng khi demo hoặc kiểm thử lúc chưa cắm mạch ESP32-S3; tách biệt hoàn toàn với luồng vận hành thật",
            ),
        ],
        [1.45, 1.25, 1.92, 1.90],
    )

    # Section 4
    _page(doc, "4. Cấu trúc mã nguồn, luồng chạy chương trình và quy trình MLOps")
    _add_table_safe(
        doc,
        ["Thư mục / Tệp", "Chức năng trong hệ thống"],
        [
            ("esp/src/main_firmware.cpp", "Vòng đời chu kỳ 15 phút: đọc cảm biến, lọc burst, lưu hàng đợi RTC và gửi HTTP"),
            ("esp/src/tinyml_edge_engine.cpp; esp/include/model_data.h", "Chuẩn hóa Min-Max, kiểm tra miền, suy luận M1 INT8 và hạ cấp raw_degraded"),
            ("pi/telemetry_store.py", "Kiểm định gói tin đầu vào, lưu SQLite theo thời điểm đo và gom trung bình theo giờ"),
            ("pi/single_station_model.py; pi/single_station_engine.py", "Tạo 9 đặc trưng 4 kênh, chạy GRU/ONNX, ghép dải P10/P50/P90 và Theil-Sen/MAD"),
            ("pi/air_quality_advisory.py", "Phân loại VN-AQI QĐ 1459, tổng hợp cảnh báo dự báo 24h và khuyến nghị sức khỏe"),
            ("pi/personalized_health_model.py; pi/personalized_health.py", "Mạng MLP 14→32→16→4 (ONNX), lưu hồ sơ & phản hồi SQLite và đánh giá rủi ro cá nhân hóa"),
            ("pi/web_server.py; pi/web/index.html", "REST API (/api/status, /api/telemetry, /api/forecast, /api/map, /api/advisory, /api/health/*) và thẻ cảnh báo y tế cỡ lớn"),
            ("mlops/scripts/demo_ai_handover.py", "Chương trình demo một lệnh cho toàn bộ luồng AI và tổng hợp chỉ số xác thực"),
            ("mlops/scripts/train_single_station_forecaster.py; artifact_release.py", "Huấn luyện GRU 4 kênh, xuất ONNX, hiệu chuẩn phần dư và kiểm định parity phát hành"),
            ("docs/ai-handover/README.md và các tệp 01–04", "Bộ tài liệu kỹ thuật Markdown đầy đủ đi kèm báo cáo Word này"),
        ],
        [2.75, 3.77],
    )
    _add_code_box(
        doc,
        "Luồng dữ liệu end-to-end từ thiết bị biên đến bảng điều khiển",
        [
            "[1] ESP32-S3 (15 phút/lần): làm ấm 30s -> lấy 30 mẫu trimmed mean -> kiểm tra miền M1 INT8",
            "[2] Truyền tin LAN HTTP: POST /api/telemetry (nếu mất mạng lưu RTC FIFO; ACK < 2.048 B)",
            "[3] Gateway Pi 5: telemetry_store.py lưu SQLite -> gom trung bình thành 24 mốc giờ liên tục",
            "[4] SingleStationEngine: chuẩn hóa 9 đặc trưng -> chạy ONNX/PyTorch GRU -> ghép P10/P50/P90",
            "[5] Phân tích & Cảnh báo: Theil-Sen/MAD -> air_quality_advisory.py & PersonalizedHealthEngine (ONNX/SQLite)",
            "[6] Giám sát: GET/POST /api/health/{profiles,assess,feedback} + GET /api/status,telemetry,forecast,advisory -> Web UI (#cardPersonalizedHealth)",
        ],
    )
    _add_h2(doc, "4.1. Hướng dẫn chạy chương trình bàn giao trên Windows PowerShell")
    _add_code_box(
        doc,
        "Lệnh cài đặt môi trường, chạy demo AI một lệnh, khởi động Web UI và kiểm định artifact",
        [
            "# 1. Cài đặt thư viện chuẩn (Python 3.12)",
            "Set-Location D:\\AQ",
            "pip install -r requirements.txt",
            "",
            "# 2. Chạy demo bàn giao trọn luồng AI (Edge M1 -> GRU/ONNX -> Anomaly -> VN-AQI -> Y tế cá nhân)",
            "python mlops/scripts/demo_ai_handover.py --mode full",
            "python mlops/scripts/demo_ai_handover.py --mode health",
            "python mlops/scripts/demo_ai_handover.py --mode full --json-out \"$env:TEMP\\ai-handover-demo.json\"",
            "",
            "# 3. Khởi động Gateway và Web Dashboard (mở http://127.0.0.1:8080)",
            "python -m pi.web_server 8080",
            "",
            "# 4. Kiểm định parity và chữ ký toàn bộ artifact mô hình (không ghi đè file gốc)",
            "python mlops/scripts/artifact_release.py --all-models --report \"$env:TEMP\\artifact-verify.json\"",
            "",
            "# 5. Chạy kiểm thử tự động Python và C++17 native",
            "pytest tests/ -q",
            "Set-Location esp",
            "g++ -std=c++17 -O2 -Iinclude tests/test_firmware_15min_cycle.cpp src/display_mqtt_hal.cpp src/power_scheduler.cpp src/st7789_lcd_driver.cpp src/tinyml_edge_engine.cpp src/sensor_drivers.cpp -o \"$env:TEMP\\aq-15min.exe\" && & \"$env:TEMP\\aq-15min.exe\"",
        ],
    )
    _add_h2(doc, "4.2. Kết quả chạy thực tế chương trình demo bàn giao")
    _add_table_safe(
        doc,
        ["Tình huống kiểm tra M1 Edge", "PM2.5 thô (µg/m³)", "PM2.5 sau M1 (µg/m³)", "Hệ số C", "Chế độ đầu ra"],
        RECORDED_DEMO["edge"],
        [2.32, 1.05, 1.15, 0.85, 1.15],
        right_align_cols={1, 2, 3},
    )
    _add_table_safe(
        doc,
        ["Mốc dự báo GRU 4 kênh", "PM2.5 dự báo (µg/m³)", "Cận dưới P10", "Cận trên P90", "VN-AQI dự báo"],
        RECORDED_DEMO["horizons"],
        [1.32, 1.35, 1.30, 1.30, 1.25],
        right_align_cols={1, 2, 3, 4},
    )
    _add_p(
        doc,
        f"Ở mô-đun phát hiện dị thường trên cùng cửa sổ dữ liệu Hà Nội (PM2.5 kỳ vọng {RECORDED_DEMO['anomaly']['expected']} µg/m³), trạng thái bình thường cho điểm {RECORDED_DEMO['anomaly']['normal_score']} (< ngưỡng {RECORDED_DEMO['anomaly']['threshold']}, không báo động), còn kịch bản tiêm đột biến 260 µg/m³ cho điểm {RECORDED_DEMO['anomaly']['spike_score']} (kích hoạt cảnh báo). Thời gian suy luận 1 lượt sau warmup trên CPU máy phát triển đạt {RECORDED_DEMO['host_cpu_ms'][0]} (PyTorch) và {RECORDED_DEMO['host_cpu_ms'][1]} (ONNX Runtime), với độ lệch tối đa giữa hai bản là {RECORDED_DEMO['pt_onnx_diff']}.",
    )

    # Section 5
    _page(doc, "5. Kết quả thực nghiệm, kiểm thử tự động và độ tin cậy số học")
    _add_h2(doc, "5.1. Đánh giá mô hình dự báo mặc định trên tập Holdout theo thời gian")
    hm = single["holdout_test_metrics"]
    hn = single["hanoi_holdout_metrics"]
    _add_table_safe(
        doc,
        ["Tập kiểm tra & Mô hình", "MAE chung (µg/m³)", "RMSE chung (µg/m³)", "R² chung", "R² (+1h / +6h / +24h)"],
        [
            (
                "Holdout gộp VN (n=2.254): GRU 4 kênh",
                f"{hm['neural']['mae_overall']:.2f}", f"{hm['neural']['rmse_overall']:.2f}", f"{hm['neural']['r2_overall']:.3f}",
                f"{hm['neural']['r2_horizons']['+1h']:.3f} / {hm['neural']['r2_horizons']['+6h']:.3f} / {hm['neural']['r2_horizons']['+24h']:.3f}",
            ),
            (
                "Holdout gộp VN: Persistence",
                f"{hm['persistence']['mae_overall']:.2f}", f"{hm['persistence']['rmse_overall']:.2f}", f"{hm['persistence']['r2_overall']:.3f}",
                f"{hm['persistence']['r2_horizons']['+1h']:.3f} / {hm['persistence']['r2_horizons']['+6h']:.3f} / {hm['persistence']['r2_horizons']['+24h']:.3f}",
            ),
            (
                "Holdout gộp VN: Damped Holt",
                f"{hm['damped_holt']['mae_overall']:.2f}", f"{hm['damped_holt']['rmse_overall']:.2f}", f"{hm['damped_holt']['r2_overall']:.3f}",
                f"{hm['damped_holt']['r2_horizons']['+1h']:.3f} / {hm['damped_holt']['r2_horizons']['+6h']:.3f} / {hm['damped_holt']['r2_horizons']['+24h']:.3f}",
            ),
            (
                "Lát cắt Hà Nội (n=1.590): GRU 4 kênh",
                f"{hn['neural']['mae_overall']:.2f}", f"{hn['neural']['rmse_overall']:.2f}", f"{hn['neural']['r2_overall']:.3f}",
                f"{hn['neural']['r2_horizons']['+1h']:.3f} / {hn['neural']['r2_horizons']['+6h']:.3f} / {hn['neural']['r2_horizons']['+24h']:.3f}",
            ),
            (
                "Lát cắt Hà Nội: Persistence",
                f"{hn['persistence']['mae_overall']:.2f}", f"{hn['persistence']['rmse_overall']:.2f}", f"{hn['persistence']['r2_overall']:.3f}",
                f"{hn['persistence']['r2_horizons']['+1h']:.3f} / {hn['persistence']['r2_horizons']['+6h']:.3f} / {hn['persistence']['r2_horizons']['+24h']:.3f}",
            ),
            (
                "Lát cắt Hà Nội: Damped Holt",
                f"{hn['damped_holt']['mae_overall']:.2f}", f"{hn['damped_holt']['rmse_overall']:.2f}", f"{hn['damped_holt']['r2_overall']:.3f}",
                f"{hn['damped_holt']['r2_horizons']['+1h']:.3f} / {hn['damped_holt']['r2_horizons']['+6h']:.3f} / {hn['damped_holt']['r2_horizons']['+24h']:.3f}",
            ),
        ],
        [2.25, 0.90, 0.95, 0.78, 1.64],
        right_align_cols={1, 2, 3, 4},
    )
    _add_p(
        doc,
        f"Mô hình GRU 4 kênh đạt sai số MAE thấp hơn hai phương pháp nền tại cả 5 mốc thời gian, đồng thời duy trì R² dương suốt 24 giờ trong khi Persistence và Damped Holt đều rớt xuống R² âm từ mốc +6h đến +12h. Trên tập hiệu chuẩn riêng ({interval['sample_count']:,} cửa sổ), dải phân vị phần dư P10/P90 đạt độ phủ {interval['calibration_coverage']*100:.2f}%; khi đánh giá trên tập Test độc lập, độ phủ thực nghiệm đạt {interval['independent_test_coverage']*100:.2f}% so với mức danh định 80%.",
    )
    _add_figure(doc, "fig_handover_forecast_horizons.png", "Hình 3. Sai số MAE toàn VN, hệ số R² tại Hà Nội theo chân trời dự báo và dải phân vị phần dư hiệu chuẩn q10/q50/q90.")

    _add_h2(doc, "5.2. Hiệu chuẩn biên M1, cận trên cổng V1 và thí nghiệm 22 cấu hình")
    cal_rows = [
        ("M1 INT8 hiện hành (ESP32-S3)", m1["domains"]),
        ("Cận trên lý thuyết cổng V1 (chẩn đoán)", m1["gate_capacity_bound"]["domains"]),
        ("Random Forest 4 kênh (Python/Pi)", physical["physical_calibrator_candidate"]["historical_test"]),
        ("Tổ hợp nhân quả EPA (RF + CatBoost)", threshold["epa_selected_candidate"]["domains"]),
        ("CatBoost chung (19 đặc trưng nhân quả)", threshold["joint_selected_candidate"]["domains"]),
    ]
    _add_table_safe(
        doc,
        ["Mô hình / Ứng viên", "Overall R²", "EPA R²", "RH > 75% R²", "EPA MAE (µg/m³)"],
        [
            (
                name,
                f"{d['overall']['r2']:.4f}",
                f"{d['epa']['r2']:.4f}",
                f"{d.get('wet', d.get('wet_season'))['r2']:.4f}",
                f"{d['epa']['mae']:.4f}",
            )
            for name, d in cal_rows
        ],
        [2.32, 1.00, 1.00, 1.05, 1.15],
        right_align_cols={1, 2, 3, 4},
    )
    _add_p(
        doc,
        "Các ứng viên cây quyết định dùng lịch sử nhân quả EWMA cải thiện mạnh độ chính xác trên 3.000 mẫu EPA (tổ hợp EPA đạt R² = 0,8193 và MAE = 1,7751 µg/m³), nhưng đều bị tụt mạnh trên nhóm mô phỏng có độ ẩm RH > 75% (-0,1046 và -0,0016). Do chưa vượt đồng thời toàn bộ 4 điều kiện cổng chất lượng, nhóm giữ nguyên trọng số M1 hiện hành và không hạ ngưỡng kiểm thử.",
    )
    _add_figure(doc, "fig_handover_m1_and_calibrators.png", "Hình 4. Đối chiếu R² theo miền và EPA MAE giữa M1 hiện hành, cận trên cổng V1 và các ứng viên thí nghiệm.")

    _add_h2(doc, "5.3. Kết quả nhánh nghiên cứu, độ tin cậy số học và kiểm thử tự động")
    _add_table_safe(
        doc,
        ["Hạng mục kiểm định", "Kết quả đo thực tế", "Phạm vi và ý nghĩa kỹ thuật"],
        [
            ("M2 (DilatedTCNBiGRUForecaster)", f"R² +1h: {m2['metrics']['r2_1h']:.4f}; +24h: {m2['metrics']['r2_24h']:.4f}; MAE {m2['metrics']['mae']:.2f}", "Nghiên cứu 14 đặc trưng; parity ONNX 1,19e-7"),
            ("M3 (MultiStationDeepAutoencoder)", f"Best val loss {m3['best_val_loss']:.6f}; MSE nền {m3_sum['reported_training_metrics']['baseline_mse_mean']:.6f}", "Nghiên cứu 8 trạm; hiện chỉ có 4/8 chuỗi phân biệt"),
            ("V5 (HierarchicalCentralAI)", f"Val R² {v5['metrics']['val_r2']:.4f}; MAE {v5['metrics']['mae_pm_overall']:.2f}; recon {v5['metrics']['recon_err']:.6f}", "Nghiên cứu đa nhiệm 16 đặc trưng; parity ONNX 1,79e-7"),
            ("Parity C++/Python của M1", f"Max PM err {m1['parity']['max_pm_error']:.2e} µg/m³; Float->INT8 p95 {m1['float_to_int8']['p95_pm_error']:.4f}", "Khớp hoàn toàn giữa header C++ và checkpoint INT8"),
            ("Kiểm thử toàn bộ Python (pytest)", RECORDED_TESTS["pytest_summary"], "Đúng 3 ca fail thuộc cổng chất lượng M1; 912 ca còn lại xanh (gồm 5 test y tế cá nhân và --mode health)"),
            ("Kiểm thử C++17 native trên host", f"{RECORDED_TESTS['cpp_15min']}; {RECORDED_TESTS['cpp_m1']}", "Kiểm chứng logic FSM 15 phút, RTC FIFO, ST7789, SHT40 và M1"),
            ("Kiểm thử giao diện trình duyệt", RECORDED_TESTS["chrome_smoke"], "Kiểm tra luồng HTTP -> SQLite -> API -> #cardPersonalizedHealth không lỗi JS và không tràn mobile 390 px"),
        ],
        [1.95, 2.25, 2.32],
    )

    # Section 6
    _page(doc, "6. Giới hạn trung thực, kế hoạch sau Thứ 7 và bộ Q&A bảo vệ")
    _add_callout(
        doc,
        "4 giới hạn trung thực cần trình bày thẳng thắn",
        [
            "1. Chất lượng hiệu chuẩn tại biên M1 chưa đạt ngưỡng R² >= 0,80 (Overall 0,7388; EPA 0,0787; Wet 0,5248), nên 3 bài test cổng chất lượng đang giữ fail có chủ đích.",
            "2. Độ lệch đơn vị khí SGP41: SGP41 xuất raw ticks 25.000–35.000 vượt giới hạn TINYML_X_MAX[7] = 1.089 trong model_data.h, khiến firmware tự hạ cấp về raw_degraded khi gắn SGP41.",
            "3. Khoảng tin cậy P10/P90 trên tập Test độc lập đạt độ phủ 69,49% thay vì 80% danh định do biến động phân bố theo mùa; bộ dữ liệu 8 trạm của M3 mới có 4 chuỗi phân biệt.",
            "4. Chưa nạp firmware và đo đạc thực địa (RAM, độ trễ, dòng ngủ sâu, độ chính xác đối chứng) trên mạch ESP32-S3 và Raspberry Pi 5 đặt tại 54 Triều Khúc.",
            "5. Mô hình y tế cá nhân PersonalizedHealthRiskNet huấn luyện trên dữ liệu thời tiết/PM Hà Nội kết hợp nhãn dịch tễ (WHO AQG 2021 / QĐ 1459 / hệ số thông khí US-EPA) và hiệu chỉnh phản hồi triệu chứng tại SQLite, mang tính cảnh báo dự phòng chứ không thay thế chẩn đoán lâm sàng của bác sĩ.",
        ],
    )
    _add_table_safe(
        doc,
        ["Ưu tiên sau Thứ 7 (từ 06/12/2026)", "Công việc cần thực hiện", "Tiêu chí hoàn thành"],
        [
            ("Ưu tiên 1: Nạp mạch & đo thực địa", "Nạp firmware ESP32-S3 bằng PlatformIO; kiểm chứng dòng ngủ sâu, RTC sau reboot và chạy benchmark Pi 5 tại 54 Triều Khúc.", "Có log telemetry thực, đo RAM RSS và latency trực tiếp trên phần cứng đích."),
            ("Ưu tiên 2: Xử lý M1 & đơn vị SGP41", "Chuyển đổi sang Sensirion VOC Index (1..500) ở firmware và thu dữ liệu đồng vị trí thực địa để huấn luyện lại M1.", "Vượt cả 4 điều kiện cổng chất lượng và mở lại 3 test M1 thành xanh."),
            ("Ưu tiên 3: Tái hiệu chỉnh P10/P90", "Cập nhật dữ liệu đo thực tế UTT theo mùa nồm/hanh và hiệu chỉnh lại phân vị phần dư.", "Độ phủ kiểm định độc lập tiến sát 80% trên chuỗi dữ liệu mới."),
            ("Ưu tiên 4: Mở rộng đa trạm M3", "Thu thập thêm các điểm đo độc lập trước khi kích hoạt lại Autoencoder đa trạm M3.", "Đủ 8 chuỗi độc lập được xác minh provenance."),
        ],
        [1.55, 2.75, 2.22],
    )

    _add_h2(doc, "Bộ câu hỏi Q&A bảo vệ kỹ thuật cho buổi báo cáo")
    qa_list = [
        (
            "Câu 1. Hệ thống hiện tại đang dùng những mô hình AI nào ở từng tầng?",
            f"Tầng biên ESP32-S3 dùng StandardMLPLite INT8 ({m1['parameters']} tham số, 1.056 B hằng số C++) để hiệu chuẩn PM2.5 khi đủ kênh hợp lệ. Tầng Gateway Pi 5 chạy mặc định SingleStationForecasterNet ({single['total_params']:,} tham số, ONNX 22,29 KB) dự báo PM2.5 24 giờ, kết hợp PersonalizedHealthRiskNet (MLP 14->32->16->4, 1.076 tham số, ONNX) cảnh báo rủi ro y tế cá nhân hóa, Theil-Sen/MAD phát hiện đột biến và pi/air_quality_advisory.py phân loại VN-AQI QĐ 1459.",
        ),
        (
            "Câu 2. Vì sao chọn MLP 833 tham số cho ESP32-S3 và GRU 1 tầng cho Pi 5 thay vì mô hình lớn hơn?",
            "ESP32-S3 chỉ có 512 KB SRAM và cần nhân tử tĩnh 0-heap; các mô hình cây như Random Forest nặng tới 162,31 MB không thể đưa lên vi điều khiển. Trên Pi 5, đầu vào là chuỗi 24 giờ của 4 cảm biến có thật nên GRU 1 tầng 4.920 tham số đủ đạt MAE thấp hơn Persistence và Damped Holt ở mọi mốc giờ mà giữ tệp ONNX chỉ ~22 KB.",
        ),
        (
            "Câu 3. Nếu cảm biến khí CO₂ (S8) hoặc VOC (SGP41) chưa lắp hoặc vượt ngưỡng thì hệ thống có bị treo hay bịa số không?",
            "Không. Thiếu kênh khí sẽ giữ nguyên giá trị null trong SQLite và API. Nếu đầu vào vượt miền huấn luyện của M1 (chẳng hạn SGP41 raw ticks > 1.089), kernel biên tự hạ cấp về chế độ raw_degraded và giữ nguyên giá trị PM thô; bộ dự báo GRU và khuyến nghị sức khỏe không sử dụng dữ liệu bịa.",
        ),
        (
            "Câu 4. Tại sao ứng viên Random Forest và CatBoost đạt EPA R² > 0,81 nhưng vẫn không được thay thế M1?",
            "Các ứng viên đó sử dụng lịch sử EWMA 19 chiều trên Python và đạt EPA R² = 0,8193 nhưng bị tụt xuống R² âm (-0,1046) ở miền mô phỏng có độ ẩm RH > 75%. Theo nguyên tắc phát hành an toàn, mô hình phải đạt đồng thời mọi miền và kiểm chứng parity C++ trước khi thay trọng số đang chạy.",
        ),
        (
            "Câu 5. Làm sao chứng minh dữ liệu huấn luyện không bị rò rỉ tương lai (Look-Ahead Leakage)?",
            "Pipeline dự báo lọc bỏ trạm trùng SHA-256 trước khi chia, áp dụng chia gộp theo thời gian thực với khoảng đệm tối thiểu 48 giờ giữa các tập Train, Validation, Calibration và Test, chỉ tính cận chuẩn hóa Min-Max trên tập Train và khóa digest SHA-256 của normalizer vào tệp hiệu chuẩn P10/P90.",
        ),
        (
            "Câu 6. Vì sao vẫn còn 3 bài test lỗi trong tổng số 915 bài kiểm thử?",
            "Cả 3 bài đó là cổng chất lượng đánh giá trực tiếp độ chính xác hiệu chuẩn của M1 đang nằm trong esp/include/model_data.h (yêu cầu R² >= 0,80 và EPA MAE <= 3). Nhóm cố ý giữ nguyên ngưỡng kiểm định thay vì hạ chuẩn hay bỏ qua test để phản ánh trung thực điểm cần cải thiện bằng dữ liệu thực địa (912 ca còn lại đều đạt).",
        ),
        (
            "Câu 7. Để chạy thử toàn bộ phần AI cho người chấm hoặc thành viên nhóm xem ngay thì dùng lệnh nào?",
            "Mở PowerShell tại D:\\AQ và chạy `python mlops/scripts/demo_ai_handover.py --mode full` để xem ngay kết quả M1 Edge, dự báo 24 giờ bằng PyTorch và ONNX, kiểm tra dị thường Theil-Sen/MAD, khuyến nghị VN-AQI và phân tầng cảnh báo y tế cá nhân hóa. Muốn xem giao diện bản đồ, thẻ cảnh báo y tế cỡ lớn và API thực tế, chạy `python -m pi.web_server 8080`.",
        ),
        (
            "Câu 8. Hệ thống cảnh báo riêng cho người dị ứng bụi mịn hoặc có bệnh nền hô hấp hoạt động như thế nào?",
            "Gateway tải sẵn PersonalizedHealthRiskNet (ONNX) kết hợp 6 kênh môi trường với hồ sơ sức khỏe trong SQLite (tuổi, dị ứng bụi mịn, hen/COPD, tim mạch, thai kỳ, số giờ ngoài trời, mức vận động). Khi người dùng bấm phản hồi triệu chứng ngay trên thẻ cảnh báo #cardPersonalizedHealth, hệ số nhạy cảm cá nhân tự dịch chuyển giúp hạ ngưỡng cảnh báo sớm hơn ở các lần đo tiếp theo, đồng thời luôn giữ quy tắc khóa cứng an toàn theo PM2.5.",
        ),
        (
            "Câu 9. Khi mới bật hệ thống chưa cắm cảm biến thì thẻ cảnh báo lấy dữ liệu ban đầu ở đâu, có sẵn dữ liệu nền không?",
            "Trọng số AI (personalized_health_risk.onnx đã huấn luyện sẵn từ dữ liệu Hà Nội và chuẩn dịch tễ) cùng 5 hồ sơ sức khỏe mặc định (DEFAULT_PRESETS trong SQLite) đều có sẵn ngay khi khởi chạy. Riêng số đo không khí hiện tại cố ý không nạp giá trị giả mặc định theo hợp đồng an toàn fail-closed (test_real_startup_has_no_fabricated_reading_or_forecast): khi chưa nhận bản tin POST /api/telemetry, Dashboard hiển thị CHƯA ĐỦ DỮ LIỆU ĐO (UNAVAILABLE), và sẽ chấm điểm cảnh báo ngay khi có gói đo hợp lệ đầu tiên; trường hợp cần trình chiếu khi chưa cắm mạch thì dùng chế độ demo riêng biệt.",
        ),
    ]
    for q, a in qa_list:
        _add_h2(doc, q)
        _add_p(doc, a)

    _audit(doc)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print(f"SAVED_DOCX: {OUT.relative_to(ROOT)}")
    print(f"Stats: figures={len(doc.inline_shapes)}, tables={len(doc.tables)}, paragraphs={len(doc.paragraphs)}, bytes={OUT.stat().st_size}")
    return OUT


if __name__ == "__main__":
    build_report()
