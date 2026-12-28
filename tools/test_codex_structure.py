"""Repository layout checks run in the existing, dependency-free tools CI job."""

import ast
import csv
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class RepositoryStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        cls.files = {Path(path.decode()) for path in paths.split(b"\0") if path}
        cls.targets = cls.files | {parent for path in cls.files for parent in path.parents}

    def test_relative_markdown_links_resolve_in_checkout(self):
        """Do not rely on files present only on a developer's machine."""
        for path in sorted(self.files):
            if path.suffix != ".md":
                continue
            text = (ROOT / path).read_text(encoding="utf-8")
            text = re.sub(r"^```.*?^```[ \t]*$", "", text, flags=re.M | re.S)
            for raw in re.findall(r"\[[^\]\n]*\]\(([^)\n]+)\)", text):
                url = urlsplit(raw.split(' "', 1)[0].strip("<>"))
                if url.scheme or url.netloc or not url.path:
                    continue
                with self.subTest(source=path.as_posix(), link=raw):
                    dest = (ROOT / path.parent / unquote(url.path)).resolve().relative_to(ROOT)
                    self.assertTrue(dest in self.targets, f"{path} links to missing {dest}")

    def test_archived_paths_are_unique_and_recoverable_by_object_id(self):
        # Shallow CI clones lack historical Git objects. The full restore command
        # and base commit are recorded in docs/history/README.md.
        seen = set()
        with (ROOT / "docs/history/archive.tsv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                path = Path(row["path"])
                self.assertFalse(path.is_absolute() or ".." in path.parts)
                self.assertNotIn(path, seen)
                self.assertRegex(row["git_blob"], r"^[0-9a-f]{40}$")
                self.assertGreaterEqual(int(row["bytes"]), 0)
                seen.add(path)
        self.assertTrue(seen)

    def test_generated_preview_and_local_data_are_untracked(self):
        for path in self.files:
            self.assertFalse({"node_modules", ".venv", "__pycache__"} & set(path.parts), str(path))
            self.assertFalse(path.name == ".env" or path.suffix in {".sqlite", ".sqlite3"}, str(path))
        self.assertFalse(Path("web/public/previews/ai-neural.html") in self.files)
        self.assertTrue(Path("web/scripts/neural-demo.template.html") in self.files)

    def test_retired_server_imports_do_not_return(self):
        retired = re.compile(r"^app\.(routers|schemas|services)(\.|$)")
        for path in self.files:
            if path.suffix != ".py" or path.parts[0] != "server":
                continue
            module = ast.parse((ROOT / path).read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(module):
                if isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                else:
                    continue
                for name in names:
                    self.assertIsNone(retired.match(name), f"{path}:{node.lineno} imports {name}")

    def test_deployment_uses_shared_image_definitions(self):
        for file in ("deploy/azure/ci-smoke.sh", ".github/workflows/release-azure.yml"):
            text = (ROOT / file).read_text(encoding="utf-8")
            for image in ("api", "web"):
                dockerfile = f"deploy/images/Dockerfile.{image}"
                self.assertIn(dockerfile, text)
                self.assertTrue(Path(dockerfile) in self.files)
        web = (ROOT / "deploy/images/Dockerfile.web").read_text(encoding="utf-8")
        for config in re.findall(r"^COPY .*?(deploy/\S+\.conf) ", web, re.M):
            self.assertTrue(Path(config) in self.files, config)


if __name__ == "__main__":
    unittest.main()
