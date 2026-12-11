"""Daily tab-separated .txt telemetry logger and safe HTTP directory listing."""
from datetime import datetime, timedelta, timezone
import html
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple


HANOI_TZ = timezone(timedelta(hours=7))
TXT_COLUMNS = (
    "time_vn",
    "station_id",
    "pm25",
    "pm10",
    "temp_c",
    "rh_percent",
    "co2_ppm",
    "gas_proxy",
    "vn_aqi",
    "sensor_valid",
)
TXT_HEADER = "\t".join(TXT_COLUMNS) + "\n"
SAFE_TXT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.txt$")
_NUMERIC_CHANNELS = ("pm25", "pm10", "temp_c", "rh_percent", "co2_ppm", "gas_proxy")


def resolve_txt_dir(database_path=None, txt_dir=None) -> Optional[Path]:
    """Resolve the telemetry .txt directory, returning None for in-memory test runs."""
    if txt_dir is not None:
        return Path(txt_dir).resolve()
    if database_path and str(database_path) != ":memory:":
        return Path(database_path).resolve().parent / "txt"
    return None


def ensure_txt_dir(txt_dir: Optional[Path]) -> Optional[Path]:
    """Create the .txt directory if configured and return it."""
    if txt_dir is None:
        return None
    txt_dir.mkdir(parents=True, exist_ok=True)
    return txt_dir


def format_telemetry_row(row: Dict, vn_aqi: Optional[int] = None) -> str:
    """Format one validated telemetry row as a single TSV line in UTC+7 time."""
    dt = datetime.fromtimestamp(float(row["timestamp_epoch"]), HANOI_TZ)
    time_vn = dt.isoformat(sep=" ", timespec="seconds")
    station = str(row.get("station_id", "")).replace("\t", " ").replace("\r", " ").replace("\n", " ")
    values = [
        "-" if row.get(ch) is None else f"{float(row[ch]):.2f}"
        for ch in _NUMERIC_CHANNELS
    ]
    aqi_str = "-" if vn_aqi is None else str(int(vn_aqi))
    valid_str = "true" if row.get("sensor_valid") else "false"
    return "\t".join([time_vn, station, *values, aqi_str, valid_str]) + "\n"


def append_telemetry_txt(
    txt_dir: Optional[Path], row: Dict, vn_aqi: Optional[int] = None
) -> Optional[Path]:
    """Append one telemetry row to its UTC+7 daily YYYY-MM-DD.txt file."""
    if txt_dir is None:
        return None
    txt_dir.mkdir(parents=True, exist_ok=True)
    day_name = datetime.fromtimestamp(float(row["timestamp_epoch"]), HANOI_TZ).strftime("%Y-%m-%d.txt")
    target = txt_dir / day_name
    needs_header = not target.exists() or target.stat().st_size == 0
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        if needs_header:
            handle.write(TXT_HEADER)
        handle.write(format_telemetry_row(row, vn_aqi=vn_aqi))
    return target


def list_txt_files(txt_dir: Optional[Path]) -> List[Dict]:
    """List valid .txt log files directly inside txt_dir, newest filename first."""
    if txt_dir is None or not txt_dir.is_dir():
        return []
    base = txt_dir.resolve()
    entries = []
    for item in base.iterdir():
        resolved = item.resolve()
        if resolved.parent != base or not resolved.is_file():
            continue
        if not SAFE_TXT_NAME_RE.match(resolved.name):
            continue
        stat = resolved.stat()
        entries.append({
            "name": resolved.name,
            "size_bytes": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime, HANOI_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        })
    entries.sort(key=lambda entry: entry["name"], reverse=True)
    return entries


def read_txt_file(txt_dir: Optional[Path], filename: str) -> Optional[Tuple[str, bytes]]:
    """Safely read one .txt log file inside txt_dir, blocking traversal and non-.txt names."""
    if txt_dir is None or not filename or "/" in filename or "\\" in filename or ".." in filename:
        return None
    if not SAFE_TXT_NAME_RE.match(filename):
        return None
    base = txt_dir.resolve()
    candidate = (base / filename).resolve()
    if candidate.parent != base or not candidate.is_file():
        return None
    return candidate.name, candidate.read_bytes()


def render_txt_index_html(files: List[Dict]) -> bytes:
    """Render a minimal HTML listing of daily .txt telemetry files."""
    if not files:
        body = "<p>Chưa có file dữ liệu .txt nào.</p>"
    else:
        rows_html = []
        for entry in files:
            safe_name = html.escape(entry["name"])
            safe_mod = html.escape(entry["modified"])
            size_kb = f"{entry['size_bytes'] / 1024:.1f} KB"
            rows_html.append(
                f"<tr><td><a href='/data/{safe_name}'>{safe_name}</a></td>"
                f"<td>{entry['size_bytes']} B ({size_kb})</td>"
                f"<td>{safe_mod}</td>"
                f"<td><a href='/data/{safe_name}'>Xem</a> | "
                f"<a href='/data/{safe_name}?download=1'>Tải về</a></td></tr>"
            )
        body = (
            "<table><thead><tr><th>File</th><th>Dung lượng</th><th>Cập nhật (UTC+7)</th>"
            "<th>Thao tác</th></tr></thead><tbody>" + "".join(rows_html) + "</tbody></table>"
        )
    doc = (
        "<!DOCTYPE html><html lang='vi'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Dữ liệu AQ (.txt)</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;"
        "background:#0f172a;color:#e2e8f0}a{color:#38bdf8}table{width:100%;border-collapse:collapse;"
        "margin-top:16px}th,td{padding:8px 10px;border-bottom:1px solid #334155;text-align:left}</style>"
        "</head><body><h1>Thư mục dữ liệu quan trắc (.txt)</h1>"
        "<p><a href='/'>Quay lại Dashboard</a></p>"
        f"{body}</body></html>"
    )
    return doc.encode("utf-8")
