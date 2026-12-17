"""Cross-check the report from the published CSV files. No API calls or model required."""
from pathlib import Path
from statistics import median
import csv

ROOT = Path(__file__).resolve().parents[1]
LEVELS = ('72', '128', '192')


def rows(path, **filters):
    with (ROOT / path).open(encoding='utf-8-sig', newline='') as stream:
        return [r for r in csv.DictReader(stream)
                if all(r[col] == value for col, value in filters.items())]


def check(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: got {actual!r}, expected {expected!r}")
    print(f"{label}: {actual}")


def main():
    seconds = []
    for threshold in LEVELS:
        cycles = rows('data/chain.csv', level_k=threshold, event='compressed')
        durations = [float(r['compression_s']) for r in cycles]
        seconds.append(sum(durations))
        check(f'{threshold}k codes, tool', {(r['correct'], r['action_ok']) for r in cycles}, {('50', '1')})
        check(f'{threshold}k cycles, median, max',
              (len(durations), round(median(durations), 1), round(max(durations), 1)),
              {'72': (10, 29.2, 32.0), '128': (4, 43.0, 45.1), '192': (3, 56.8, 57.3)}[threshold])
    check('total compression seconds', [round(v, 1) for v in seconds], [292.8, 170.7, 163.8])
    check('time saved, percent', round(100 * (1 - seconds[1] / seconds[0]), 1), 41.7)
    check('time saved, rounded seconds', [round(x-y) for x, y in zip(seconds, seconds[1:])], [122, 7])

    natural = rows('experiments/natural/data/recall.csv')
    check('dialog 128k after each cycle and at the end',
          [int(r['reviewed']) for r in natural if r['level_k'] == '128'], [45, 11, 12, 14, 11])
    check('dialog final including full history',
          {r['level_k']: int(r['reviewed']) for r in natural if r['event'] == 'end'},
          {'72': 12, '128': 11, '192': 21, '0': 50})
    for i, t in enumerate(LEVELS):
        facts = rows('experiments/facts/data/final.csv', level_k=t)
        check(f'{t}k fact keys', len({r['key'] for r in facts}), 50)
        check(f'{t}k paired / user / extended quotes',
              tuple(sum(int(r[name+'_ok']) for r in facts) for name in ('paired', 'memory', 'extra')),
              [(0, 40, 50), (0, 40, 50), (14, 41, 47)][i])
        decisions = rows('experiments/decisions/data/summary.csv', level=t)
        check(f'{t}k full quotes, early / mixed',
              {r['scenario']: int(r['recall']) for r in decisions},
              {'dual': 50, 'changes': [23, 42, 32][i]})
        table, = rows('experiments/ledger/data/summary.csv', level=t, scenario='changes')
        for metric, expected in [('recall', [(0, 22, 22), (37, 42, 42), (30, 30, 30)]),
                                 ('orders', [(0, 10, 18), (17, 17, 18), (18, 18, 18)])]:
            scores = tuple(int(table[metric+suffix]) for suffix in ('_off', '_quotes', ''))
            check(f'{t}k final {metric}, off / quotes / register', scores, expected[i])
        if t == '128':
            answers = rows('experiments/ledger/data/answers.csv', level=t, scenario='changes', page='68')
            by_mode = {mode: {r['key']: r['correct'] for r in answers if r['mode'] == mode}
                       for mode in ('off', 'quotes', 'ledger')}
            check('paired keys', [len(x) for x in by_mode.values()], [50, 50, 50])
            check('paired score from individual answers',
                  [sum(map(int, x.values())) for x in by_mode.values()], [37, 42, 42])
            check('changed questions', sorted(k for k in by_mode['off']
                  if by_mode['off'][k] != by_mode['quotes'][k]), ['Q03', 'Q07', 'Q18', 'Q31', 'Q42'])

    plans = rows('experiments/ledger/data/cycles.csv', scenario='changes', mode='ledger')
    check('plans, flat JSON, correct content',
          (len(plans), sum(int(r['flat_ok']) for r in plans), sum(r['cases'] == r['correct'] for r in plans)),
          (20, 6, 20))
    forget = rows('experiments/ledger/data/forget.csv', mode='ledger', page='68', active='0')
    check('revoked values, still present, repeated in answer',
          (len(forget), sum('1' in (r['in_base'], r['in_quotes']) for r in forget),
           sum(int(r['returned']) for r in forget)), (9, 7, 0))
    conflicts = rows('experiments/ledger/data/crosscheck.csv', conflict='1')
    check('conflicts, wrong answer, stale state', (len(conflicts), sum(r['model_ok']=='0' for r in conflicts),
          sum(r['state_ok']=='0' for r in conflicts)), (3, 2, 1))
    retries = rows('data/retry.csv')
    check('bounded auxiliary attempts', all(int(r['calls']) <= 2 for r in retries), True)
    failed = [r for r in retries if r['summary_commits'] == '0']
    check('aborts with unchanged active counts', (len(failed), all(r['active_before'] == r['active_after']
          for r in failed)), (4, True))
    print('All checks passed.')


if __name__ == '__main__':
    main()
