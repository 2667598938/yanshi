"""Exercise the documentation check with synthetic input and the actual checkout."""

import unittest

from check_docs import ARCHIVE_INDEX, BASELINE, audit, check


class DocumentationTests(unittest.TestCase):
    def test_relative_files_directories_fragments_and_code(self):
        docs = {
            "docs/guide.md": (
                "[home](../README.md#setup) ![icon](art/a%20b.png)\n"
                "[dir](art/) [ref](#heading) [outside](https://example.org)\n"
                "`[literal](absent)`\n~~~md\n[example](absent)\n~~~\n"
            )
        }
        errors, count, _ = check(set(docs) | {"README.md", "docs/art/a b.png"}, docs)
        self.assertEqual((errors, count), ([], 3))

    def test_case_and_directory_escape(self):
        docs = {"docs/page.md": "[x](../readme.md)\n[y](../../README.md)"}
        errors, _, _ = check(set(docs) | {"README.md"}, docs)
        self.assertEqual(len(errors), 2)
        self.assertIn("docs/page.md:2", errors[1])

    def test_new_section_article_needs_an_index_entry(self):
        docs = {"docs/operations/README.md": "", "docs/operations/new.md": "# new"}
        self.assertIn("missing entry", check(set(docs), docs)[0][0])
        docs["docs/operations/README.md"] = "[new](new.md)"
        self.assertFalse(check(set(docs), docs)[0])

    def test_archived_target_needs_a_real_path_and_a_working_index(self):
        source = f"{BASELINE}/review-archives/F5/README.md"
        target = f"{BASELINE}/spec/one.md"
        docs = {source: "[one](spec/one.md)", ARCHIVE_INDEX: "",
                "docs/history/README.md": "[index](source-links.md)"}
        self.assertTrue(check(set(docs) | {target}, docs)[0])
        docs[ARCHIVE_INDEX] = "[one](../specification-baseline/spec/one.md)"
        self.assertTrue(check(set(docs), docs)[0])
        self.assertEqual(check(set(docs) | {target}, docs), ([], 3, 1))

    def test_repository_documentation(self):
        errors, summary = audit()
        self.assertFalse(errors, summary + "\n" + "\n".join(errors))


if __name__ == "__main__":
    unittest.main()
