import argparse
import json
import numpy as np
import pandas as pd

from pathlib import Path
from itertools import product


ROOT = Path(__file__).resolve().parents[2]
SIZES = (1000, 10000, 100000, 1000000)
DATABASES = ('mongodb', 'neo4j')
EXPERIMENTS = ('E1', 'E2', 'E3', 'E4', 'E5')
CONDITIONS = ('without_index', 'with_index')
ORDERS = ('baseline_first', 'indexed_first')
FINAL_RUNS = (
    'run_1000_20261130T171413_278638Z', 'run_1000_20261130T171443_362269Z',
    'run_10000_20261130T171737_378514Z', 'run_10000_20261130T171807_488889Z',
    'run_100000_20261130T172130_709494Z', 'run_100000_20261130T172444_829149Z',
    'run_1000000_20261130T173127_088304Z', 'run_1000000_20261130T180357_629735Z',
)
KEY = ['database', 'dataset_size', 'experiment', 'query_name', 'condition']
PAIR = KEY[:-1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_runs(input_dir):
    raw, summaries, metadata = [], [], []
    seen = set()
    expected = set(product(DATABASES, EXPERIMENTS, CONDITIONS))
    for name in FINAL_RUNS:
        folder = input_dir / name
        meta = json.loads((folder / 'metadata.json').read_text(encoding='utf-8'))
        settings = meta['settings']
        size = settings['count']
        order = 'indexed_first' if settings['indexed_first'] else 'baseline_first'
        require(meta['status'] == 'complete' and settings['warmups'] == 5 and settings['repetitions'] == 30
                and settings['database'] == 'both' and settings['query'] == 'all', f'{name}: unexpected run settings')
        require((size, order) not in seen, f'{name}: duplicate run')
        seen.add((size, order))
        r = pd.read_csv(folder / 'measurements.csv')
        s = pd.read_csv(folder / 'summary.csv')
        require(len(r) == 600 and len(s) == 20, f'{name}: wrong row count')
        require(r.dataset_size.eq(size).all() and s.dataset_size.eq(size).all(), f'{name}: wrong dataset size')
        require(set(s[['database','experiment','condition']].itertuples(index=False, name=None)) == expected,
                f'{name}: unexpected configurations')
        require(not s.duplicated(KEY).any() and not r.duplicated(KEY + ['repetition']).any(), f'{name}: duplicate rows')
        require(np.isfinite(r.latency_ms).all() and (r.latency_ms > 0).all() and (r.elapsed_ns > 0).all(), f'{name}: invalid times')
        require(np.allclose(r.elapsed_ns / 1e6, r.latency_ms, rtol=0, atol=1e-8), f'{name}: incorrect units')
        for k, group in r.groupby(KEY):
            require(set(group.repetition) == set(range(1,31)), f'{name}: missing repetitions {k}')
        stats = r.groupby(KEY).agg(n=('latency_ms','size'), median=('latency_ms','median'),
                                    mean=('latency_ms','mean'), sd=('latency_ms','std'),
                                    min_count=('result_count','min'), max_count=('result_count','max')).reset_index()
        check = s.merge(stats, on=KEY, validate='one_to_one', how='outer', indicator=True)
        require(check._merge.eq('both').all() and check.n.eq(30).all(), f'{name}: raw/summary keys differ')
        for a,b in [('median_ms','median'),('mean_ms','mean'),('stdev_ms','sd')]:
            require(np.allclose(check[a],check[b]), f'{name}: summary mismatch {a}')
        require(check.result_count.eq(check.min_count).all() and check.result_count.eq(check.max_count).all(), f'{name}: result counts differ')
        plans = folder / 'plans'
        require(len(list(plans.glob('*.json'))) == 20, f'{name}: incorrect number of plans')
        for row in s.itertuples(index=False):
            plan = json.loads((plans / f'{row.database}_{row.experiment}_{row.condition}.json').read_text(encoding='utf-8'))
            m = plan['metrics']
            require(m['result_count'] == row.result_count and m['index_used'] == row.index_used,
                    f'{name}: plan count/index mismatch')
            require(' | '.join(m['operators']) == row.operators, f'{name}: operators mismatch')
            for field in ('docs_examined','keys_examined','db_hits','profile_server_ms'):
                value = getattr(row, field)
                require((pd.isna(value) and m.get(field) is None) or value == m.get(field), f'{name}: plan metric mismatch {field}')
        raw.append(r.assign(run=name, order=order))
        summaries.append(s.assign(run=name, order=order))
        metadata.append(meta)
    require(seen == set(product(SIZES, ORDERS)), 'Missing size/order combinations')
    r, s = pd.concat(raw, ignore_index=True), pd.concat(summaries, ignore_index=True)
    require(r.groupby(['dataset_size','experiment']).result_count.nunique().eq(1).all(), 'Result counts differ across conditions/databases/orders')
    require(r.groupby(['experiment']).query_name.nunique().eq(1).all(), 'Inconsistent query names')
    require(all({k:m[k] for k in ('platform','python','drivers','batch_size','database_versions')} ==
                {k:metadata[0][k] for k in ('platform','python','drivers','batch_size','database_versions')} for m in metadata), 'Software configuration differs')
    return r, s, metadata


def statistics(raw, keys):
    result = raw.groupby(keys, as_index=False).agg(
        n=('latency_ms','size'), median_ms=('latency_ms','median'), mean_ms=('latency_ms','mean'),
        stdev_ms=('latency_ms','std'), min_ms=('latency_ms','min'), max_ms=('latency_ms','max'),
        q1_ms=('latency_ms',lambda s:s.quantile(.25)), q3_ms=('latency_ms',lambda s:s.quantile(.75)),
        p95_ms=('latency_ms',lambda s:s.quantile(.95)), result_count=('result_count','first'))
    result['iqr_ms'] = result.q3_ms - result.q1_ms
    return result


def speedups(stats, keys):
    a = stats[stats.condition.eq('without_index')].drop(columns='condition')
    b = stats[stats.condition.eq('with_index')].drop(columns='condition')
    p = a.merge(b, on=keys, suffixes=('_without','_with'), validate='one_to_one')
    out = p[keys].copy()
    out['result_count'] = p.result_count_without
    out['result_fraction'] = out.result_count / out.dataset_size
    out['median_without_ms'] = p.median_ms_without
    out['median_with_ms'] = p.median_ms_with
    out['speedup'] = p.median_ms_without / p.median_ms_with
    out['reduction_pct'] = 100 * (1 - 1 / out.speedup)
    return out


def internal_metrics(s):
    a = s[s.condition.eq('without_index')]
    b = s[s.condition.eq('with_index')]
    keys = PAIR + ['order','run']
    p = a.merge(b, on=keys, suffixes=('_without','_with'), validate='one_to_one')
    out = p[keys].copy()
    out['metric'] = np.where(p.database.eq('mongodb'), 'documents_examined', 'db_hits')
    for c in ('without','with'):
        out[c] = np.where(p.database.eq('mongodb'),p[f'docs_examined_{c}'],p[f'db_hits_{c}'])
        out[f'index_used_{c}'] = p[f'index_used_{c}']
        out[f'operators_{c}'] = p[f'operators_{c}']
    out['reduction_pct'] = 100 * (1 - out['with'] / out['without'])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT/'results')
    parser.add_argument('--output', type=Path, default=ROOT/'results'/'analysis')
    args = parser.parse_args()
    raw, summary, meta = load_runs(args.input)
    pooled = statistics(raw, KEY)
    by_order = statistics(raw, KEY + ['order'])
    speed = speedups(pooled, PAIR)
    order_speed = speedups(by_order, PAIR + ['order'])
    internal = internal_metrics(summary)
    args.output.mkdir(parents=True, exist_ok=True)
    tables = {'combined_results':raw,'run_summaries':summary,'statistics':pooled,'statistics_by_order':by_order,
              'speedup':speed,'speedup_by_order':order_speed,'internal_metrics':internal,
              'measured_runtime':raw.groupby(['run','dataset_size','order'],as_index=False).agg(measured_ms=('latency_ms','sum'))}
    for name, table in tables.items():
        table.to_csv(args.output/f'{name}.csv', index=False)
    report = {'runs':len(meta),'measurements':len(raw),'configurations_by_order':len(by_order),'pooled_configurations':len(pooled),
              'plans':len(summary),'index_used_in_indexed_profiles':int(summary[summary.condition.eq('with_index')].index_used.sum()),
              'unexpected_index_in_baseline_profiles':int(summary[summary.condition.eq('without_index')].index_used.sum()),
              'metadata':meta}
    (args.output/'validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'Validated {len(meta)} runs, {len(raw)} measurements, {len(summary)} plans.')
    print(speed[speed.dataset_size.eq(1000000)][['database','experiment','median_without_ms','median_with_ms','speedup']].to_string(index=False))
    print(f'Output: {args.output}')


if __name__ == '__main__':
    main()