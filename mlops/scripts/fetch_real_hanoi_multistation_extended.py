"""
Tải dữ liệu lưới Open-Meteo 2023–2024 tại các tọa độ Hà Nội.
Chỉ xuất dữ liệu bối cảnh; không xác nhận tám nguồn đo độc lập.
"""

import json
import sys
import time
import urllib.request
from typing import Dict, List
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mlops.scripts.station_sources import grid_station_records, write_grid_context

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

STATIONS_CONFIG = [
    {"id": "STATION_01", "name": "HUS_NguyenTrai", "lat": 20.9982, "lon": 105.8065},
    {"id": "STATION_02", "name": "CV_NhanChinh", "lat": 20.9997, "lon": 105.8035},
    {"id": "STATION_03", "name": "KhuongDinh", "lat": 20.9885, "lon": 105.8192},
    {"id": "STATION_04", "name": "NguyenTuan", "lat": 21.0028, "lon": 105.8020},
    {"id": "STATION_05", "name": "KimGiang", "lat": 20.9820, "lon": 105.8125},
    {"id": "STATION_06", "name": "TrungHoa", "lat": 21.0075, "lon": 105.7950},
    {"id": "STATION_07", "name": "ThanhXuanBac", "lat": 20.9940, "lon": 105.7975},
    {"id": "STATION_08", "name": "CentralHub", "lat": 20.9930, "lon": 105.8080},
]

START_DATE = "2023-01-01"
END_DATE = "2024-10-31"

def fetch_station_archive(station: Dict, start_date: str, end_date: str) -> List[Dict]:
    lat = station["lat"]
    lon = station["lon"]
    sid = station["id"]
    sname = station["name"]

    print(f" -> Đang tải dữ liệu 2 năm cho {sid} ({sname}, {lat}, {lon})...")

    aq_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?"
        f"latitude={lat}&longitude={lon}&start_date={start_date}&end_date={end_date}&"
        f"hourly=pm10,pm2_5,carbon_monoxide,nitrogen_dioxide&timezone=Asia%2FHo_Chi_Minh"
    )

    weather_url = (
        f"https://archive-api.open-meteo.com/v1/archive?"
        f"latitude={lat}&longitude={lon}&start_date={start_date}&end_date={end_date}&"
        f"hourly=temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,wind_direction_10m&timezone=Asia%2FHo_Chi_Minh"
    )

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NCKH-AirQuality-Downloader/2.0"}

    # Fetch Air Quality
    req_aq = urllib.request.Request(aq_url, headers=headers)
    with urllib.request.urlopen(req_aq, timeout=20) as resp:
        aq_json = json.loads(resp.read().decode("utf-8"))

    # Fetch Weather
    weather_request = urllib.request.Request(weather_url, headers=headers)
    with urllib.request.urlopen(weather_request, timeout=20) as resp:
        w_json = json.loads(resp.read().decode("utf-8"))

    records = grid_station_records(station, aq_json, w_json)
    print(f"    {len(records):,} giờ dữ liệu lưới được ghép theo timestamp.")
    return records


def main():
    print(f"Tải dữ liệu lưới bối cảnh {START_DATE} → {END_DATE}")
    all_data = []
    for station in STATIONS_CONFIG:
        all_data.extend(fetch_station_archive(station, START_DATE, END_DATE))
        time.sleep(0.5)
    out_path = "mlops/data/hanoi_thanhxuan_2yr_grid_context.csv"
    manifest = write_grid_context(all_data, out_path, station_count=len(STATIONS_CONFIG))
    print(f"Đã lưu {manifest['row_count']:,} dòng bối cảnh vào {out_path}")


if __name__ == "__main__":
    main()

