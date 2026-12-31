"""Offline checks only. Never load local settings or contact LiveKit."""

import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SfuDefaults(unittest.TestCase):
    def test_server_default_is_literal_false(self):
        tree = ast.parse((ROOT / "server/app/config.py").read_text(encoding="utf-8"))
        defaults = [
            ast.literal_eval(field.value)
            for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Settings"
            for field in node.body if isinstance(field, ast.AnnAssign)
            and isinstance(field.target, ast.Name) and field.target.id == "room_sfu_enabled"
        ]
        self.assertEqual(len(defaults), 1)
        self.assertIs(defaults[0], False)

    def test_examples_explicitly_disable_sfu(self):
        for path in ("server/.env.example", "deploy/azure/server.env.example",
                     "deploy/aliyun/server.env.example"):
            with self.subTest(path=path):
                lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
                values = [line.strip() for line in lines
                          if line.partition("=")[0].strip().lower() == "room_sfu_enabled"]
                self.assertEqual(values, ["ROOM_SFU_ENABLED=false"])
