"""v9 / v10 motion, no rendering: body height and width change, settling after release.
    python3 pompli_v10_check.py OUT_DIR
"""
import json
import os
import sys

import numpy as np

import pompli_v9_anim as a9
import pompli_v9_shape as sh
import pompli_v10_anim as a10

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
V = sh.surface_nets(sh.BODY, 0.008)[0]
H0, W0 = np.ptp(V[:, 2]), np.ptp(V[:, 0])
a9.CLIPS["depart-arret"] = a9._clip(a10.start_stop, 3.2, False)     # same targets, v9 springs


def size(a, sq):
    Y = a.deform(V, a.full(dict(sq=sq)))
    return (np.ptp(Y[:, 2]) / H0 - 1) * 100, (np.ptp(Y[:, 0]) / W0 - 1) * 100


def clip_stats(a, name):
    c = a.CLIPS[name]
    T = c["seconds"]
    t = np.arange(0, T, 1 / 120)
    q = [c["pose"](x) for x in t]
    sq = np.array([x.get("sq", 1.0) for x in q])
    hw = np.array([size(a, s) for s in (sq.min(), sq.max())])
    arm = np.array([x.get("arm_l", (a.REST,))[0] for x in q])
    # release test: hold the most deformed pose of the clip, then let go to rest
    pk = q[int(np.argmax(np.abs(sq - 1)))]
    held = a.full(dict(sq=float(sq[np.argmax(np.abs(sq - 1))])))
    raw_sq = 1 + (held["sq"] - 1) / a.ELASTIC.get("squash", 1.0)
    rel = a.elastic(lambda x: dict(sq=raw_sq if x < 1.0 else 1.0, arm_l=pk.get("arm_l", (a.REST, a.FWD, 0))
                                   if x < 1.0 else (a.REST, a.FWD, 0)), 3.0)
    tt = np.arange(1.0, 3.0, 1 / 240)
    u = np.array([rel(x)["sq"] - 1 for x in tt])
    g = np.array([rel(x)["arm_l"][0] - a.REST for x in tt])
    big = np.nonzero((np.abs(u) > 0.005) | (np.abs(g) > 3))[0]
    s = u[np.abs(u) > 0.005]
    return dict(h=[round(float(hw[0, 0]), 1), round(float(hw[1, 0]), 1)],
                w=[round(float(hw[:, 1].min()), 1), round(float(hw[:, 1].max()), 1)],
                arm=[round(float(arm.min())), round(float(arm.max()))],
                tips_mm=round(float(max(abs(x.get("hair_lag", 0)) for x in q)) * 1000, 1),
                settle_s=round(float(big[-1] / 240) if len(big) else 0.0, 2),
                swings=int((np.diff(np.sign(s)) != 0).sum()))


res = {}
for name in a10.CLIPS:
    if name != "bouches":
        res[name] = dict(v9=clip_stats(a9, name), v10=clip_stats(a10, name))
        print(name, *("%s h%s w%s bras%s poil%s t%s n%d" % ((k,) + tuple(res[name][k][x] for x in
              ("h", "w", "arm", "tips_mm", "settle_s", "swings"))) for k in ("v9", "v10")), sep=" | ")
json.dump(dict(clips=res, elastic=dict(v9=a9.ELASTIC, v10=a10.ELASTIC)), open(os.path.join(out, "mesures.json"), "w"), indent=1)
