"""Isolated deterministic fact-verifier prototype; not wired into runtime.

This intentionally checks fixture-defined phrase evidence, not semantics.
"""
from dataclasses import dataclass
import re


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _phrase_present(text: str, phrase: str) -> bool:
    """Match a normalized phrase as a whole token sequence, not a substring."""
    phrase_tokens = _norm(phrase).split()
    if not phrase_tokens:
        return False
    text_tokens = _norm(text).split()
    width = len(phrase_tokens)
    return any(
        text_tokens[index:index + width] == phrase_tokens
        for index in range(len(text_tokens) - width + 1)
    )


def _sentences(text: str) -> tuple[str, ...]:
    return tuple(_norm(part) for part in re.split(r"[.!?;]+", text) if _norm(part))


def _negated_phrase_present(text: str, phrase: str) -> bool:
    """Detect narrow negation within the same sentence/semicolon clause."""
    phrase_tokens = _norm(phrase).split()
    if not phrase_tokens:
        return False
    for tokens in (sentence.split() for sentence in _sentences(text)):
        for i in range(len(tokens) - len(phrase_tokens) + 1):
            if tokens[i:i + len(phrase_tokens)] != phrase_tokens:
                continue
            prefix = tokens[max(0, i - 3):i]
            if prefix[-2:] == ["not", "only"]:
                continue
            if prefix[-1:] in (["not"], ["never"], ["without"], ["no"]):
                return True
            if any(prefix[-n:] == pattern for n, pattern in (
                (2, ["did", "not"]), (2, ["does", "not"]),
                (2, ["do", "not"]), (2, ["is", "not"]),
                (2, ["was", "not"]), (3, ["does", "not", "record"]),
                (3, ["did", "not", "record"]), (3, ["do", "not", "record"]),
            )):
                return True
    return False


def _quoted_phrase_present(text: str, phrase: str) -> bool:
    """Treat a matching phrase inside straight/curly quotation marks as reported speech."""
    phrase_tokens = _norm(phrase).split()
    if not phrase_tokens:
        return False
    for sentence in _sentences(text):
        tokens = sentence.split()
        for i in range(len(tokens) - len(phrase_tokens) + 1):
            if tokens[i:i + len(phrase_tokens)] != phrase_tokens:
                continue
            # Locate the original phrase in its sentence and check quote parity.
            original_parts = re.split(r"[.!?;]+", text)
            for part in original_parts:
                normalized_part = _norm(part)
                if not _phrase_present(normalized_part, phrase):
                    continue
                before = part.lower().find(phrase.lower())
                if before >= 0:
                    prefix = part[:before]
                    suffix = part[before + len(phrase):]
                    if prefix.count('"') % 2 or suffix.count('"') % 2:
                        return True
                    if prefix.count("'") % 2 or suffix.count("'") % 2:
                        return True
                    if prefix.count("“") > prefix.count("”") or suffix.count("”") > suffix.count("“"):
                        return True
    return False


def _source_near_phrase(text: str, phrase: str, source_id: str) -> bool:
    """Require a source token in the claim sentence or its immediately following citation sentence."""
    parts = [part for part in re.split(r"[.!?;]+", text) if _norm(part)]
    phrase_norm = _norm(phrase)
    source_pattern = re.compile(r"(?<![A-Z0-9_-])" + re.escape(source_id) + r"(?![A-Z0-9_-])", re.IGNORECASE)
    for index, part in enumerate(parts):
        if not _phrase_present(part, phrase):
            continue
        for candidate in parts[index:index + 2]:
            if source_pattern.search(candidate):
                return True
    return False


def _unestablished_phrase_present(text: str, phrase: str) -> bool:
    """Detect narrow hedge/claim/mention context within a sentence/clause."""
    phrase_tokens = _norm(phrase).split()
    markers = {
        "possibly", "maybe", "alleged", "allegedly", "claimed", "claim",
        "claims", "draft", "unverified", "disputed", "mention", "mentions",
        "mentioned", "speculative", "uncertain", "example", "glossary",
        "illustrative", "hypothetical", "heading", "title", "keyword",
        "index", "search", "contents", "label",
    }
    for sentence in _sentences(text):
        tokens = sentence.split()
        for i in range(len(tokens) - len(phrase_tokens) + 1):
            if tokens[i:i + len(phrase_tokens)] != phrase_tokens:
                continue
            prefix = tokens[max(0, i - 3):i]
            suffix = tokens[i + len(phrase_tokens):i + len(phrase_tokens) + 4]
            if markers.intersection(prefix) or markers.intersection(suffix):
                return True
    return False

@dataclass(frozen=True)
class SourceEvidence:
    """Explicit source text supplied by a deterministic evaluation fixture."""
    source_id: str
    text: str


@dataclass(frozen=True)
class Fact:
    fact_id: str
    supported_phrases: tuple[str, ...]
    contradiction_phrases: tuple[str, ...] = ()
    source_id: str | None = None


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    supported_fact_ids: tuple[str, ...]
    missing_fact_ids: tuple[str, ...]
    contradicted_fact_ids: tuple[str, ...]
    missing_constraints: tuple[str, ...]
    missing_source_ids: tuple[str, ...]
    abstention_required: bool = False
    unsupported_source_ids: tuple[str, ...] = ()
    conflicting_source_ids: tuple[str, ...] = ()
    unsupported_fact_ids: tuple[str, ...] = ()
    conflicting_fact_ids: tuple[str, ...] = ()


def _source_phrase_status(text: str, phrase: str) -> str:
    """Return supported, denied, unestablished, or absent using narrow lexical rules."""
    normalized = _norm(text)
    phrase_norm = _norm(phrase)
    if not phrase_norm or not _phrase_present(text, phrase):
        return "absent"
    if _negated_phrase_present(text, phrase):
        return "denied"
    if _unestablished_phrase_present(text, phrase) or _quoted_phrase_present(text, phrase):
        return "unestablished"
    return "supported"


def _validate_verify_inputs(
    answer: object,
    facts: object,
    required_constraints: object,
    available_source_ids: object,
    required_source_ids: object,
    source_evidence: object,
    abstention_required: object,
) -> None:
    """Reject malformed verifier inputs before lexical processing."""
    if not isinstance(answer, str):
        raise TypeError("answer must be a string")
    if not isinstance(abstention_required, bool):
        raise TypeError("abstention_required must be a boolean")
    for name, value in (
        ("facts", facts),
        ("required_constraints", required_constraints),
        ("available_source_ids", available_source_ids),
        ("required_source_ids", required_source_ids),
        ("source_evidence", source_evidence),
    ):
        if not isinstance(value, tuple):
            raise TypeError(f"{name} must be a tuple")
    for index, fact in enumerate(facts):
        if not isinstance(fact, Fact):
            raise TypeError(f"facts[{index}] must be a Fact")
        if not isinstance(fact.fact_id, str) or not fact.fact_id.strip():
            raise ValueError(f"facts[{index}].fact_id must be a nonblank string")
        for field_name, phrases in (
            ("supported_phrases", fact.supported_phrases),
            ("contradiction_phrases", fact.contradiction_phrases),
        ):
            if not isinstance(phrases, tuple) or any(
                not isinstance(item, str) or not item.strip() for item in phrases
            ):
                raise ValueError(
                    f"facts[{index}].{field_name} must be a tuple of nonblank strings"
                )
        if fact.source_id is not None and (
            not isinstance(fact.source_id, str) or not fact.source_id.strip()
        ):
            raise ValueError(f"facts[{index}].source_id must be None or a nonblank string")
    for name, values in (
        ("required_constraints", required_constraints),
        ("available_source_ids", available_source_ids),
        ("required_source_ids", required_source_ids),
    ):
        if any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError(f"{name} must contain only nonblank strings")
    for index, evidence in enumerate(source_evidence):
        if not isinstance(evidence, SourceEvidence):
            raise TypeError(f"source_evidence[{index}] must be SourceEvidence")
        if not isinstance(evidence.source_id, str) or not evidence.source_id.strip():
            raise ValueError(f"source_evidence[{index}].source_id must be nonblank")
        if not isinstance(evidence.text, str):
            raise TypeError(f"source_evidence[{index}].text must be a string")


def verify_answer(
    answer: str,
    *,
    facts: tuple[Fact, ...],
    required_constraints: tuple[str, ...] = (),
    available_source_ids: tuple[str, ...] = (),
    required_source_ids: tuple[str, ...] = (),
    source_evidence: tuple[SourceEvidence, ...] = (),
    abstention_required: bool = False,
) -> VerificationResult:
    """Verify against explicit, fixture-owned phrase rules and source IDs."""
    _validate_verify_inputs(
        answer, facts, required_constraints, available_source_ids,
        required_source_ids, source_evidence, abstention_required,
    )
    normalized = _norm(answer)
    supported, missing, contradicted = [], [], []
    for fact in facts:
        matches = any(_phrase_present(answer, p) for p in fact.supported_phrases)
        negated_matches = any(
            _negated_phrase_present(answer, p) for p in fact.supported_phrases
        )
        unestablished_matches = any(
            _unestablished_phrase_present(answer, p)
            or _quoted_phrase_present(answer, p)
            for p in fact.supported_phrases
        )
        conflicts = any(_phrase_present(answer, p) for p in fact.contradiction_phrases)
        if conflicts or negated_matches:
            contradicted.append(fact.fact_id)
        elif unestablished_matches:
            missing.append(fact.fact_id)
        elif matches:
            supported.append(fact.fact_id)
        else:
            missing.append(fact.fact_id)

    missing_constraints = tuple(
        c for c in required_constraints if not _phrase_present(answer, c)
    )
    available = set(available_source_ids)
    cited = set(re.findall(r"\b[A-Z][A-Z0-9_-]*\b", answer))
    fact_source_ids = tuple(f.source_id for f in facts if f.source_id)
    source_requirements = tuple(dict.fromkeys((*required_source_ids, *fact_source_ids)))
    missing_sources_list = [
        sid for sid in source_requirements
        if sid not in available or sid not in cited
    ]
    # A fact-linked source must be cited beside its claim, not merely elsewhere in the answer.
    for fact in facts:
        if fact.source_id and fact.source_id in available and not any(
            _source_near_phrase(answer, phrase, fact.source_id)
            for phrase in fact.supported_phrases
        ):
            if fact.source_id not in missing_sources_list:
                missing_sources_list.append(fact.source_id)
    missing_sources = tuple(missing_sources_list)

    unsupported_source_ids: list[str] = []
    conflicting_source_ids: list[str] = []
    unsupported_fact_ids: list[str] = []
    conflicting_fact_ids: list[str] = []
    if source_evidence:
        evidence_by_id: dict[str, list[SourceEvidence]] = {}
        for evidence in source_evidence:
            evidence_by_id.setdefault(evidence.source_id, []).append(evidence)
        for fact in facts:
            if not fact.source_id:
                continue
            matching_phrases = [
                phrase for phrase in fact.supported_phrases
                if _phrase_present(answer, phrase)
            ]
            if not matching_phrases:
                continue
            evidence_items = evidence_by_id.get(fact.source_id, [])
            if not evidence_items:
                if fact.source_id not in unsupported_source_ids:
                    unsupported_source_ids.append(fact.source_id)
                unsupported_fact_ids.append(fact.fact_id)
                continue
            statuses = [
                _source_phrase_status(item.text, phrase)
                for item in evidence_items
                for phrase in matching_phrases
            ]
            has_support = "supported" in statuses
            has_conflicting_evidence = any(
                status in ("denied", "unestablished") for status in statuses
            )
            # Absence means this record says nothing about the fact; it is not
            # contradictory evidence and must not create a conflict.
            if has_support and has_conflicting_evidence:
                if fact.source_id not in conflicting_source_ids:
                    conflicting_source_ids.append(fact.source_id)
                conflicting_fact_ids.append(fact.fact_id)
            elif not has_support:
                if fact.source_id not in unsupported_source_ids:
                    unsupported_source_ids.append(fact.source_id)
                unsupported_fact_ids.append(fact.fact_id)

    # An abstention-only fixture passes only when there are no required facts,
    # no required constraints, and the answer explicitly signals inability.
    # Require whole-token phrases so words like "unknownness" cannot satisfy abstention.
    abstains = any(_phrase_present(normalized, phrase) for phrase in (
        "cannot verify", "not enough evidence", "unknown", "i do not know"
    ))
    abstention_ok = (not abstention_required) or (
        abstains and not facts and not required_constraints
    )
    passed = (
        not missing and not contradicted and not missing_constraints
        and not missing_sources and not unsupported_source_ids
        and not conflicting_source_ids and abstention_ok
    )
    return VerificationResult(
        passed=passed,
        supported_fact_ids=tuple(supported),
        missing_fact_ids=tuple(missing),
        contradicted_fact_ids=tuple(contradicted),
        missing_constraints=missing_constraints,
        missing_source_ids=missing_sources,
        abstention_required=abstention_required,
        unsupported_source_ids=tuple(unsupported_source_ids),
        conflicting_source_ids=tuple(conflicting_source_ids),
        unsupported_fact_ids=tuple(unsupported_fact_ids),
        conflicting_fact_ids=tuple(conflicting_fact_ids),
    )


# Provenance evaluation is deliberately separate from lexical claim support.
# It validates only caller-supplied metadata; it cannot authenticate a source.
from datetime import date


def _nonblank(value: str | None) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class SourceProvenance:
    """Caller-supplied provenance metadata for one source record."""
    source_id: str
    origin: str | None = None
    published_at: str | None = None
    authority_label: str | None = None
    supersedes_source_id: str | None = None


@dataclass(frozen=True)
class ProvenanceResult:
    missing_provenance_ids: tuple[str, ...] = ()
    stale_source_ids: tuple[str, ...] = ()
    unknown_authority_source_ids: tuple[str, ...] = ()
    mismatched_source_ids: tuple[str, ...] = ()
    conflicting_date_source_ids: tuple[str, ...] = ()
    superseded_source_ids: tuple[str, ...] = ()
    invalid_publication_date_source_ids: tuple[str, ...] = ()
    conflicting_origin_source_ids: tuple[str, ...] = ()
    conflicting_authority_source_ids: tuple[str, ...] = ()
    duplicate_source_ids: tuple[str, ...] = ()
    supersession_cycle_source_ids: tuple[str, ...] = ()
    unresolved_supersession_target_source_ids: tuple[str, ...] = ()


def _validate_provenance_inputs(
    records: object,
    expected_source_ids: object,
    known_authority_labels: object,
) -> None:
    """Reject malformed provenance fixture structures before evaluation."""
    for name, value in (
        ("records", records),
        ("expected_source_ids", expected_source_ids),
        ("known_authority_labels", known_authority_labels),
    ):
        if not isinstance(value, tuple):
            raise TypeError(f"{name} must be a tuple")
    for name, values in (
        ("expected_source_ids", expected_source_ids),
        ("known_authority_labels", known_authority_labels),
    ):
        if any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError(f"{name} must contain only nonblank strings")
    for index, record in enumerate(records):
        if not isinstance(record, SourceProvenance):
            raise TypeError(f"records[{index}] must be SourceProvenance")
        if not isinstance(record.source_id, str) or not record.source_id.strip():
            raise ValueError(f"records[{index}].source_id must be a nonblank string")
        for field_name in (
            "origin", "published_at", "authority_label", "supersedes_source_id"
        ):
            value = getattr(record, field_name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"records[{index}].{field_name} must be a string or None")


def evaluate_source_provenance(
    records: tuple[SourceProvenance, ...],
    *,
    expected_source_ids: tuple[str, ...],
    as_of_date: str,
    max_age_days: int | None = None,
    known_authority_labels: tuple[str, ...] = (),
) -> ProvenanceResult:
    """Evaluate caller-supplied fixture metadata, without authenticating sources.

    Dates are validated regardless of whether a freshness threshold is set.
    Freshness is assessed only with an explicit non-negative max_age_days.
    Authority labels are checked only against the caller's vocabulary.
    Duplicate and conflicting records are reported, never silently collapsed.
    Superseded records remain visible; cycles are reported explicitly.
    """
    _validate_provenance_inputs(records, expected_source_ids, known_authority_labels)
    if not isinstance(as_of_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of_date):
        raise ValueError("as_of_date must be a valid ISO date (YYYY-MM-DD)")
    try:
        as_of = date.fromisoformat(as_of_date)
    except ValueError as exc:
        raise ValueError("as_of_date must be a valid ISO date (YYYY-MM-DD)") from exc
    if max_age_days is not None and (
        not isinstance(max_age_days, int) or isinstance(max_age_days, bool)
        or max_age_days < 0
    ):
        raise ValueError("max_age_days must be a non-negative integer or None")

    expected = set(expected_source_ids)
    by_id: dict[str, list[SourceProvenance]] = {}
    for record in records:
        by_id.setdefault(record.source_id, []).append(record)

    record_ids = set(by_id)
    missing: set[str] = set()
    stale: set[str] = set()
    unknown_authority: set[str] = set()
    invalid_dates: set[str] = set()
    conflicting_dates: set[str] = set()
    conflicting_origins: set[str] = set()
    conflicting_authorities: set[str] = set()
    duplicates = {sid for sid, items in by_id.items() if len(items) > 1}
    mismatched = record_ids.symmetric_difference(expected)

    for source_id in sorted(expected | record_ids):
        source_records = by_id.get(source_id, [])
        if not source_records:
            missing.add(source_id)
            continue

        dates = {record.published_at for record in source_records if _nonblank(record.published_at)}
        origins = {record.origin for record in source_records if _nonblank(record.origin)}
        authorities = {
            record.authority_label for record in source_records if _nonblank(record.authority_label)
        }
        if len(dates) > 1:
            conflicting_dates.add(source_id)
        if len(origins) > 1:
            conflicting_origins.add(source_id)
        if len(authorities) > 1:
            conflicting_authorities.add(source_id)

        for record in source_records:
            if not _nonblank(record.origin) or not _nonblank(record.published_at) or not _nonblank(record.authority_label):
                missing.add(source_id)

            published = None
            if _nonblank(record.published_at):
                if not isinstance(record.published_at, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", record.published_at):
                    invalid_dates.add(source_id)
                    missing.add(source_id)
                else:
                    try:
                        published = date.fromisoformat(record.published_at)
                    except ValueError:
                        invalid_dates.add(source_id)
                        missing.add(source_id)

            if published is not None:
                age = (as_of - published).days
                if age < 0 or (max_age_days is not None and age > max_age_days):
                    stale.add(source_id)

            if known_authority_labels and (
                not _nonblank(record.authority_label)
                or record.authority_label not in known_authority_labels
            ):
                unknown_authority.add(source_id)

    supersession_edges = {
        (record.source_id, record.supersedes_source_id)
        for record in records
        if record.supersedes_source_id
    }
    superseded = {old_id for _, old_id in supersession_edges if old_id in record_ids}
    unresolved_targets = {
        old_id for _, old_id in supersession_edges if old_id not in record_ids
    }

    # Iterative depth-first traversal avoids recursion limits on long chains.
    graph: dict[str, set[str]] = {}
    for newer_id, older_id in supersession_edges:
        if older_id in record_ids:
            graph.setdefault(newer_id, set()).add(older_id)
    cycle_nodes: set[str] = set()
    state: dict[str, int] = {}  # 0/unseen, 1/on current path, 2/complete
    for root in sorted(graph):
        if state.get(root, 0) != 0:
            continue
        path: list[str] = [root]
        positions: dict[str, int] = {root: 0}
        state[root] = 1
        stack = [(root, iter(sorted(graph.get(root, ())))) ]
        while stack:
            node, children = stack[-1]
            try:
                child = next(children)
            except StopIteration:
                stack.pop()
                state[node] = 2
                positions.pop(node, None)
                path.pop()
                continue
            child_state = state.get(child, 0)
            if child_state == 1:
                cycle_nodes.update(path[positions[child]:])
            elif child_state == 0:
                state[child] = 1
                positions[child] = len(path)
                path.append(child)
                stack.append((child, iter(sorted(graph.get(child, ())))))

    return ProvenanceResult(
        missing_provenance_ids=tuple(sorted(missing)),
        stale_source_ids=tuple(sorted(stale)),
        unknown_authority_source_ids=tuple(sorted(unknown_authority)),
        mismatched_source_ids=tuple(sorted(mismatched)),
        conflicting_date_source_ids=tuple(sorted(conflicting_dates)),
        superseded_source_ids=tuple(sorted(superseded)),
        invalid_publication_date_source_ids=tuple(sorted(invalid_dates)),
        conflicting_origin_source_ids=tuple(sorted(conflicting_origins)),
        conflicting_authority_source_ids=tuple(sorted(conflicting_authorities)),
        duplicate_source_ids=tuple(sorted(duplicates)),
        supersession_cycle_source_ids=tuple(sorted(cycle_nodes)),
        unresolved_supersession_target_source_ids=tuple(sorted(unresolved_targets)),
    )
