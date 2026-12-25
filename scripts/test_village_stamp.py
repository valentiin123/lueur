"""A stale result must never pass: each kind of input or output is altered in a
throwaway tree and the stamp must stop matching."""
import multiprocessing
import os
import pathlib
import sys
import tempfile
import time
from concurrent.futures.process import BrokenProcessPool

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "art" / "village"))
import hidden
import jobs
import stamp
import support

FILES = {"art/village/build.py": "b", "art/village/hidden.py": "h", "art/village/assets.lock.json": "l",
         "art/village/.cache/source.zip": "z", "art/village/out/textures/albedo.png": "a",
         "scripts/village_woods.py": "w", "scripts/village_woods.json": "j", "scripts/ci_python/sitecustomize.py": "s",
         "art/village/out/mesh/a.glb": "m", "art/village/out/placement.json": "p",
         "art/village/out/textures/lightmap.png": "i"}
ENV = {"python": "3.12", "packages": ["numpy 2.5.5"], "opengl": "llvmpipe"}


def square(x):
    time.sleep(0.01 * (5 - x % 5))  # done out of order
    return x * x, os.getpid()


def fail(x):
    if x == 3:
        raise ValueError("worker error")
    return x


def die(x):
    if x == 3 and multiprocessing.parent_process():
        os._exit(9)  # as the kernel does when memory runs out
    return x


def raises(kind, call):
    try:
        call()
    except kind:
        return
    raise AssertionError("%s not raised" % kind.__name__)


def processes():
    os.environ.pop("VILLAGE_JOBS", None)
    assert [jobs.workers(4, free) for free in (0.5, 3.2, 8.0, 64.0)] == [1, 2, 4, 4]
    assert jobs.workers(2, 64.0) == 2 and jobs.available() > 0
    assert jobs.fits(2.0, 4, 6.0) == 2 and jobs.fits(9.0, 4, 6.0) == 1 and jobs.fits(0.0, 4, 6.0) == 4
    rng = np.random.default_rng(1)  # the number of threads of link() changes nothing
    tris = rng.random((20000, 1, 3)) * 4 + rng.random((20000, 3, 3)) * 0.1
    comp = rng.integers(0, 500, 20000)
    labels, real = [], (jobs.available, support.CHUNK)
    for free, support.CHUNK in ((0.0, real[1]), (64.0, 1000)):
        jobs.available = lambda: free
        labels.append(support.link(tris, comp, 500, 0.055, [(0.05, None)])[0])
    jobs.available, support.CHUNK = real
    assert (labels[0] == labels[1]).all()
    if sys.platform == "linux":
        multiprocessing.set_start_method("spawn", force=True)  # must not matter: fork is asked for
    for count in (1, 2, 5):
        os.environ["VILLAGE_JOBS"] = str(count)
        assert jobs.workers(4, 0.0) == count
        got = jobs.parallel(square, list(range(20)))
        assert [v for v, _ in got] == [x * x for x in range(20)], "order or values differ with %d" % count
        raises(ValueError, lambda: jobs.parallel(fail, list(range(8))))
        if sys.platform == "linux" and count > 1:
            assert os.getpid() not in {pid for _, pid in got}
            raises(BrokenProcessPool, lambda: jobs.parallel(die, list(range(8))))
    del os.environ["VILLAGE_JOBS"]


def no_context(**_):
    raise RuntimeError("no display")


def lost_opengl():
    real = hidden.moderngl.create_standalone_context
    hidden.moderngl.create_standalone_context, hidden.required = no_context, True
    try:
        raises(RuntimeError, lambda: hidden.strip("mesh", ()))
        hidden.required = False
        assert hidden.strip("mesh", ()) == "mesh" and hidden.blind()
    finally:
        hidden.moderngl.create_standalone_context = real
        hidden.required = False
        hidden._state.clear()


def main():
    processes()
    lost_opengl()
    os.environ["MESA_TEST"] = "1"
    assert stamp.environment("x")["variables"]["MESA_TEST"] == "1"
    del os.environ["MESA_TEST"]
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        out = root / "art" / "village" / "out"
        for name, text in FILES.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        key = stamp.fingerprint(root, "source", ENV)
        stamp.record(out, key)

        def fresh(source="source", env=ENV):
            return stamp.fresh(out, stamp.fingerprint(root, source, env))

        assert fresh(), "nothing changed: must be reused"
        cases = 0
        for name, text in FILES.items():
            for change in ("edited", "removed"):
                if change == "edited":
                    (root / name).write_text(text + "!")
                else:
                    (root / name).unlink()
                assert not fresh(), "%s %s went unnoticed" % (name, change)
                (root / name).write_text(text)
                cases += 1
        for name in ("art/village/new.py", "art/village/.cache/new.bin", "art/village/out/mesh/extra.glb"):
            (root / name).write_text("x")
            assert not fresh(), "%s added went unnoticed" % name
            (root / name).unlink()
            cases += 1
        for change in ({"python": "3.13"}, {"packages": ["numpy 2.5.6"]}, {"opengl": "none"}, {"opengl": "other"}):
            assert not fresh(env=dict(ENV, **change)), "%s went unnoticed" % change
            cases += 1
        since = time.time()
        time.sleep(0.05)
        assert not stamp.touched(root, since)
        (root / "art/village/build.py").write_text("b")  # edited then put back
        assert stamp.touched(root, since) == ["art/village/build.py"] and fresh()
        assert not fresh(env=dict(ENV, variables={"MESA_X": "1"}))
        assert not fresh(source="patched otherwise")
        stamp.path(out).write_text("{broken")
        assert not fresh()
        stamp.record(out, key)
        assert fresh()
        stamp.forget(out)
        assert not fresh()
        print("village stamp: %d alterations all rebuild" % (cases + 3))


if __name__ == "__main__":
    main()
