"""
Experiment 07 - Training on several sessions
============================================
Problem: a model trained on one session drifted by up to 27 cm on another day / another
sitting position (live test 4). Attempted fix: train on ALL calibration recordings,
made in different sitting and head positions.

Realistic measurement, "leave one session out": the model is trained without that session
and the error is measured on that session's test dots. Reported:

  own session : trained on the same session (an upper bound, not reachable in practice)
  raw         : the model's error on a new day, without correction
  9 dots      : after the 9-dot session correction, as in the live program
  fine-tune   : the 9 dots added to the training data with weight w

Usage:  python experiments/07_train_multi_session.py [--profile NAME]
Output: the profile's gaze model, trained on all recordings (same as ``gaze-mouse train``)
"""

import argparse

import numpy as np

from gaze_mouse import paths
from gaze_mouse.tracking import model as gaze_model
from gaze_mouse.tracking.correction import SessionCorrection

SMOOTH_FRAMES = 10
FT_WEIGHTS = (1, 5, 20, 50)


def point_means(pred, Y, pid):
    ids = np.unique(pid)
    return np.array([pred[pid == i].mean(axis=0) for i in ids]), np.array([Y[pid == i][0] for i in ids])


def smooth_err(pred, r, mask):
    """Per-frame error (cm) of a ~0.33 s moving average, as in live use."""
    pid = r.point_id[mask]
    sm = pred.copy()
    for g in np.unique(pid):
        idx = np.where(pid == g)[0]
        for j, i in enumerate(idx):
            sm[i] = pred[idx[max(0, j - SMOOTH_FRAMES + 1) : j + 1]].mean(axis=0)
    return np.linalg.norm((sm - r.Y[mask]) * r.screen_cm, axis=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=paths.DEFAULT_PROFILE)
    args = ap.parse_args()
    recs = [gaze_model.load_recording(p) for p in paths.calibration_files(args.profile)]
    print(f"{len(recs)} recordings:")
    for r in recs:
        print(f"  {r.name}: train {r.train.sum()} frames, test {r.test.sum()} frames")
    if len(recs) < 2:
        raise SystemExit("At least 2 recordings are needed.")

    print(
        f"\n{'left out':28s} {'own':>6s} {'raw':>6s} {'9 dots':>7s}  fine-tune w={FT_WEIGHTS}  (cm, median)"
    )
    rows = []
    want = np.array([(x, y) for y in (0.08, 0.5, 0.92) for x in (0.08, 0.5, 0.92)])
    for k, r in enumerate(recs):
        own = gaze_model.new_model().fit(r.X[r.train], r.Y_train[r.train])
        e_own = np.median(smooth_err(own.predict(r.X[r.test]), r, r.test))
        others = [o for i, o in enumerate(recs) if i != k]
        m = gaze_model.train(others)
        pred_test = m.predict(r.X[r.test])
        e_raw = np.median(smooth_err(pred_test, r, r.test))
        # 9-dot session correction: the 9 grid dots nearest to a 3 x 3 grid
        P, T = point_means(m.predict(r.X[r.grid]), r.Y[r.grid], r.point_id[r.grid])
        pick = [int(np.argmin(np.linalg.norm(T - w, axis=1))) for w in want]
        corr = SessionCorrection().fit(P[pick], T[pick])
        e_corr = np.median(smooth_err(np.array([corr(p) for p in pred_test]), r, r.test))
        # Fine-tuning: the same 9 dots' frames added to training with a high weight
        ids = np.unique(r.point_id[r.grid])[pick]
        cal = r.grid & np.isin(r.point_id, ids)
        Xa = np.vstack([o.X[o.train] for o in others] + [r.X[cal]])
        Ya = np.vstack([o.Y_train[o.train] for o in others] + [r.Y[cal]])
        e_ft = []
        for wgt in FT_WEIGHTS:
            sample_w = np.r_[np.ones(len(Xa) - cal.sum()), np.full(cal.sum(), wgt)]
            ft = gaze_model.new_model().fit(Xa, Ya, ridgecv__sample_weight=sample_w)
            e_ft.append(np.median(smooth_err(ft.predict(r.X[r.test]), r, r.test)))
        rows.append((e_own, e_raw, e_corr, *e_ft))
        print(f"{r.name:28s} {e_own:6.2f} {e_raw:6.2f} {e_corr:7.2f}  " + " ".join(f"{e:6.2f}" for e in e_ft))
    a = np.array(rows)
    print(
        f"{'MEAN':28s} {a[:, 0].mean():6.2f} {a[:, 1].mean():6.2f} {a[:, 2].mean():7.2f}  "
        + " ".join(f"{e:6.2f}" for e in a[:, 3:].mean(axis=0))
    )

    out = paths.model_path(args.profile)
    gaze_model.save(gaze_model.train(recs), recs, out)
    print(f"\nModel ({len(recs)} recordings) saved: {out}")


if __name__ == "__main__":
    main()
