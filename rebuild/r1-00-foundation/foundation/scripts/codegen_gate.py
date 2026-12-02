"""An unconditional denial gate for R1-00; never generates client files."""
import json
from pathlib import Path


def result() -> dict:
    lock = json.loads((Path(__file__).resolve().parents[1] / 'contracts/openapi-gate.json').read_text())
    return {'allowed': False, 'gate': lock['gate'], 'reason': 'FORMAL_CONTRACT_NOT_APPROVED',
            'source_volumes': len(lock['files']), 'historical_original_pass': lock['historical_original_meta_schema_pass'],
            'new_codegen_files': 0}


if __name__ == '__main__':
    print(json.dumps(result(), sort_keys=True))
    raise SystemExit(2)
