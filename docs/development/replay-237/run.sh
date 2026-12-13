#!/usr/bin/env bash
# From the repository root, use only trusted commits and local dependencies.
set -euo pipefail
if [[ $# -lt 2 || $# -gt 3 || ! $1 =~ ^(start|completion)$ ]]; then
  echo "Usage: bash $0 start|completion REV [OTHER_REV]" >&2
  exit 2
fi
basis=$1
first=$(git rev-parse --verify --end-of-options "$2^{commit}")
tree=$(git rev-parse "$first^{tree}")
if [[ $# == 3 ]]; then
  second=$(git rev-parse --verify --end-of-options "$3^{commit}")
  tree=$(git merge-tree --write-tree "$first" "$second")
fi
echo "basis=$basis first=$first second=${second:-none} tree=$tree"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git archive "$tree" web | tar -x -C "$tmp"
cp docs/development/replay-237/attribution.js "$tmp/web/tests/attribution.test.js"
cd "$tmp/web"
if [[ -n ${WEB_DEPS:-} ]]; then
  # This probe imports only the data module. Permit the historical lock without matter-js.
  node --input-type=module <<'JS'
import { deepStrictEqual } from 'node:assert'
import { readFileSync } from 'node:fs'
const read = path => JSON.parse(readFileSync(path, 'utf8'))
const target = read('package-lock.json')
const supplied = read(process.env.WEB_DEPS + '/package-lock.json')
if (!supplied.packages['node_modules/matter-js']) {
  delete target.packages['node_modules/matter-js']
  delete target.packages[''].dependencies['matter-js']
}
deepStrictEqual(target, supplied)
JS
  cp -R "$WEB_DEPS/node_modules" .
else
  npm ci --offline --ignore-scripts --no-audit --no-fund
fi
tests=(tests/attribution.test.js)
if [[ $basis == completion ]]; then
  tests+=(tests/focus-day-projection.test.js)
  test -f "${tests[1]}"
fi
DAY_BASIS=$basis ./node_modules/.bin/vitest run --silent=false "${tests[@]}"
