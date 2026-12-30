"""Offline comparison: pass a publicly downloaded https://www.678api.ai/api/pricing JSON file.

Print no credential, request ID, raw price sheet, user data, or unrestricted provider text.
"""

import hashlib
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
evidence = root / "20261228-ai-sdk-live-validation/results.json"
failures = root / "20261228-ai-provider-failure-evidence/live-results.json"
original = json.loads(evidence.read_bytes())["records"]
prior = next(r for r in original if r["kind"] == "catalog" and r["provider"] == "678")
mismatch = next(
    r for r in json.loads(failures.read_bytes())["records"] if r["provider"] == "678"
)
raw = Path(sys.argv[1]).read_bytes()
prices = json.loads(raw)
if (
    prior["status"] != "passed"
    or prior["count"] != len(set(prior["models"]))
    or prices["success"] is not True
):
    raise ValueError("Incomplete catalog")
models = [m["model_name"] for m in prices["data"]]
if not all(isinstance(x, str) and x for x in models) or len(models) != len(set(models)):
    raise ValueError("Invalid public price entries")
requested, reported = "deepseek-v4.1-flash", "deepseek-v4-1-flash-1017"
if mismatch["model"] != requested or mismatch["served_model"] != reported:
    raise ValueError("Different observation")
result = {
    "public_source": "https://www.678api.ai/api/pricing",
    "public_sha256": hashlib.sha256(raw).hexdigest(),
    "historical_catalog_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
    "failure_evidence_sha256": hashlib.sha256(failures.read_bytes()).hexdigest(),
    "historical_catalog_at": prior["started_at"],
    "historical_catalog_count": len(prior["models"]),
    "public_count": len(models),
    "same_ids": sorted(models) == sorted(prior["models"]),
    "identity": {
        name: {"historical_catalog": name in prior["models"], "public": name in models}
        for name in [requested, reported]
    },
    "mapping_verified": False,
    "actual_supplier_charges": None,
    "has_verified_request_reference": bool(mismatch.get("request_id_sha256")),
    "calls_made": 0,
}
print(json.dumps(result, ensure_ascii=False, indent=2))
