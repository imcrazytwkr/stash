"""Unit tests for PathMap and LockFile (plan_tests.md §4.2)."""

import unittest

from lib.path_map import PathMap
from models import LinkType, LockFile, NodeRef


class PathMapTest(unittest.TestCase):

    def test_add_rejects_duplicate_key(self):
        pm = PathMap()
        pm.add(["a"], 1)
        with self.assertRaises(KeyError):
            pm.add(["a"], 2)

    def test_put_overwrites(self):
        pm = PathMap()
        pm.put(["a"], 1)
        pm.put(["a"], 2)
        self.assertEqual(pm.get(["a"]), 2)

    def test_get_returns_default_on_miss(self):
        pm = PathMap()
        self.assertIsNone(pm.get(["missing"]))
        self.assertEqual(pm.get(["missing"], "default"), "default")

    def test_is_empty(self):
        pm = PathMap()
        self.assertTrue(pm.is_empty())
        pm.add(["a"], 1)
        self.assertFalse(pm.is_empty())


class LockFileTest(unittest.TestCase):

    def test_put_rejects_non_symlink(self):
        lf = LockFile()
        with self.assertRaises(ValueError):
            lf.put(["a"], NodeRef.for_file(["a"]))

    def test_put_tracks_modules(self):
        lf = LockFile()
        lf.put(["a"], NodeRef.for_link(["a"], "m1"))
        lf.put(["b"], NodeRef.for_link(["b"], "m2"))
        self.assertEqual(set(lf.module_names()), {"m1", "m2"})
        self.assertEqual([n.strpath for n in lf.module_files("m1")], ["a"])

    def test_put_moving_key_reassigns_module(self):
        lf = LockFile()
        lf.put(["a"], NodeRef.for_link(["a"], "m1"))
        lf.put(["a"], NodeRef.for_link(["a"], "m2"))
        self.assertEqual(set(lf.module_names()), {"m2"})
        self.assertEqual([n.strpath for n in lf.module_files("m2")], ["a"])
        self.assertEqual(list(lf.module_files("m1")), [])


if __name__ == "__main__":
    unittest.main()
