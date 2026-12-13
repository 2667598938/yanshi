"""Compare committed dependency inputs and optional Actions logs with #235 batch 12.

Offline evidence comparison only. Never runs package managers or changes locks.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOBS = {
    "web/package.json": "4b4793d47c229f66355643b626764ddc32eb817b",
    "web/package-lock.json": "103fa5593ebd014065b8b3d84fd7b9f0dd35e3f3",
    "server/requirements.lock": "a810960794b66e00300a41bbc57b577382ddfbe7",
}
COMMAND = "##[group]Run npm audit --audit-level=high --registry=https://registry.npmjs.org"
BASELINE = {
    "command": COMMAND,
    "summary": "5 moderate severity vulnerabilities",
    "severity": ["Severity: moderate", "Severity: moderate"],
    "paths": sorted("node_modules/" + name for name in (
        "glob", "minimatch", "js-beautify", "editorconfig", "@vue/test-utils",
    )),
    "advisories": sorted([
        "glob/GHSA-qxr8-q827-836c", "glob/GHSA-c6wh-w8c3-cv3g",
        "minimatch/GHSA-g3hv-75wg-m249", "minimatch/GHSA-c859-jr93-m5j4",
    ]),
}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=ROOT, text=True, stderr=subprocess.PIPE
    ).strip()


def inputs(ref):
    oid = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    files = git("ls-tree", oid, "--", *BLOBS)
    blobs = {}
    for line in files.splitlines():
        meta, path = line.split("\t", 1)
        blobs[path] = meta.split()[-1]
    return oid, blobs


def report(log):
    # gh run view --log prefixes each UTC timestamp with the job and step.
    lines = [
        re.sub(r"^.*?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", line).strip()
        for line in re.sub(r"\x1b\[[0-9;]*m", "", log).splitlines()
    ]
    starts = [i for i, line in enumerate(lines)
              if re.match(r"##\[group\]Run npm audit(?: |$)", line)]
    if len(starts) != 1:
        raise ValueError("expected one explicit npm audit step")
    start = starts[0]
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("##[group]")), len(lines))
    step = lines[start:end]
    summaries = [line for line in step if re.fullmatch(
        r"found 0 vulnerabilities|[0-9]+ (?:.* )?vulnerabilit(?:y|ies)(?: \(.*\))?", line
    )]
    if len(summaries) != 1 or any(s.lower().startswith(("npm error", "npm err!")) for s in step):
        raise ValueError("missing, ambiguous or failed audit result")
    summary = summaries[0]
    body = step[:step.index(summary)]
    if summary != "found 0 vulnerabilities" and body.count("# npm audit report") != 1:
        raise ValueError("missing or ambiguous npm audit report")
    advisories = []
    package = None
    for i, line in enumerate(body):
        if line.startswith("Severity:"):
            package = body[i - 1].split(" ")[0]
        for advisory in re.findall(r"GHSA-[\w-]+", line):
            advisories.append(f"{package}/{advisory}")
    return {
        "command": step[0],
        "summary": summary,
        "severity": sorted(s for s in body if s.startswith("Severity:")),
        "paths": sorted(s for s in body if s.startswith("node_modules/")),
        "advisories": sorted(advisories),
    }


def compare(label, expected, actual):
    changes = [key for key, value in expected.items() if actual.get(key) != value]
    print(label, "changed" if changes else "matches baseline")
    for key in changes:
        if key == "command":
            print("  command differs from the expected audit threshold or registry")
        else:
            print(f"  {key}: {expected[key]} -> {actual.get(key, 'missing')}")
    return bool(changes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("refs", nargs="*", default=["HEAD"])
    parser.add_argument("--log", action="append", type=Path, default=[],
                        help="frontend Actions job log (repeat for multiple jobs)")
    args = parser.parse_args(argv)
    changed = False
    label = ""
    try:
        for ref in args.refs:
            label = ref
            oid, blobs = inputs(ref)
            changed |= compare(f"{ref} {oid}", BLOBS, blobs)
        if not args.log:
            print("Inputs only. No audit report checked.")
        for path in args.log:
            label = path
            result = report(path.read_text(encoding="utf-8-sig"))
            changed |= compare(f"{path} ({result['summary']})", BASELINE, result)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Cannot compare {label}: {exc}", file=sys.stderr)
        return 2
    return int(changed)


if __name__ == "__main__":
    sys.exit(main())
