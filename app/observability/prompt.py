from __future__ import annotations

import hashlib


def prompt_metadata(template: str, prompt_id: str, version: str = "1") -> dict[str, str]:
    return {
        "prompt_id": prompt_id,
        "prompt_version": version,
        "prompt_hash": hashlib.sha256(template.encode("utf-8")).hexdigest(),
    }
