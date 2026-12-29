"""Resample paired days within each week, preserving the comparison."""
import csv
import numpy as np
import matplotlib.pyplot as plt
from formats import CODECS

with open('daily.csv') as f:
    data = list(csv.DictReader(f))
rng = np.random.default_rng(42)
idx = np.hstack([rng.integers(0,7,(10000,7)),rng.integers(7,14,(10000,7))])
sizes = (1,5,15,60)
fig, axes = plt.subplots(1,2,figsize=(11,5),layout='constrained')
with open('summary.csv','w') as f:
    out = csv.writer(f)
    out.writerow('batch codec bytes cpu_us_per_row savings_vs_json_zlib_pct low95 high95'.split())
    for codec in CODECS:
        traffic, cost = [], []
        for batch in sizes:
            def series(name, field):
                rows = sorted((r for r in data if r['codec']==name and int(r['batch'])==batch),
                              key=lambda r:int(r['day']))
                assert [int(r['day']) for r in rows] == list(range(14))
                return np.array([float(r[field]) for r in rows])
            a = series(codec,'bytes')
            b = series('json-zlib','bytes')
            cpu = series(codec,'cpu_us_per_row').mean()
            draws = 100*(1-a[idx].sum(1)/b[idx].sum(1))
            out.writerow([batch,codec,int(a.sum()),round(cpu,3),
                          round(100*(1-a.sum()/b.sum()),3),*np.percentile(draws,[2.5,97.5]).round(3)])
            traffic.append(a.sum()/20160)
            cost.append(cpu)
        if codec in ['json-zlib','fixed','delta','delta-zlib','delta-zstd']:
            for ax, values in zip(axes,[traffic,cost]):
                ax.plot(range(4), values, 'o-',label=codec)
for ax, label in zip(axes,['Application bytes per record','Process CPU per record (µs)']):
    ax.set_xticks(range(4), sizes)
    ax.set_xlabel('Records per frame')
    ax.set_title(label,loc='left',weight='bold')
    ax.grid(axis='y',alpha=.25)
    ax.spines[['right','top']].set_visible(False)
axes[0].legend(frameon=False)
fig.savefig('tradeoffs.png',dpi=170)
