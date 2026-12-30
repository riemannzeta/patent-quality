"""Litigation rate by early forward citations, counting all 5-year citations vs. only
those granted before the (actual or placebo) suit date.

Usage: python src/figure.py PILOT_PARQUET OUT_PNG
"""

import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

d = pd.read_parquet(sys.argv[1])
d = d[~d.excluded]
bins = [-1, 0, 2, 5, 10, 20, np.inf]
labels = ["0", "1–2", "3–5", "6–10", "11–20", ">20"]
fig, ax = plt.subplots(figsize=(6.5, 3.6))
x = np.arange(len(labels))
for col, name, color in [("cites5", "all 5-year citations", "#444"),
                         ("cites5_pre", "pre-suit citations only", "#b5532a")]:
    r = d.groupby(pd.cut(d[col], bins, labels=labels), observed=True).litigated.mean() * 100
    ax.plot(x, r.values, "o-", color=color, lw=1.2, ms=4)
    ax.text(x[-1] + 0.15, r.values[-1], name, va="center", fontsize=9, color=color)
ax.set_xticks(x, labels, fontsize=9)
ax.set_xlabel("forward citations within 5 years of grant", fontsize=9)
ax.set_ylabel("% litigated", fontsize=9)
ax.set_xlim(-0.3, len(labels) + 1.6)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.tick_params(labelsize=9)
fig.tight_layout()
fig.savefig(sys.argv[2], dpi=160)
