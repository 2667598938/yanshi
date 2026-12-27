"""删除后保留幂等键和签名，原回执中的相应正文替换为墓碑。"""

import json


def scrub(text, revisions):
    receipt = json.loads(text)
    changed = False
    for item in receipt.get("changed", []):
        version = revisions.get(item["id"])
        if version is not None and item["revision"] < version and item.get("record") is not None:
            item.update(record=None, revision=version)
            changed = True
    if changed:
        return json.dumps(receipt, ensure_ascii=False)
    return text
