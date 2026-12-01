"""Bind completed measurements and source files; never train or publish."""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).parent

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))
def relative(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()

baseline=read(ROOT/'mlops/runs/2026-11-30-m1-m3-improvement/baseline/manifest.json')
protected={name:digest(ROOT/name)==expected for name,expected in baseline.items()
           if name!='mlops/models/training_summary_report.json'}
assert len(protected)==24 and all(protected.values())
(OUT/'protected-artifacts.json').write_text(json.dumps(dict(
    comparison='previous improvement baseline; active inventory excluded',
    checks=protected,all_unchanged=True),indent=2)+'\n',encoding='utf8')

suite=ET.parse(OUT/'full-pytest.xml').getroot().find('testsuite')
counts={k:int(suite.attrib[k]) for k in ('tests','failures','errors','skipped')}
counts['passed']=counts['tests']-counts['failures']-counts['errors']-counts['skipped']
counts['seconds']=float(suite.attrib['time'])
counts['failed_tests']=[case.attrib['classname']+'::'+case.attrib['name']
    for case in suite.findall('testcase') if case.find('failure') is not None]
counts['new_contract_tests']=sum(case.attrib['classname'] in {
    'tests.test_causal_calibration','tests.test_causal_calibrator_evaluation'}
    for case in suite.findall('testcase'))
warning=re.search(r'(\d+) warnings in ',(OUT/'full-pytest.log').read_text(encoding='utf8'))
counts['warnings']=int(warning.group(1))
assert counts['tests']==762 and counts['passed']==759 and counts['new_contract_tests']==72

recipe=read(OUT/'frozen-ensemble-v2.json')
epa=read(OUT/'historical-evaluation-v2/evaluation.json')
joint=read(OUT/'joint-historical-evaluation/evaluation.json')
joint_frozen=read(OUT/'joint-historical-evaluation/frozen-joint.json')
diagnostics=read(OUT/'domain-diagnostics.json')
assert digest(OUT/'frozen-ensemble-v2.json')==epa['manifest_sha256']
assert digest(OUT/'joint-historical-evaluation/frozen-joint.json')==joint['manifest_sha256']
assert digest(ROOT/recipe['feature_encoder']['path'])==recipe['feature_encoder']['sha256']
assert digest(ROOT/joint_frozen['model']['path'])==joint_frozen['model']['sha256']
assert digest(ROOT/'mlops/data/real_collocation_hourly.csv')==epa['source_sha256']
for name,expected in joint_frozen['source_hashes'].items():
    assert digest(ROOT/'mlops/data'/name)==expected
for component in recipe['components']:
    assert digest(ROOT/component['path'])==component['sha256']
assert epa['published'] is False and joint['published'] is False
assert epa['quality_passed'] is False and joint['quality_passed'] is False

residual=read(OUT/'selection.json')
local=read(OUT/'local-selection.json')
temporal=read(OUT/'temporal/selection.json')
instant_joint=read(OUT/'joint/selection.json')
temporal_joint=read(OUT/'joint-temporal-eligible/selection.json')
configurations=(len(residual['experiments'])
    +sum(e['name']!='previous_random_forest' for e in local['experiments'])
    +len(temporal['experiments'])+len(instant_joint['experiments'])+len(temporal_joint['experiments']))
assert configurations==22

evidence=[ROOT/p for p in (
    'mlops/scripts/causal_calibration.py','mlops/scripts/evaluate_causal_calibrator.py',
    'mlops/requirements-experiments.txt','tests/test_causal_calibration.py',
    'tests/test_causal_calibrator_evaluation.py','docs/reports/2026-11-30-threshold-push.md')]
evidence += [OUT/p for p in (
    'residual_study.py','local_study.py','joint_study.py','temporal_study.py',
    'joint_temporal_study.py','evaluate_joint_temporal.py','record_evidence.py',
    'selection.json','local-selection.json','temporal/selection.json','joint/selection.json',
    'joint-temporal-eligible/selection.json','frozen-ensemble.json','frozen-ensemble-v2.json',
    'historical-evaluation-v2/evaluation.json','historical-evaluation-v2/predictions.npz',
    'joint-historical-evaluation/evaluation.json','joint-historical-evaluation/frozen-joint.json',
    'joint-historical-evaluation/predictions.npz','domain-diagnostics.json',
    'active-native-verification.json','full-pytest.xml','full-pytest.log','pytest-execution.json',
    'protected-artifacts.json','loaded-artifact-probe.json')]
evidence += [ROOT/c['path'] for c in recipe['components']]
evidence += [ROOT/joint_frozen['model']['path']]
evidence=sorted({p.resolve() for p in evidence},key=str)

report=dict(date='2026-11-30',timezone='Asia/Saigon',workspace=str(ROOT),
    status='EPA thresholds passed by staged causal models; all-domain release remains blocked',
    deployment_mode='single_station',configured_station_ids=['STATION_01'],
    active_model_weights_updated=False,native_or_board_deployment_performed=False,
    new_algorithm_configurations=configurations,full_suite=counts,
    active_native_verification=read(OUT/'active-native-verification.json'),
    epa_selected_candidate=epa,joint_selected_candidate=joint,domain_diagnostics=diagnostics,
    validation=dict(epa_selected=recipe['selection_metrics'],joint_selected=temporal_joint['selected']),
    protected=protected,loaded_artifact_probe=read(OUT/'loaded-artifact-probe.json'),
    versions={p:version(p) for p in ('numpy','scipy','scikit-learn','joblib','catboost','xgboost','torch')},
    limitations=[
        'Historical periods have been inspected repeatedly; no independent field acceptance',
        'EPA gains use additional causal raw history, not an interchangeable static ESP checkpoint',
        'Both new candidates still fail overall and mixed wet-domain release gates',
        'The EPA-selected ensemble cold-starts simulation; the joint model restores simulation history',
        'No gas, synthesized PM-ratio, site, sensor identity or absolute-date regression features',
        'Large Python/Pi research artifacts; no native ESP export, timing or board measurements'],
    evidence=[dict(path=relative(p),sha256=digest(p),storage_bytes=p.stat().st_size) for p in evidence])
destination=ROOT/'docs/reports/2026-11-30-threshold-push.json'
destination.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
saved=read(destination)
assert all(digest(ROOT/e['path'])==e['sha256'] for e in saved['evidence'])
print(json.dumps(dict(full_suite=counts,new_configurations=configurations,
    epa_best=epa['domains']['epa'],epa_wet=diagnostics['epa_selected_ensemble']['epa_wet'],
    evidence_hashes=len(evidence),protected_unchanged=sum(protected.values()),report=str(destination)),indent=2))
