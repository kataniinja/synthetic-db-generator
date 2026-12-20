from generator import ROOT, SOURCE, generate, metrics, read_source, save_csv, shuffled


def series(source):
    base = metrics(source)
    keys = [k for k in base if k.startswith('r ·')]
    means = [k for k in base if k.endswith('среднее')]
    query = 'От 10 км и 50 мин, %'
    for n in (500, 2000, 10000):
        for seed in range(1, 21):
            rows = generate(source, n, seed)
            test = metrics(rows)
            control = metrics(shuffled(rows, seed))
            diff_r = max(abs(test[k] - base[k]) for k in keys)
            diff_mean = max(abs(test[k] / base[k] - 1) * 100 for k in means)
            yield n, seed, diff_r, diff_mean, test[query], control[query]



HEADER = ['n', 'seed', 'max_r_error', 'max_mean_error_pct', 'synthetic_pct', 'control_pct']


def experiment():
    rows = list(series(read_source(SOURCE)))
    (ROOT / 'runs').mkdir(exist_ok=True)
    save_csv(ROOT / 'runs' / 'series.csv', HEADER, rows)
    summary = []
    for n in (500, 2000, 10000):
        group = [r for r in rows if r[0] == n]
        passed = sum(r[2] < 0.05 and r[3] < 3 for r in group)
        summary.append((n, max(r[2] for r in group), max(r[3] for r in group), f'{passed} из 20'))
    return summary


if __name__ == '__main__':
    print(experiment())
