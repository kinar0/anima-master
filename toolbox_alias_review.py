"""Lossless alias merging for offline Toolbox maintenance batches."""
from __future__ import annotations

import unicodedata


def alias_key(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def merge_aliases(current, proposed, removals=None):
    """Omission is not rejection; only a reasoned, explicit removal deletes."""
    removals = {} if removals is None else removals
    if not isinstance(removals, dict) or any(
        alias not in current or not isinstance(reason, str) or not reason.strip()
        for alias, reason in removals.items()
    ):
        raise ValueError('旧别名删除须对应现有别名，并填写逐项理由')
    removed_keys = {alias_key(a) for a in removals}
    if any(alias_key(a) in removed_keys for a in proposed):
        raise ValueError('同一别名不能同时采纳和删除')
    unique = {}
    for alias in [*(a for a in current if alias_key(a) not in removed_keys), *proposed]:
        unique.setdefault(alias_key(alias), alias.strip())
    return list(unique.values())
