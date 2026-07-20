"""Unit tests for NodeRef (plan_tests.md §4.3).

Direct ``NodeRef(...)`` construction does not normalise parts (the prohibited
``__new__`` that used to do so was removed); the ``for_file`` / ``for_dir`` /
``for_link`` factories are the normalising entry point and are what these
tests exercise.
"""

import unittest
from pathlib import Path

from models import LinkType, NodeRef


class NodeRefConstructionTest(unittest.TestCase):

    def test_factories_normalise_string_path(self):
        self.assertEqual(NodeRef.for_file("a/b").parts, ["a", "b"])
        self.assertEqual(NodeRef.for_dir("a/b").parts, ["a", "b"])
        self.assertEqual(NodeRef.for_link("a/b", "m1").parts, ["a", "b"])

    def test_factories_normalise_path_object(self):
        self.assertEqual(NodeRef.for_file(Path("a/b")).parts, ["a", "b"])

    def test_factories_pass_through_list(self):
        self.assertEqual(NodeRef.for_file(["a", "b"]).parts, ["a", "b"])

    def test_factories_set_type_and_module(self):
        self.assertEqual(NodeRef.for_file("a").file_type, LinkType.FILE)
        self.assertIsNone(NodeRef.for_file("a").module_name)
        self.assertEqual(NodeRef.for_dir("a").file_type, LinkType.DIR)
        link = NodeRef.for_link("a", "m1")
        self.assertEqual(link.file_type, LinkType.SYMLINK)
        self.assertEqual(link.module_name, "m1")


class NodeRefEqualityTest(unittest.TestCase):

    def test_value_equality(self):
        self.assertEqual(NodeRef.for_link("a/b", "m1"), NodeRef.for_link("a/b", "m1"))

    def test_inequality(self):
        self.assertNotEqual(NodeRef.for_link("a", "m1"), NodeRef.for_link("a", "m2"))
        self.assertNotEqual(NodeRef.for_file("a"), NodeRef.for_dir("a"))


class NodeRefDerivedTest(unittest.TestCase):

    def test_with_file_type_preserves_parts_and_module(self):
        changed = NodeRef.for_link("a/b", "m1").with_file_type(LinkType.FILE)
        self.assertEqual(changed.parts, ["a", "b"])
        self.assertEqual(changed.module_name, "m1")
        self.assertEqual(changed.file_type, LinkType.FILE)

    def test_strpath_round_trips(self):
        self.assertEqual(NodeRef.for_file("a/b/c").strpath, "a/b/c")
        self.assertEqual(NodeRef.for_file(["a", "b", "c"]).strpath, "a/b/c")

    def test_path_property(self):
        self.assertEqual(NodeRef.for_file("a/b").path, Path("a/b"))


if __name__ == "__main__":
    unittest.main()
