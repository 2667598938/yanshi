"""交接表由仓库源文件重建，不接受评分反推或孤立编号。"""

import unittest
from copy import deepcopy

import handoff


class HandoffTest(unittest.TestCase):
    def test_rebuild(self):
        data = handoff.collect()
        self.assertEqual(data["完成度"], "53.0%")
        self.assertEqual(data["剩余点"], 663)
        self.assertEqual(len(data["F5"]), 555)
        self.assertEqual(len(data["专题"]), 949)
        self.assertEqual(len(data["产品决策"]), 154)
        self.assertEqual(len(data["历史验收"]), 229)
        self.assertGreaterEqual(len(data["测试定位"]), 662)
        self.assertEqual(len(data["验收分组"]), 33)
        self.assertEqual(data["新增正式通过"], 0)

    def test_bad_sources(self):
        base = handoff.baseline()
        for key in ("总点数", "折算点数"):
            bad = deepcopy(base)
            bad[key] += 1
            with self.assertRaises(ValueError):
                handoff.collect(bad)
        with self.assertRaises(ValueError):
            handoff.index([{"id": "same"}] * 2, "id")
