"""Train-only diagnostic; never opens the historical test CSV or publishes."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from mlops.scripts.train_and_quantize_standard_mlp_lite import (
    StandardMLPLite, load_dataset, quantized_parameters, regression_metrics,
)

torch.set_num_threads(2)
X, C, Y, domains = load_dataset(str(ROOT / 'mlops/data/multisensor_training_set.csv'),
                              domain_tail=15000, return_domains=True)
Y, C = Y[:, 0], C[:, 0]
rng = np.random.default_rng(42)
sim, epa = np.flatnonzero(~domains), np.flatnonzero(domains)
rng.shuffle(sim)
ns, ne = round(len(sim) * .1), round(len(epa) * .1)
fit, val = np.r_[sim[ns:], epa[:-ne]], np.r_[sim[:ns], epa[-ne:]]


def predict(model, normalized, physical):
    q = quantized_parameters(model)
    h = np.maximum(normalized @ q['w1'].astype(np.float32).T * q['scale1'] + q['b1'], 0)
    h = np.maximum(h @ q['w2'].astype(np.float32).T * q['scale2'] + q['b2'], 0)
    z = (h @ q['w_out'].astype(np.float32).T * q['scale_out'] + q['b_out'])[:, 0]
    return physical[:, 0] * (.25 + .8 / (1 + np.exp(-np.clip(z, -80, 80))))


def run(transform):
    torch.manual_seed(42)
    raw = X.copy()
    if transform == 'log':
        raw[:, [0, 1, 6, 7]] = np.log1p(np.maximum(raw[:, [0, 1, 6, 7]], 0))
    lo, hi = raw[fit].min(0), raw[fit].max(0)
    normalized = np.clip((raw - lo) / np.maximum(hi - lo, 1e-6), 0, 1)
    model = StandardMLPLite()
    tx = torch.from_numpy(normalized[fit])
    pm = torch.from_numpy(X[fit, 0])
    target, ct = torch.from_numpy(Y[fit]), torch.from_numpy(C[fit])
    weights = np.zeros(len(fit), np.float32)
    cweights = np.zeros(len(fit), np.float32)
    for group in (False, True):
        mask = domains[fit] == group
        weights[mask] = .5 * len(fit) / mask.sum() / max(float(Y[fit][mask].var()), 1.)
        cweights[mask] = .5 * len(fit) / mask.sum()
    weights, cweights = torch.from_numpy(weights), torch.from_numpy(cweights)
    opt = torch.optim.AdamW(model.parameters(), lr=.002, weight_decay=1e-5)
    rng = np.random.default_rng(1042)
    best, best_epoch, records = -np.inf, 0, []
    start = time.perf_counter()
    for epoch in range(1, 101):
        model.train()
        order = rng.permutation(len(fit))
        for start_i in range(0, len(order), 512):
            ix = order[start_i:start_i + 512]
            coeff = model(tx[ix])[:, 0]
            loss = (weights[ix] * (pm[ix] * coeff - target[ix]).square()).mean()
            loss = loss + .1 * (cweights[ix] * (coeff - ct[ix]).square()).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            opt.step()
        pred = predict(model, normalized[val], X[val])
        results = {name: regression_metrics(Y[val][mask], pred[mask]) for name, mask in
                   [('simulation', ~domains[val]), ('epa', domains[val]), ('wet', X[val, 4] > 75)]}
        score = min(result['r2'] for result in results.values())
        record = dict(epoch=epoch, score=score, **results)
        records.append(record)
        if score > best:
            best, best_epoch = score, epoch
            torch.save(model.state_dict(), Path(__file__).parent / f'best-{transform}.pt')
            (Path(__file__).parent / f'best-{transform}-scaler.json').write_text(
                json.dumps({'x_min': lo.tolist(), 'x_max': hi.tolist()}), encoding='utf-8')
        if epoch == 1 or epoch % 5 == 0:
            print(transform, epoch, {key: round(result['r2'], 5) for key, result in results.items()},
                  'best', best_epoch, round(best, 5), flush=True)
        if epoch - best_epoch >= 25:
            break
    out = dict(transform=transform, best_epoch=best_epoch, best_min_r2=best,
               elapsed_seconds=time.perf_counter()-start, selection_only=True, records=records)
    (Path(__file__).parent / f'validation-{transform}.json').write_text(json.dumps(out, indent=2), encoding='utf-8')
    return out


for transform in sys.argv[1:] or ['identity', 'log']:
    run(transform)
