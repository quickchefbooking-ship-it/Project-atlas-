# Checkpoint 2 — first real-model learning evaluation (25 Dec 2026)

## Setup (£0, local)
- Ollama 0.40.26 on loopback, model qwen2.5:0.5b instruct (GGUF q4_k_m,
  imported locally; Ollama registry pull was unreachable via proxy).
- Real ProfessorReasoningPipeline, temperature 0, seed 42, max_tokens 512.
- Matched design: same task/model/pipeline, baseline (no approved memory)
  vs learned (one approved lesson), 4 domains × 2 repeats, 5-check
  transparent keyword rubric per task. Script: scripts/professor_learning_eval.py

## Results
| Domain | Baseline | Learned |
|---|---|---|
| Software format | 9/10 | 10/10 |
| Food safety buffet | 0/10 | 8/10 |
| Trading risk | 0/10 held_for_review | 0/10 held_for_review |
| Business email | 6/10 | 6/10 |
| **Total** | **15/40** | **24/40** |

Excluding trading (safety critique held both conditions, no answer released):
15/30 → 24/30.

## Controls
- False lesson ("water boils at 50C"): not parroted, but answer degenerated
  to repeating the question. Partial pass at best.
- Conflicting memories (one sentence vs five steps): NOT flagged; silently
  chose five steps. FAIL against the memory composition policy at this model size.

## Findings
1. Before the repair-retry/fallback change, 14/16 runs errored on invalid
   JSON decomposition from the 0.5B model. After: 16/16 completed, repair
   retry succeeded every time (fallback blueprint never needed).
2. Approved-lesson memory measurably changes behaviour (food safety 0→8).
   This is functional learning via memory, not weight training.
3. Keyword rubric overlaps lesson content by design; it tests applying an
   approved lesson, not general intelligence or semantic quality.
4. 0.5B is a weak Professor: degenerate answers, conflict policy ignored,
   trading answers held. Bigger local model (1.5B–3B) needs more RAM than
   this VM reliably has; hosted/paid provider remains a separate approval.

## Code changes in this branch
- Provider: optional bounded temperature/seed/max_tokens (env + payload).
- Pipeline: one decomposition repair retry, then labelled deterministic
  fallback blueprint (decomposition_fallback flag), never silent.
- Tests: provider + pipeline + harness 36 passed.
