"""Measure the four task stimuli (what differs between the Indian and Western pieces, apart from the label).

Usage:
    python tools/measure_stimuli.py [--out OUT_DIR]

Reads stimuli/A..D_*.mp3 and writes, in OUT_DIR:
    stimulus_measures.csv   one row per stimulus: whole-file summary measures
    stimulus_seconds.csv    one row per second per stimulus (for within-piece analyses)
    stimulus_pitch.npz      f0 contours (Hz) for the figures

Measures (course topics in brackets):
  tempo, onsets per second and per beat      [rhythm, speed, gati]
  RMS loudness and its variation             [dynamics]
  glide share, off-grid share                [gamakas, ornamentation: smooth transitions between notes vs plain notes]
  spectral centroid / flatness               [timbre]
  chroma polyphony                           [harmony: chords vs a single melodic line]
  Sa and Pa share of chroma                  [drone / tampura: Sa and Pa are the consonant base]
Pitch tracking (pYIN) on a polyphonic recording is approximate, so the glide measures describe the
dominant melodic line only and are compared between pieces, not read as absolute values.
"""
import argparse, os
import numpy as np
import pandas as pd
import librosa

HERE = os.path.dirname(os.path.abspath(__file__))
STIM = os.path.join(HERE, "..", "stimuli")
FILES = {"A": "A_raga_slow.mp3", "B": "B_raga_fast.mp3", "C": "C_western_slow.mp3", "D": "D_western_fast.mp3"}
BPM = {"A": 60, "B": 100, "C": 60, "D": 100}
SR = 22050
HOP = 512


def glide_stats(f0, voiced, sr=SR, hop=HOP):
    """Share of voiced frames that are gliding or sit between the 12-tone grid points."""
    cents = np.full_like(f0, np.nan)
    ok = voiced & np.isfinite(f0) & (f0 > 0)
    cents[ok] = 1200 * np.log2(f0[ok] / 440.0)
    # tuning-free grid: offset that puts the most frames on a semitone line
    off = np.nanmedian(((cents[ok] + 50) % 100) - 50) if ok.sum() else 0.0
    dev = ((cents - off + 50) % 100) - 50                  # distance in cents to the nearest grid line
    dt = hop / sr
    # slope over ~70 ms (3 frames) to ignore single-frame jitter
    slope = np.full_like(cents, np.nan)
    c = pd.Series(cents).interpolate(limit=2, limit_area="inside").to_numpy()
    for i in range(3, len(c) - 3):
        if np.isfinite(c[i - 3]) and np.isfinite(c[i + 3]):
            slope[i] = (c[i + 3] - c[i - 3]) / (6 * dt)
    return cents, dev, slope


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="stimulus_measures")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    rows, secs, pitch = [], [], {}
    for k, fn in FILES.items():
        y, sr = librosa.load(os.path.join(STIM, fn), sr=SR, mono=True)
        y = y.astype(np.float32); dur = len(y) / sr
        yh, yp = librosa.effects.hpss(y)
        # loudness
        rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]
        rms_db = 20 * np.log10(np.maximum(rms, 1e-6))
        sec_db = pd.Series(rms_db).groupby(np.arange(len(rms_db)) * HOP // sr).mean()
        # onsets (all, percussive, harmonic)
        def onsets(sig):
            return librosa.onset.onset_detect(y=sig, sr=sr, hop_length=HOP, units="time", backtrack=False)
        on_all, on_p, on_h = onsets(y), onsets(yp), onsets(yh)
        tempo = float(np.atleast_1d(librosa.feature.tempo(y=y, sr=sr, hop_length=HOP))[0])
        # pitch (dominant melodic line, from the harmonic part)
        f0, voiced, _ = librosa.pyin(yh, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C7"), sr=sr,
                                     frame_length=2048, hop_length=HOP, fill_na=np.nan)
        voiced = np.asarray(voiced, bool)
        cents, dev, slope = glide_stats(f0, voiced)
        v = np.isfinite(slope)
        glide = np.abs(slope[v]) > 300          # more than 3 semitones per second: moving
        offgrid = np.abs(dev[np.isfinite(dev)]) > 30
        # timbre
        cen = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=HOP)[0]
        flat = librosa.feature.spectral_flatness(y=y, hop_length=HOP)[0]
        hp_ratio = 10 * np.log10((np.sum(yh ** 2) + 1e-9) / (np.sum(yp ** 2) + 1e-9))
        # harmony: how many pitch classes sound at once
        ch = librosa.feature.chroma_cqt(y=yh, sr=sr, hop_length=HOP)
        ch_n = ch / np.maximum(ch.max(axis=0, keepdims=True), 1e-9)
        poly = (ch_n > 0.6).sum(axis=0)
        # tonic and fifth share (tonic = the strongest pitch class over the whole piece)
        prof = ch.sum(axis=1); tonic = int(np.argmax(prof)); fifth = (tonic + 7) % 12
        sa_pa = float((prof[tonic] + prof[fifth]) / prof.sum())
        tuning = float(librosa.estimate_tuning(y=y, sr=sr))
        beats_per_s = BPM[k] / 60
        rows.append(dict(stimulus=k, file=fn, duration_s=round(dur, 1), bpm_nominal=BPM[k], tempo_est=round(tempo, 1),
                         onsets_per_s=round(len(on_all) / dur, 2), onsets_per_beat=round(len(on_all) / dur / beats_per_s, 2),
                         perc_onsets_per_s=round(len(on_p) / dur, 2), harm_onsets_per_s=round(len(on_h) / dur, 2),
                         rms_db_mean=round(float(rms_db.mean()), 1), rms_db_sd=round(float(rms_db.std()), 2),
                         voiced_share=round(float(voiced.mean()), 2),
                         glide_share=round(float(glide.mean()), 3), offgrid_share=round(float(offgrid.mean()), 3),
                         pitch_slope_abs_median_cents_s=round(float(np.median(np.abs(slope[v]))), 0),
                         centroid_hz=round(float(cen.mean()), 0), flatness=round(float(flat.mean()), 4),
                         harm_perc_db=round(float(hp_ratio), 1), polyphony_mean=round(float(poly.mean()), 2),
                         tonic_pitchclass=tonic, sa_pa_share=round(sa_pa, 3), tuning_cents=round(100 * tuning, 0)))
        # per-second series for within-piece analyses
        t_f = np.arange(len(f0)) * HOP / sr
        sec = np.arange(int(dur))
        def per_sec(arr_t, val):
            s = pd.Series(val, index=np.floor(arr_t).astype(int)); return s.groupby(level=0)
        on_cnt = pd.Series(np.floor(on_all).astype(int)).value_counts().reindex(sec, fill_value=0)
        gl_full = np.full(len(f0), np.nan); gl_full[np.where(v)[0]] = (np.abs(slope[v]) > 300).astype(float)
        of_full = np.where(np.isfinite(dev), (np.abs(dev) > 30).astype(float), np.nan)
        gl_s = per_sec(t_f, gl_full).mean().reindex(sec); of_s = per_sec(t_f, of_full).mean().reindex(sec)
        cen_s = per_sec(librosa.frames_to_time(np.arange(len(cen)), sr=sr, hop_length=HOP), cen).mean().reindex(sec)
        poly_s = per_sec(librosa.frames_to_time(np.arange(len(poly)), sr=sr, hop_length=HOP), poly.astype(float)).mean().reindex(sec)
        pon_s = pd.Series(np.floor(on_p).astype(int)).value_counts().reindex(sec, fill_value=0)
        df = pd.DataFrame({"stimulus": k, "second": sec, "onsets": on_cnt.values, "perc_onsets": pon_s.values,
                           "rms_db": sec_db.reindex(sec).values, "glide": gl_s.values, "offgrid": of_s.values,
                           "centroid": cen_s.values, "polyphony": poly_s.values})
        secs.append(df)
        keep = np.where(t_f < 60)[0]
        pitch[k + "_t"] = t_f[keep].astype(np.float32); pitch[k + "_f0"] = f0[keep].astype(np.float32)
        print(k, "done", flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "stimulus_measures.csv"), index=False)
    pd.concat(secs).to_csv(os.path.join(a.out, "stimulus_seconds.csv"), index=False)
    np.savez(os.path.join(a.out, "stimulus_pitch.npz"), **pitch)
    print(pd.DataFrame(rows).T.to_string())


if __name__ == "__main__":
    main()
