"""The woods around the village stay where they are when the houses change."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import village_woods  # noqa: E402

build = village_woods.load()


def trees(out):
    return {name: list(where) for name, where in out.items() if name.startswith("tree")}


class Woods(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trees = trees(build.scatter())
        cls.spots = [(x, z) for where in cls.trees.values() for x, _, z, _, _ in where]

    def test_the_two_trees_by_the_start_are_there(self):
        for spot in ((14.802, -25.715), (7.891, -24.843)):
            self.assertIn(spot, self.spots)

    def test_no_tree_stands_in_a_house(self):
        self.assertEqual([p for p in self.spots if build.inside_house(*p, 0.3) and p != build.TREE], [])

    def test_a_house_more_or_less_moves_no_tree(self):
        kept = list(build.PLACES)
        try:
            build.PLACES[:] = [p for p in kept if p[0] != "h_tower"]
            self.assertEqual(trees(build.scatter()), self.trees)
        finally:
            build.PLACES[:] = kept


if __name__ == "__main__":
    unittest.main()
