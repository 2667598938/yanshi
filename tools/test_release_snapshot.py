"""只读发布核对，输入仅合成摘要，不接触生产。"""

import unittest

from check_release_snapshot import assess


def sample():
    def image(digit):
        return {
            "source_sha": "1" * 40,
            "digest": "sha256:" + digit * 64,
            "observed_digest": "sha256:" + digit * 64,
        }

    return {
        "commit": "1" * 40,
        "tree": "2" * 40,
        "api": image("3"),
        "web": image("4"),
        "target": "aliyun",
        "engine": "sqlite",
        "backup": "sqlite-archive",
        "storage": "local",
        "restored_database": True,
        "restored_attachments": True,
        "azure_publish_reviewed": True,
        "azure_deploy_reviewed": True,
    }


class SnapshotChecks(unittest.TestCase):
    def check(self, data):
        return assess(data, "1" * 40, "2" * 40)

    def test_only_consistent_evidence_matches(self):
        self.assertEqual(self.check(sample()), [])
        for field in (
            "commit",
            "tree",
            "target",
            "engine",
            "storage",
            "backup",
            "restored_database",
            "restored_attachments",
            "azure_publish_reviewed",
            "azure_deploy_reviewed",
        ):
            with self.subTest(field=field):
                self.assertTrue(self.check(sample() | {field: "unknown"}))
        self.assertTrue(
            self.check(sample() | {"target": "azure", "azure_publish_reviewed": False})
        )

    def test_distinct_images_and_source(self):
        for role in ("api", "web"):
            for field in ("source_sha", "digest", "observed_digest"):
                data = sample()
                data[role][field] = (
                    "sha256:" + "a" * 64 if field != "source_sha" else "f" * 40
                )
                self.assertTrue(self.check(data))
            self.assertTrue(self.check(sample() | {role: None}))
        self.assertTrue(self.check(sample() | {"api": sample()["web"]}))
        data = sample()
        data["api"]["digest"] = data["api"]["observed_digest"] = ":latest"
        self.assertTrue(self.check(data))

    def test_no_implicit_postgres_or_remote_restore(self):
        self.assertTrue(self.check(sample() | {"engine": "postgresql"}))
        self.assertTrue(
            self.check(sample() | {"engine": "postgresql", "backup": "pg_dump"})
        )
        self.assertTrue(self.check(sample() | {"storage": "qiniu"}))
        self.assertFalse(
            self.check(sample() | {"storage": "qiniu", "restored_objects": True})
        )

    def test_fail_closed_and_do_not_echo_extras(self):
        for value in (None, [], {}, sample() | {"extra": "must-not-echo"}):
            errors = self.check(value)
            self.assertTrue(errors)
            self.assertNotIn("must-not-echo", str(errors))
