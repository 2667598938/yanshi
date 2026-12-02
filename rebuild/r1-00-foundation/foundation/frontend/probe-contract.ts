// TypeScript compile and runtime probe only; no Vue package or generated business API.
type ProbeHealth = { environment: 'synthetic'; process: 'available'; dependency_readiness: 'not_assessed' };
function validateHealth(raw: unknown): raw is ProbeHealth {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return false;
  const obj = raw as Record<string, unknown>;
  return Object.keys(obj).length === 3 && obj.environment === 'synthetic' &&
    obj.process === 'available' && obj.dependency_readiness === 'not_assessed';
}
const cases: Array<[unknown, boolean]> = [
  [{environment:'synthetic',process:'available',dependency_readiness:'not_assessed'},true],
  [{environment:'production',process:'available',dependency_readiness:'not_assessed'},false],
  [{environment:'synthetic',process:'available',dependency_readiness:'ready'},false],
  [{environment:'synthetic',process:'available',dependency_readiness:'not_assessed',token:'synthetic'},false],
  [null,false], [[],false], ['ok',false], [{environment:'synthetic'},false]
];
for (const [value, expected] of cases) if (validateHealth(value) !== expected) throw new Error('probe contract mismatch');
console.log(JSON.stringify({passed: cases.length, scope:'typescript-only', vue:'not_installed'}));
