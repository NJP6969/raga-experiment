"""Figures for the report. Usage: python figures.py RESULTS_DIR EXPLORATORY_DIR DATA_DIR OUT_DIR [STIMULUS_DIR]

RESULTS_DIR      analyze.py output (clean_digit_level.csv)
EXPLORATORY_DIR  exploratory.py output (block_level.csv, person_style_advantage.csv)
DATA_DIR         frozen raw files (for the 'how Indian' ratings)
STIMULUS_DIR     tools/measure_stimuli.py output (optional; adds the stimulus-profile figure)
"""
import os, sys, glob
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

res, expl, data, out = sys.argv[1:5]
stim = sys.argv[5] if len(sys.argv) > 5 else None
os.makedirs(out, exist_ok=True)
IND, WES, QUI = "#2f5d50", "#8a6d3b", "#777777"
LAB = {"A": "Indian\nslow", "B": "Indian\nfast", "C": "Western\nslow", "D": "Western\nfast", "E": "Quiet"}
COL = {"A": IND, "B": IND, "C": WES, "D": WES, "E": QUI}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150})

dig = pd.read_csv(os.path.join(res, "clean_digit_level.csv"), dtype={"participant": str})
n = dig["session_id"].nunique()

# 1. recall by condition, 95% CI over participants, one dot per person
per = dig.groupby(["session_id", "condition"])["correct"].mean().unstack()
fig, ax = plt.subplots(figsize=(6.4, 4))
for i, c in enumerate("ABCDE"):
    v = per[c].dropna(); m = v.mean(); ci = 1.96 * v.std() / np.sqrt(len(v))
    ax.scatter(np.random.default_rng(1).normal(i, 0.06, len(v)), v, s=9, color=COL[c], alpha=0.35, linewidths=0)
    ax.errorbar(i, m, yerr=ci, color="black", capsize=4, marker="o", markersize=5, lw=1.4)
ax.set_xticks(range(5)); ax.set_xticklabels([LAB[c] for c in "ABCDE"])
ax.set_ylabel("Digits recalled in the right position"); ax.set_ylim(0, 1.02)
ax.set_title(f"Recall by condition (mean and 95% CI; dots = people, n = {n})", fontsize=10)
fig.tight_layout(); fig.savefig(os.path.join(out, "fig1_recall_by_condition.png")); plt.close(fig)

# 2. familiarity vs Indian advantage, one dot per person
adv = pd.read_csv(os.path.join(expl, "person_style_advantage.csv")).dropna(subset=["adv"])   # people with both styles
rng = np.random.default_rng(2)
fig, ax = plt.subplots(figsize=(6.2, 4))
ax.axhline(0, color="#999", lw=0.8)
ax.scatter(adv["famC"] + rng.normal(0, 0.06, len(adv)), 100 * adv["adv"], s=28, color=IND, alpha=0.7, linewidths=0)
g = adv.groupby("famC")["adv"].mean() * 100
ax.plot(g.index, g.values, color="black", marker="_", markersize=22, lw=0, mew=2)
for k, v in adv.groupby("famC").size().items():
    ax.annotate(f"n={v}", (k, ax.get_ylim()[0] + 1), ha="center", fontsize=8, color="#555")
ax.set_xticks([1, 2, 3, 4, 5]); ax.set_xticklabels(["1\nnot at all", "2", "3", "4", "5\nvery"])
ax.set_xlabel("Familiarity with Carnatic music"); ax.set_ylabel("Indian minus Western recall (percentage points)")
ax.set_title(f"Is the Indian advantage larger for people who know Carnatic music?\n(dots = people with both styles, n = {len(adv)}; lines = group means)", fontsize=10)
fig.tight_layout(); fig.savefig(os.path.join(out, "fig2_familiarity_vs_advantage.png")); plt.close(fig)

# 3. serial position curves, music vs quiet
spc = dig.assign(grp=np.where(dig["style"] == "quiet", "Quiet", np.where(dig["style"] == "raga", "Indian", "Western")))
t = spc.groupby(["grp", "serial_position"])["correct"].mean().unstack(0)
fig, ax = plt.subplots(figsize=(6, 3.8))
for g, c in (("Quiet", QUI), ("Indian", IND), ("Western", WES)):
    ax.plot(t.index, t[g], marker="o", color=c, label=g, lw=1.6)
ax.set_xlabel("Serial position"); ax.set_ylabel("Proportion correct"); ax.set_ylim(0, 1)
ax.set_title("Serial position curves", fontsize=10); ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(os.path.join(out, "fig3_serial_position.png")); plt.close(fig)

# 4. alertness and mood by condition
blk = pd.read_csv(os.path.join(expl, "block_level.csv"))
fig, axs = plt.subplots(1, 2, figsize=(8, 3.6), sharey=True)
for ax, k in zip(axs, ("alertness", "mood")):
    for i, c in enumerate("ABCDE"):
        v = blk.loc[blk["condition"] == c, k].dropna()
        ax.errorbar(i, v.mean(), yerr=1.96 * v.std() / np.sqrt(len(v)), color=COL[c], marker="o", capsize=4)
    ax.set_xticks(range(5)); ax.set_xticklabels([LAB[c] for c in "ABCDE"], fontsize=8); ax.set_title(k.capitalize(), fontsize=10)
axs[0].set_ylabel("Rating (1-5)"); axs[0].set_ylim(1, 5)
fig.suptitle("Alertness and mood by condition (mean and 95% CI)", fontsize=10); fig.tight_layout()
fig.savefig(os.path.join(out, "fig4_alertness_mood.png")); plt.close(fig)

# 5. manipulation check
files = glob.glob(os.path.join(data, "*_trials.csv"))
rows = []
for f in files:
    t = pd.read_csv(f, dtype=str)
    if t["session_id"].iloc[0] not in set(dig["session_id"]): continue
    r = t[(t.task == "rating") & (t.stimulus == "indian") & (t.block_position.astype(int) > 0)]
    rows.append(r.assign(response=r.response.astype(float)))
rt = pd.concat(rows)
fig, ax = plt.subplots(figsize=(5, 3.6))
ct = rt.groupby(["style", "response"]).size().unstack(0).reindex(range(1, 6), fill_value=0)
ct = ct / ct.sum()
x = np.arange(1, 6)
ax.bar(x - 0.18, ct["raga"], 0.36, color=IND, label="Indian (veena)"); ax.bar(x + 0.18, ct["western"], 0.36, color=WES, label="Western (guitars)")
ax.set_xlabel("'How Indian did the music sound?'  (1 = not at all, 5 = very)"); ax.set_ylabel("Share of ratings")
ax.set_title("Manipulation check", fontsize=10); ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(os.path.join(out, "fig5_manipulation_check.png")); plt.close(fig)

# 6. stimulus profile
if stim and os.path.exists(os.path.join(stim, "stimulus_measures.csv")):
    M = pd.read_csv(os.path.join(stim, "stimulus_measures.csv")).set_index("stimulus")
    P = np.load(os.path.join(stim, "stimulus_pitch.npz"))
    fig = plt.figure(figsize=(10.5, 7))
    ax1 = fig.add_subplot(2, 2, 1); ax2 = fig.add_subplot(2, 2, 2, sharey=ax1)
    for ax, k, name, col in ((ax1, "A", "Indian (veena), 60 BPM", IND), (ax2, "C", "Western (guitars), 60 BPM", WES)):
        t = P[k + "_t"]; f0 = P[k + "_f0"]; m = (t >= 20) & (t <= 32)
        ax.plot(t[m], 1200 * np.log2(f0[m] / 440.0) / 100, color=col, lw=1.2)
        ax.set_title(name, fontsize=10); ax.set_xlabel("Time in the piece (s)")
    ax1.set_ylabel("Pitch of the dominant line\n(semitones from A4)")
    fig.text(0.5, 0.955, "12 seconds of pitch track: glides vs separate notes", ha="center", fontsize=10)
    names = {"A": "Indian\nslow", "B": "Indian\nfast", "C": "Western\nslow", "D": "Western\nfast"}
    cols = [COL[c] for c in "ABCD"]
    panels = [("glide_share", "Share of the melody that glides"), ("onsets_per_beat", "Note onsets per beat"),
              ("rms_db_sd", "Loudness variation (dB, SD)"), ("polyphony_mean", "Pitch classes sounding at once")]
    for i, (key, title) in enumerate(panels):
        ax = fig.add_subplot(2, 4, 5 + i)
        ax.bar(range(4), [M.loc[c, key] for c in "ABCD"], color=cols)
        ax.set_xticks(range(4)); ax.set_xticklabels([names[c] for c in "ABCD"], fontsize=7); ax.set_title(title, fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.94)); fig.savefig(os.path.join(out, "fig6_stimulus_profile.png")); plt.close(fig)
print("figures written to", out)
