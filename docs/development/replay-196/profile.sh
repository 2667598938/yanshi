#!/usr/bin/env bash
# From the repository root, with main's Python environment and installed web modules.
set -euo pipefail
py=$(command -v "${1:?pass the Python executable}")
[[ "$py" = /* ]] || py="$PWD/$py"
modules=$(cd "${2:?pass web/node_modules}" && pwd -P)
test -x "$modules/.bin/vitest"
fixtures=docs/development/replay-196
dates=f49fceea4462de5c6de270a5c29db95bc4cc07cd
school=7192cedb682587079ab9f6fa95d113dfcd50b8df
refs=(
  "$dates" "$school"
  4266e13f07094095e95f55a3fcb6c2b8f65ae507
  89aee4c75d0fcfc61aec987359e27d28b3112d67
  82329decb6ee7ae238042fa256ab4f87926cc8eb
  9a89aa829fca8bf29982ea04f6562b4abd1bd34e
  0fb4da41a97b8a457e907e0101f81b5b0265f262
)
for ref in "${refs[@]}"; do
  git --no-replace-objects cat-file -e "$ref^{commit}"
done
work=$(mktemp -d)
work=$(cd "$work" && pwd -P)
echo "Evidence: $work"
for ref in "${refs[@]}"; do
  tag=${ref:0:8}
  echo "$tag"
  dir="$work/$tag"
  mkdir "$dir"
  git --no-replace-objects archive "$ref" server web | tar -x -C "$dir"
  cp "$fixtures/dates.py" "$dir/server/app/tests/"
  (
    cd "$dir/server"
    env -i HOME="$work" PATH="$PATH" ENVIRONMENT=test DATABASE_URL=sqlite:///:memory: \
      "$py" -m pytest -q --tb=short app/tests/dates.py app/tests/test_onboarding_register.py \
      app/tests/test_group_v1.py::test_personal_time_nodes_sync_delete_and_validation
  )
  ln -s "$modules" "$dir/web/node_modules"
  tests="$dir/web/tests"
  # No live catalog, notification or profile requests. Only affect this temporary export.
  printf '\nglobalThis.fetch = async () => { throw new Error("offline fixture") }\n' >> "$tests/setup.js"
  cp "$fixtures/home-dates.js" "$tests/home-dates.test.js"
  cases=(tests/home-dates.test.js)
  if [[ "$ref" != "$school" ]]; then
    git --no-replace-objects show "$dates:web/tests/onboarding-view.test.js" > "$tests/date.test.js"
    cases+=(tests/date.test.js)
  fi
  if [[ "$ref" != "$dates" ]]; then
    git --no-replace-objects show "$school:web/tests/profile-daily-goal.test.js" > "$tests/school.test.js"
    cat "$fixtures/school-state.js" >> "$tests/school.test.js"
    cases+=(tests/school.test.js)
  fi
  rc=0
  (
    cd "$dir/web" || exit 2
    env -i HOME="$work" PATH="$PATH" SCHOOL_REF="$tag" node_modules/.bin/vitest run \
      "${cases[@]}" --reporter=json --outputFile="$dir/views.json"
  ) || rc=$?
  "$py" - "$dir/views.json" "$tag" "$rc" <<'PY'
import json
from pathlib import Path
import sys

path, tag, code = sys.argv[1:]
report = json.loads(Path(path).read_text(encoding="utf-8"))
tests = [test for suite in report["testResults"] for test in suite["assertionResults"]]
failed = [test for test in tests if test["status"] == "failed"]
passed = sum(test["status"] == "passed" for test in tests)
expected = {
    "可以分别略过未知日期和梦校，继续填写科目和时间": "2027-12-25",
    "当前账号未选梦校时，名片与设置不显示设备上旧账号的记录": "北京大学",
}
if tag in ("f49fceea", "7192cedb"):
    expected = {}
total = {"f49fceea": 6, "7192cedb": 10}.get(tag, 14)
print(f"{tag} views: {passed}/{total}, Vitest exit {code}")
if (len(tests) != total or passed != total - len(expected)
        or len(failed) != len(expected) or int(code) != int(bool(expected))
        or {t["title"] for t in failed} != set(expected)
        or any(expected[t["title"]] not in t["failureMessages"][0] for t in failed)):
    raise SystemExit(f"Unexpected snapshot, inspect {path}")
PY
done
