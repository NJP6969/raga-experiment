"""Deeper exploratory analyses (15 of them, in three tiers). All exploratory, all reported.

Usage: python deep.py DATA_DIR CLEAN_DIGIT_CSV STIMULUS_DIR [--out OUT_DIR] [--perm 300] [--boot 2000]

Tier 1 (mechanism and the null):  1 error types, 2 Bayes factors / multilevel H4 / permutation, 3 event-locked acoustics,
                                  4 reliability and capacity
Tier 2:                           5 cost over lists and blocks, 6 carryover, 7 response times, 8 alertness as explanation,
                                  9 rated Indian-ness, 10 class vs later, 11 ordinal ratings, 12 random slopes
Tier 3:                           13 low-effort lists, 14 power simulation, 15 baseline state
Headline p values are collected and corrected (Benjamini-Hochberg) within each tier at the end.
"""
import argparse, os, warnings
import numpy as np, pandas as pd
import statsmodels.api as sm, statsmodels.formula.api as smf
from scipy import stats
import analyze
warnings.filterwarnings("ignore")

DUR = {"A": 363.44, "B": 217.29, "C": 468.14, "D": 280.11}
FEATS = ["onsets", "perc_onsets", "rms_db", "glide", "offgrid", "centroid", "polyphony"]
L = []; P = []   # output lines; (tier, name, p)
def out(s=""): L.append(str(s))
def reg(tier, name, p): P.append((tier, name, float(p)))
def sec(t): out(f"\n{'=' * 8} {t}")
def gee(f, d, fam=None, cov=None):
    fam = fam or sm.families.Binomial()
    return smf.gee(f, groups="session_id", data=d, family=fam, cov_struct=cov or sm.cov_struct.Exchangeable()).fit()
def orci(m, k):
    ci = np.exp(m.conf_int().loc[k]); return f"{np.exp(m.params[k]):.2f} ({ci[0]:.2f}-{ci[1]:.2f}) p={m.pvalues[k]:.3f}"
def bf01(b, se, tau): # Savage-Dickey style normal approximation: H0 b=0 vs H1 b~N(0,tau^2)
    return stats.norm.pdf(b, 0, np.sqrt(se**2 + tau**2)) ** -1 * stats.norm.pdf(b, 0, se)


def errors(s, r):
    nd = [c for c in r if c != "-"]; dist = set(nd)
    ok = {d for i, d in enumerate(r) if d != "-" and s[i] == d}
    return dict(omit=r.count("-"), misplaced=len(dist - ok), repeat=len(nd) - len(dist),
                swap=sum(1 for i in range(8) if r[i] == s[i + 1] and r[i + 1] == s[i]),
                ncorrect=sum(a == b for a, b in zip(s, r)), item=len(dist))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("data_dir"); ap.add_argument("clean_csv"); ap.add_argument("stim_dir")
    ap.add_argument("--out", default="results_deep"); ap.add_argument("--perm", type=int, default=300); ap.add_argument("--boot", type=int, default=2000)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); rng = np.random.default_rng(7)

    dig = pd.read_csv(a.clean_csv, dtype={"participant": str, "session_id": str})
    dig["music"] = (dig.style != "quiet").astype(int)
    dig["style_c"] = dig.style.map({"raga": .5, "western": -.5, "quiet": 0.}); dig["tempo_c"] = dig.tempo.map({"fast": .5, "slow": -.5, "none": 0.})
    dig["pos_c"] = dig.block_position - 3; dig["list_c"] = dig["list"] - 4.5
    sid = dig.drop_duplicates("session_id").set_index("session_id")
    zs = lambda s: (s - s.mean()) / (s.std(ddof=0) if s.std(ddof=0) > 0 else 1)
    dig["famC_z"] = dig.session_id.map(zs(sid.fam_carnatic.astype(float)))
    music = dig[dig.music == 1].copy()
    raw = analyze.load(analyze.select_files(a.data_dir, lambda s: None)); raw = raw[raw.session_id.isin(sid.index)].copy()
    rec = raw[raw.task == "recall"].copy(); rec["block_position"] = rec.block_position.astype(int); rec["list"] = rec.trial.astype(int)
    keys = dig[["session_id", "block_position"]].drop_duplicates()
    rec = rec.merge(keys, on=["session_id", "block_position"]); rec["rt"] = rec.rt_ms.astype(float) / 1000
    rec["music"] = (rec.style != "quiet").astype(int); rec["style_c"] = rec.style.map({"raga": .5, "western": -.5, "quiet": 0.})
    rec["tempo_c"] = rec.tempo.map({"fast": .5, "slow": -.5, "none": 0.}); rec["pos_c"] = rec.block_position - 3; rec["list_c"] = rec["list"] - 4.5
    E = pd.DataFrame([errors(s, r) for s, r in zip(rec.stimulus, rec.response)], index=rec.index); rec = pd.concat([rec, E], axis=1)
    out(f"Sample: {len(sid)} people, {len(rec)} lists, {len(dig)} digits (the registered sample).")

    # ---------------- 1 error types
    sec("1  ERROR TYPES (per list of 9; mean quiet vs music; GEE Gaussian music + block position; style/tempo in music blocks)")
    for k, lab in (("ncorrect", "correct position"), ("item", "distinct digits reported (item memory)"), ("omit", "omissions (dash)"),
                   ("misplaced", "recalled but misplaced (order)"), ("swap", "adjacent swaps"), ("repeat", "repeated digits")):
        q, m = rec[rec.music == 0][k].mean(), rec[rec.music == 1][k].mean()
        g = gee(f"{k} ~ music + pos_c", rec, sm.families.Gaussian()); g2 = gee(f"{k} ~ style_c * tempo_c + pos_c", rec[rec.music == 1], sm.families.Gaussian())
        out(f"{lab:42s} quiet {q:.2f} music {m:.2f} | music effect {g.params['music']:+.2f} p={g.pvalues['music']:.3f} | Indian-Western {g2.params['style_c']:+.2f} p={g2.pvalues['style_c']:.3f} | fast-slow {g2.params['tempo_c']:+.2f} p={g2.pvalues['tempo_c']:.3f}")
        reg(1, f"E1 music effect on {lab}", g.pvalues["music"]); reg(1, f"E1 style effect on {lab}", g2.pvalues["style_c"])
    rec["order_share"] = rec.misplaced / (rec.misplaced + rec.ncorrect).replace(0, np.nan)
    g = gee("order_share ~ music + pos_c", rec.dropna(subset=["order_share"]), sm.families.Gaussian())
    out(f"Share of recalled digits that are misplaced: quiet {rec[rec.music == 0].order_share.mean():.3f} music {rec[rec.music == 1].order_share.mean():.3f}, effect {g.params['music']:+.3f} p={g.pvalues['music']:.3f}")
    reg(1, "E1 order share music effect", g.pvalues["music"])

    # ---------------- 2 Bayes factors, multilevel H4, permutation
    sec("2  BAYES FACTORS, MULTILEVEL H4, PERMUTATION")
    m1 = gee("correct ~ style_c * tempo_c + pos_c", music); m4 = gee("correct ~ style_c * famC_z + tempo_c + pos_c", music)
    out("BF01 = evidence for 'no effect' over 'effect ~ N(0, tau^2)' on the log odds (tau .2 / .405 / .8); >3 moderate, >10 strong support for no effect")
    for nm, mm, k in (("style (H3)", m1, "style_c"), ("tempo (H2)", m1, "tempo_c"), ("style x tempo", m1, "style_c:tempo_c"), ("H4 interaction", m4, "style_c:famC_z")):
        out(f"{nm:16s} b={mm.params[k]:+.3f} se={mm.bse[k]:.3f}  BF01: " + " / ".join(f"{bf01(mm.params[k], mm.bse[k], t):.1f}" for t in (.2, .405, .8)))
    try:
        from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM
        md = music.copy(); md["sid"] = md.session_id
        vc = {"person": "0 + C(sid)", "p_style": "0 + C(sid):style_c"}
        bm = BinomialBayesMixedGLM.from_formula("correct ~ style_c * famC_z + tempo_c + pos_c", vc, md).fit_vb()
        i = list(bm.model.exog_names).index("style_c:famC_z"); mu, sd = bm.fe_mean[i], bm.fe_sd[i]
        out(f"Multilevel H4 (random intercept and random style slope per person, variational Bayes): log-odds {mu:+.3f} +/- {sd:.3f}; OR {np.exp(mu):.2f}; posterior P(>0) = {stats.norm.cdf(mu / sd):.3f}  (GEE: {orci(m4, 'style_c:famC_z')})")
    except Exception as e:
        out(f"Multilevel model failed: {e}")
    per = music.groupby(["session_id", "style"]).correct.mean().unstack(); per["adv"] = per.raga - per.western
    per["fam"] = sid.fam_carnatic.astype(float); per = per.dropna()
    def slope(x, y): return np.polyfit(x, y, 1)[0]
    obs = slope(per.fam, per.adv); perms = np.array([slope(rng.permutation(per.fam.values), per.adv.values) for _ in range(20000)])
    pp = (np.sum(perms >= obs) + 1) / (len(perms) + 1)
    out(f"Permutation test, person level (20,000 shuffles of familiarity): slope {obs:+.4f} recall per familiarity point, one-sided p={pp:.4f}, two-sided p={(np.sum(np.abs(perms) >= abs(obs)) + 1) / (len(perms) + 1):.4f}")
    reg(2, "E2 H4 person-level permutation (two-sided)", (np.sum(np.abs(perms) >= abs(obs)) + 1) / (len(perms) + 1))
    base = m4.tvalues["style_c:famC_z"]; fam_map = sid.fam_carnatic.astype(float); ids = fam_map.index.values; cnt = 0; n = a.perm
    for _ in range(n):
        sh = dict(zip(ids, rng.permutation(fam_map.values))); d = music.copy(); d["famC_z"] = zs(d.session_id.map(sh))
        try:
            t = gee("correct ~ style_c * famC_z + tempo_c + pos_c", d).tvalues["style_c:famC_z"]
            cnt += abs(t) >= abs(base)
        except Exception: pass
    out(f"Permutation test of the registered GEE statistic ({n} shuffles of familiarity across people): two-sided p={(cnt + 1) / (n + 1):.3f} (model p={m4.pvalues['style_c:famC_z']:.3f})")
    reg(2, "E2 H4 GEE-statistic permutation", (cnt + 1) / (n + 1))

    # ---------------- 3 event-locked acoustics
    sec("3  EVENT-LOCKED ACOUSTICS (each digit paired with the music in its second; z within piece; GEE; controls: serial position, list, condition)")
    ss = pd.read_csv(os.path.join(a.stim_dir, "stimulus_seconds.csv")).set_index(["stimulus", "second"]).sort_index()
    zz = ss.groupby(level=0).transform(lambda s: (s - s.mean()) / s.std(ddof=0)).fillna(0.0)   # seconds with no tracked pitch = piece average
    r = rec[rec.condition.isin(list(DUR))].copy(); r["ts"] = pd.to_datetime(r.timestamp, utc=True)
    r["start"] = r.ts - pd.to_timedelta(r.rt + 9.7, unit="s")
    first = r[r["list"] == 1].set_index(["session_id", "block_position"]).start
    r = r.join((first - pd.Timedelta(seconds=32.5)).rename("m0"), on=["session_id", "block_position"])
    r["pos"] = (r.start - r.m0).dt.total_seconds() % r.condition.map(DUR)
    rows = []
    for x in r.itertuples():
        dur = int(DUR[x.condition])
        for k in range(9):
            s = int(np.floor(x.pos + 0.7 + k + 0.5)) % dur
            f = zz.loc[(x.condition, s), FEATS]; fp = zz.loc[(x.condition, (s - 1) % dur), FEATS]
            rows.append({"session_id": x.session_id, "block_position": x.block_position, "list": x.list, "serial_position": k + 1, **f.to_dict(),
                         **{c + "_prev": fp[c] for c in FEATS}})
    D = pd.DataFrame(rows).merge(music, on=["session_id", "block_position", "list", "serial_position"], suffixes=("", "_m"))
    D["pc"] = np.nan
    X = D[FEATS].values; X = (X - X.mean(0)) / X.std(0); u, s_, vt = np.linalg.svd(X, full_matrices=False); pc = X @ vt[0]
    if np.corrcoef(pc, D["onsets"])[0, 1] < 0: pc = -pc
    D["pc"] = pc / pc.std()
    out(f"{len(D)} digit-moments, {D.session_id.nunique()} people. First principal component of the 7 features (explains {s_[0]**2 / (s_**2).sum():.0%}); loads on: " + ", ".join(f"{c} {v:+.2f}" for c, v in zip(FEATS, vt[0] * (1 if np.corrcoef(X @ vt[0], D['onsets'])[0, 1] > 0 else -1))))
    out("OR per 1 SD of the feature in the digit's own second | in the previous second")
    for c in FEATS + ["pc"]:
        g = gee(f"correct ~ {c} + serial_position + list_c + C(condition)", D)
        if c != "pc":
            D[c + "_prev"] = D[c + "_prev"]; gp = gee(f"correct ~ {c}_prev + serial_position + list_c + C(condition)", D)
            out(f"{c:12s} {orci(g, c)} | {orci(gp, c + '_prev')}"); reg(3, f"E3 {c} (own second)", g.pvalues[c]); reg(3, f"E3 {c} (previous second)", gp.pvalues[c + "_prev"])
        else:
            out(f"{'composite':12s} {orci(g, c)}"); reg(3, "E3 acoustic composite", g.pvalues[c])
    q1 = gee("correct ~ style_c + tempo_c + serial_position + list_c", D).qic()[0]; q2 = gee("correct ~ pc + serial_position + list_c", D).qic()[0]
    q3 = gee("correct ~ style_c + tempo_c + pc + serial_position + list_c", D).qic()[0]
    out(f"QIC (lower is better): style+tempo labels {q1:.1f} | acoustic composite {q2:.1f} | both {q3:.1f}")

    # ---------------- 4 reliability and capacity
    sec("4  RELIABILITY OF THE MUSIC COST AND CAPACITY")
    rec["odd"] = rec["list"] % 2
    pl = rec.groupby(["session_id", "music", "odd"]).ncorrect.mean().unstack([1, 2]) / 9
    pl = pl.dropna(); cost_o = pl[(0, 1)] - pl[(1, 1)]; cost_e = pl[(0, 0)] - pl[(1, 0)]
    rho = np.corrcoef(cost_o, cost_e)[0, 1]; sb = 2 * rho / (1 + rho)
    out(f"Split-half reliability of each person's music cost (odd vs even lists): r={rho:.2f}, Spearman-Brown {sb:.2f} (n={len(pl)}); mean cost {cost_o.add(cost_e).mean() / 2:.3f}, SD of cost {((cost_o + cost_e) / 2).std():.3f}")
    reg(4, "E4 split-half correlation of music cost", stats.pearsonr(cost_o, cost_e)[1])
    span = (pl[(0, 1)] + pl[(1, 1)]) / 2; cost = cost_e
    rs, ps = stats.spearmanr(span, cost); out(f"Capacity (mean recall on odd lists, quiet and music) vs music cost on even lists: Spearman rho={rs:+.2f}, p={ps:.3f}  (positive = higher capacity, bigger cost)")
    reg(4, "E4 capacity vs music cost", ps)
    try:
        from sklearn.mixture import GaussianMixture
        c = ((cost_o + cost_e) / 2).values.reshape(-1, 1); b = [GaussianMixture(k, random_state=0, n_init=5).fit(c).bic(c) for k in (1, 2)]
        out(f"Mixture of music-cost groups: BIC 1 group {b[0]:.1f}, 2 groups {b[1]:.1f} ({'2 groups better' if b[1] < b[0] - 2 else 'no support for separate groups'})")
    except Exception as e:
        out(f"mixture skipped: {e}")

    # ---------------- 5 cost over lists/blocks ; 6 carryover
    sec("5  DOES THE MUSIC COST CHANGE ACROSS LISTS OR BLOCKS? (OR for music x list / music x block position)")
    g = gee("correct ~ music * list_c + pos_c", dig); out(f"music x list: {orci(g, 'music:list_c')}"); reg(2, "E5 music x list", g.pvalues["music:list_c"])
    g = gee("correct ~ music * pos_c", dig); out(f"music x block position: {orci(g, 'music:pos_c')}"); reg(2, "E5 music x block position", g.pvalues["music:pos_c"])
    sec("6  CARRYOVER FROM THE PREVIOUS BLOCK (blocks 2-5; previous condition from the assigned order)")
    mp = {"A": .5, "B": .5, "C": -.5, "D": -.5, "E": 0.}
    dig["prev"] = [o[b - 2] if b > 1 else None for o, b in zip(dig.session_id.map(raw.drop_duplicates("session_id").set_index("session_id").order), dig.block_position)]
    d6 = dig.dropna(subset=["prev"]).copy(); d6["prev_music"] = (d6.prev != "E").astype(int); d6["prev_style"] = d6.prev.map(mp)
    d6["prev_fast"] = d6.prev.map({"B": .5, "D": .5, "A": -.5, "C": -.5, "E": 0.})
    g = gee("correct ~ music + prev_music + pos_c", d6); out(f"all blocks 2-5: current music {orci(g, 'music')} | previous block was music {orci(g, 'prev_music')}"); reg(2, "E6 previous block music", g.pvalues["prev_music"])
    g = gee("correct ~ style_c * tempo_c + prev_style + prev_fast + prev_music + pos_c", d6[d6.music == 1])
    out(f"music blocks: previous block Indian-vs-Western {orci(g, 'prev_style')} | previous fast-vs-slow {orci(g, 'prev_fast')} | previous was music {orci(g, 'prev_music')}")
    reg(2, "E6 previous style", g.pvalues["prev_style"]); reg(2, "E6 previous tempo", g.pvalues["prev_fast"])

    # ---------------- 7 response times
    sec("7  RESPONSE TIMES (log seconds to finish typing; GEE Gaussian)")
    rec["lrt"] = np.log(rec.rt.clip(lower=0.3))
    g = gee("lrt ~ music + pos_c + list_c", rec, sm.families.Gaussian()); out(f"music vs quiet: {100 * (np.exp(g.params['music']) - 1):+.1f}% time, p={g.pvalues['music']:.3f}  (quiet median {rec[rec.music == 0].rt.median():.1f}s, music {rec[rec.music == 1].rt.median():.1f}s)"); reg(2, "E7 music on response time", g.pvalues["music"])
    g = gee("lrt ~ style_c * tempo_c + pos_c + list_c", rec[rec.music == 1], sm.families.Gaussian())
    out(f"style {100 * (np.exp(g.params['style_c']) - 1):+.1f}% p={g.pvalues['style_c']:.3f} | tempo {100 * (np.exp(g.params['tempo_c']) - 1):+.1f}% p={g.pvalues['tempo_c']:.3f}")
    rec["lrt_w"] = rec.lrt - rec.groupby("session_id").lrt.transform("mean"); rec["pc_w"] = rec.ncorrect / 9 - rec.groupby("session_id").ncorrect.transform("mean") / 9
    rho, p = stats.spearmanr(rec.lrt_w, rec.pc_w); out(f"Within person, slower lists are {'more' if rho > 0 else 'less'} accurate: Spearman rho={rho:+.2f}, p={p:.3g}")
    g = gee("pc_w ~ lrt_w * music", rec, sm.families.Gaussian()); out(f"slope of accuracy on log time: quiet {g.params['lrt_w']:+.3f}, music change {g.params['lrt_w:music']:+.3f} (p={g.pvalues['lrt_w:music']:.3f})"); reg(2, "E7 speed-accuracy x music", g.pvalues["lrt_w:music"])

    # ---------------- 8 alertness as explanation
    sec("8  HOW MUCH OF THE MUSIC COST IS ALERTNESS? (within-person, cluster bootstrap over people)")
    rt = raw[raw.task == "rating"].copy(); rt["response"] = rt.response.astype(float); rt["block_position"] = rt.block_position.astype(int)
    w = rt.pivot_table(index=["session_id", "block_position"], columns="stimulus", values="response", aggfunc="first").reset_index()
    B = dig.groupby(["session_id", "block_position", "music", "pos_c"], as_index=False).correct.mean().merge(w, on=["session_id", "block_position"]).dropna(subset=["alertness", "mood"])
    dm = lambda c: B[c] - B.groupby("session_id")[c].transform("mean")
    Z = pd.DataFrame({"y": dm("correct"), "music": dm("music"), "pos": dm("pos_c"), "al": dm("alertness"), "mo": dm("mood"), "sid": B.session_id})
    groups = {s: g_[["y", "music", "pos", "al", "mo"]].values for s, g_ in Z.groupby("sid")}
    def share(arrs):
        M = np.vstack(arrs); y = M[:, 0]
        bt = np.linalg.lstsq(M[:, [1, 2]], y, rcond=None)[0][0]; bd = np.linalg.lstsq(M[:, [1, 2, 3, 4]], y, rcond=None)[0][0]
        return bt, bd, 1 - bd / bt
    bt, bd, sh = share(list(groups.values())); keys_ = list(groups)
    bs = np.array([share([groups[keys_[i]] for i in rng.integers(0, len(keys_), len(keys_))])[2] for _ in range(a.boot)])
    out(f"Music cost on block recall: total {bt:+.3f}, after alertness+mood {bd:+.3f}; share explained {sh:.0%}, 95% bootstrap CI {np.percentile(bs, 2.5):.0%} to {np.percentile(bs, 97.5):.0%} ({a.boot} resamples of people)")
    reg(2, "E8 share explained > 0 (bootstrap)", 2 * min((bs <= 0).mean(), (bs >= 0).mean()) + 1 / a.boot)

    # ---------------- 9 rated Indian-ness
    sec("9  PERCEIVED INDIAN-NESS (rating minus the person's own mean within that style) x familiarity")
    ind = rt[rt.stimulus == "indian"][["session_id", "block_position", "response"]].rename(columns={"response": "ind"})
    d9 = music.merge(ind, on=["session_id", "block_position"]); d9["ind_w"] = d9.ind - d9.groupby(["session_id", "style"]).ind.transform("mean")
    g = gee("correct ~ ind_w * famC_z + style_c + tempo_c + pos_c", d9[d9.ind_w.abs() > 0] if (d9.ind_w.abs() > 0).any() else d9)
    out(f"blocks rated more Indian than the person's other block of the same style: {orci(g, 'ind_w')} ; x familiarity {orci(g, 'ind_w:famC_z')}"); reg(2, "E9 perceived Indian x familiarity", g.pvalues["ind_w:famC_z"])

    # ---------------- 10 class vs later
    sec("10  IN CLASS vs LATER")
    ct = pd.to_datetime(raw.drop_duplicates("session_id").set_index("session_id").consent_time, utc=True)
    cls = ((ct >= "2026-10-27T10:00Z") & (ct <= "2026-10-27T10:45Z")); dig["inclass"] = dig.session_id.map(cls).astype(int)
    out(f"in class {int(cls.sum())} people, later/other {int((~cls).sum())}; mean recall quiet: class {dig[(dig.inclass == 1) & (dig.music == 0)].correct.mean():.3f} later {dig[(dig.inclass == 0) & (dig.music == 0)].correct.mean():.3f}; music: class {dig[(dig.inclass == 1) & (dig.music == 1)].correct.mean():.3f} later {dig[(dig.inclass == 0) & (dig.music == 1)].correct.mean():.3f}")
    g = gee("correct ~ music * inclass + pos_c", dig); out(f"music cost, later vs class: music x later {orci(g, 'music:inclass')}"); reg(2, "E10 music x class", g.pvalues["music:inclass"])

    # ---------------- 11 ordinal ratings
    sec("11  RATINGS AS ORDERED CATEGORIES (ordinal GEE, independence working correlation, robust SE; odds of a higher rating)")
    bl = rt[rt.block_position > 0].merge(dig[["session_id", "block_position", "music", "style_c", "tempo_c", "pos_c"]].drop_duplicates(), on=["session_id", "block_position"])
    for k in ("alertness", "mood"):
        d = bl[bl.stimulus == k].copy(); d["y"] = d.response.astype(int)
        for lab, sub, f in (("music vs quiet", d, "y ~ music + pos_c"), ("style, tempo (music blocks)", d[d.music == 1], "y ~ style_c + tempo_c + pos_c")):
            try:
                m = smf.ordinal_gee(f, groups="session_id", data=sub, cov_struct=sm.cov_struct.Independence()).fit()
                ks = [c for c in m.params.index if c in ("music", "style_c", "tempo_c")]
                out(f"{k:9s} {lab:28s} " + " | ".join(f"{c} {orci(m, c)}" for c in ks))
                if lab.startswith("music"): reg(2, f"E11 {k} music (ordinal)", m.pvalues["music"])
            except Exception as e:
                out(f"{k} {lab}: failed ({e})")

    # ---------------- 12 random slopes (two-stage)
    sec("12  HOW MUCH DO PEOPLE DIFFER IN THEIR MUSIC COST? (block-level mixed model, random music slope per person, likelihood-ratio test)")
    bl = dig.groupby(["session_id", "block_position", "music"], as_index=False).correct.mean()
    try:
        m0 = smf.mixedlm("correct ~ music", bl, groups=bl.session_id).fit(reml=False)
        m1 = smf.mixedlm("correct ~ music", bl, groups=bl.session_id, re_formula="~music").fit(reml=False)
        lr = max(0.0, 2 * (m1.llf - m0.llf)); p12 = 0.5 * stats.chi2.sf(lr, 1) + 0.5 * stats.chi2.sf(lr, 2)
        sd = float(np.sqrt(max(m1.cov_re.loc["music", "music"], 0))); mu = m1.params["music"]
        out(f"Average music effect {100 * mu:+.1f} points of recall; SD of the person-specific effect {100 * sd:.1f} points; likelihood-ratio test for a random slope: chi2={lr:.2f}, p={p12:.3f} (blocks, 5 per person; lists and digits are not independent so they are not used here)")
        out(f"If person-specific effects are normal with this mean and SD, about {100 * stats.norm.cdf(0, mu, max(sd, 1e-9)):.0f}% of people would show a recall cost")
        reg(2, "E12 random music slope (LRT)", p12)
    except Exception as e:
        out(f"random-slope model failed: {e}")

    # ---------------- 13 low-effort lists
    sec("13  LOW-EFFORT LISTS")
    rec["flag"] = ((rec.repeat >= 3) | (rec.omit >= 6) | rec.response.isin(["123456789", "987654321"]) | ((rec.rt < 2.0) & (rec.ncorrect <= 2))).astype(int)
    out(f"{rec.flag.mean():.1%} of lists flagged (3+ repeated digits, 6+ dashes, 123456789/987654321, or answered in under 2 s with 2 or fewer right); by condition: " + ", ".join(f"{c} {rec[rec.condition == c].flag.mean():.1%}" for c in "ABCDE"))
    g = gee("flag ~ music + pos_c", rec, sm.families.Binomial()); out(f"music raises flagged lists: {orci(g, 'music')}"); reg(3, "E13 music on flagged lists", g.pvalues["music"])
    fk = rec[["session_id", "block_position", "list", "flag"]]
    dd = dig.merge(fk, on=["session_id", "block_position", "list"]); dd = dd[dd.flag == 0]; mm = dd[dd.music == 1]
    dd["famC_z"] = zs_ = dd.session_id.map(zs(dd.drop_duplicates("session_id").set_index("session_id").fam_carnatic.astype(float)))
    mm = dd[dd.music == 1]
    out(f"Without flagged lists ({len(dd)} digits): H1 {orci(gee('correct ~ music + pos_c', dd), 'music')} | H3 style {orci(gee('correct ~ style_c * tempo_c + pos_c', mm), 'style_c')} | H2 tempo {orci(gee('correct ~ style_c * tempo_c + pos_c', mm), 'tempo_c')} | H4 {orci(gee('correct ~ style_c * famC_z + tempo_c + pos_c', mm), 'style_c:famC_z')}")

    # ---------------- 14 power simulation
    sec("14  POWER FOR A FOLLOW-UP ON THE FAMILIARITY EFFECT (person-level simulation)")
    sl = slope(per.fam, per.adv); res_sd = np.std(per.adv - np.polyval(np.polyfit(per.fam, per.adv, 1), per.fam), ddof=2)
    out(f"From this study: Indian-minus-Western advantage rises {sl * 100:+.1f} percentage points per familiarity point (SD around the line {res_sd * 100:.1f} points); current spread: {sid.fam_carnatic.astype(int).value_counts(normalize=True).sort_index().round(2).to_dict()}")
    def power(n, share_f, slope_, reps=1500):
        hits = 0
        for _ in range(reps):
            fam = np.where(rng.random(n) < share_f, rng.integers(3, 6, n), rng.integers(1, 3, n)); y = slope_ * fam + rng.normal(0, res_sd, n)
            hits += stats.linregress(fam, y).pvalue < .05 and stats.linregress(fam, y).slope > 0
        return hits / reps
    cur = (sid.fam_carnatic.astype(int) >= 3).mean()
    out(f"Power (alpha .05, one-sided direction) for true slope = observed / half of observed; rows = share of people with familiarity 3-5 (now {cur:.0%}), columns = N people")
    out("share_fam  N=      50     100     150     200  | slope = observed")
    for sf in (cur, .3, .5):
        out(f"{sf:8.0%}      " + "  ".join(f"{power(n, sf, sl):6.2f}" for n in (50, 100, 150, 200)))
    out("share_fam  N=      50     100     150     200  | slope = half of observed")
    for sf in (cur, .3, .5):
        out(f"{sf:8.0%}      " + "  ".join(f"{power(n, sf, sl / 2):6.2f}" for n in (50, 100, 150, 200)))

    # ---------------- 15 baseline state
    sec("15  BASELINE STATE AND THE MUSIC COST")
    base = rt[rt.block_position == 0].pivot_table(index="session_id", columns="stimulus", values="response")
    cpp = dig.groupby(["session_id", "music"]).correct.mean().unstack(); cst = (cpp[0] - cpp[1]).dropna()
    for k in ("alertness", "mood"):
        x = base[k].reindex(cst.index); ok = x.notna(); rr_, pp_ = stats.spearmanr(x[ok], cst[ok])
        out(f"baseline {k} vs music cost: Spearman rho={rr_:+.2f}, p={pp_:.3f} (n={ok.sum()})"); reg(3, f"E15 baseline {k}", pp_)

    # ---------------- corrections
    sec("MULTIPLE-COMPARISON TABLE (Benjamini-Hochberg within tier; exploratory)")
    T = pd.DataFrame(P, columns=["tier", "test", "p"])
    T["q"] = np.nan
    for t, g in T.groupby("tier"):
        o = g.p.sort_values().index; m = len(g); q = (g.p.loc[o] * m / np.arange(1, m + 1))[::-1].cummin()[::-1].clip(upper=1); T.loc[o, "q"] = q.values
    out(f"{len(T)} headline tests. Those with q < .10 (and any with raw p < .05):")
    for r_ in T[(T.q < .10) | (T.p < .05)].sort_values("p").itertuples(): out(f"  tier {r_.tier}  {r_.test:50s} p={r_.p:.4f} q={r_.q:.3f}")
    T.to_csv(os.path.join(a.out, "deep_pvalues.csv"), index=False)
    open(os.path.join(a.out, "deep_summary.txt"), "w", encoding="utf8").write("\n".join(L) + "\n")
    print("wrote", os.path.join(a.out, "deep_summary.txt"), f"({len(L)} lines)")


if __name__ == "__main__":
    main()
