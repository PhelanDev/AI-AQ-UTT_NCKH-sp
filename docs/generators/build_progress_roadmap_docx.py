"""Build the Vietnamese Word progress roadmap and model training report for D:/AQ."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT / "docs" / "figures"
OUT_DOCX = ROOT / "docs" / "reports" / "Bao_Cao_Lo_Trinh_Tien_Do_Du_An_AQ_2026-12-03.docx"
SCRATCH_TRACE = Path(
    r"C:\Users\LEGION\.gemini\antigravity\brain\13927a9b-2643-49ec-8d3d-d8ff0d2eb7db\scratch\single_station_learning_curve.json"
)

NAVY = RGBColor(0x1B, 0x36, 0x5D)
BLUE = RGBColor(0x2B, 0x4C, 0x7E)
INK = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x47, 0x55, 0x69)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _set_run_font(run, name="Times New Roman", size=11.5, bold=False, italic=False, color=INK):
    run.font.name = name
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), name)
    rFonts.set(qn("w:hAnsi"), name)
    rFonts.set(qn("w:cs"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


def _set_cell_margins(cell, top=90, bottom=90, left=130, right=130):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_cell_shading(cell, hex_color: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)


def _set_table_borders(table, color="CBD5E1", sz="4"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="{sz}" w:space="0" w:color="1B365D"/>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="1B365D"/>'
        f'  <w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="E2E8F0"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def _mark_row_header_and_nosplit(row, is_header=False):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))
    if is_header:
        trPr.append(OxmlElement("w:tblHeader"))


def _add_p(doc, text="", bold=False, italic=False, size=11.5, color=INK,
           align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=5, indent=0.0):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.22
    if indent:
        p.paragraph_format.first_line_indent = Inches(indent)
    if text:
        r = p.add_run(text)
        _set_run_font(r, size=size, bold=bold, italic=italic, color=color)
    return p


def _add_bullet(doc, lead: str, body: str):
    p = doc.add_paragraph(style="List Bullet")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.2
    if lead:
        r1 = p.add_run(lead)
        _set_run_font(r1, size=11.0, bold=True, color=INK)
    r2 = p.add_run(body)
    _set_run_font(r2, size=11.0, bold=False, color=INK)
    return p


def _add_h1(doc, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="1B365D"/></w:pBdr>'
    )
    pPr.append(pBdr)
    r = p.add_run(text)
    _set_run_font(r, size=14.0, bold=True, color=NAVY)
    return p


def _add_h2(doc, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _set_run_font(r, size=12.0, bold=True, color=BLUE)
    return p


def _add_callout(doc, title: str, lines: list[str], fill_hex="F4F7FA", border_hex="1B365D"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    _set_cell_shading(cell, fill_hex)
    _set_cell_margins(cell, top=120, bottom=120, left=180, right=160)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:left w:val="single" w:sz="18" w:space="0" w:color="{border_hex}"/>'
        f'  <w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'  <w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(borders)
    _mark_row_header_and_nosplit(tbl.rows[0])

    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(4)
    r0 = p0.add_run(title)
    _set_run_font(r0, size=11.0, bold=True, color=NAVY)
    for idx, line in enumerate(lines):
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2 if idx < len(lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.18
        r = p.add_run(line)
        _set_run_font(r, size=10.5, bold=False, color=INK)
    _add_p(doc, "", space_before=0, space_after=4)


def _add_table(doc, headers: list[str], rows: list[list[str]], col_widths: list[float], right_align_cols: set[int] | None = None):
    right_align_cols = right_align_cols or set()
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl)

    # Header
    hdr_row = tbl.rows[0]
    _mark_row_header_and_nosplit(hdr_row, is_header=True)
    for c_idx, h_text in enumerate(headers):
        cell = hdr_row.cells[c_idx]
        cell.width = Inches(col_widths[c_idx])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, "1B365D")
        _set_cell_margins(cell, top=90, bottom=90, left=100, right=100)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h_text)
        _set_run_font(r, size=9.8, bold=True, color=WHITE)

    # Body
    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        _mark_row_header_and_nosplit(row, is_header=False)
        fill = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.width = Inches(col_widths[c_idx])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_shading(cell, fill)
            _set_cell_margins(cell, top=75, bottom=75, left=100, right=100)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            _set_run_font(r, size=9.5, bold=(c_idx == 0), color=INK)

    _add_p(doc, "", space_before=0, space_after=4)


def _add_figure(doc, filename: str, caption: str, width_in: float = 6.45):
    img_path = FIG_DIR / filename
    if not img_path.exists():
        raise FileNotFoundError(f"Missing figure: {img_path}")
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(8)
    r = p_cap.add_run(caption)
    _set_run_font(r, size=9.5, italic=True, color=MUTED)


def _load_metrics():
    ss = json.loads((ROOT / "mlops" / "models" / "single_station_forecaster_params.json").read_text(encoding="utf-8"))
    cal = json.loads((ROOT / "mlops" / "models" / "single_station_forecaster_interval_calibration.json").read_text(encoding="utf-8"))
    summary = json.loads((ROOT / "mlops" / "models" / "training_summary_report.json").read_text(encoding="utf-8"))
    trace = json.loads(SCRATCH_TRACE.read_text(encoding="utf-8"))

    with (ROOT / "mlops" / "logs" / "central_ai_training_log.csv").open("r", encoding="utf-8") as f:
        v5_prod = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
    with (ROOT / "mlops" / "runs" / "2026-11-30-retraining-v5-runtime-aligned" / "v5" / "training_history.csv").open("r", encoding="utf-8") as f:
        v5_align = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]

    return ss, cal, summary, trace, v5_prod, v5_align


def build_report() -> Path:
    ss, cal, summary, trace, v5_prod, v5_align = _load_metrics()
    best_trace_row = next(r for r in trace["history"] if r["epoch"] == trace["best_epoch"])

    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.27)
    sec.page_height = Inches(11.69)
    sec.top_margin = Inches(0.8)
    sec.bottom_margin = Inches(0.8)
    sec.left_margin = Inches(0.95)
    sec.right_margin = Inches(0.8)
    sec.different_first_page_header_footer = True

    # Normal style
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11.5)
    normal.font.color.rgb = INK

    # Header & Footer (from page 2 onward)
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _set_run_font(hp.add_run("Báo cáo lộ trình và tiến độ dự án AI-AQ-UTT (Cập nhật 03/12/2026)"), size=8.5, italic=True, color=MUTED)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _set_run_font(fp.add_run("Trang "), size=9.0, color=MUTED)
    fp._p.append(parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls("w")))
    _set_run_font(fp.add_run(" / "), size=9.0, color=MUTED)
    fp._p.append(parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"/>' % nsdecls("w")))

    # Cover Page
    _add_p(doc, "TRƯỜNG ĐẠI HỌC CÔNG NGHỆ GIAO THÔNG VẬN TẢI (UTT)", bold=True, size=12.0, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=18, space_after=4)
    _add_p(doc, "Hệ thống quan trắc và dự báo chất lượng không khí AI-AQ-UTT (54 Triều Khúc, Hà Nội)", size=11.0, color=BLUE, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=48)
    _add_p(doc, "BÁO CÁO TỔNG HỢP LỘ TRÌNH PHÁT TRIỂN,", bold=True, size=20.0, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    _add_p(doc, "TIẾN ĐỘ HIỆN TẠI VÀ KẾT QUẢ HUẤN LUYỆN MÔ HÌNH AI", bold=True, size=18.0, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=16)
    _add_p(
        doc,
        "Tổng hợp dữ liệu xác thực từ lịch sử Git (02/11/2026 đến 03/12/2026), nhật ký kiểm thử, tệp tham số mô hình thực tế và đợt rà soát sửa lỗi Codex 6.1 Ultra.",
        italic=True, size=11.5, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=36,
    )

    _add_callout(
        doc,
        "Thông tin phiên bản báo cáo",
        [
            "Ngày cập nhật: 03/12/2026.",
            "Mốc mã nguồn: Commit 0a8675a (02/12/2026) kèm 12 tệp cập nhật trong đợt vá Codex 6.1 Ultra (chưa commit).",
            "Phạm vi hệ thống chính: Trạm đơn thực tế STATION_01 trên ESP32-S3, gateway Raspberry Pi (SQLite + GRU 4 kênh), Web Dashboard và bảng chuẩn VN-AQI QĐ 1459/QĐ-TCMT.",
            "Kết quả kiểm thử toàn repo ngày 03/12/2026: 819 passed, 3 failed (cả 3 đều thuộc cổng chất lượng hiệu chuẩn M1 trên ESP); bộ hợp đồng mục tiêu 163/163 đạt; chu kỳ 15 phút C++ native 18/18 đạt.",
            "Hạn chế trung thực: Chưa nạp và đo đạc trực tiếp trên mạch ESP32-S3 thật, chưa đo hiệu năng thực địa trên Raspberry Pi 5 tại 54 Triều Khúc.",
        ],
    )
    doc.add_page_break()

    # Section 1
    _add_h1(doc, "1. Tóm tắt hiện trạng dự án ngày 03/12/2026")
    _add_p(
        doc,
        "Tính đến ngày 03/12/2026, luồng vận hành phần mềm cốt lõi cho cấu hình trạm đơn thực tế STATION_01 đã hoàn thiện từ khâu thu mẫu tại thiết bị biên ESP32-S3, lưu hàng đợi RTC khi mất mạng, truyền HTTP có xác nhận ACK về Raspberry Pi, lưu bền vững trong SQLite, chuẩn hóa chỉ số VN-AQI theo Quyết định 1459/QĐ-TCMT đến dự báo PM2.5 24 giờ bằng mô hình nơ-ron 4 kênh trên bảng điều khiển web.",
    )
    _add_p(
        doc,
        "Đợt rà soát bằng Codex và vá lỗi theo kỷ luật TDD ngày 03/12/2026 đã xử lý dứt điểm 6 lỗi hợp đồng xuyên tầng vừa phát sinh hoặc còn sót, đồng thời giữ nguyên toàn bộ 7 tệp trọng số và metadata mô hình triển khai không bị thay đổi ngoài ý muốn. Tuy vậy, dự án vẫn còn 4 nhóm việc mở: chất lượng hiệu chuẩn M1 trên ESP chưa vượt ngưỡng 0,80 (dẫn tới 3 bài kiểm thử cổng chất lượng đang báo lỗi có chủ đích), sai lệch đơn vị khí SGP41 thô so với giới hạn 1.089 trong header C++, 1 tệp smoke test giao diện bị cũ chuỗi tiếng Việt, và kiểm thử phần cứng thực tế.",
    )

    _add_table(
        doc,
        ["Hạng mục kiểm chứng", "Giá trị xác thực ngày 03/12/2026", "Trạng thái hiện tại"],
        [
            ["Lịch sử phát triển Git", "73 commit (02/11/2026 - 02/12/2026) + 12 tệp vá ngày 03/12", "Đã ghi nhận đầy đủ"],
            ["Kiểm thử toàn repo (pytest)", "819 đạt, 3 lỗi (3/3 thuộc cổng chất lượng M1 ESP), 139,28 giây", "Đạt phần mềm gateway/MLOps"],
            ["Kiểm thử hợp đồng mục tiêu (03/12)", "163/163 bài kiểm thử vượt qua", "Đạt hoàn toàn"],
            ["Mô phỏng chu kỳ 15p C++ native", "18/18 trường hợp đạt (biên dịch bằng g++ trên Windows)", "Đạt trên HAL giả"],
            ["Kiểm định cấu trúc ONNX", "9/9 tệp ONNX vượt onnx.checker (full_check=True)", "Đạt"],
            ["Mô hình dự báo mặc định trên Pi", "SingleStationForecasterNet (GRU 4 kênh, 4.920 tham số, ~22 KB ONNX)", "Đang chạy mặc định"],
            ["Hiệu năng Holdout của GRU 4 kênh", "MAE toàn VN 14,32 µg/m³ (R² +1h: 0,907; +24h: 0,294)", "Vượt Persistence và Holt"],
            ["Mô hình hiệu chuẩn tại biên M1", "StandardMLPLite INT8 (833 tham số), Overall R² 0,739; EPA 0,079", "Chưa đạt cổng chất lượng 0,80"],
        ],
        [2.05, 3.05, 1.42],
    )

    # Section 2
    _add_h1(doc, "2. Lộ trình phát triển toàn bộ dự án (02/11/2026 - 03/12/2026)")
    _add_p(
        doc,
        "Trong hơn một tháng phát triển qua 73 commit chính thức và đợt vá ngày 03/12/2026, kiến trúc dự án đã dịch chuyển rõ từ mô hình giả lập 8 trạm phụ thuộc nhiều chỉ số khí sang hệ thống thực dụng cho 1 trạm đo thật 4 kênh vật lý, đồng thời củng cố hàng loạt lỗ hổng rò rỉ dữ liệu và sai khác hợp đồng giữa Python, ONNX và C++.",
    )

    _add_table(
        doc,
        ["Giai đoạn & Thời gian", "Các commit tiêu biểu", "Nội dung kỹ thuật trọng tâm"],
        [
            ["GĐ 1: Khởi tạo & sửa 7 lỗi lõi (02/11 - 06/11)", "950d5a3, b90dde4..e85d597, d092f4e, da1aadc", "Dựng hệ thống 2 tầng ban đầu; xử lý rò rỉ scaler train/test, chuẩn hóa đầu vào/ra mạng dự báo, mở rộng dữ liệu 5 năm và chốt cấu hình 1 trạm demo."],
            ["GĐ 2: Chu kỳ 15p & AQ_Lite (08/11 - 11/11)", "95f286d..7cfad39, 4becd8b, ac97afb, ae295ce", "Hoàn thiện máy trạng thái 15 phút, lọc burst 30 mẫu (trimmed mean 20%), hàng đợi offline store-and-forward, LCD ST7789, REST API và huấn luyện lại 4 mô hình."],
            ["GĐ 3: Dashboard & Giao diện di động (13/11 - 23/11)", "91a01dc..9b27fc4, 39fda98, 31c72fe", "Thiết kế lại giao diện Slate/Light-Dark, tọa độ UTT (20.983688, 105.797477), biểu đồ 24 giờ, thanh kéo mốc dự báo, sửa sai khác diff_1h và tối ưu màn hình 320-768 px."],
            ["GĐ 4: Hai đợt kiểm toán toàn diện (17/11 - 30/11)", "06a6cad, 64aaace, báo cáo kiểm toán 30/11", "Sửa 16 lỗi đợt 1; kiểm kê 477 tệp, phát hiện 31 vấn đề A01-A31 (constructor RTC ghi đè dữ liệu, lộ dữ liệu demo sau khởi động lại, trùng chuỗi giữa các mã trạm M3, giới hạn cổng M1 V1)."],
            ["GĐ 5: Trạm đơn 4 kênh & vá Codex (02/12 - 03/12)", "0a8675a + 12 tệp vá ngày 03/12", "Hợp nhất VN-AQI QĐ 1459; đặt GRU 4 kênh làm mặc định trên Pi; nối driver SenseAir S8/SGP41; sửa lỗi chia fold gộp rỗng, đồng bộ 4 kênh _predict_neural, khóa state.lock, đồng bộ khung UART 0xFE và tắt heater SGP41 0x3615."],
        ],
        [1.55, 1.55, 3.42],
    )

    _add_figure(
        doc,
        "fig_progress_roadmap_2026_12.png",
        "Hình 1. Lộ trình 5 giai đoạn phát triển từ 02/11 đến 03/12/2026 (trái) và tỷ lệ vượt qua các bộ kiểm chứng tự động ngày 03/12/2026 (phải).",
    )

    _add_h2(doc, "Các cập nhật trọng yếu trong ngày 02/12 và 03/12/2026")
    _add_bullet(doc, "Thống nhất công thức VN-AQI theo QĐ 1459/QĐ-TCMT: ", "Đồng bộ bảng 7 bậc và phép làm tròn half-up giữa firmware C++, cơ sở dữ liệu lịch sử TelemetryStore và API trả về hiện tại (kiểm chứng PM2.5 = 50 cho AQI 100, 120 cho 179, 375 cho 417 thay vì lệch 100 với 136,5 như trước).")
    _add_bullet(doc, "Đưa mô hình nơ-ron 4 kênh thuần làm mặc định trên Pi: ", "Thay thế bộ dự báo thống kê Holt mặc định cũ bằng SingleStationForecasterNet thông qua SingleStationEngine, đồng thời sửa lỗi central_engine.py hiểu nhầm 1 vectơ 4 kênh thành 4 trạm riêng lẻ.")
    _add_bullet(doc, "Nối driver SenseAir S8 và SGP41 vào chu trình thu mẫu ESP32-S3: ", "Tích hợp hàm đọc CO2 qua UART0 có đồng bộ khung 0xFE và SGP41 qua I2C 0x59 có lệnh tắt heater 0x3615 trước khi vào Deep Sleep; giữ an toàn hạ cấp raw_degraded khi vắng cảm biến khí.")
    _add_bullet(doc, "Gia cố pipeline huấn luyện và server web (Codex 6.1 Ultra): ", "Xử lý an toàn các fold rỗng theo thời gian chung cho trạm HANOI_GROUND trong split_pooled_stations_chronological, chặn chia 0 trong compute_normalizer_bounds, cập nhật đủ 4 kênh ở bước cuối _predict_neural(), và khóa toàn bộ thao tác đọc/ghi current_telemetry dưới state.lock.")

    # Section 3
    _add_h1(doc, "3. Kiến trúc hệ thống đang triển khai và phân vai mô hình")
    _add_p(
        doc,
        "Kiến trúc hiện hành tách bạch rõ hai tầng vận hành chính cho trạm đơn thực tế STATION_01 và tách riêng các mô hình đa trạm thuộc nhánh nghiên cứu để tránh hiểu nhầm phạm vi kiểm chứng.",
    )

    _add_figure(
        doc,
        "fig_system_architecture_current.png",
        "Hình 2. Sơ đồ luồng dữ liệu, xử lý tại biên ESP32-S3, gateway Raspberry Pi và vị trí phân vai các mô hình AI ngày 03/12/2026.",
    )

    _add_table(
        doc,
        ["Tên mô hình / Lớp", "Vị trí triển khai", "Đầu vào & Tham số", "Hiện trạng vận hành ngày 03/12/2026"],
        [
            ["SingleStationForecasterNet (GRU dư 1 tầng)", "Raspberry Pi Gateway (mặc định)", "Cửa sổ 24x9 từ 4 kênh (PM2.5, PM10, T, RH) + diff_1h + chu kỳ sin/cos giờ, tháng; 4.920 tham số", "Đang chạy mặc định qua ONNX (~22 KB, 1,42 ms host CPU), sai lệch parity PT/ONNX 1,19e-7."],
            ["StandardMLPLite (M1 TinyML INT8)", "ESP32-S3 tại biên", "8 đặc trưng (Dual PM, T, RH, tương tác, proxy khí); 833 tham số (1.056 B hằng số)", "Đang bật khi đủ kênh khí hợp lệ; parity C++ đạt, nhưng chất lượng 4 miền chưa đạt cổng 0,80."],
            ["HierarchicalCentralAI (V5 hợp nhất)", "Raspberry Pi (nhánh nghiên cứu)", "16 đặc trưng kèm thông tin không gian và khí; 6.912 tham số", "Lưu trong repo, đạt parity 1,79e-7, không chạy mặc định ở cấu hình gateway 1 trạm."],
            ["DilatedTCNBiGRUForecaster (M2)", "Raspberry Pi (nhánh nghiên cứu)", "14 đặc trưng chuẩn hóa; 6.192 tham số", "Lưu trong repo, R² báo cáo +1h: 0,655; 24h: 0,385; không chạy mặc định."],
            ["MultiStationDeepAutoencoder (M3)", "Raspberry Pi (nhánh nghiên cứu 8 trạm)", "48 -> 32 -> 16 -> 32 -> 48 (8 trạm x 6 kênh); 4.224 tham số", "Tạm chặn tái huấn luyện do bộ CSV Thanh Xuân hiện chỉ có 4 chuỗi đo phân biệt trong 8 mã trạm."],
        ],
        [1.55, 1.25, 1.85, 1.87],
    )

    # Section 4
    _add_h1(doc, "4. Quá trình học và kết quả đánh giá các mô hình AI")

    _add_h2(doc, "4.1. Mô hình dự báo mặc định 4 kênh (SingleStationForecasterNet)")
    _add_p(
        doc,
        f"Để huấn luyện trên chuỗi thật không trùng lặp, script train_single_station_forecaster.py kiểm tra chữ ký SHA-256 của chuỗi PM2.5 và chỉ giữ 4 chuỗi phân biệt (HANOI_GROUND, HN_HOANKIEM, HN_THANHXUAN, HP_DINHVU), tự động loại 2 trạm bản sao giống hệt HN_HOANKIEM là HN_DONGANH và BN_YENPHONG. Sau bản vá ngày 03/12/2026, bộ chia gộp theo mốc thời gian chung (khoảng cách 48 giờ giữa các tập) tạo ra {trace['pooled_split_windows']['train']:,} cửa sổ Train, {trace['pooled_split_windows']['val']:,} Validation, {trace['pooled_split_windows']['calib']:,} Calibration và {trace['pooled_split_windows']['test']:,} Test độc lập.",
    )

    _add_figure(
        doc,
        "fig_single_station_gru_learning.png",
        "Hình 3. Quá trình học thực tế theo epoch của SingleStationForecasterNet dưới bộ chia gộp thời gian không chồng lấp sau bản vá 03/12/2026 (chạy seed=42, batch 256, tối đa 30 epoch, không ghi đè trọng số lưu hành).",
    )

    _add_p(
        doc,
        f"Trong lượt chạy theo dõi đường học trên bộ chia gộp mới, hàm mất mát SmoothL1 trên tập Validation giảm đều từ {trace['history'][0]['val_loss']:.5f} (epoch 1) xuống cực tiểu {trace['best_val_loss']:.5f} tại epoch {trace['best_epoch']}, tương ứng MAE {best_trace_row['val_mae_pm']:.2f} µg/m³ và R² trên Validation đạt {best_trace_row['val_r2_1h']:.3f} ở mốc +1h, {best_trace_row['val_r2_6h']:.3f} ở mốc +6h và {best_trace_row['val_r2_24h']:.3f} ở mốc +24h. Không có hiện tượng phân kỳ giữa hai đường Train và Validation suốt 30 epoch.",
    )

    _add_figure(
        doc,
        "fig_single_station_holdout_benchmark.png",
        "Hình 4. So sánh sai số MAE toàn Việt Nam (trái, n=2.254) và hệ số R² riêng Hà Nội (phải, n=1.590) giữa GRU 4 kênh đang triển khai với hai phương pháp nền từ tham số lưu hành.",
    )

    all_m = ss["holdout_test_metrics"]
    hn_m = ss["hanoi_holdout_metrics"]
    _add_table(
        doc,
        ["Tập kiểm tra & Mô hình", "MAE chung", "RMSE chung", "R² chung", "R² (+1h / +6h / +24h)"],
        [
            [
                "Holdout toàn VN: GRU 4 kênh (mặc định)",
                f"{all_m['neural']['mae_overall']:.2f}",
                f"{all_m['neural']['rmse_overall']:.2f}",
                f"{all_m['neural']['r2_overall']:.3f}",
                f"{all_m['neural']['r2_horizons']['+1h']:.3f} / {all_m['neural']['r2_horizons']['+6h']:.3f} / {all_m['neural']['r2_horizons']['+24h']:.3f}",
            ],
            [
                "Holdout toàn VN: Persistence",
                f"{all_m['persistence']['mae_overall']:.2f}",
                f"{all_m['persistence']['rmse_overall']:.2f}",
                f"{all_m['persistence']['r2_overall']:.3f}",
                f"{all_m['persistence']['r2_horizons']['+1h']:.3f} / {all_m['persistence']['r2_horizons']['+6h']:.3f} / {all_m['persistence']['r2_horizons']['+24h']:.3f}",
            ],
            [
                "Holdout toàn VN: Damped Holt",
                f"{all_m['damped_holt']['mae_overall']:.2f}",
                f"{all_m['damped_holt']['rmse_overall']:.2f}",
                f"{all_m['damped_holt']['r2_overall']:.3f}",
                f"{all_m['damped_holt']['r2_horizons']['+1h']:.3f} / {all_m['damped_holt']['r2_horizons']['+6h']:.3f} / {all_m['damped_holt']['r2_horizons']['+24h']:.3f}",
            ],
            [
                "Holdout Hà Nội: GRU 4 kênh (mặc định)",
                f"{hn_m['neural']['mae_overall']:.2f}",
                f"{hn_m['neural']['rmse_overall']:.2f}",
                f"{hn_m['neural']['r2_overall']:.3f}",
                f"{hn_m['neural']['r2_horizons']['+1h']:.3f} / {hn_m['neural']['r2_horizons']['+6h']:.3f} / {hn_m['neural']['r2_horizons']['+24h']:.3f}",
            ],
            [
                "Holdout Hà Nội: Persistence",
                f"{hn_m['persistence']['mae_overall']:.2f}",
                f"{hn_m['persistence']['rmse_overall']:.2f}",
                f"{hn_m['persistence']['r2_overall']:.3f}",
                f"{hn_m['persistence']['r2_horizons']['+1h']:.3f} / {hn_m['persistence']['r2_horizons']['+6h']:.3f} / {hn_m['persistence']['r2_horizons']['+24h']:.3f}",
            ],
            [
                "Holdout Hà Nội: Damped Holt",
                f"{hn_m['damped_holt']['mae_overall']:.2f}",
                f"{hn_m['damped_holt']['rmse_overall']:.2f}",
                f"{hn_m['damped_holt']['r2_overall']:.3f}",
                f"{hn_m['damped_holt']['r2_horizons']['+1h']:.3f} / {hn_m['damped_holt']['r2_horizons']['+6h']:.3f} / {hn_m['damped_holt']['r2_horizons']['+24h']:.3f}",
            ],
        ],
        [2.25, 0.85, 0.90, 0.82, 1.70],
        right_align_cols={1, 2, 3, 4},
    )
    _add_p(
        doc,
        f"Về độ bất định dự báo, khoảng phân vị dư P10/P90 được hiệu chỉnh trên tập Calibration độc lập ({cal['interval_calibration']['sample_count']:,} cửa sổ) cho độ phủ hiệu chuẩn {cal['interval_calibration']['calibration_coverage']*100:.2f}%, và khi đo trên tập Test độc lập đạt độ phủ thực nghiệm {all_m['independent_interval_coverage_80']*100:.2f}%. Sự chênh lệch 10,5 điểm phần trăm so với mức danh định 80% là căn cứ để tái hiệu chỉnh khi gom thêm dữ liệu thực địa mùa nồm và mùa hanh.",
    )

    _add_h2(doc, "4.2. Mô hình trung tâm hợp nhất V5 (HierarchicalCentralAI, nhánh nghiên cứu)")
    ep17 = v5_prod[16]
    best_align_loss_row = min(v5_align, key=lambda r: r["val_loss"])
    best_align_r2_row = max(v5_align, key=lambda r: r["val_r2"])
    _add_p(
        doc,
        f"Nhật ký huấn luyện lưu hành (central_ai_training_log.csv, 20 epoch) ghi nhận checkpoint tốt nhất tại epoch 17 với val_loss = {ep17['val_loss']:.4f}, val_r2 = {ep17['val_r2']:.3f} và val_MAE = {ep17['val_mae_pm']:.2f} µg/m³ (R² theo mốc: +1h {ep17['r2_1h']:.3f}, +6h {ep17['r2_6h']:.3f}, +24h {ep17['r2_24h']:.3f}). Bước nhảy từ 0,404 lên 0,511 ở epoch 16 phản ánh thời điểm lịch mở khóa phần đầu dự báo +3h. Trong thử nghiệm đồng bộ runtime ngày 30/11 (25 epoch), đường loss hội tụ mịn hơn ngay từ đầu, đạt val_loss cực tiểu {best_align_loss_row['val_loss']:.4f} tại epoch {int(best_align_loss_row['epoch'])} và val_r2 đỉnh {best_align_r2_row['val_r2']:.3f} tại epoch {int(best_align_r2_row['epoch'])}.",
    )

    _add_figure(
        doc,
        "fig_central_ai_v5_learning.png",
        "Hình 5. Đường cong học Train/Validation Loss (trái) và Validation R² (phải) của HierarchicalCentralAI V5 giữa bản lưu hành và bản đồng bộ runtime ngày 30/11/2026.",
    )

    _add_h2(doc, "4.3. Mô hình hiệu chuẩn tại biên M1 (StandardMLPLite trên ESP32-S3)")
    m1 = summary["models"]["M1_Edge_TinyML_ESP32S3"]
    dom = m1["domains"]
    cap = m1["gate_capacity_bound"]["domains"]
    _add_p(
        doc,
        f"Kiểm định trực tiếp trên header C++ esp/include/model_data.h xác nhận parity số học C++/Python đạt yêu cầu (sai số lớn nhất {m1['parity']['max_pm_error']:.2e} µg/m³) và lượng tử hóa INT8 đạt yêu cầu (p95 sai số PM = {m1['float_to_int8']['p95_pm_error']:.3f} µg/m³). Tuy nhiên, chất lượng thực tế trên 4 miền kiểm tra đều chưa đạt ngưỡng đề ra, đồng thời phép tính cận trên lý thuyết của chính công thức cổng V1 cũng thấp hơn 0,80 ở tất cả các miền.",
    )

    _add_figure(
        doc,
        "fig_m1_edge_calibration_gap.png",
        "Hình 6. So sánh R² hiện tại của M1 với cận trên lý thuyết cổng V1 và ngưỡng 0,80 (trái), cùng sai số MAE/RMSE theo 4 miền đánh giá (phải).",
    )

    _add_table(
        doc,
        ["Miền đánh giá", "Số mẫu", "M1 hiện tại R²", "Cận trên cổng V1 R²", "MAE / RMSE (µg/m³)", "Ngưỡng nghiệm thu"],
        [
            ["Toàn bộ (Overall)", f"{dom['overall']['samples']:,}", f"{dom['overall']['r2']:.4f}", f"{cap['overall']['r2']:.4f}", f"{dom['overall']['mae']:.2f} / {dom['overall']['rmse']:.2f}", "R² >= 0,80 (Chưa đạt)"],
            ["Mô phỏng (Simulation)", f"{dom['simulation']['samples']:,}", f"{dom['simulation']['r2']:.4f}", f"{cap['simulation']['r2']:.4f}", f"{dom['simulation']['mae']:.2f} / {dom['simulation']['rmse']:.2f}", "Theo dõi phụ"],
            ["Nồm ẩm (RH > 75%)", f"{dom['wet_season']['samples']:,}", f"{dom['wet_season']['r2']:.4f}", f"{cap['wet_season']['r2']:.4f}", f"{dom['wet_season']['mae']:.2f} / {dom['wet_season']['rmse']:.2f}", "R² >= 0,80 (Chưa đạt)"],
            ["EPA đối chứng", f"{dom['epa']['samples']:,}", f"{dom['epa']['r2']:.4f}", f"{cap['epa']['r2']:.4f}", f"{dom['epa']['mae']:.2f} / {dom['epa']['rmse']:.2f}", "R² >= 0,795 & MAE <= 3 (Chưa đạt)"],
        ],
        [1.35, 0.70, 0.95, 1.10, 1.15, 1.27],
        right_align_cols={1, 2, 3, 4},
    )
    _add_p(
        doc,
        "Trong thử nghiệm ngày 30/11 bằng tổ hợp đặc trưng lịch sử nhân quả 19 chiều (EWMA 2/6/24 giờ kết hợp Random Forest và CatBoost), chỉ số trên 3.000 mẫu EPA đạt R² = 0,8193 và MAE = 1,78 µg/m³, nhưng khi kiểm chứng đồng thời trên nhóm mô phỏng có độ ẩm RH > 75% thì R² tụt xuống âm (-0,604). Vì vậy, nhóm quyết định giữ nguyên trọng số M1 hiện hành và không hạ ngưỡng test.",
    )

    # Section 5
    _add_h1(doc, "5. Kết quả kiểm thử, rà soát Codex và tính toàn vẹn hiện vật")
    _add_p(
        doc,
        "Đợt rà soát độc lập và sửa lỗi theo kỷ luật TDD ngày 03/12/2026 đã sửa 12 tệp nguồn và tệp kiểm thử (gồm 5 tệp firmware C++/contract, 3 tệp pipeline/gateway Python và 4 tệp pytest), đồng thời giữ nguyên SHA-256 của toàn bộ 7 tệp trọng số và metadata mô hình bảo vệ.",
    )

    _add_table(
        doc,
        ["Hạng mục sửa lỗi (03/12)", "Tệp chính liên quan", "Cách khắc phục và kiểm chứng"],
        [
            ["Crash fold rỗng ở chia gộp thời gian", "mlops/scripts/train_single_station_forecaster.py", "Thêm _split_range_metadata và _concatenate_window_folds bỏ qua fold rỗng nhưng vẫn bắt buộc fold toàn cục không rỗng; khóa hằng số trong compute_normalizer_bounds."],
            ["Lệch kênh bước cuối khi suy luận Pi", "pi/single_station_engine.py", "_predict_neural() cập nhật đồng bộ cả 4 kênh (PM2.5, PM10, T, RH) tại hàng cuối window[-1, :4] thay vì chỉ cập nhật PM2.5."],
            ["Đọc không khóa state trên Web Server", "pi/web_server.py", "Bổ sung telemetry_snapshot() và đọc current_telemetry dưới state.lock ở cả /api/status và POST /api/telemetry."],
            ["Trượt khung UART SenseAir S8", "esp/src/sensor_drivers.cpp, sensor_drivers.h", "Đồng bộ byte header 0xFE kèm dồn bộ đệm từng bước trước khi giải mã Modbus CRC-16 khi có nhiễu UART."],
            ["Chưa tắt heater SGP41 trước ngủ sâu", "esp/src/sensor_drivers.cpp, main_firmware.cpp", "Gửi lệnh turn_heater_off (0x36, 0x15) ở cả hai nhánh đủ kênh và nhánh giảm cấp khi phát hiện SGP41 trước Deep Sleep."],
            ["Làm rõ hợp đồng ngưỡng báo lỗi", "tests/test_single_station_*, test_gateway_event_contracts.py", "Khóa test đồng thời cho kịch bản split rỗng, snapshot dưới lock, frame S8 lệch byte và lệnh tắt heater SGP41."],
        ],
        [1.65, 2.05, 2.82],
    )

    # Section 6
    _add_h1(doc, "6. Các tồn đọng kỹ thuật hiện tại và lộ trình tiếp theo")
    _add_p(
        doc,
        "Danh sách công việc tiếp theo được sắp xếp theo mức độ ưu tiên nhằm đưa thiết bị ra chạy thực địa ổn định tại 54 Triều Khúc (UTT):",
    )

    _add_table(
        doc,
        ["Ưu tiên", "Vấn đề tồn đọng", "Nguyên nhân kỹ thuật gốc", "Hành động đề xuất tiếp theo"],
        [
            ["Cao", "Chất lượng M1 ESP chưa đạt (3 test đang FAIL) và lệch miền SGP41", "SGP41 xuất sraw_voc (~25.000-35.000) vượt TINYML_X_MAX[7] = 1.089 nên vẫn rơi về raw_degraded; cổng V1 bị giới hạn dung lượng.", "Tích hợp Sensirion VOC Index ở firmware hoặc thu dữ liệu đồng vị trí thực địa để huấn luyện lại M1 với công thức bù ẩm mới."],
            ["Trung bình", "tests/dashboard_browser_smoke.py lỗi 2 dòng assertion cũ", "Commit 0a8675a đã đổi nhãn UI trong pi/web/index.html sang tiếng Anh nhưng file smoke test chưa cập nhật theo.", "Cập nhật dòng 43 và 70 của dashboard_browser_smoke.py khớp chuỗi trạng thái tiếng Anh hiện hành."],
            ["Cao (Phần cứng)", "Chưa nạp mạch ESP32-S3 thật và chưa đo thực địa Pi 5", "Máy phát triển Windows chưa cài PlatformIO CLI và chưa gắn mạch đo thực tế (dòng ngủ sâu, UART0 GPIO 8/9 vs USB-CDC).", "Đối chiếu board_pins.h với sơ đồ mạch thật, biên dịch/nạp qua PlatformIO, kiểm chứng RTC sau reboot thật và đo latency/RAM trên Pi 5."],
            ["Trung bình (Dữ liệu)", "Độ phủ khoảng tin cậy 80% trên Test đạt 69,49%; nhánh M3 thiếu 8 trạm độc lập", "Chuyển mùa giữa các tháng cuối năm gây lệch biên phân vị; bộ Thanh Xuân chỉ có 4 chuỗi độc lập trong 8 ID.", "Huấn luyện lại SingleStationForecasterNet bằng bộ chia gộp sau 03/12 kết hợp dữ liệu thực địa UTT để tái hiệu chỉnh P10/P90."],
        ],
        [0.85, 1.55, 2.00, 2.12],
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"SAVED_DOCX: {OUT_DOCX}")
    return OUT_DOCX


if __name__ == "__main__":
    build_report()
