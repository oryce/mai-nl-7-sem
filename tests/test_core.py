"""Контрольные проверки. Запускаются только явно: python -m unittest discover -s tests -v."""

import math
import tempfile
import unittest
from pathlib import Path

from zfuzzy import (
    FuzzyNumber,
    Interval,
    ZDistribution,
    alpha_grid,
    cluster,
    load_numbers,
    save_numbers,
)


class FuzzyChecks(unittest.TestCase):
    def test_known_density_and_membership(self):
        # k1=4, k2=2: f(x)=2x/(1+x)^3, максимум 8/27 при x=1/2.
        z = ZDistribution(4, 2)
        self.assertAlmostEqual(z.pdf(0.5), 8 / 27)
        self.assertAlmostEqual(z.membership(1), 27 / 32)
        self.assertEqual(z.membership(0), 0)
        self.assertEqual(z.membership(0.5), 1)

    def test_cut_equations_and_nesting(self):
        z = ZDistribution(6, 10, loc=-2, scale=3)
        cuts = [z.cut(a) for a in (0.001, 0.1, 0.5, 0.9, 1)]
        for a, c in zip((0.001, 0.1, 0.5, 0.9, 1), cuts):
            self.assertAlmostEqual(z.membership(c.left), a, places=10)
            self.assertAlmostEqual(z.membership(c.right), a, places=10)
        for outer, inner in zip(cuts, cuts[1:]):
            self.assertLessEqual(outer.left, inner.left)
            self.assertGreaterEqual(outer.right, inner.right)

    def test_interval_arithmetic_signs(self):
        a, b = Interval(-2, 3), Interval(4, 5)
        self.assertEqual(a + b, Interval(2, 8))
        self.assertEqual(a - b, Interval(-7, -1))
        self.assertEqual(a * b, Interval(-10, 15))
        self.assertEqual(a / b, Interval(-0.5, 0.75))
        with self.assertRaises(ZeroDivisionError):
            a / Interval(-1, 1)

    def test_nonclosure_and_dependency_semantics(self):
        a = ZDistribution().fuzzy()
        difference = a - a
        self.assertLess(difference.cuts[0].left, 0)
        self.assertGreater(difference.cuts[0].right, 0)
        self.assertEqual(difference.cuts[-1], Interval(0, 0))
        self.assertAlmostEqual(a.distance(a), 0)
        self.assertEqual(a.compare(a), 0)

    def test_distance_and_clustering_known_points(self):
        grid = alpha_grid(3)

        def crisp(x):
            return FuzzyNumber(grid, tuple(Interval(x, x) for _ in grid), str(x))

        xs = [crisp(x) for x in (0, 1, 10, 11)]
        self.assertAlmostEqual(xs[0].distance(xs[2]), 10)
        result = cluster(xs, k=2)
        self.assertEqual(result.clusters, ((0, 1), (2, 3)))
        for diameter in result.diameters:
            self.assertAlmostEqual(diameter, 1, places=12)
        threshold = cluster(xs, threshold=1)
        self.assertEqual(threshold.clusters, result.clusters)
        self.assertTrue(all(d <= 1 for d in threshold.diameters))
        self.assertEqual(len(cluster(xs, threshold=0).clusters), 4)
        self.assertEqual(len(cluster(xs, k=1).clusters), 1)

    def test_midpoint_length_of_cut(self):
        a = ZDistribution().fuzzy()
        c = a.cut(0.5)
        midpoint, length = a.midpoint_length(0.5)
        self.assertAlmostEqual(midpoint, (c.left + c.right) / 2)
        self.assertAlmostEqual(length, c.right - c.left)
        self.assertAlmostEqual(midpoint, 0.468847, places=5)
        self.assertAlmostEqual(length, 0.706768, places=5)
        shifted = ZDistribution(loc=3).fuzzy()
        self.assertAlmostEqual(shifted.midpoint_length(0.5)[0], midpoint + 3, places=9)
        with self.assertRaises(ValueError):
            a.midpoint_length(0)

    def test_json_roundtrip(self):
        numbers = [ZDistribution().fuzzy()]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "numbers.json"
            save_numbers(p, numbers)
            self.assertEqual(load_numbers(p), numbers)

    def test_invalid_parameters(self):
        for kwargs in ({"k1": 2}, {"k2": 0}, {"scale": -1}, {"loc": math.inf}):
            with self.assertRaises(ValueError):
                ZDistribution(**kwargs)
        with self.assertRaises(ValueError):
            alpha_grid(2)
        with self.assertRaises(ValueError):
            ZDistribution().cut(0)


if __name__ == "__main__":
    unittest.main()
