"""Record observed verification outputs; no training or deployment writes."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


manifest = json.loads((ROOT/'mlops/runs/2026-11-30-m1-m3-improvement/baseline/manifest.json').read_text())
protected = {name: digest(ROOT/name) == expected for name, expected in manifest.items()
             if name != 'mlops/models/training_summary_report.json'}
assert len(protected) == 24 and all(protected.values()), protected
(OUT/'protected-artifacts.json').write_text(json.dumps(dict(
    comparison='previous improvement baseline, active inventory excluded',
    checks=protected, all_unchanged=all(protected.values())), indent=2)+'\n', encoding='utf8')

suite = ET.parse(OUT/'full-pytest.xml').getroot().find('testsuite')
counts = {key: int(suite.attrib[key]) for key in ('tests', 'failures', 'errors', 'skipped')}
counts['passed'] = counts['tests']-counts['failures']-counts['errors']-counts['skipped']
counts['seconds'] = float(suite.attrib['time'])
counts['failed_tests'] = [case.attrib['classname']+'::'+case.attrib['name']
                        for case in suite.findall('testcase') if case.find('failure') is not None]
assert counts['tests'] == 690 and counts['failures'] == 3 and counts['passed'] == 687, counts
browser = dict(browser='158.0.8127.88', status='PASS', page_errors=[],
    external_dependencies='blocked', mobile_width=390, configured_stations=1,
    forecast_method='damped_holt_single_station', gas_channels='absent, never fabricated',
    evidence_kind='recorded stdout from completed tests/dashboard_browser_smoke.py invocation')
(OUT/'browser-smoke.json').write_text(json.dumps(browser, indent=2)+'\n', encoding='utf8')

candidate = json.loads((OUT/'verified-physical-source/evaluation.json').read_text())
for name, expected in candidate['frozen_artifact_hashes'].items():
    assert digest(OUT/'verified-physical-source'/name) == expected
assert candidate['published'] is False and candidate['quality_passed'] is False

names = [
    'pi/single_station_engine.py', 'pi/config.py', 'pi/telemetry_store.py',
    'pi/web_server.py', 'pi/web/index.html',
    'mlops/scripts/train_all_lite.py', 'mlops/scripts/retrain_verified_models.py',
    'mlops/scripts/compare_physical_calibrators.py', 'mlops/requirements-experiments.txt',
    'tests/test_single_station_exhibition.py', 'tests/test_physical_calibrator_experiments.py',
    'tests/dashboard_browser_smoke.py', 'docs/reports/2026-11-30-single-station.md',
]
names += ['mlops/runs/2026-11-30-single-station/'+p for p in (
    'full-pytest.xml', 'full-pytest.log', 'browser-smoke.json', 'protected-artifacts.json',
    'verified-physical-source/evaluation.json', 'verified-physical-source/selection.json',
    'verified-physical-source/selected.joblib', 'eight-feature-study/selection.json',
    'normalized-weight-study/boosted-selection.json', 'boosted-selection.json')]
report = dict(date='2026-11-30', workspace=str(ROOT),
    status='single-station exhibition implemented; three deployed M1 quality checks remain failing',
    deployment_mode='single_station', configured_station_ids=['STATION_01'],
    active_model_weights_updated=False, full_suite=counts, browser=browser,
    physical_calibrator_candidate=candidate, protected=protected,
    limitations=['No firmware upload or physical board validation',
        'Statistical 24h forecasts are not independently validated or interval-calibrated',
        'Historical test periods have been inspected before; not blind field acceptance',
        'Random Forest improves EPA quality but regresses on simulation and fails release gates'],
    evidence=[dict(path=name, sha256=digest(ROOT/name)) for name in names])
destination = ROOT/'docs/reports/2026-11-30-single-station.json'
destination.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
print(json.dumps(dict(full_suite=counts, protected_unchanged=sum(protected.values()),
    evidence_hashes=len(names), report=str(destination)), indent=2))
