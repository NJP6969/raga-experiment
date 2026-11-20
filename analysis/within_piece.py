"""Exploratory within-piece analysis: does what the music is doing while the digits are shown predict recall?

Usage:
    python within_piece.py DATA_DIR CLEAN_DIGIT_CSV STIMULUS_DIR [--out OUT_DIR]

For each music list, the time of the list's first digit is rebuilt from the log (response time minus the
time taken to respond minus the 9.7 s presentation), and the start of the music is taken to be 32.5 s
before the first list of the block (30 s lead-in plus the 2.5 s 'Numbers' cue). The music loops, so the
position in the piece is the elapsed time modulo the track length. The per-second features of that
stretch (STIMULUS_DIR/stimulus_seconds.csv, from tools/measure_stimuli.py) are averaged over the 9 s the
digits were on screen.

Timing check: list-to-list gaps reconstruct to 0.43 s (median) against 0.40 s expected, 98% within 0.25 s,
so positions are good to about half a second; the music's own start latency is not measured.

Limits worth stating with any result: everyone hears the block from second 0, so a given list number
falls in nearly the same stretch of music for everyone (only response speed spreads them), and there
are about 8 stretches per piece. The list number (practice, fatigue) is therefore controlled for, and
the feature is standardised within each piece. Exploratory; seven features, Holm correction reported.
"""
import argparse, os
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
import analyze

DUR = {"A": 363.44, "B": 217.29, "C": 468.14, "D": 280.11}
FEATS = ["onsets", "perc_onsets", "rms_db", "glide", "offgrid", "centroid", "polyphony"]
NAMES = {"onsets": "note onsets per second", "perc_onsets": "percussive onsets per second", "rms_db": "loudness (dB)",
         "glide": "share of the melody gliding", "offgrid": "share of pitch off the semitone grid",
         "centroid": "spectral centroid (brightness)", "polyphony": "pitch classes sounding at once"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir"); ap.add_argument("clean_csv"); ap.add_argument("stim_dir"); ap.add_argument("--out", default="results_within")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    dig = pd.read_csv(a.clean_csv, dtype={"participant": str, "session_id": str})
    dig = dig[dig["style"] != "quiet"].copy()
    raw = analyze.load(analyze.select_files(a.data_dir, lambda s: None))
    r = raw[(raw["task"] == "recall") & raw["session_id"].isin(dig["session_id"].unique()) & raw["condition"].isin(list(DUR))].copy()
    r["ts"] = pd.to_datetime(r["timestamp"], utc=True); r["rt"] = r["rt_ms"].astype(float) / 1000
    r["block_position"] = r["block_position"].astype(int); r["list"] = r["trial"].astype(int)
    r["start"] = r["ts"] - pd.to_timedelta(r["rt"] + 9.7, unit="s")
    first = r[r["list"] == 1].set_index(["session_id", "block_position"])["start"]
    r = r.join((first - pd.Timedelta(seconds=32.5)).rename("music_start"), on=["session_id", "block_position"])
    r["pos"] = ((r["start"] - r["music_start"]).dt.total_seconds())
    r["dur"] = r["condition"].map(DUR)
    r["pos"] = r["pos"] % r["dur"]
    sec = pd.read_csv(os.path.join(a.stim_dir, "stimulus_seconds.csv"))
    sec = sec.set_index(["stimulus", "second"]).sort_index()
    z = sec.groupby(level=0).transform(lambda s: (s - s.mean()) / s.std(ddof=0))
    rows = []
    for x in r.itertuples():
        s0 = int(np.floor(x.pos + 0.7)); idx = [(x.condition, (s0 + i) % int(DUR[x.condition])) for i in range(9)]
        feat = z.loc[idx, FEATS].mean()
        raw_f = sec.loc[idx, FEATS].mean()
        rows.append({"session_id": x.session_id, "block_position": x.block_position, "list": x.list, "condition": x.condition,
                     "pos": x.pos, **{f: feat[f] for f in FEATS}, **{f + "_raw": raw_f[f] for f in FEATS}})
    W = pd.DataFrame(rows)
    W.to_csv(os.path.join(a.out, "list_windows.csv"), index=False)
    d = dig.merge(W, left_on=["session_id", "block_position", "list"], right_on=["session_id", "block_position", "list"], how="inner", suffixes=("", "_w"))
    d["list_c"] = d["list"] - 4.5
    d["style_c"] = d["style"].map({"raga": 0.5, "western": -0.5})
    lines = []
    def log(s=""):
        print(s); lines.append(str(s))
    log(f"Music lists: {W[['session_id','block_position','list']].drop_duplicates().shape[0]}, participants: {d['session_id'].nunique()}")
    sd_pos = W.groupby(["condition", "list"])["pos"].std().unstack(0).round(1)
    log("\nSpread of the list's position in the piece across people (SD, seconds), by list number:\n" + sd_pos.to_string())
    log("\nWindow features by list number (z within piece), averaged over people:")
    log(W.groupby("list")[FEATS].mean().round(2).to_string())
    log("\nCorrelation of each feature with list number (across list-windows):")
    log(W[FEATS].apply(lambda c: np.corrcoef(c, W["list"])[0, 1]).round(2).to_string())
    out = []
    for f in FEATS:
        m = smf.gee(f"correct ~ {f} + list_c + C(condition)", groups="session_id", data=d, family=sm.families.Binomial(),
                    cov_struct=sm.cov_struct.Exchangeable()).fit()
        m2 = smf.gee(f"correct ~ {f} * style_c + list_c + C(condition)", groups="session_id", data=d, family=sm.families.Binomial(),
                     cov_struct=sm.cov_struct.Exchangeable()).fit()
        ci = np.exp(m.conf_int().loc[f])
        out.append({"feature": NAMES[f], "OR per 1 SD": np.exp(m.params[f]), "2.5%": ci[0], "97.5%": ci[1], "p": m.pvalues[f],
                    "p (feature x style)": m2.pvalues[f + ":style_c"]})
    T = pd.DataFrame(out)
    order = T["p"].argsort().to_numpy(); m_ = len(T)
    holm = np.empty(m_); run = 0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m_ - rank) * T["p"].iloc[i])); holm[i] = run
    T["p (Holm, 7 tests)"] = holm
    log("\nRecall vs what the music was doing during the digits (odds ratio per 1 SD more of the feature, within a piece;\n"
        "controls: list number, condition; GEE clustered by participant). Exploratory.")
    log(T.round(3).to_string(index=False))
    T.to_csv(os.path.join(a.out, "within_piece_models.csv"), index=False)
    open(os.path.join(a.out, "within_piece_summary.txt"), "w", encoding="utf8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
