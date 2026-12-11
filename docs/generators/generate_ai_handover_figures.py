"""Render the handover figures from frozen repository evidence, without training."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pi.personalized_health import demo_personalized_health
OUT = ROOT / "docs/figures"
BLUE, ORANGE, GREEN = "#0072B2", "#D55E00", "#009E73"
INK, MUTED, GRID, WHITE = "#1E293B", "#475569", "#CBD5E1", "#FFFFFF"
FIGURES = ["ai_ecosystem_map", "model_selection_matrix", "forecast_horizons", "m1_and_calibrators", "personalized_health"]


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def load_sources():
    return {
        "single": read_json("mlops/models/single_station_forecaster_params.json"),
        "interval": read_json("mlops/models/single_station_forecaster_interval_calibration.json")["interval_calibration"],
        "summary": read_json("mlops/models/training_summary_report.json"),
        "lite": read_json("mlops/models/standard_mlp_lite_params.json"),
        "m2": read_json("mlops/models/central_forecaster_params.json"),
        "m3": read_json("mlops/models/central_autoencoder_params.json"),
        "v5": read_json("mlops/models/central_unified_ai_params.json"),
        "res": read_json("mlops/models/robust_resmlp_19k_params.json"),
        "threshold": read_json("docs/reports/2026-11-30-threshold-push.json"),
        "physical": read_json("docs/reports/2026-11-30-single-station.json"),
        "health": read_json("mlops/models/personalized_health_risk_params.json"),
    }


def calibrators(d):
    m1 = d["summary"]["models"]["M1_Edge_TinyML_ESP32S3"]
    rf = d["physical"]["physical_calibrator_candidate"]["historical_test"]
    return [
        ("M1 INT8\nhiện hành", m1["domains"], BLUE),
        ("Cận trên V1\ndùng nhãn test", m1["gate_capacity_bound"]["domains"], MUTED),
        ("Random Forest\n4 kênh", rf, GREEN),
        ("Tổ hợp EPA\nRF + CatBoost", d["threshold"]["epa_selected_candidate"]["domains"], ORANGE),
        ("CatBoost chung\nlịch sử nhân quả", d["threshold"]["joint_selected_candidate"]["domains"], INK),
    ]


def model_sizes(d):
    models = d["summary"]["models"]
    entries = [
        ("M1 INT8", d["lite"]["total_params"], d["lite"]["model_constants_bytes"], "hằng số C++"),
        ("M3", d["m3"]["total_params"], (ROOT/"mlops/models/central_autoencoder.onnx").stat().st_size, "ONNX"),
        ("GRU 4ch", d["single"]["total_params"], (ROOT/"mlops/models/single_station_forecaster.onnx").stat().st_size, "ONNX"),
        ("M2", d["m2"]["total_params"], (ROOT/"mlops/models/central_forecaster.onnx").stat().st_size, "ONNX"),
        ("V5", models["V5_Hierarchical_Central_AI"]["parameter_count"], (ROOT/"mlops/models/central_unified_ai.onnx").stat().st_size, "ONNX"),
        ("ResMLP Full", d["res"]["total_params"], (ROOT/"mlops/models/robust_resmlp_19k.pt").stat().st_size, "PyTorch"),
    ]
    rf = next(x for x in d["threshold"]["evidence"] if x["path"].endswith("verified-physical-source/selected.joblib"))
    actual_size = (ROOT/rf["path"]).stat().st_size
    assert actual_size == rf["storage_bytes"], "RF storage receipt differs from file"
    entries.append(("RF thử nghiệm", None, actual_size, "joblib"))
    return entries


def style():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
        "axes.titlesize": 12, "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID,
        "axes.spines.top": False, "axes.spines.right": False,
        "figure.facecolor": WHITE, "axes.facecolor": WHITE, "savefig.facecolor": WHITE})


def save(fig, stem, footnote):
    fig.text(.02, .015, footnote, color=MUTED, fontsize=8, va="bottom")
    target = OUT / f"fig_handover_{stem}.png"
    fig.savefig(target, dpi=300, bbox_inches="tight", pad_inches=.18)
    plt.close(fig)
    print(target.relative_to(ROOT))


def ecosystem(d):
    fig, ax = plt.subplots(figsize=(13, 7.1))
    fig.subplots_adjust(left=.015, right=.985, top=.88, bottom=.12)
    ax.set(xlim=(0, 13), ylim=(0, 7)); ax.axis("off")
    fig.suptitle("Hệ sinh thái AI hiện có trong repository AQ", fontsize=17, weight="bold", y=.97)

    def card(x, y, w, h, title, text, color):
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=.08,rounding_size=.12",
            linewidth=1.6,edgecolor=color,facecolor=WHITE))
        ax.text(x+.19,y+h-.26,title,fontsize=11.5,weight="bold",color=color,va="top")
        ax.text(x+.19,y+h-.80,text,fontsize=10.4,linespacing=1.6,va="top")

    card(.15,3.25,3.05,3.30,"TẦNG BIÊN · ESP32-S3",
         f"STATION_01 · chu kỳ 15 phút\n2 × PMS7003 + SHT40\nM1 INT8 · {d['lite']['total_params']:,} tham số\n{d['lite']['model_constants_bytes']:,} B hằng số · 0-heap\nNgoài miền → raw_degraded",BLUE)
    card(4.1,3.25,4.45,3.30,"TẦNG GATEWAY · Raspberry Pi 5",
         f"POST /api/telemetry → SQLite\nGRU 4ch · {d['single']['total_params']:,} tham số\nY tế cá nhân MLP/ONNX · 1.076 ts\nTheil-Sen/MAD + VN-AQI QĐ 1459\nREST: forecast, health/assess, feedback",GREEN)
    card(9.45,3.25,3.1,3.30,"WEB DASHBOARD",
         "HTTP / Leaflet + Thẻ y tế cỡ lớn\nSố đo + Dự báo 24h (P10–P90)\nHồ sơ bệnh nền + vận động\nNgưỡng riêng & nút phản hồi\nCảnh báo 4 bậc cá nhân hóa",BLUE)
    for x0,x1 in [(3.25,4.0),(8.6,9.35)]:
        ax.annotate("",xy=(x1,4.9),xytext=(x0,4.9),arrowprops={"arrowstyle":"->","color":INK,"lw":1.8})
    card(.15,.25,6.0,2.30,"RESEARCH · không chạy mặc định tại trạm đơn",
         "M2: DilatedTCNBiGRUForecaster\nM3: Autoencoder + EMA 3σ + dấu vết vật lý\nV5: HierarchicalCentralAI · hai đầu ra",MUTED)
    card(6.6,.25,5.95,2.30,"EXPERIMENTS · chưa phát hành lên ESP",
         "HGB / ExtraTrees / Random Forest\nHiệu chuẩn vật lý + lịch sử EWMA\nCatBoost / XGBoost · kiểm tra theo miền",ORANGE)
    save(fig,"ai_ecosystem_map","Nguồn: model JSON, pi/single_station_engine.py, pi/web_server.py, esp/src/main_firmware.cpp. Active không đồng nghĩa đã đạt nghiệm thu.")


def selection(d):
    entries = model_sizes(d)
    fig,(a,b)=plt.subplots(1,2,figsize=(12.5,6.0))
    fig.subplots_adjust(left=.15,right=.90,top=.82,bottom=.18,wspace=.5)
    fig.suptitle("Quy mô mô hình và dung lượng artifact thực tế",fontsize=17,weight="bold",y=.97)
    colors=[BLUE,MUTED,GREEN,MUTED,MUTED,ORANGE,ORANGE]
    y=np.arange(len(entries)); names=[x[0] for x in entries]
    a.barh(y[:-1],[x[1] for x in entries[:-1]],color=colors[:-1],height=.6)
    a.set(xscale="log",yticks=y,yticklabels=names,xlim=(400,180000),xlabel="Số tham số mạng · thang log",title="a. Tham số học được")
    a.text(500,y[-1] - 0.08,"Không quy đổi tham số cây thành tham số mạng",fontsize=8.3,va="center",color=MUTED,
           bbox=dict(facecolor=WHITE, edgecolor="none", pad=1.5))
    for i,x in enumerate(entries[:-1]): a.text(x[1]*1.08,i,f"{x[1]:,}",va="center",fontsize=9)
    b.barh(y,[x[2] for x in entries],color=colors,height=.6)
    b.set(xscale="log",yticks=y,yticklabels=names,xlim=(500,2e9),xlabel="Byte trên đĩa / hằng số C++ · thang log",title="b. Dung lượng lưu trữ")
    for i,x in enumerate(entries):
        label=f"{x[2]/1e6:.2f} MB" if x[2]>=1e6 else (f"{x[2]/1000:.2f} KB" if x[2]>2000 else f"{x[2]:,} B")
        b.text(x[2]*1.15,i,label,va="center",fontsize=9)
    for ax in [a,b]: ax.invert_yaxis(); ax.grid(axis="x",alpha=.35,color=GRID); ax.set_axisbelow(True)
    save(fig,"model_selection_matrix","Nguồn: JSON mô hình + stat của artifact. KB = 1.000 B; MB = 1.000.000 B. M1 là hằng số; các mô hình khác dùng ONNX, PT hoặc joblib, không phải RAM runtime.")


def horizons(d):
    p,c=d["single"],d["interval"]
    fig,axes=plt.subplots(1,3,figsize=(14.2,5.9))
    fig.subplots_adjust(left=.06,right=.98,bottom=.29,top=.78,wspace=.34)
    fig.suptitle("Dự báo 24 giờ và hiệu chuẩn khoảng dư lượng",fontsize=17,weight="bold",y=.97)
    keys=list(p["holdout_test_metrics"]["neural"]["mae_horizons"]); h=[int(k[1:-1]) for k in keys]
    for name,label,col,marker in [("neural","GRU 4ch",BLUE,"o"),("persistence","Persistence",ORANGE,"s"),("damped_holt","Damped Holt",GREEN,"^")]:
        axes[0].plot(h,[p["holdout_test_metrics"][name]["mae_horizons"][k] for k in keys],label=label,color=col,marker=marker)
        axes[1].plot(h,[p["hanoi_holdout_metrics"][name]["r2_horizons"][k] for k in keys],label=label,color=col,marker=marker)
    axes[0].set(title=f"a. MAE toàn VN · n={p['split_windows']['test']:,}",ylabel="MAE · µg/m³")
    axes[1].set(title=f"b. R² Hà Nội · n={p['split_windows']['hanoi_test']:,}",ylabel="R²"); axes[1].axhline(0,color=MUTED,lw=.7)
    t=c["horizon_hours"]
    axes[2].fill_between(t,c["residual_q10"],c["residual_q90"],color=BLUE,alpha=.16,label="Dải dư lượng q10–q90")
    for name,col,ls in [("q10",GREEN,"--"),("q50",INK,"-"),("q90",ORANGE,"--")]:
        axes[2].plot(t,c[f"residual_{name}"],label=name,color=col,linestyle=ls)
    axes[2].set(title="c. Offset hiệu chuẩn theo horizon",ylabel="Observed − prediction · µg/m³")
    for ax in axes:
        ax.set(xlabel="Horizon · giờ",xticks=h); ax.grid(alpha=.35,color=GRID); ax.legend(fontsize=8,loc="upper center",bbox_to_anchor=(.5,-.22),ncol=2)
    save(fig,"forecast_horizons",f"Nguồn: single_station_forecaster_params.json và interval_calibration.json. Coverage calibration: {c['calibration_coverage']:.2%}; independent test: {c['independent_test_coverage']:.2%}; danh định 80%.")


def m1_calibrators(d):
    cs=calibrators(d); fig,(a,b)=plt.subplots(1,2,figsize=(13.5,6.6))
    fig.subplots_adjust(left=.07,right=.98,top=.81,bottom=.31,wspace=.26)
    fig.suptitle("M1 hiện hành, cận trên gate và các ứng viên hiệu chuẩn",fontsize=17,weight="bold",y=.97)
    x=np.arange(3); w=.15
    for i,(label,domains,color) in enumerate(cs):
        vals=[domains["epa"]["r2"],domains["overall"]["r2"],domains.get("wet",domains.get("wet_season"))["r2"]]
        bars=a.bar(x+(i-2)*w,vals,w,label=label.replace("\n"," "),color=color,hatch="//" if i==1 else None)
        a.bar_label(bars,labels=[f"{v:.3f}" for v in vals],fontsize=7,rotation=90,padding=3,
                    bbox=dict(facecolor=WHITE, alpha=0.88, edgecolor="none", pad=0.8))
    a.set(xticks=x,xticklabels=["EPA","Overall","RH >75%"],ylabel="R²",ylim=(-.22,1.15),title="a. Hiệu năng theo miền")
    a.plot([-.45,.45],[.795,.795],color=INK,ls=":",lw=1.2,label="EPA ≥0,795")
    a.plot([.55,2.45],[.80,.80],color=ORANGE,ls="--",lw=1.2,label="Overall / RH ≥0,80")
    maes=[domains["epa"]["mae"] for _,domains,_ in cs]
    bars=b.bar(np.arange(len(cs)),maes,color=[c for _,_,c in cs])
    b.bar_label(bars,labels=[f"{v:.3f}" for v in maes],padding=4,fontsize=9)
    b.axhline(3.0,color=ORANGE,ls="--",lw=1.3,label="EPA MAE ≤3,0 µg/m³")
    b.set(xticks=np.arange(len(cs)),xticklabels=[c[0] for c in cs],ylabel="EPA MAE · µg/m³",ylim=(0,max(maes)*1.20),title="b. Sai số tuyệt đối tại EPA")
    b.tick_params(axis="x",labelsize=8)
    for ax in (a,b): ax.grid(axis="y",alpha=.3,color=GRID); ax.set_axisbelow(True)
    handles,labels=a.get_legend_handles_labels()
    fig.legend(handles,labels,loc="lower center",bbox_to_anchor=(.5,.08),ncol=3,fontsize=8.5,frameon=False)
    b.legend(loc="upper right",fontsize=8)
    save(fig,"m1_and_calibrators","Nguồn: training_summary_report.json, 2026-11-30-threshold-push.json và single-station.json. Cận trên V1 dùng nhãn test; ứng viên có lịch sử đầu vào khác M1. Chưa mô hình nào đạt đủ gate.")


def personalized_health(d):
    bm = d["health"]["benchmarks"]
    demo = demo_personalized_health(58.0)
    fig, (a, b) = plt.subplots(1, 2, figsize=(13.6, 5.8))
    fig.subplots_adjust(left=.07, right=.96, top=.80, bottom=.22, wspace=.30)
    fig.suptitle("Mô hình Y tế Cá nhân hóa (PersonalizedHealthRiskNet) và Hiệu chỉnh Ngưỡng", fontsize=16, weight="bold", y=.96)

    models = [("logistic_regression", "Logistic Reg.", MUTED), ("personalized_health_mlp", "Health MLP (ONNX)", BLUE), ("hist_gradient_boosting", "HistGradientBoost", GREEN)]
    metrics = [("accuracy", "Accuracy"), ("macro_f1", "Macro-F1"), ("high_critical_recall", "Recall High+Crit")]
    x = np.arange(len(metrics)); w = 0.25
    for idx, (m_key, m_label, col) in enumerate(models):
        vals = [bm[m_key][k] for k, _ in metrics]
        bars = a.bar(x + (idx - 1) * w, vals, w, label=m_label, color=col)
        a.bar_label(bars, labels=[f"{v:.3f}" for v in vals], fontsize=7.5, padding=3)
    a.set(xticks=x, xticklabels=[lbl for _, lbl in metrics], ylim=(0.65, 1.07), ylabel="Điểm số trên tập test", title="a. Đối chuẩn phân loại 4 mức rủi ro")
    a.grid(axis="y", alpha=.35, color=GRID); a.set_axisbelow(True)
    a.legend(fontsize=8.5, loc="lower right")

    cases = [
        ("Khỏe mạnh\n(offset 0.0)", demo["comparisons"][0]),
        ("Dị ứng PM2.5\n(offset +0.20)", demo["comparisons"][1]),
        ("Dị ứng sau p/hồi\n(offset +0.56)", demo["after_severe_feedback_32ug"]),
        ("Hen + Chạy bộ\n(offset +0.35)", demo["comparisons"][2]),
    ]
    labels = [c[0] for c in cases]
    thresholds = [c[1]["personal_pm25_threshold"] for c in cases]
    scores = [round(c[1]["risk_score"] * 100, 1) for c in cases]
    y = np.arange(len(cases)); h = 0.34
    bars_s = b.barh(y - h / 2, scores, h, label="Điểm rủi ro AI (/100)", color=ORANGE)
    bars_t = b.barh(y + h / 2, thresholds, h, label="Ngưỡng PM2.5 riêng (µg/m³)", color=BLUE)
    b.bar_label(bars_s, labels=[f"{v:.1f}" for v in scores], fontsize=8, padding=3)
    b.bar_label(bars_t, labels=[f"{v:.1f} µg/m³" for v in thresholds], fontsize=8, padding=3)
    b.set(yticks=y, yticklabels=labels, xlim=(0, 114), xlabel="Giá trị chỉ số", title="b. Phản ứng theo hồ sơ tại PM2.5 = 58 µg/m³")
    b.invert_yaxis(); b.grid(axis="x", alpha=.35, color=GRID); b.set_axisbelow(True)
    b.legend(fontsize=8.5, loc="lower right")
    sp = d["health"]["split"]
    save(fig, "personalized_health", f"Nguồn: personalized_health_risk_params.json (n_test={sp['test_samples']:,}, gap={sp['chronological_gap_rows']}h, ONNX parity={d['health']['onnx_parity_max_diff']:.2e}). Cảnh báo dịch tễ, không thay chẩn đoán bác sĩ.")


def main():
    OUT.mkdir(parents=True,exist_ok=True); style(); d=load_sources()
    ecosystem(d); selection(d); horizons(d); m1_calibrators(d); personalized_health(d)


if __name__ == "__main__":
    main()
