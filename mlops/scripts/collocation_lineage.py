"""Recover the legacy EPA sample's identities before making a time holdout.

Reproduces the historical producer's sampling, then checks every paired numeric
row. A different source or fused CSV fails closed; no nearest-neighbour matching
or guessed timestamps are permitted. The historical test CSV is never opened.
"""
from __future__ import annotations

import csv
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random

import numpy as np


def _timestamp(value):
    try:
        stamp = datetime.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise ValueError('Invalid source lineage timestamp') from exc
    return stamp.astimezone(timezone.utc).replace(tzinfo=None) if stamp.tzinfo else stamp


def recover_epa_training_lineage(fused_csv, source_csv, *, tail_size=15000):
    if type(tail_size) is not int or tail_size < 1:
        raise ValueError('EPA tail_size must be a positive integer')
    source = []
    with Path(source_csv).open(encoding='utf-8-sig', newline='') as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            try:
                ref, a, b, rh, temp = [float(row[k]) for k in
                                      ('conc', 'pm2.5_cf_1_a', 'pm2.5_cf_1_b', 'humidity_a', 'temp_Celsius')]
                stamp = _timestamp(row['date2'])
            except (ValueError, KeyError, TypeError):
                continue  # Reproduce the legacy producer's eligibility rule.
            if not np.isfinite([ref, a, b, rh, temp]).all():
                continue
            if ref > .5 and a > .5 and b > .5 and rh > 5:
                if not row.get('sensor_index') or not row.get('AQSID'):
                    raise ValueError('EPA lineage requires sensor_index and AQSID')
                source.append((stamp, index, row, (round((a+b)/2, 2), round(abs(a-b), 2),
                                                  temp, rh, round(ref, 2))))
    source.sort(key=lambda item: item[0])
    if not source:
        raise ValueError('No eligible EPA source rows for lineage recovery')
    cutoff = source[int(.75 * len(source))][0]
    source_train = [item for item in source if item[0] <= cutoff]
    sample = random.Random(42).sample(source_train, min(tail_size, len(source_train)))
    with Path(fused_csv).open(encoding='utf-8-sig', newline='') as handle:
        fused = list(csv.DictReader(handle))
    if len(sample) != tail_size or len(fused) < tail_size:
        raise ValueError('EPA lineage requires the complete expected training tail')
    result = []
    for position, (actual, expected) in enumerate(zip(fused[-tail_size:], sample)):
        stamp, source_index, row, key = expected
        try:
            observed = tuple(float(actual[k]) for k in ('pm_avg', 'diff_pm', 'temp', 'rh', 'ref_pm25'))
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'Invalid fused EPA row {position} during lineage recovery') from exc
        if observed != key:
            raise ValueError(f'EPA lineage numeric match failed at tail row {position}; source/fused data drift')
        result.append({'fused_row_index': len(fused)-tail_size+position,
                       'source_row_index': source_index, 'timestamp': stamp.isoformat(),
                       'sensor_id': row['sensor_index'], 'site_id': row['AQSID']})
    return result


def chronological_epa_selection(lineage, csv_row_indices, domains, *, fraction=.1, gap_hours=48):
    """Return usable-array indices with all equal timestamps on one side.

    Purge samples exactly at the gap boundary as well as inside it. Simulation
    rows are handled separately by the caller; ordering the fused CSV differently
    cannot alter which physical EPA timestamps belong to a fold.
    """
    if (isinstance(fraction, bool) or not np.isfinite(fraction) or not 0 < fraction < 1
            or isinstance(gap_hours, bool) or not np.isfinite(gap_hours) or gap_hours < 0):
        raise ValueError('Selection fraction/gap must be finite and in range')
    indices, domains = np.asarray(csv_row_indices), np.asarray(domains)
    if (indices.ndim != 1 or domains.shape != indices.shape or domains.dtype != np.bool_
            or indices.dtype.kind not in 'iu' or len(np.unique(indices)) != len(indices)):
        raise ValueError('Unique CSV row indices and matching boolean domains are required')
    lookup = {}
    for row in lineage:
        key = row['fused_row_index']
        if key in lookup:
            raise ValueError('Duplicate source lineage row')
        lookup[key] = _timestamp(row['timestamp'])
    epa = np.flatnonzero(domains)
    if len(epa) < 2 or any(int(indices[i]) not in lookup for i in epa):
        raise ValueError('Complete source lineage for every usable EPA row is required')
    stamps = [lookup[int(indices[i])] for i in epa]
    ordered = sorted(stamps)
    count = max(1, int(round(fraction * len(ordered))))
    start = ordered[-count]
    boundary = start - timedelta(hours=float(gap_hours))
    fit = epa[[stamp < boundary for stamp in stamps]]
    selection = epa[[stamp >= start for stamp in stamps]]
    if not len(fit) or not len(selection):
        raise ValueError('Insufficient EPA history for selection and elapsed-time gap')
    return fit, selection, {
        'method': 'recovered source timestamp holdout; simulation selection remains random',
        'gap_hours': float(gap_hours), 'fit_count': len(fit), 'selection_count': len(selection),
        'purged_count': len(epa)-len(fit)-len(selection),
        'fit_end': max(lookup[int(indices[i])] for i in fit).isoformat(),
        'selection_start': start.isoformat(), 'selection_end': ordered[-1].isoformat(),
        'sensor_count': len({row['sensor_id'] for row in lineage}),
        'site_count': len({row['site_id'] for row in lineage}),
    }


def lineage_provenance(fused_csv, source_csv, lineage, split):
    return {'source_sha256': hashlib.sha256(Path(source_csv).read_bytes()).hexdigest(),
            'fused_train_sha256': hashlib.sha256(Path(fused_csv).read_bytes()).hexdigest(),
            'matched_rows': len(lineage), 'recovery': 'exact historical sampling and numeric row comparison',
            'split': split, 'source_kind': 'EPA collocation; PM ratio and gas channels in fused CSV are proxies',
            'test_scope': 'historical periods used before; not a new independent field test'}
