"""Generate immutable per-run Personal evidence from real pytest XML, never turn skips into passes."""
import hashlib,json,os,re,subprocess,xml.etree.ElementTree as ET
from pathlib import Path

root=Path.cwd()
xml=root/"personal-ai-junit.xml"
if not xml.exists():
    raise SystemExit("Independent test XML missing; cannot manufacture a test result")
tree=ET.parse(xml)
tests=[]
for node in tree.iter("testcase"):
    failure=node.find("failure")
    error=node.find("error")
    skipped=node.find("skipped")
    status="failed" if failure is not None or error is not None else "blocked" if skipped is not None else "passed"
    message=(failure if failure is not None else error if error is not None else skipped)
    tests.append({"name":node.attrib.get("name"),"class":node.attrib.get("classname"),
                  "seconds":node.attrib.get("time"),"status":status,
                  "message":message.attrib.get("message","") if message is not None else ""})
cases={}
for i in range(1,21):
    case="PG-T"+str(i).zfill(2)
    rows=[row for row in tests if case in row["name"].replace("_","-")]
    statuses={row["status"] for row in rows}
    cases[case]={"status":"failed" if "failed" in statuses else "blocked" if "blocked" in statuses else "passed_scoped" if statuses else "not_run",
                 "subtest_names":[row["name"] for row in rows]}
base=os.environ["AUDIT_BASE_SHA"]
head=os.environ["AUDIT_SOURCE_SHA"]
files=subprocess.check_output(["git","diff","--name-only","-z",base,"HEAD"]).decode("utf-8").split("\0")
files=[name for name in files if name]
repo=root.parent
source_hashes={name:hashlib.sha256((repo/name).read_bytes()).hexdigest() for name in files if (repo/name).is_file()}
result={"baseline_sha":base,"reviewed_head_sha":head,"actual_checkout_sha":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        "command":"python -m pytest app/tests/personal_ai -q -ra --junitxml=personal-ai-junit.xml",
        "environment":"GitHub Actions isolated synthetic runner; prior Cloud workspace not used",
        "scope":"Approved-invariant tests and Proposed AI-D13 gaps distinguished; scoped pass is not whole-feature acceptance",
        "counts":{s:sum(row["status"]==s for row in tests) for s in ("passed","failed","blocked")},
        "cases":cases,"tests":tests,"reviewed_changed_files":files,"sha256":source_hashes,
        "release_recommendation":"blocked" if any(row["status"]!="passed" for row in tests) else "requires_remaining_review"}
(root/"personal-ai-results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
paths=[root/name for name in ("personal-ai-junit.xml","personal-ai-pytest.log","personal-ai-results.json")]
(root/"personal-ai-SHA256SUMS").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n" for p in paths))
summary=json.dumps({"baseline":base,"head":head,"counts":result["counts"],"cases":cases,"release_recommendation":result["release_recommendation"]},ensure_ascii=False,indent=2)
print("PERSONAL_AUDIT_RESULT\n"+summary)
print((root/"personal-ai-SHA256SUMS").read_text())
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as file:file.write("# Personal AI Independent Audit\n\n```json\n"+summary+"\n```\n\nSkips are blocked dependencies; passes cover only listed subtests.\n")
