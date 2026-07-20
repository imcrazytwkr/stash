"""Unit tests for lib.file_node (plan_tests.md §4.1).

Exercises the prefix trie directly: common-prefix counting, insert (simple,
diverging split, prefix-of-existing), find, foldability (squash) and leaf
enumeration.
"""

import unittest

from errors import PrefixError
from lib.file_node import FileNode, get_common_prefix_length
from models import LinkType


class CommonPrefixLengthTest(unittest.TestCase):

    def test_identical(self):
        self.assertEqual(get_common_prefix_length(["a", "b", "c"], ["a", "b", "c"]), 3)

    def test_prefix_of(self):
        self.assertEqual(get_common_prefix_length(["a", "b"], ["a", "b", "c", "d"]), 2)

    def test_disjoint(self):
        self.assertEqual(get_common_prefix_length(["a", "b"], ["x", "y"]), 0)

    def test_empty(self):
        self.assertEqual(get_common_prefix_length([], ["a"]), 0)
        self.assertEqual(get_common_prefix_length([], []), 0)


class InsertTest(unittest.TestCase):

    def test_simple_insert_returns_leaf(self):
        root = FileNode.create_root()
        node = root.insert(["a"], LinkType.SYMLINK, "m1")
        self.assertIs(node, root.edges["a"])
        self.assertEqual(node.file_type, LinkType.SYMLINK)
        self.assertEqual(node.module_name, "m1")

    def test_empty_prefix_into_dir_returns_self(self):
        root = FileNode.create_root()
        self.assertIs(root.insert([], LinkType.DIR), root)

    def test_empty_prefix_into_non_dir_raises_prefix_error(self):
        root = FileNode.create_root()
        leaf = root.insert(["a"], LinkType.SYMLINK, "m1")
        with self.assertRaises(PrefixError):
            leaf.insert([], LinkType.SYMLINK, "m1")

    def test_adding_child_to_non_dir_raises(self):
        root = FileNode.create_root()
        leaf = root.insert(["a"], LinkType.SYMLINK, "m1")
        with self.assertRaises(ValueError):
            leaf.insert(["b"], LinkType.SYMLINK, "m1")

    def test_diverging_paths_split_into_shared_dir(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        root.insert(["d", "b"], LinkType.SYMLINK, "m1")
        d = root.edges["d"]
        self.assertEqual(d.file_type, LinkType.DIR)
        self.assertEqual(set(d.edges), {"a", "b"})

    def test_dir_prefix_of_existing_wraps_it(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        d = root.insert(["d"], LinkType.DIR)
        self.assertEqual(d.file_type, LinkType.DIR)
        self.assertIn("a", d.edges)

    def test_non_dir_prefix_of_existing_raises_prefix_error(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        with self.assertRaises(PrefixError):
            root.insert(["d"], LinkType.SYMLINK, "m1")


class FindTest(unittest.TestCase):

    def test_hit(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        node = root.find(["d", "a"])
        self.assertIsNotNone(node)
        self.assertEqual(node.file_type, LinkType.SYMLINK)

    def test_miss(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        self.assertIsNone(root.find(["x"]))
        self.assertIsNone(root.find(["d", "z"]))

    def test_empty_prefix_returns_none(self):
        self.assertIsNone(FileNode.create_root().find([]))


class SquashTest(unittest.TestCase):

    def test_leaf_symlink_not_foldable(self):
        root = FileNode.create_root()
        leaf = root.insert(["a"], LinkType.SYMLINK, "m1")
        self.assertFalse(leaf.can_squash())

    def test_dir_of_same_module_symlinks_folds(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        root.insert(["d", "b"], LinkType.SYMLINK, "m1")
        d = root.edges["d"]
        self.assertTrue(d.can_squash())
        d.squash()
        self.assertEqual(d.file_type, LinkType.SYMLINK)
        self.assertEqual(d.module_name, "m1")
        self.assertTrue(d.is_leaf())

    def test_dir_of_different_modules_not_foldable(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        root.insert(["d", "b"], LinkType.SYMLINK, "m2")
        self.assertFalse(root.edges["d"].can_squash())

    def test_dir_with_non_symlink_child_not_foldable(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        root.insert(["d", "f"], LinkType.FILE)
        self.assertFalse(root.edges["d"].can_squash())


class IterleavesTest(unittest.TestCase):

    def test_leaves_after_inserts(self):
        root = FileNode.create_root()
        root.insert(["a"], LinkType.SYMLINK, "m1")
        root.insert(["d", "b"], LinkType.SYMLINK, "m1")
        self.assertEqual(sorted(n.strpath for n in root.leaves()), ["a", "d/b"])

    def test_leaves_after_squash(self):
        root = FileNode.create_root()
        root.insert(["d", "a"], LinkType.SYMLINK, "m1")
        root.insert(["d", "b"], LinkType.SYMLINK, "m1")
        root.edges["d"].squash()
        leaves = root.leaves()
        self.assertEqual([n.strpath for n in leaves], ["d"])
        self.assertEqual(leaves[0].module_name, "m1")

    def test_unfold_symlink_on_deeper_insert(self):
        root = FileNode.create_root()
        folded = root.insert(["d1"], LinkType.SYMLINK, "m1")
        self.assertEqual(folded.file_type, LinkType.SYMLINK)

        # Inserting a deeper path unfolds the symlink into a directory
        root.insert(["d1", "c"], LinkType.SYMLINK, "m2")
        d1 = root.edges["d1"]
        self.assertEqual(d1.file_type, LinkType.DIR)
        self.assertIsNone(d1.module_name)
        self.assertIn("c", d1.edges)


if __name__ == "__main__":
    unittest.main()
