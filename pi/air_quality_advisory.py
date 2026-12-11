"""PM2.5-derived VN-AQI categories and Vietnamese health guidance (QĐ 1459)."""
import math
from typing import Sequence

from pi.spatial_temporal_engine import vn_aqi_pm25_int

_STANDARD = "QD_1459_QD_TCMT"
_LEVELS = ("none", "info", "advisory", "warning", "high", "critical")
_TIERS = (
    (50, "GOOD", "Tốt", "Good", "#10B981", "none",
     "Có thể duy trì các hoạt động ngoài trời bình thường.",
     "Nhóm nhạy cảm có thể sinh hoạt bình thường, theo dõi triệu chứng cá nhân."),
    (100, "MODERATE", "Trung bình", "Moderate", "#F59E0B", "info",
     "Có thể hoạt động ngoài trời; giảm gắng sức nếu thấy khó chịu.",
     "Trẻ em, người cao tuổi, người mắc bệnh tim phổi nên giảm vận động kéo dài ngoài trời."),
    (150, "POOR", "Kém", "Poor", "#F97316", "advisory",
     "Giảm thời gian và cường độ vận động ngoài trời, tránh khu vực nhiều bụi.",
     "Nhóm nhạy cảm nên hạn chế ra ngoài và ưu tiên hoạt động trong nhà có không khí sạch."),
    (200, "BAD", "Xấu", "Bad", "#EF4444", "warning",
     "Hạn chế hoạt động ngoài trời; nếu cần ra ngoài, dùng khẩu trang lọc bụi vừa khít.",
     "Nhóm nhạy cảm nên tránh vận động ngoài trời và ở nơi có không khí được lọc."),
    (300, "VERY_BAD", "Rất xấu", "Very Bad", "#A855F7", "high",
     "Tránh hoạt động ngoài trời, chuyển sinh hoạt vào nơi có không khí sạch.",
     "Nhóm nhạy cảm nên ở trong nhà có lọc không khí; liên hệ cơ sở y tế nếu có triệu chứng."),
    (500, "HAZARDOUS", "Nguy hại", "Hazardous", "#7F1D1D", "critical",
     "Ở trong nhà có không khí được lọc, tránh ra ngoài trừ khi thật cần thiết.",
     "Bảo vệ trẻ em, người cao tuổi và người bệnh; tìm trợ giúp y tế khi khó thở hoặc đau ngực."),
)


def _valid_number(value, lower=0., upper=math.inf):
    try:
        return (not isinstance(value, bool) and math.isfinite(value)
                and lower <= value <= upper)
    except (TypeError, ValueError, OverflowError):
        return False


def classify_vn_aqi(aqi: int | float) -> dict:
    """Round half up, cap at 500, and select one of the six VN-AQI tiers."""
    if not _valid_number(aqi):
        raise ValueError("AQI must be a finite nonnegative number, not bool")
    value = min(500, int(math.floor(float(aqi) + 0.5)))
    index = next(i for i, tier in enumerate(_TIERS) if value <= tier[0])
    _, code, vi, en, color, level, general, sensitive = _TIERS[index]
    return {"aqi": value, "tier_index": index, "tier_code": code,
            "label_vi": vi, "label_en": en, "color_hex": color, "alert_level": level,
            "general_advice_vi": general, "sensitive_advice_vi": sensitive, "standard": _STANDARD}


def classify_pm25(pm25: float) -> dict:
    """Use the same scalar PM2.5 conversion as the gateway and firmware."""
    if not _valid_number(pm25):
        raise ValueError("PM2.5 must be a finite nonnegative number, not bool")
    return dict(classify_vn_aqi(vn_aqi_pm25_int(float(pm25))), pm25_ugm3=float(pm25))


def build_health_advisory(pm25: float | None, *, vn_aqi: int | None = None,
                          forecast_pm25_24h: Sequence[float] | None = None,
                          anomaly: dict | None = None, co2_ppm: float | None = None,
                          voc_index: float | None = None) -> dict:
    """Combine current classification with valid forecasts and observed auxiliary channels."""
    if pm25 is None and vn_aqi is None:
        return {"status": "UNAVAILABLE", "alert_level": "none", "current": None,
                "forecast_summary": None, "alerts": [], "recommendations_vi": [],
                "summary_vi": "Chưa có dữ liệu đo hợp lệ để phân loại và khuyến nghị sức khỏe.",
                "standard": _STANDARD}
    current = classify_vn_aqi(vn_aqi) if vn_aqi is not None else classify_pm25(pm25)
    if pm25 is not None:
        if not _valid_number(pm25):
            raise ValueError("PM2.5 must be finite and nonnegative, not bool")
        current["pm25_ugm3"] = float(pm25)
    recommendations = [current["general_advice_vi"], current["sensitive_advice_vi"]]
    alerts, forecast_summary = [], None

    def add_alert(code, severity, message, action):
        alerts.append({"code": code, "severity": severity, "message_vi": message})
        recommendations.append(action)

    if (forecast_pm25_24h is not None and len(forecast_pm25_24h) == 24
            and all(_valid_number(p) for p in forecast_pm25_24h)):
        peak_hour = max(range(24), key=lambda i: forecast_pm25_24h[i]) + 1
        peak = float(forecast_pm25_24h[peak_hour - 1])
        peak_cls = classify_pm25(peak)
        worsening = (peak_cls["aqi"] > 100 and (peak_cls["tier_index"] > current["tier_index"]
                     or peak_cls["aqi"] >= current["aqi"] + 25))
        forecast_summary = {"peak_pm25": peak, "peak_aqi": peak_cls["aqi"],
            "peak_horizon_hour": peak_hour, "peak_tier_code": peak_cls["tier_code"],
            "peak_label_vi": peak_cls["label_vi"], "worsening_alert": bool(worsening)}
        if worsening:
            add_alert("FORECAST_WORSENING", peak_cls["alert_level"],
                f"Dự báo PM2.5 xấu đi, đạt mức {peak_cls['label_vi']} sau {peak_hour} giờ.",
                f"Sắp xếp lại hoạt động ngoài trời trước giờ đỉnh +{peak_hour}h; theo dõi số đo mới.")
    if isinstance(anomaly, dict) and bool(anomaly.get("is_anomaly")):
        add_alert("TEMPORAL_ANOMALY", "advisory",
            "Phát hiện biến động PM đột ngột theo thời gian trên 1 trạm; chưa kết luận nguyên nhân vật lý.",
            "Kiểm tra cảm biến và đối chiếu các số đo PM tiếp theo trước khi kết luận nguyên nhân.")
    if co2_ppm is not None and _valid_number(co2_ppm) and co2_ppm >= 1000:
        high = co2_ppm >= 2000
        add_alert("CO2_HIGH" if high else "CO2_ELEVATED", "warning" if high else "advisory",
            f"CO₂ đo được {co2_ppm:.0f} ppm: cần cải thiện thông khí.",
            "Giảm số người trong phòng và tăng thông khí khi chất lượng không khí ngoài trời cho phép.")
    if voc_index is not None and _valid_number(voc_index, 1., 500.) and voc_index >= 150:
        high = voc_index >= 250
        add_alert("VOC_HIGH" if high else "VOC_ELEVATED", "warning" if high else "advisory",
            f"Chỉ số VOC đo được {voc_index:.0f}: phát hiện mức tăng của tín hiệu VOC.",
            "Kiểm tra và giảm nguồn hơi dung môi, chất tẩy rửa; thông khí khi điều kiện ngoài trời phù hợp.")
    level = max([current["alert_level"], *(a["severity"] for a in alerts)], key=_LEVELS.index)
    trend = (f"; đỉnh dự báo 24h là AQI {forecast_summary['peak_aqi']}"
             f" sau {forecast_summary['peak_horizon_hour']} giờ" if forecast_summary else "")
    action = recommendations[-1] if alerts else current["general_advice_vi"]
    summary = f"VN-AQI hiện tại {current['aqi']} ({current['label_vi']}){trend}. {action}"
    return {"status": "READY", "standard": _STANDARD, "alert_level": level,
            "current": current, "forecast_summary": forecast_summary, "alerts": alerts,
            "recommendations_vi": list(dict.fromkeys(recommendations)), "summary_vi": summary}
