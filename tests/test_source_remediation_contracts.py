"""Source lineage, time alignment and safe data replacement contracts."""
import csv
import json
from datetime import datetime, timedelta

import numpy as np
import pytest


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_real_epa_lineage_is_exact_and_chronological_without_loading_test():
    from mlops.scripts.collocation_lineage import recover_epa_training_lineage, chronological_epa_selection
    from mlops.scripts.train_and_quantize_standard_mlp_lite import load_dataset
    path = 'mlops/data/multisensor_training_set.csv'
    lineage = recover_epa_training_lineage(path, 'mlops/data/real_collocation_hourly.csv')
    assert len(lineage) == 15000
    assert all(row['sensor_id'] and row['site_id'] for row in lineage)
    X, _, _, domains, csv_rows = load_dataset(path, domain_tail=15000, return_domains=True,
                                             return_row_indices=True)
    fit, selection, report = chronological_epa_selection(lineage, csv_rows, domains)
    assert len(fit) + len(selection) + report['purged_count'] == domains.sum()
    assert not set(fit) & set(selection)
    assert np.all(domains[fit]) and np.all(domains[selection])
    assert datetime.fromisoformat(report['selection_start']) - datetime.fromisoformat(report['fit_end']) > timedelta(hours=48)
    assert X.dtype == np.float32


def test_epa_recovery_rejects_drift_instead_of_attaching_false_lineage(tmp_path):
    from mlops.scripts.collocation_lineage import recover_epa_training_lineage
    source, fused = [], []
    origin = datetime(2020, 1, 1)
    for i in range(200):
        source.append({'date2': (origin + timedelta(hours=i)).isoformat(), 'conc': 4,
                       'pm2.5_cf_1_a': 8, 'pm2.5_cf_1_b': 10, 'humidity_a': 60,
                       'temp_Celsius': 20, 'sensor_index': 'device-1', 'AQSID': 'site-1'})
    fused.append({'pm_avg': 123, 'diff_pm': 2, 'temp': 20, 'rh': 60, 'ref_pm25': 4})
    with pytest.raises(ValueError, match='match|lineage|drift'):
        recover_epa_training_lineage(write_csv(tmp_path/'fused.csv', fused),
                                    write_csv(tmp_path/'source.csv', source), tail_size=1)


@pytest.mark.parametrize('fraction,gap', [(0, 48), (1, 48), (np.nan, 48), (.1, -1), (.1, np.inf)])
def test_chronological_selection_rejects_invalid_controls(fraction, gap):
    from mlops.scripts.collocation_lineage import chronological_epa_selection
    with pytest.raises(ValueError):
        chronological_epa_selection([], np.arange(2), np.array([True, True]),
                                    fraction=fraction, gap_hours=gap)


def test_chronological_selection_is_row_order_invariant_and_purges_exact_boundary():
    from mlops.scripts.collocation_lineage import chronological_epa_selection
    origin = datetime(2024, 1, 1)
    lineage = [{'fused_row_index': i, 'timestamp': (origin+timedelta(hours=i)).isoformat(),
                'sensor_id': 'a', 'site_id': 'b'} for i in range(200)]
    indices = np.arange(200)
    fit, selection, report = chronological_epa_selection(lineage[::-1], indices, np.ones(200, bool))
    assert selection[0] == 180
    assert fit[-1] == 131  # 132 is exactly 48h before selection: purge it.
    reverse = chronological_epa_selection(lineage, indices[::-1], np.ones(200, bool))
    assert set(indices[fit]) == set(indices[::-1][reverse[0]])
    assert report == reverse[2]


def payload(times, weather=False):
    keys = (['temperature_2m', 'relative_humidity_2m', 'wind_speed_10m',
             'wind_direction_10m', 'surface_pressure'] if weather else
            ['pm2_5', 'pm10', 'carbon_monoxide', 'nitrogen_dioxide'])
    return {'hourly': {'time': times, **{key: [20.0+i for i in range(len(times))] for key in keys}}}


def test_grid_join_uses_timestamps_and_never_makes_up_missing_channels():
    from mlops.scripts.station_sources import grid_station_records
    station = {'id': 'STATION_01', 'name': 'example', 'lat': 21., 'lon': 105.}
    times = ['2024-01-01T00:00', '2024-01-01T01:00']
    aq, weather = payload(times), payload(times[::-1], True)
    rows = grid_station_records(station, aq, weather)
    assert rows[0]['temperature_c'] == 21
    assert rows[1]['temperature_c'] == 20
    aq['hourly']['pm2_5'][0] = None
    with pytest.raises(ValueError, match='missing|finite|pm2_5'):
        grid_station_records(station, aq, weather)


@pytest.mark.parametrize('fault', ['missing_time', 'duplicate_time', 'short_channel', 'nan', 'inf'])
def test_grid_join_rejects_bad_responses(fault):
    from mlops.scripts.station_sources import grid_station_records
    station = {'id': 'STATION_01', 'name': 'example', 'lat': 21., 'lon': 105.}
    times = ['2024-01-01T00:00', '2024-01-01T01:00']
    aq, weather = payload(times), payload(times, True)
    if fault == 'missing_time':
        weather = payload(times[1:], True)
    elif fault == 'duplicate_time':
        aq['hourly']['time'][1] = times[0]
    elif fault == 'short_channel':
        aq['hourly']['pm10'].pop()
    else:
        weather['hourly']['temperature_2m'][0] = float(fault)
    with pytest.raises(ValueError):
        grid_station_records(station, aq, weather)


def test_measurement_import_preserves_values_and_requires_physical_device_identity(tmp_path):
    from mlops.scripts.station_sources import import_measured_stations
    origin = datetime(2024, 1, 1)
    rng = np.random.default_rng(2026)
    rows = [{'time': (origin+timedelta(hours=t)).isoformat(), 'station_id': f'STATION_{s:02}',
             'pm25': float(rng.uniform(5, 80)), 'pm10': float(rng.uniform(90, 140)),
             'temperature_c': float(rng.uniform(15, 30)), 'relative_humidity': float(rng.uniform(40, 80)),
             'co2_ppm': float(rng.uniform(400, 800)), 'gas_proxy': float(rng.uniform(50, 180))}
            for t in range(600) for s in range(1, 9)]
    source = write_csv(tmp_path/'measurements.csv', rows)
    manifest = {'source_kind': 'physical_sensor_measurements', 'source_description': 'Contract fixture only',
                'stations': [{'station_id': f'STATION_{s:02}', 'device_id': f'device-{s}',
                              'latitude': 21., 'longitude': 105.} for s in range(1, 9)]}
    manifest_path = tmp_path/'manifest.json'
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    target = tmp_path/'accepted.csv'
    result = import_measured_stations(source, manifest_path, target)
    with target.open(encoding='utf-8') as handle:
        actual = list(csv.DictReader(handle))
    assert actual[0]['pm25'] == str(rows[0]['pm25'])
    assert result['dataset_quality']['passed'] is True
    from mlops.scripts.train_central_autoencoder import prepare_48d_multistation_dataset
    loaded = prepare_48d_multistation_dataset(str(target), return_metadata=True, holdout_fraction=.1)
    assert loaded[4]['source_manifest']['csv_sha256'] == result['csv_sha256']
    assert not any(value['count'] for value in loaded[4]['gas_proxies'].values())
    before = target.read_bytes()
    manifest['stations'][1]['device_id'] = 'device-1'
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='device|distinct'):
        import_measured_stations(source, manifest_path, target)
    assert target.read_bytes() == before
    manifest['stations'][1]['device_id'] = 'device-2'
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    rows[0]['co2_ppm'] = 0  # Missing physical CO2 must not be accepted as zero.
    write_csv(source, rows)
    with pytest.raises(ValueError, match='physical sensor'):
        import_measured_stations(source, manifest_path, target)
    assert target.read_bytes() == before


def test_grid_export_cannot_replace_measured_training_data(tmp_path):
    from mlops.scripts.station_sources import write_grid_context
    target = tmp_path/'hanoi_thanhxuan_multistation_real.csv'
    target.write_bytes(b'keep existing evidence')
    with pytest.raises(ValueError, match='context|measured|training'):
        write_grid_context([], target, station_count=8)
    assert target.read_bytes() == b'keep existing evidence'


def test_context_manifest_is_rejected_by_training_loader(tmp_path):
    from mlops.scripts.station_sources import write_grid_context
    from mlops.scripts.train_central_autoencoder import prepare_48d_multistation_dataset
    target = tmp_path/'example_grid_context.csv'
    rows = [{'station_id': f'STATION_{i:02}', 'time': '2024-01-01T00:00', 'pm25': 20}
            for i in range(1, 9)]
    write_grid_context(rows, target)
    with pytest.raises(ValueError, match='context|physical|measured'):
        prepare_48d_multistation_dataset(str(target))


def test_hash_bound_station_manifest_rejects_changed_csv(tmp_path):
    from mlops.scripts.train_central_autoencoder import prepare_48d_multistation_dataset
    target = tmp_path/'measurements.csv'
    target.write_bytes(b'changed since acceptance')
    target.with_suffix('.manifest.json').write_text(json.dumps({
        'source_kind': 'physical_sensor_measurements', 'csv_sha256': '0'*64,
    }), encoding='utf-8')
    with pytest.raises(ValueError, match='hash|changed|manifest'):
        prepare_48d_multistation_dataset(str(target))


def test_partial_grid_collection_does_not_overwrite_previous_context(tmp_path):
    from mlops.scripts.station_sources import write_grid_context
    target = tmp_path/'example_grid_context.csv'
    target.write_bytes(b'previous complete data')
    rows = [{'station_id': f'STATION_{i:02}', 'time': '2024-01-01T00:00', 'pm25': 20}
            for i in range(1, 8)]
    with pytest.raises(ValueError, match='Incomplete'):
        write_grid_context(rows, target)
    assert target.read_bytes() == b'previous complete data'
    assert not target.with_suffix('.manifest.json').exists()


def test_context_pair_rolls_back_on_manifest_replacement_failure(tmp_path, monkeypatch):
    from mlops.scripts import station_sources as sources
    target = tmp_path/'example_grid_context.csv'
    manifest = target.with_suffix('.manifest.json')
    target.write_bytes(b'old csv')
    manifest.write_bytes(b'old manifest')
    replace = sources.os.replace

    def fail_manifest(source, destination):
        if destination == manifest:
            raise OSError('injected manifest failure')
        return replace(source, destination)

    monkeypatch.setattr(sources.os, 'replace', fail_manifest)
    rows = [{'station_id': f'STATION_{i:02}', 'time': '2024-01-01T00:00', 'pm25': 20}
            for i in range(1, 9)]
    with pytest.raises(OSError, match='injected'):
        sources.write_grid_context(rows, target)
    assert target.read_bytes() == b'old csv'
    assert manifest.read_bytes() == b'old manifest'
    assert {p.name for p in tmp_path.iterdir()} == {target.name, manifest.name}


@pytest.mark.parametrize('module_name', ['fetch_real_hanoi_multistation', 'fetch_real_hanoi_multistation_extended'])
def test_actual_fetchers_use_timestamp_join_without_fabricating_missing_values(monkeypatch, module_name):
    import importlib
    module = importlib.import_module('mlops.scripts.'+module_name)
    times = ['2024-01-01T00:00', '2024-01-01T01:00']
    responses = [payload(times), payload(times[::-1], True)]

    class Response:
        def __init__(self, content):
            self.content = json.dumps(content).encode('utf-8')
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self):
            return self.content

    monkeypatch.setattr(module.urllib.request, 'urlopen', lambda *a, **kw: Response(responses.pop(0)))
    if module_name.endswith('extended'):
        result = module.fetch_station_archive(module.STATIONS_CONFIG[0], '2024-01-01', '2024-01-01')
    else:
        result = module.fetch_station_data(module.STATIONS_CONFIG[0], past_days=1)
    assert result[0]['temperature_c'] == 21.
    assert result[1]['temperature_c'] == 20.


@pytest.mark.parametrize('malformed', [None, [], {'hourly': []}, {'hourly': {'time': [None]}}])
def test_bad_hourly_response_is_an_explicit_validation_error(malformed):
    from mlops.scripts.station_sources import grid_station_records
    with pytest.raises(ValueError):
        grid_station_records({}, malformed, {})


def test_master_staging_copies_lineage_dependencies_and_imports_in_isolation(monkeypatch):
    from pathlib import Path
    import os
    import sys
    from mlops.scripts import artifact_release as release
    real_run = release.subprocess.run
    calls = []

    def inspect_stage(command, *, cwd, check):
        stage = Path(cwd)
        assert (stage/'mlops/scripts/collocation_lineage.py').is_file()
        assert (stage/'mlops/data/real_collocation_hourly.csv').is_file()
        environment = os.environ.copy()
        environment.pop('PYTHONPATH', None)
        code = ("import runpy,sys;sys.path=[p for p in sys.path if p];"
                "runpy.run_path(sys.argv[1],run_name='aq_import_probe');"
                "import mlops.scripts.collocation_lineage")
        result = real_run([sys.executable, '-c', code, command[-1]], cwd=cwd,
                          env=environment, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        calls.append('isolated stage imports')

    monkeypatch.setattr(release.subprocess, 'run', inspect_stage)
    monkeypatch.setattr(release, 'publish_lite_release', lambda *args: {'staged': True})
    assert release.train_staged_lite() == {'staged': True}
    assert calls == ['isolated stage imports']
