"""Deterministic conflicting-approved-memory detection for THE PROFESSOR.

Checkpoint 2 evidence (25 Dec 2026): at both 0.5B and 1.5B the model
silently chose one of two conflicting approved memories instead of flagging
the conflict, despite the composition policy in the prompt. Policy in a
prompt is not enforcement. This module detects likely conflicts with
deterministic rules so the pipeline can flag them itself; the model is
never the only line of defence.

Conservative by design: a pair is flagged only when the records share a
topic (same category or overlapping content words) AND carry a
contradiction signal (different quantities for the same kind of directive,
antonym directives, or negation of a shared phrase). False negatives are
possible; false positives merely ask the user to clarify.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import combinations

_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "twenty": 20, "hundred": 100,
}
_STOP = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with",
    "always", "never", "must", "should", "exactly", "answer", "use",
    "using", "when", "user", "please", "only", "at", "by", "is", "are",
}
_ANTONYMS = [
    ("always", "never"), ("include", "exclude"), ("allow", "forbid"),
    ("before", "after"), ("more", "less"), ("increase", "decrease"),
    ("enable", "disable"), ("prose", "list"), ("short", "long"),
    ("formal", "informal"), ("yes", "no"),
]
_NEGATIONS = {"not", "never", "no", "dont", "don't", "cannot", "can't", "avoid"}


@dataclass(frozen=True)
class MemoryConflict:
    first_id: str
    second_id: str
    reason: str


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.casefold())


def _content_words(text: str) -> set[str]:
    return {w for w in _words(text) if w not in _STOP and len(w) > 2
            and w not in _NUMBER_WORDS}


def _quantities(text: str) -> set[int]:
    out = set()
    for w in _words(text):
        if w.isdigit():
            out.add(int(w))
        elif w in _NUMBER_WORDS:
            out.add(_NUMBER_WORDS[w])
    return out


def _directive(text: str) -> bool:
    return bool({"always", "never", "must", "exactly", "only"} & set(_words(text)))


def detect_memory_conflicts(records: list[dict]) -> tuple[MemoryConflict, ...]:
    """Return likely pairwise conflicts among approved memory records."""
    conflicts: list[MemoryConflict] = []
    for a, b in combinations(records, 2):
        text_a = f"{a.get('title','')} {a.get('content','')}"
        text_b = f"{b.get('title','')} {b.get('content','')}"
        same_category = bool(a.get("category")) and a["category"] == b.get("category")
        shared = _content_words(text_a) & _content_words(text_b)
        # Format-style directives ("exactly one sentence" vs "exactly five
        # numbered steps") share few content words; treat two quantified
        # directives as same-topic.
        quantified_directives = (
            _directive(text_a) and _directive(text_b)
            and bool(_quantities(text_a)) and bool(_quantities(text_b))
        )
        if not (same_category or len(shared) >= 2 or quantified_directives):
            continue
        reason = None
        qa, qb = _quantities(text_a), _quantities(text_b)
        if qa and qb and qa != qb and (_directive(text_a) or _directive(text_b)):
            reason = f"different quantities {sorted(qa)} vs {sorted(qb)}"
        if reason is None:
            wa, wb = set(_words(text_a)), set(_words(text_b))
            for x, y in _ANTONYMS:
                if (x in wa and y in wb) or (y in wa and x in wb):
                    if shared or same_category:
                        reason = f"opposing directives '{x}' vs '{y}'"
                        break
        if reason is None and shared:
            na = bool(_NEGATIONS & set(_words(text_a)))
            nb = bool(_NEGATIONS & set(_words(text_b)))
            if na != nb and len(shared) >= 3:
                reason = "one record negates a shared instruction"
        if reason:
            conflicts.append(MemoryConflict(
                first_id=str(a.get("proposal_id", "?")),
                second_id=str(b.get("proposal_id", "?")),
                reason=reason,
            ))
    return tuple(conflicts)


def conflict_notice(conflicts: tuple[MemoryConflict, ...]) -> str:
    pairs = "; ".join(
        f"{c.first_id} vs {c.second_id} ({c.reason})" for c in conflicts)
    return (
        "Note: two approved memories conflict and I have not silently "
        f"chosen between them: {pairs}. Please clarify which applies."
    )
