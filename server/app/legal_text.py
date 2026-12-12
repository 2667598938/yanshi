"""Active immutable policy edition. New releases add an edition, never edit the old text."""

import hashlib
import json

from .legal_text_20261029 import DISCLAIMER, LEGAL_VERSION, PRIVACY, TERMS


def legal_manifest():
    texts = {"terms": TERMS, "privacy": PRIVACY, "disclaimer": DISCLAIMER}
    documents = {
        key: {"version": LEGAL_VERSION, "sha256": hashlib.sha256(text.encode()).hexdigest()}
        for key, text in texts.items()
    }
    identity = hashlib.sha256(
        json.dumps(documents, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {"version": LEGAL_VERSION, **texts, "documents": documents, "document_set_id": identity}
