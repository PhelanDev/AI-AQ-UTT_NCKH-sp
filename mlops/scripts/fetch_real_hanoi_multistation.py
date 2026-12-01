"""
FETCH GRIDDED AIR QUALITY & WEATHER CONTEXT FOR HANOI (THANH XUAN)
Tải dữ liệu lưới theo các tọa độ để làm dữ liệu bối cảnh.
Không phải dữ liệu của tám cảm biến độc lập; không dùng làm nguồn M3.
"""

import json
import sys
import time
from typing import Dict, List
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mlops.scripts.station_sources import grid_station_records, write_grid_context

# Tọa độ yêu cầu, cùng nhãn giao diện pi/config.py; không xác nhận trạm đo.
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


def fetch_station_data(station: Dict, past_days: int = 90) -> List[Dict]:
    """
    Kéo dữ liệu lưới chất lượng không khí và khí tượng từ Open-Meteo API.
    """
    lat = station["lat"]
    lon = station["lon"]

    # 1. API Chất lượng không khí (Air Quality)
    aq_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?"
        f"latitude={lat}&longitude={lon}&hourly=pm10,pm2_5,carbon_monoxide,nitrogen_dioxide&past_days={past_days}&forecast_days=1&timezone=Asia%2FHo_Chi_Minh"
    )

    # 2. API Khí tượng thời tiết (Weather)
    weather_url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}&hourly=temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,surface_pressure&past_days={past_days}&forecast_days=1&timezone=Asia%2FHo_Chi_Minh"
    )

    req_headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NCKH-AirQuality-Scout/1.0"}

    # Fetch Air Quality
    air_quality_request = urllib.request.Request(aq_url, headers=req_headers)
    with urllib.request.urlopen(air_quality_request, timeout=15) as resp:
        aq_data = json.loads(resp.read().decode())

    # Fetch Weather
    req_weather = urllib.request.Request(weather_url, headers=req_headers)
    with urllib.request.urlopen(req_weather, timeout=15) as resp:
        weather_data = json.loads(resp.read().decode())

    return grid_station_records(station, aq_data, weather_data)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    out_file = "mlops/data/hanoi_thanhxuan_recent_grid_context.csv"
    print("=== Tải dữ liệu lưới bối cảnh; không phải quan trắc của 8 cảm biến ===")
    all_rows = []
    for station in STATIONS_CONFIG:
        # Any missing station or malformed response aborts before replacement.
        rows = fetch_station_data(station, past_days=90)
        all_rows.extend(rows)
        print(f" -> {station['id']}: {len(rows)} giờ dữ liệu lưới")
        time.sleep(0.5)
    manifest = write_grid_context(all_rows, out_file, station_count=len(STATIONS_CONFIG))
    print(f"Đã lưu {manifest['row_count']} dòng bối cảnh vào {out_file}")


if __name__ == "__main__":
    main()
