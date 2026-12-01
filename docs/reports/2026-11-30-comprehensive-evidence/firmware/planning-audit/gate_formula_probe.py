"""Pure-math evidence for conflicting formulas in an authored planning document."""
from pathlib import Path
import json
import math


def sigmoid(value):
    return 1.0 / (1.0 + math.exp(-value))


def gate(rh, co2, center, width):
    rh_weight = sigmoid((rh - 58.0) / 3.0)
    return rh_weight + (1.0 - rh_weight) * sigmoid((co2 - center) / width)


samples = []
for rh in [40.0, 58.0, 80.0]:
    for co2 in [720.0, 740.0, 760.0]:
        interface = gate(rh, co2, 760.0, 25.0)
        implementation = gate(rh, co2, 720.0, 15.0)
        samples.append({
            "rh_percent": rh,
            "co2_ppm": co2,
            "line44_gate_760_25": interface,
            "line80_gate_720_15": implementation,
            "absolute_gate_difference": abs(implementation - interface),
        })

assert math.isclose(sigmoid((760 - 760) / 25), 0.5)
assert math.isclose(sigmoid((720 - 720) / 15), 0.5)
assert all(sample["line80_gate_720_15"] > sample["line44_gate_760_25"] for sample in samples)
assert samples[2]["absolute_gate_difference"] > 0.43

result = {
    "status": "PASS: both written formulas evaluate successfully and disagree",
    "scope": "Planning formula arithmetic only; no project model, firmware, tests or training executed",
    "samples": samples,
}
(Path(__file__).parent / "gate-formula-probe.json").write_text(
    json.dumps(result, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(result, indent=2))
