"""Builds the village with the woods of 0.11.0 kept where they were.

art/village/build.py draws the woods from the same random stream as the houses,
so one house more moved every tree (0.12: the two trees by the start were gone).
The belt is read from village_woods.json and the stream is put back where 0.11
had it. The source of build.py is patched in memory; it fails if the lines it
looks for change.

    python scripts/village_woods.py          build (art/village/build.py)
    python scripts/village_woods.py fetch    art/village/fetch_assets.py, then build
"""
import pathlib
import subprocess
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
VILLAGE = HERE.parent / "art" / "village"

HAND = '    for name, x, z, s, y in (\n            ("tree_blossom"'
BELT = "    # the belt of woods and hedges that closes the village into the country\n"
AFTER = "    # corners with a story, each against a side or back wall\n"

# 8065 numbers had been drawn when the woods began (two per hand-placed tree
# just before), 9474 when they ended.
TURNS = """    rng = random.Random(77)
    rng.getrandbits(32 * (8065 - 2 * 20))
"""
WOODS = """    for name, spots in json.loads(WOODS.read_text()).items():
        for x, z, yaw, s in spots:
            put(name, x, z, yaw, s)
    rng = random.Random(77)
    rng.getrandbits(32 * 9474)

"""


def patched(source):
    for mark in (HAND, BELT, AFTER):
        if source.count(mark) != 1:
            raise SystemExit("village_woods: art/village/build.py changed near %r" % mark)
    start, end = source.index(BELT), source.index(AFTER)
    source = source[:start] + BELT + WOODS + source[end:]
    return source.replace(HAND, TURNS + HAND)


def load(name="build"):
    """art/village/build.py as a module, with the woods pinned."""
    path = VILLAGE / "build.py"
    sys.path.insert(0, str(VILLAGE))
    module = types.ModuleType(name)
    module.__file__ = str(path)
    module.WOODS = HERE / "village_woods.json"
    if name != "__main__":
        sys.modules[name] = module
    module.SOURCE = patched(path.read_text())  # part of the build's fingerprint
    exec(compile(module.SOURCE, str(path), "exec"), module.__dict__)
    return module


def fetch():
    """fetch_assets.py ends by running build.py: run this script there instead."""
    sys.path.insert(0, str(VILLAGE))
    import fetch_assets

    def run(command, **options):
        if str(command[-1]) == str(VILLAGE / "build.py"):
            command = [sys.executable, __file__]
        return subprocess.run(command, **options)

    fetch_assets.subprocess = types.SimpleNamespace(run=run)
    fetch_assets.main()


if __name__ == "__main__":
    if "fetch" in sys.argv[1:]:
        fetch()
    else:
        load().main()  # registered under its name: worker processes find it
