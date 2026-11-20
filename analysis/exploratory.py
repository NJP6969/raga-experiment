"""Exploratory analyses tied to the course material (all labelled exploratory, all reported).

Usage:
    python exploratory.py DATA_DIR CLEAN_DIGIT_CSV [--out results_exploratory]

CLEAN_DIGIT_CSV is clean_digit_level.csv written by analyze.py, so the sample (exclusions) is
exactly the registered one. Ratings, Hindustani familiarity and training years come from the raw
files in DATA_DIR. Nothing here was registered; every test is reported whatever it shows, with no
correction across tests, so read the p values as descriptive.

  E1  Alertness and mood by condition (class: speed creates excitement; raga is not a fixed emotion)
  E2  Do alertness/mood account for the music effect on recall?
  E3  Familiarity: Carnatic vs Hindustani; does familiarity change the cost of music? (class: effects
      are subjective, liking and familiarity)
  E4  Formal training (class: music and concentration is hard for musicians)
  E5  Do more familiar listeners separate the two styles more sharply on 'how Indian'?
  E6  Fatigue / practice: recall across blocks and across lists within a block
  E7  Serial position: is the music cost larger early or late in the list?
  E8  Phone vs computer
  E9  Equivalence bounds for the style and tempo effects (what size of effect can be ruled out)
"""
import argparse, os
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats
import analyze

lines = []
def log(s=""):
    print(s); lines.append(str(s))


def gee(formula, data, title, keys=None):
    m = smf.gee(formula, groups="session_id", data=data, family=sm.families.Binomial(),
                cov_struct=sm.cov_struct.Exchangeable()).fit()
    ci = m.conf_int()
    tab = pd.DataFrame({"OR": np.exp(m.params), "2.5%": np.exp(ci[0]), "97.5%": np.exp(ci[1]), "p": m.pvalues})
    log(f"\n--- {title} ---\n{formula}   (digits = {len(data)}, participants = {data['session_id'].nunique()})")
    log((tab.loc[keys] if keys else tab).round(3).to_string())
    return m


def lmm(formula, data, title):
    m = smf.mixedlm(formula, data, groups=data["session_id"]).fit()
    log(f"\n--- {title} ---\n{formula}   (observations = {len(data)}, participants = {data['session_id'].nunique()})")
    t = m.summary().tables[1]
    log(t.to_string())
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir"); ap.add_argument("clean_csv"); ap.add_argument("--out", default="results_exploratory")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    dig = pd.read_csv(a.clean_csv, dtype={"participant": str, "session_id": str})
    sess = set(dig["session_id"])
    raw = analyze.load(analyze.select_files(a.data_dir, lambda s: None))
    raw = raw[raw["session_id"].isin(sess)].copy()
    meta = raw.drop_duplicates("session_id").set_index("session_id")[["fam_hindustani", "training_years", "device"]].astype(
        {"fam_hindustani": float, "training_years": float})
    dig["famH"] = dig["session_id"].map(meta["fam_hindustani"])
    dig["train"] = dig["session_id"].map(meta["training_years"])
    dig["style_c"] = dig["style"].map({"raga": 0.5, "western": -0.5, "quiet": 0.0})
    dig["tempo_c"] = dig["tempo"].map({"fast": 0.5, "slow": -0.5, "none": 0.0})
    dig["music"] = (dig["style"] != "quiet").astype(int)
    dig["pos_c"] = dig["block_position"] - 3
    sid = dig.drop_duplicates("session_id").set_index("session_id")
    def z(s):
        sd = s.std(ddof=0); return (s - s.mean()) / (sd if sd > 0 else 1)
    dig["famC_z"] = dig["session_id"].map(z(sid["fam_carnatic"].astype(float)))
    dig["famH_z"] = dig["session_id"].map(z(sid["famH"].astype(float)))
    dig["train_z"] = dig["session_id"].map(z(np.log1p(sid["train"])))
    music = dig[dig["music"] == 1]
    log(f"Sample: {len(sess)} participants, {len(dig)} digits (the registered sample).")

    # block-level ratings
    r = raw[raw["task"] == "rating"].copy()
    r["response"] = r["response"].astype(float)
    r["block_position"] = r["block_position"].astype(int)
    wide = r.pivot_table(index=["session_id", "block_position"], columns="stimulus", values="response", aggfunc="first").reset_index()
    bl = wide[wide["block_position"] == 0].set_index("session_id")[["alertness", "mood"]].add_prefix("base_")
    wide = wide[wide["block_position"] > 0]
    blk = dig.groupby(["session_id", "block_position", "condition", "style", "tempo"], as_index=False)["correct"].mean()
    blk = blk.merge(wide, on=["session_id", "block_position"], how="left").join(bl, on="session_id")
    blk["style_c"] = blk["style"].map({"raga": 0.5, "western": -0.5, "quiet": 0.0})
    blk["tempo_c"] = blk["tempo"].map({"fast": 0.5, "slow": -0.5, "none": 0.0})
    blk["music"] = (blk["style"] != "quiet").astype(int)
    blk["pos_c"] = blk["block_position"] - 3
    for k in ("alertness", "mood"):
        blk[k + "_chg"] = blk[k] - blk["base_" + k]

    # ---------------- E1
    log("\n=============== E1: alertness and mood by condition (exploratory) ===============")
    log("Mean rating (1-5) by condition:")
    log(blk.groupby("condition")[["alertness", "mood"]].mean().round(2).to_string())
    for k in ("alertness", "mood"):
        m = blk[blk["music"] == 1].dropna(subset=[k])
        lmm(f"{k} ~ style_c * tempo_c + pos_c", m, f"E1 {k}: style x tempo (music blocks)")
        m = blk.dropna(subset=[k])
        lmm(f"{k} ~ music + pos_c", m, f"E1 {k}: music vs quiet")

    # ---------------- E2
    log("\n=============== E2: do alertness / mood account for the music cost? (exploratory) ===============")
    d2 = dig.merge(blk[["session_id", "block_position", "alertness", "mood"]], on=["session_id", "block_position"], how="left")
    d2 = d2.dropna(subset=["alertness", "mood"]).copy()
    for k in ("alertness", "mood"):
        d2[k + "_w"] = d2[k] - d2.groupby("session_id")[k].transform("mean")
    m0 = gee("correct ~ music + pos_c", d2, "E2 baseline (same rows)", ["music"])
    m1 = gee("correct ~ music + pos_c + alertness_w + mood_w", d2, "E2 adding within-person alertness and mood", ["music", "alertness_w", "mood_w"])
    log(f"\nMusic log-odds: {m0.params['music']:.3f} -> {m1.params['music']:.3f} after adding alertness and mood "
        f"({100 * (1 - m1.params['music'] / m0.params['music']):.0f}% change).")

    # ---------------- E3
    log("\n=============== E3: familiarity, Carnatic vs Hindustani (exploratory) ===============")
    log(f"Carnatic familiarity counts: {sid['fam_carnatic'].astype(int).value_counts().sort_index().to_dict()}")
    log(f"Hindustani familiarity counts: {sid['famH'].astype(int).value_counts().sort_index().to_dict()}")
    log(f"Correlation Carnatic vs Hindustani familiarity (Spearman): {stats.spearmanr(sid['fam_carnatic'].astype(float), sid['famH'])[0]:.2f}")
    gee("correct ~ style_c * famC_z + tempo_c + pos_c", music, "E3a registered H4 model (Carnatic)", ["style_c", "style_c:famC_z"])
    gee("correct ~ style_c * famH_z + tempo_c + pos_c", music, "E3b same with Hindustani familiarity", ["style_c", "style_c:famH_z"])
    gee("correct ~ style_c * famC_z + style_c * famH_z + tempo_c + pos_c", music, "E3c both familiarities together", ["style_c:famC_z", "style_c:famH_z"])
    gee("correct ~ music * famC_z + pos_c", dig, "E3d does Carnatic familiarity change the cost of music (music vs quiet)?", ["music", "famC_z", "music:famC_z"])
    gee("correct ~ tempo_c * famC_z + style_c + pos_c", music, "E3e does Carnatic familiarity change the tempo effect?", ["tempo_c", "tempo_c:famC_z"])
    per = music.groupby(["session_id", "style"])["correct"].mean().unstack()
    per["adv"] = per["raga"] - per["western"]
    per["famC"] = sid["fam_carnatic"].astype(int)
    log("\nIndian-minus-Western recall by Carnatic familiarity (one row per level):")
    log(per.groupby("famC")["adv"].agg(["mean", "std", "count"]).round(3).to_string())
    per.reset_index().to_csv(os.path.join(a.out, "person_style_advantage.csv"), index=False)

    # ---------------- E4
    log("\n=============== E4: formal training (exploratory, descriptive: very few trained people) ===============")
    log(f"Years of training: {sid['train'].astype(int).value_counts().sort_index().to_dict()}  (n with training > 0: {(sid['train'] > 0).sum()})")
    gee("correct ~ music * train_z + pos_c", dig, "E4 music cost by (log) years of training", ["music", "train_z", "music:train_z"])
    trained = dig.assign(trained=(dig["session_id"].map(sid["train"]) > 0).astype(int))
    log("\nRecall by condition, trained vs not (proportion correct):")
    log(trained.groupby(["trained", "condition"])["correct"].mean().unstack().round(3).to_string())

    # ---------------- E5
    log("\n=============== E5: do familiar listeners separate the styles more sharply? (exploratory) ===============")
    rr = r[(r["stimulus"] == "indian") & (r["block_position"] > 0)].copy()
    rr["style"] = rr["style"].map({"raga": "raga", "western": "western"})
    ind = rr.groupby(["session_id", "style"])["response"].mean().unstack().dropna()
    ind["sep"] = ind["raga"] - ind["western"]
    ind["famC"] = sid["fam_carnatic"].reindex(ind.index).astype(float)
    ind["famH"] = sid["famH"].reindex(ind.index)
    rho, p = stats.spearmanr(ind["famC"], ind["sep"])
    log(f"Rating separation (Indian minus Western 'how Indian') vs Carnatic familiarity: Spearman rho = {rho:.2f}, p = {p:.3f} (n = {len(ind)})")
    log(ind.groupby("famC")["sep"].agg(["mean", "count"]).round(2).to_string())
    log(f"People who rated the Western style as Indian as or more than the Indian style: {(ind['sep'] <= 0).sum()} of {len(ind)}")

    # ---------------- E6
    log("\n=============== E6: fatigue and practice (exploratory) ===============")
    log("Mean recall by block position (all conditions, counterbalanced across positions):")
    log(dig.groupby("block_position")["correct"].mean().round(3).to_string())
    lst = dig.groupby(["session_id", "block_position", "list"])["correct"].mean().reset_index()
    log("\nMean recall by list number within a block:")
    log(lst.groupby("list")["correct"].mean().round(3).to_string())
    m = smf.gee("correct ~ pos_c", groups="session_id", data=dig, family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
    log(f"Block-position slope (log-odds per block): {m.params['pos_c']:.3f}, p = {m.pvalues['pos_c']:.3f}")
    d6 = dig.assign(list_c=dig["list"] - 4.5)
    m = smf.gee("correct ~ list_c", groups="session_id", data=d6, family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
    log(f"List-number slope within a block (log-odds per list): {m.params['list_c']:.3f}, p = {m.pvalues['list_c']:.3f}")

    # ---------------- E7
    log("\n=============== E7: serial position (exploratory) ===============")
    d7 = dig.copy()
    d7["region"] = pd.cut(d7["serial_position"], [0, 3, 6, 9], labels=["early(1-3)", "middle(4-6)", "late(7-9)"])
    log("Recall by region and music/quiet:")
    log(d7.groupby(["region", "music"], observed=True)["correct"].mean().unstack().round(3).assign(cost=lambda x: x[0] - x[1]).to_string())
    d7["late"] = (d7["serial_position"] >= 7).astype(int); d7["early"] = (d7["serial_position"] <= 3).astype(int)
    gee("correct ~ music * late + pos_c", d7[d7["serial_position"] != 5], "E7 is the music cost bigger for late than for early positions?", ["music", "late", "music:late"])

    # ---------------- E8
    log("\n=============== E8: phone vs computer (exploratory) ===============")
    log(sid["device"].value_counts().to_dict())
    gee("correct ~ music * C(device) + pos_c", dig, "E8 music cost by device", None)

    # ---------------- E9
    log("\n=============== E9: what size of effect can be ruled out? (exploratory) ===============")
    m = smf.gee("correct ~ style_c * tempo_c + pos_c", groups="session_id", data=music, family=sm.families.Binomial(),
                cov_struct=sm.cov_struct.Exchangeable()).fit()
    for k, lab in (("style_c", "style (Indian vs Western)"), ("tempo_c", "tempo (fast vs slow)")):
        b, se = m.params[k], m.bse[k]
        lo90, hi90 = np.exp(b - 1.645 * se), np.exp(b + 1.645 * se)
        lo95, hi95 = np.exp(b - 1.96 * se), np.exp(b + 1.96 * se)
        bound = max(abs(np.log(lo90)), abs(np.log(hi90)))
        log(f"{lab}: OR {np.exp(b):.2f}, 95% CI {lo95:.2f}-{hi95:.2f}, 90% CI {lo90:.2f}-{hi90:.2f}. "
            f"Equivalence (TOST, alpha .05) holds for any bound wider than OR {np.exp(bound):.2f}, i.e. effects beyond {np.exp(bound):.2f}x "
            f"(or {1 / np.exp(bound):.2f}x) in the odds of recall can be rejected.")
        p0 = float(np.exp(b))
    pr = dig.groupby("session_id")["correct"].mean().mean()
    log(f"For scale: mean recall is {pr:.2f}; an odds ratio of 1.25 at this level is about {100 * (1.25 * pr / (1 - pr) / (1 + 1.25 * pr / (1 - pr)) - pr):.1f} percentage points.")

    open(os.path.join(a.out, "exploratory_summary.txt"), "w", encoding="utf8").write("\n".join(lines) + "\n")
    blk.to_csv(os.path.join(a.out, "block_level.csv"), index=False)
    log(f"\nWrote {a.out}/exploratory_summary.txt")


if __name__ == "__main__":
    main()
