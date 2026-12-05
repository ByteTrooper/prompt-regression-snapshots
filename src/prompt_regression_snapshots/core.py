"""Golden-snapshot regression checks for LLM replies.

LLM output is never byte-identical, so a plain diff is useless. Each snapshot
carries rules that say what may change:

  * ``mask``: regexes whose matches are replaced by a placeholder before
    comparing (order ids, dates, timestamps),
  * ``min_similarity``: difflib ratio on the normalised text (1.0 = exact),
  * ``must_contain`` / ``must_not_contain``: phrases that must or must not appear,
  * ``numbers``: numbers in the golden text must appear in the new text, within
    ``number_tolerance`` (relative).
  * ``max_words``: optional length cap, useful for voice replies.

Pure standard library. It does not call any model: you pass in the outputs.
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

_WS = re.compile(r"\s+")
_NUM = re.compile(r"(?<![\w-])-?\d+(?:[.,]\d+)?")


@dataclass
class Rules:
    mask: List[str] = field(default_factory=list)
    min_similarity: float = 1.0
    must_contain: List[str] = field(default_factory=list)
    must_not_contain: List[str] = field(default_factory=list)
    numbers: bool = False
    number_tolerance: float = 0.0
    max_words: Optional[int] = None

    @classmethod
    def from_dict(cls, d: dict) -> "Rules":
        known = set(cls.__dataclass_fields__)
        extra = set(d) - known
        if extra:
            raise ValueError(f"unknown rule(s): {sorted(extra)}")
        r = cls(**d)
        if not 0.0 <= r.min_similarity <= 1.0:
            raise ValueError("min_similarity must be within 0..1")
        if r.number_tolerance < 0:
            raise ValueError("number_tolerance must be >= 0")
        return r


@dataclass
class CaseResult:
    case_id: str
    passed: bool
    similarity: float = 1.0
    reasons: List[str] = field(default_factory=list)
    diff: str = ""


def apply_masks(text: str, mask: Optional[List[str]] = None) -> str:
    # placeholders contain no digits, so masked ids never count as numbers
    for i, pat in enumerate(mask or []):
        text = re.sub(pat, f"<mask{chr(97 + i % 26)}>", text)
    return text


def normalize(text: str, mask: Optional[List[str]] = None) -> str:
    return _WS.sub(" ", apply_masks(text, mask)).strip().lower()


def _numbers(text: str) -> List[float]:
    out = []
    for m in _NUM.findall(text):
        out.append(float(m.replace(",", ".")))
    return out


def compare(case_id: str, golden: str, new: str, rules: Rules) -> CaseResult:
    g, n = normalize(golden, rules.mask), normalize(new, rules.mask)
    sim = difflib.SequenceMatcher(None, g, n).ratio()
    reasons: List[str] = []
    if sim < rules.min_similarity:
        reasons.append(f"similarity {sim:.3f} < {rules.min_similarity:.3f}")
    low = n
    for phrase in rules.must_contain:
        if phrase.lower() not in low:
            reasons.append(f"missing required phrase: {phrase!r}")
    for phrase in rules.must_not_contain:
        if phrase.lower() in low:
            reasons.append(f"contains forbidden phrase: {phrase!r}")
    if rules.numbers:
        new_nums = _numbers(apply_masks(new, rules.mask))
        for want in _numbers(apply_masks(golden, rules.mask)):
            ok = any(abs(x - want) <= rules.number_tolerance * max(abs(want), 1e-12) for x in new_nums)
            if not ok:
                reasons.append(f"number {want:g} not found (tolerance {rules.number_tolerance:g})")
    if rules.max_words is not None and len(new.split()) > rules.max_words:
        reasons.append(f"{len(new.split())} words > max_words {rules.max_words}")
    diff = ""
    if reasons:
        diff = "\n".join(difflib.unified_diff(g.split(), n.split(), "golden", "new", lineterm="", n=2))
    return CaseResult(case_id, not reasons, sim, reasons, diff)


def _load(path) -> Dict[str, dict]:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def check_all(snapshot_path, outputs: Dict[str, str]) -> List[CaseResult]:
    """Compare ``outputs`` (case id -> new reply) with the stored snapshots.

    A case in the snapshot file with no output counts as a failure. An output
    with no snapshot is a failure too: record it with update_snapshots first.
    """
    snaps = _load(snapshot_path)
    results: List[CaseResult] = []
    for cid, snap in snaps.items():
        if cid not in outputs:
            results.append(CaseResult(cid, False, 0.0, ["no output for this case"]))
            continue
        results.append(compare(cid, snap["text"], outputs[cid], Rules.from_dict(snap.get("rules", {}))))
    for cid in outputs:
        if cid not in snaps:
            results.append(CaseResult(cid, False, 0.0, ["no snapshot recorded (run update)"]))
    return results


def update_snapshots(snapshot_path, outputs: Dict[str, str], rules: Optional[Dict[str, dict]] = None) -> int:
    """Write outputs as the new goldens. Existing rules are kept unless new ones are given."""
    snaps = _load(snapshot_path)
    rules = rules or {}
    for cid, text in outputs.items():
        keep = snaps.get(cid, {}).get("rules", {})
        r = rules.get(cid, keep)
        Rules.from_dict(r)  # validate
        snaps[cid] = {"text": text, "rules": r}
    Path(snapshot_path).write_text(json.dumps(snaps, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return len(outputs)
