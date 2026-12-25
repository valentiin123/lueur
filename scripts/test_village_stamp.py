"""A stale result must never pass: each kind of input or output is altered in a
throwaway tree and the stamp must stop matching."""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "art" / "village"))
import stamp

FILES = {"art/village/build.py": "b", "art/village/hidden.py": "h", "art/village/assets.lock.json": "l",
         "art/village/.cache/source.zip": "z", "art/village/out/textures/albedo.png": "a",
         "scripts/village_woods.py": "w", "scripts/village_woods.json": "j", "scripts/ci_python/sitecustomize.py": "s",
         "art/village/out/mesh/a.glb": "m", "art/village/out/placement.json": "p",
         "art/village/out/textures/lightmap.png": "i"}
ENV = {"python": "3.12", "packages": ["numpy 2.5.5"], "opengl": "llvmpipe"}


def main():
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
