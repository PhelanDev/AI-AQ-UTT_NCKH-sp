"""Separate gridded context from measured sensor training inputs.

The import command accepts measured six-channel CSVs and a supplier manifest.
It verifies structure, device identities, station-series quality and time folds
before replacing either the accepted CSV or its hash-bound manifest. A supplier
declaration is recorded as a declaration, not independently certified provenance.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile


def _hourly(payload, keys):
    if not isinstance(payload, dict):
        raise ValueError('Hourly response must be an object')
    data = payload.get('hourly', {})
    if not isinstance(data, dict):
        raise ValueError('Missing hourly response object')
    times = data.get('time')
    if (not isinstance(times, list) or not times or any(not isinstance(t, str) for t in times)
            or len(set(times)) != len(times)):
        raise ValueError('Missing or duplicate hourly timestamps')
    try:
        for stamp in times:
            datetime.fromisoformat(stamp)
    except ValueError as exc:
        raise ValueError('Invalid hourly timestamp') from exc
    for key in keys:
        values = data.get(key)
        if not isinstance(values, list) or len(values) != len(times):
            raise ValueError(f'Missing or short hourly channel: {key}')
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in values):
            raise ValueError(f'Missing/nonfinite hourly value: {key}')
    return {time: {key: data[key][i] for key in keys} for i, time in enumerate(times)}


def grid_station_records(station, air_quality, weather):
    aq = _hourly(air_quality, ('pm2_5', 'pm10', 'carbon_monoxide', 'nitrogen_dioxide'))
    met = _hourly(weather, ('temperature_2m', 'relative_humidity_2m', 'wind_speed_10m',
                            'wind_direction_10m', 'surface_pressure'))
    if (set(aq) != set(met) or air_quality.get('utc_offset_seconds', 0) != weather.get('utc_offset_seconds', 0)):
        raise ValueError('AQ/weather hourly timestamps or UTC offsets do not align')
    rows = []
    for stamp in sorted(aq):
        a, w = aq[stamp], met[stamp]
        if (min(a.values()) < 0 or not 0 <= w['relative_humidity_2m'] <= 100
                or w['wind_speed_10m'] < 0 or not 0 <= w['wind_direction_10m'] <= 360
                or w['surface_pressure'] <= 0):
            raise ValueError(f'Invalid AQ/weather physical range at {stamp}')
        rows.append({'station_id': station['id'], 'station_name': station['name'],
                     'lat': station['lat'], 'lon': station['lon'], 'time': stamp,
                     'pm25': a['pm2_5'], 'pm10': a['pm10'], 'co': a['carbon_monoxide'],
                     'no2': a['nitrogen_dioxide'], 'temperature_c': w['temperature_2m'],
                     'relative_humidity': w['relative_humidity_2m'],
                     'wind_speed_mps': w['wind_speed_10m'], 'wind_direction_deg': w['wind_direction_10m'],
                     'pressure_hpa': w['surface_pressure']})
    return rows


def _publish_files(files):
    """Validate first; atomic per-file replacement with ordinary-error rollback."""
    backups, staged, replaced = {}, {}, []
    try:
        for path, content in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            backups[path] = path.read_bytes() if path.exists() else None
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                staged[path] = Path(handle.name)
                handle.write(content)
        for path, temporary in staged.items():
            os.replace(temporary, path)
            replaced.append(path)
    except BaseException:
        for path in reversed(replaced):
            if backups[path] is None:
                path.unlink(missing_ok=True)
            else:
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                    restore = Path(handle.name)
                    handle.write(backups[path])
                try:
                    os.replace(restore, path)
                finally:
                    restore.unlink(missing_ok=True)
        raise
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)


def write_grid_context(rows, target, *, station_count=8):
    target = Path(target)
    if not target.name.endswith('_grid_context.csv'):
        raise ValueError('Grid context export must end in _grid_context.csv; cannot replace measured training data')
    if type(station_count) is not int or station_count < 2:
        raise ValueError('Grid context requires at least two coordinate groups')
    groups = {}
    for row in rows:
        group = groups.setdefault(row['station_id'], {})
        if row['time'] in group:
            raise ValueError('Duplicate station/time in grid context')
        group[row['time']] = row
    if len(groups) != station_count or not groups or any(set(g) != set(next(iter(groups.values()))) for g in groups.values()):
        raise ValueError('Incomplete grid context station/time coverage')
    text = io.StringIO(newline='')
    writer = csv.DictWriter(text, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    data = text.getvalue().encode('utf-8')
    manifest = {'schema_version': 1, 'source_kind': 'open_meteo_gridded_context',
                'physical_sensor_measurements': False, 'eligible_for_station_autoencoder': False,
                'station_labels_are': 'requested coordinates; not independent measured sensor identities',
                'row_count': len(rows), 'station_count': len(groups),
                'csv_sha256': hashlib.sha256(data).hexdigest()}
    _publish_files({target: data, target.with_suffix('.manifest.json'):
                    (json.dumps(manifest, indent=2)+'\n').encode('utf-8')})
    return manifest


def import_measured_stations(source_csv, manifest_path, target):
    # Load once and validate these exact bytes, closing source/read races.
    from mlops.scripts.train_central_autoencoder import prepare_48d_multistation_dataset, require_multistation_quality
    source_csv, manifest_path, target = map(Path, (source_csv, manifest_path, target))
    if (target.suffix.lower() != '.csv' or target.resolve() in (source_csv.resolve(), manifest_path.resolve())
            or target.with_suffix('.manifest.json').resolve() in (source_csv.resolve(), manifest_path.resolve())):
        raise ValueError('Accepted dataset must be a separate .csv output')
    raw = source_csv.read_bytes()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict):
        raise ValueError('Measurement manifest must be a JSON object')
    stations = manifest.get('stations', [])
    expected = {f'STATION_{i:02}' for i in range(1, 9)}
    if (manifest.get('source_kind') != 'physical_sensor_measurements'
            or not isinstance(manifest.get('source_description'), str) or not manifest['source_description'].strip()
            or not isinstance(stations, list) or len(stations) != 8
            or any(not isinstance(s, dict) for s in stations)
            or {s.get('station_id') for s in stations} != expected):
        raise ValueError('Manifest must declare eight physical sensor stations and their source')
    devices = [s.get('device_id') for s in stations]
    if any(not isinstance(d, str) or not d.strip() for d in devices) or len(set(d.strip() for d in devices)) != 8:
        raise ValueError('Eight distinct physical device IDs are required')
    for station in stations:
        lat, lon = station.get('latitude'), station.get('longitude')
        if (isinstance(lat, bool) or isinstance(lon, bool) or not isinstance(lat, (int, float))
                or not isinstance(lon, (int, float)) or not -90 <= lat <= 90 or not -180 <= lon <= 180):
            raise ValueError('Every physical station requires finite latitude/longitude')
    # Validation uses the frozen bytes, not a second read from the supplier path.
    with tempfile.TemporaryDirectory(prefix='aq-measured-import-') as directory:
        frozen = Path(directory)/'source.csv'
        frozen.write_bytes(raw)
        frozen.with_suffix('.manifest.json').write_text(json.dumps({
            **manifest, 'csv_sha256': hashlib.sha256(raw).hexdigest(),
        }, allow_nan=False), encoding='utf-8')
        data = prepare_48d_multistation_dataset(str(frozen), allow_gas_proxies=False,
                                               return_metadata=True, holdout_fraction=.1)
    quality = data[4]['dataset_quality']
    require_multistation_quality(quality)
    accepted = {**manifest, 'schema_version': 1, 'csv_sha256': hashlib.sha256(raw).hexdigest(),
                'dataset_quality': quality, 'gas_proxies_permitted': False,
                'provenance_verification': 'supplier declaration plus CSV hash, identities and series checks; not independent field certification',
                'temporal_split': {k: v for k, v in data[4].items() if k.endswith('_count') or k.endswith('_start') or k.endswith('_end')}}
    _publish_files({target: raw, target.with_suffix('.manifest.json'):
                   (json.dumps(accepted, indent=2, ensure_ascii=False, allow_nan=False)+'\n').encode('utf-8')})
    return accepted


def read_station_manifest(csv_path, source_bytes):
    """Refuse context files and changed accepted data at the training boundary."""
    path = Path(csv_path).with_suffix('.manifest.json')
    if not path.exists():
        return None  # Legacy source is explicitly reported as unverified.
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict):
        raise ValueError('Station manifest must be a JSON object')
    if manifest.get('source_kind') != 'physical_sensor_measurements':
        raise ValueError('Gridded context is not physical measured station training data')
    if manifest.get('csv_sha256') != hashlib.sha256(source_bytes).hexdigest():
        raise ValueError('Station CSV hash changed after manifest acceptance')
    stations = manifest.get('stations', [])
    if (not isinstance(stations, list) or len(stations) != 8
            or any(not isinstance(s, dict) for s in stations)
            or {s.get('station_id') for s in stations} != {f'STATION_{i:02}' for i in range(1, 9)}):
        raise ValueError('Invalid measured station manifest identities')
    devices = [s.get('device_id') for s in stations]
    if any(not isinstance(d, str) or not d.strip() for d in devices) or len(set(d.strip() for d in devices)) != 8:
        raise ValueError('Manifest requires eight distinct device IDs')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = import_measured_stations(args.source, args.manifest, args.output)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    main()
