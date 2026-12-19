import unittest

from slugify import slugify


class TestSlugify(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(slugify("Hello,  World!"), "hello-world")
        self.assertEqual(slugify("Release Notes 2.0"), "release-notes-2-0")

    def test_runs_collapse_to_one_hyphen(self):
        self.assertEqual(slugify("a -- b __ c"), "a-b-c")
        self.assertNotIn("--", slugify("x !@#$% y"))

    def test_non_ascii_is_separator(self):
        self.assertEqual(slugify("Caf\u00e9 au lait"), "caf-au-lait")

    def test_no_edge_hyphens(self):
        for t in ["  padded  ", "--x--", "(draft) Intro", "FAQ?"]:
            s = slugify(t)
            self.assertFalse(s.startswith("-"), s)
            self.assertFalse(s.endswith("-"), s)
        self.assertEqual(slugify("(draft) Intro"), "draft-intro")

    def test_max_len(self):
        self.assertEqual(slugify("hello world", max_len=7), "hello-w")
        self.assertEqual(slugify("hello world", max_len=5), "hello")
        # cut lands right after the hyphen -> hyphen dropped too
        self.assertEqual(slugify("hello world", max_len=6), "hello")
        self.assertEqual(slugify("hello world", max_len=100), "hello-world")
        self.assertEqual(slugify("hello world", max_len=1), "h")
        self.assertEqual(slugify("hello world", max_len=None), "hello-world")

    def test_misc(self):
        # empty results
        for bad in ["", "!!!", "   ", "\u00e9\u00e9"]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    slugify(bad)
        # wrong types
        for bad in [None, 42, b"bytes", ["a"]]:
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError):
                    slugify(bad)


if __name__ == "__main__":
    unittest.main()
