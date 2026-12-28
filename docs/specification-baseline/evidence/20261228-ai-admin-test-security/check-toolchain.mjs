import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createRequire } from 'node:module'

// Run from web after npm ci. Keep the package checks on the exact test toolchain.
const fromWeb = createRequire(resolve('package.json'))
const beautify = createRequire(fromWeb.resolve('js-beautify'))
const config = createRequire(beautify.resolve('editorconfig'))
const tmp = mkdtempSync(join(tmpdir(), 'yanshi-toolchain-'))
try {
  mkdirSync(join(tmp, 'src'))
  writeFileSync(join(tmp, '.editorconfig'), 'root = true\n[src/*.{js,ts}]\nindent_style = space\nindent_size = 3\n')
  writeFileSync(join(tmp, 'src/input.js'), 'function test(){return 1;}')
  writeFileSync(join(tmp, 'src/exclude.txt'), 'unrelated')
  assert.deepEqual(beautify('glob').globSync('src/*.{js,ts}', { cwd: tmp }), ['src/input.js'])
  assert.equal(config('minimatch').minimatch('src/input.js', 'src/*.{js,ts}'), true)
  assert.equal(config('semver').satisfies('1.2.3', '^1.2.0'), true)
  execFileSync(resolve('node_modules/.bin/js-beautify'), ['--editorconfig', '--replace', 'src/*.js'], {
    cwd: tmp,
    encoding: 'utf8',
  })
  assert.equal(readFileSync(join(tmp, 'src/input.js'), 'utf8').trim(), 'function test() {\n   return 1;\n}')
  console.log('PASS glob, minimatch, semver and js-beautify with EditorConfig')
} finally {
  rmSync(tmp, { recursive: true, force: true })
}
