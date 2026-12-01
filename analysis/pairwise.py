"""Every condition compared with every other (10 pairwise contrasts), Holm-corrected.

Usage: python analysis/pairwise.py RESULTS_DIR
RESULTS_DIR is the analyze.py output folder (clean_digit_level.csv).
Logistic GEE on each digit, exchangeable correlation within session, silence (E) as reference.
"""
import itertools, os, sys, warnings
import numpy as np, pandas as pd, statsmodels.api as sm, statsmodels.formula.api as smf

warnings.filterwarnings("ignore")
d = pd.read_csv(os.path.join(sys.argv[1], "clean_digit_level.csv"), dtype={"session_id": str})
d["pos_c"] = d.block_position - 3
lab = {"A": "Indian slow", "B": "Indian fast", "C": "Western slow", "D": "Western fast", "E": "Silence"}
m = smf.gee("correct ~ C(condition, Treatment('E')) + pos_c", groups="session_id", data=d,
            family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
names = {c: f"C(condition, Treatment('E'))[T.{c}]" for c in "ABCD"}
means = d.groupby("condition").correct.mean() * 100
rows = []
for a, b in itertools.combinations("ABCDE", 2):
    L = np.zeros(len(m.params))
    if a != "E": L[list(m.params.index).index(names[a])] += 1
    if b != "E": L[list(m.params.index).index(names[b])] -= 1
    t = m.t_test(L)
    est, se, p = (float(np.ravel(x)[0]) for x in (t.effect, t.sd, t.pvalue))
    rows.append((lab[a], lab[b], means[a] - means[b], np.exp(est),
                 np.exp(est - 1.96 * se), np.exp(est + 1.96 * se), p))
T = pd.DataFrame(rows, columns=["first", "second", "diff_points", "OR", "lo", "hi", "p"])
order = T.p.argsort().values; k = len(T); holm = np.empty(k); run = 0
for r, i in enumerate(order):
    run = max(run, min(1, (k - r) * T.p.iloc[i])); holm[i] = run
T["p_holm"] = holm
print(means.round(1).to_dict())
print(T.round(3).to_string(index=False))
