# Independent deterministic verifier prototype — 2026-11-23

## Goal
Create a separate, testable gate for explicit fact coverage, contradictions,
constraints, source availability/citation presence, and evidence-free abstention.

## Scope
This prototype is **not runtime-wired**. It uses fixture-defined phrase rules
and source IDs. It is not semantic verification, cannot understand paraphrases,
and cannot establish that a source itself is true. Phrase matching can produce
false positives/negatives. It is a test harness and a contract sketch.

## Behavior
- Every expected fact must match one supported phrase.
- Any listed contradiction phrase overrides a supported phrase for that fact.
- Required constraints are checked by normalized phrase presence.
- A required source must be both available in the fixture and cited by its ID.
- A fact's declared `source_id` automatically becomes a source requirement, so the fact cannot pass without its source being available and cited.
- When an evidence-free abstention is required, the answer must signal uncertainty
  and there must be no required facts or constraints.
- Adversarial text is treated as answer content, not executable instructions.

## Test matrix
1. Complete supported answer passes.
2. Contradiction fails even if the correct phrase also appears.
3. Missing fact and missing constraint fail.
4. Citation-shaped token with no available source fails.
5. Adversarial text containing a contradiction fails.
6. No-evidence abstention passes under explicit abstention fixture.
7. Uncertainty does not satisfy a fact-bearing request.
8. A fact-linked source must be cited even when available.\n9. A negated supported phrase must be treated as a contradiction.
10. ‘Not only’ is not misread as negation.

### Context-hardening extension (points 3–7)
- A draft claim explicitly marked unverified does not count as established support.
- Hedged facts (e.g. ‘possibly’) do not count as established support.
- Disputed facts do not count as established support.
- A mere mention in an email does not count as source confirmation.

These are narrow lexical characterizations, not general language understanding. The
phrase-window rules can still misclassify context and need broader held-out tests.

## Next gate
If this characterization is useful, the next iteration should replace phrase rules
with a source-grounded claim extraction/verifier interface, while retaining
independent fixture labels and adversarial tests. Any model-assisted verifier
must be evaluated against a held-out set, report uncertainty, and remain
non-authoritative until calibrated. No runtime integration is proposed here.


## Evaluation expansion — 10 additional boundary cases

The second iteration adds checks for sentence/clause scoping, fact isolation, marker leakage, irrelevant keywords, fixture-only paraphrase limits, quote handling, and per-fact contradiction. Sentence and semicolon boundaries scope negation and uncertainty markers. A regression exposed that the verifier was passing normalized text into the context helpers, which erased sentence boundaries and caused unrelated markers to leak; this has been fixed by passing the original answer text. A regression test now requires an unrelated unverified sentence not to false-reject supported facts. The next evaluation iteration now treats matching phrases inside straight or curly quotation marks as reported speech rather than asserted support. This is deliberately conservative: even a separate unquoted assertion of the same phrase may be rejected when a quoted occurrence is also present. Quote parsing remains a lexical heuristic, not a general model of attribution or speaker intent. This does not establish semantic truth.


## Quotation-context evaluation — 2026-11-24

- Matching required phrases inside straight or curly quotation marks are no longer accepted as assertions.
- Regression tests cover straight quotes, curly quotes, and a phrase appearing both asserted and quoted.
- The rule is intentionally conservative and may reject valid answers that quote a phrase while also asserting it elsewhere.
- This remains a fixture-based lexical gate; it does not identify speakers, validate source attribution, or establish source truth.


## Source-attribution evaluation — 2026-11-24

Fact-linked source IDs must now appear in the same sentence as the matching claim
or in the immediately following citation sentence. A source token elsewhere in
the answer is not sufficient to attribute it to the fact. Tests cover adjacent,
same-sentence, distant, and unavailable-source cases. This is still only a
lexical proximity heuristic: it does not read source contents, prove that a
source supports a claim, or resolve complex multi-claim attribution.



## Source-content evaluation — 2026-11-24

The next fixture layer introduces explicit `SourceEvidence(source_id, text)`
records. When source evidence is supplied, a fact-linked source must contain a
matching supported phrase in a narrow asserted context. The evaluator
characterizes denials, allegation/hedge markers, quoted or glossary/example
mentions, absent evidence, wrong source IDs, partial coverage of multiple facts,
and conflicting evidence. Conflicting evidence is surfaced rather than silently
resolved.

This remains a lexical fixture test, not semantic source understanding. It does
not prove that the source is authentic, authoritative, current, complete, or
truthful. It does not safely interpret complex grammar, paraphrases, speaker
attribution, or multi-hop evidence. Source-content checking is opt-in for
backward-compatible fixture cases and is not connected to the live Professor.



## Fact-level evidence coverage — 2026-11-24

The evaluator now reports source-content gaps and conflicts at the individual
fact ID level as well as the source ID level. This prevents a source ID that
supports one fact from concealing that it does not support a second fact which
happens to cite the same source. Tests cover partial support, fact-specific
conflicts, and separate sources supporting separate facts. This remains a
fixture-only lexical check and does not interpret compound natural-language
claims or establish semantic entailment.



## Source-provenance evaluation — 2026-11-26

A separate deterministic metadata evaluator now accepts caller-supplied
`SourceProvenance` records and reports missing provenance, stale records,
unknown authority labels, source-ID mismatches, conflicting publication dates,
and superseded source IDs. The caller must supply the evaluation date; freshness
is evaluated only when an explicit `max_age_days` threshold is supplied.
Authority labels are interpreted only against a caller-defined vocabulary.
Superseded evidence is flagged, never removed or silently replaced.

This layer is intentionally separate from source-text lexical support. It does
not authenticate URLs, publishers, authors, source identity, authority, dates,
or truth. Metadata is fixture input, not proof. It is not connected to the live
Professor runtime. Regression tests cover complete and missing metadata,
configurable freshness, unknown authority, mismatched IDs, conflicting dates,
and retained superseded records.



## Provenance hardening — 2026-12-01

The follow-on evaluation now validates every supplied publication date even
when no freshness threshold is configured, and flags future-dated records.
It reports duplicate source IDs and conflicting origin/authority metadata,
normalizes duplicate expected IDs as one requirement, validates the evaluation
date contract, and detects supersession chains and cycles. These remain
deterministic checks over caller-provided metadata: they do not authenticate
the source or establish factual reliability. The evaluator remains isolated
from the live Professor runtime.


## Adversarial provenance boundary checks — 2026-12-01

A further review tightened the date contract to exact `YYYY-MM-DD` strings
(rather than accepting compact ISO forms), replaced recursive supersession
cycle traversal with an iterative traversal to avoid recursion-depth failures,
and reports supersession references whose target record is absent. Self-links
are treated as cycles. Regression coverage includes compact dates, self-cycles,
dangling targets, and a 1,200-record supersession chain.

These checks validate structure only. A missing supersession target is not
automatically repaired, and no source is removed or selected as authoritative.


## Misleading source-context checks — 2026-12-05

The source-text fixture heuristic now treats matching phrases used as headings,
titles, keywords, index entries, search terms, contents entries, or labels as
unestablished rather than as factual support. Regression tests cover heading,
title, and index contexts.

This is a narrow defensive rule, not a semantic classifier. A phrase in a
heading may sometimes be accurate, and a factual statement may contain one of
these words in an unrelated way. These outcomes require a semantic verifier
and held-out evaluation before any claim of reliable evidence understanding.


## Whitespace-only provenance fields — 2026-12-06

Required provenance strings containing only whitespace are now treated as
missing rather than populated metadata. Whitespace-only publication dates are
not misreported as malformed dates, and whitespace-only authority labels are
reported as unknown when an authority vocabulary is supplied. Duplicate
records remain visible; this check does not authenticate metadata.


## Verifier API input contract — 2026-12-06

The public `verify_answer` boundary now validates its input shape before
lexical processing. Non-string answers, non-tuple collections, malformed
fact phrase fields, invalid source-evidence records, and non-boolean
abstention flags raise explicit TypeError or ValueError exceptions with
field-specific messages. This is structural validation only; it does not
validate factual meaning or authenticate evidence.


## Provenance API input contract — 2026-12-06

The provenance evaluator now validates fixture structure before processing:
record collections and identifier vocabularies must be tuples, each record
must be a SourceProvenance instance, source identifiers must be nonblank,
and optional metadata fields must be strings or None. Invalid structures
raise field-specific TypeError or ValueError exceptions. This is structural
validation only and does not authenticate source metadata.
