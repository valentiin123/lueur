"""Plants, woods and what leans on the walls stay where they are when the houses change."""
import json
import pathlib
import sys
import unittest

VILLAGE = pathlib.Path(__file__).resolve().parents[1] / "art" / "village"
sys.path.insert(0, str(VILLAGE))
import build  # noqa: E402

KINDS = ("tuft", "flowers", "fern", "leaves", "shroom", "bush", "pebbles", "reeds", "lily", "tree")


def plants():
    return {(model, *rec) for model, recs in build.scatter().items() if model.split("_")[0] in KINDS for rec in recs}


class Planting(unittest.TestCase):
    def check_with(self, places, changed):
        """Every plant away from the `changed` house is where it was once PLACES is `places`."""
        before, kept = plants(), list(build.PLACES)
        try:
            build.PLACES[:] = [changed]
            boxes = build.house_boxes()
            build.PLACES[:] = places
            build.BOXES[:] = build.house_boxes()
            after = plants()
        finally:
            build.PLACES[:] = kept
            build.BOXES[:] = build.house_boxes()
        def away(p):
            build.BOXES[:], old = boxes, list(build.BOXES)
            inside = build.inside_house(p[1], p[3], 1.0)
            build.BOXES[:] = old
            return not inside

        self.assertEqual(sorted(p for p in before - after if away(p)), [])
        self.assertEqual(sorted(p for p in after - before if away(p)), [])

    def test_one_house_more_moves_no_plant(self):
        new = ("h_tea", 17.0, 0, 6.0, 0.0)
        self.check_with([new] + build.PLACES, new)

    def test_one_house_less_moves_no_plant(self):
        gone = build.PLACES[0]
        self.check_with(build.PLACES[1:], gone)

    def test_every_frozen_spot_is_planted(self):
        data = json.loads((VILLAGE / "planting.json").read_text())
        frozen = [tuple(i) for h in data["houses"] for i in h["items"]]
        frozen += [(model, *rec) for model, recs in data["ground"].items() for rec in recs]
        out = build.scatter()
        self.assertEqual([f for f in frozen if list(f[1:]) not in out.get(f[0], [])], [])

    def test_as_many_ferns_as_in_0_13(self):
        self.assertEqual(len(build.scatter()["fern"]), 137)

    def test_trees_stand_where_0_13_had_them(self):
        spots = {(p[1], p[3]) for p in plants() if p[0].startswith("tree")}
        for spot in ((18.47, -20.934), (-11.647, -21.58), (3.625, -24.53)):
            self.assertIn(spot, spots)


if __name__ == "__main__":
    unittest.main()
