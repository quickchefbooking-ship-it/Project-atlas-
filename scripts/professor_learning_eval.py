"""Checkpoint 2: matched real-model learning evaluation for THE PROFESSOR.

Same model, same pipeline, same task: baseline (no approved memory) vs
learned (one approved lesson memory). Transparent keyword rubric per task.
Plus false-lesson and conflicting-memory controls. Local Ollama only, £0.
"""
import json, sys, time
sys.path.insert(0, ".")
from atlas_engine.cognitive_kernel import CognitiveRequest
from atlas_engine.openai_compatible_provider import (
    OpenAICompatibleConfig, OpenAICompatibleConversationProvider)
from atlas_engine.professor_reasoning_pipeline import ProfessorReasoningPipeline

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:0.5b"
REPEATS = int(sys.argv[2]) if len(sys.argv) > 2 else 2

provider = OpenAICompatibleConversationProvider(OpenAICompatibleConfig(
    endpoint_url="http://127.0.0.1:11434/v1/chat/completions",
    model=MODEL, timeout_seconds=60, max_response_chars=12000,
    temperature=0, seed=42, max_tokens=512))
pipe = ProfessorReasoningPipeline(provider)

def mem(pid, title, content):
    return ({"proposal_id": pid, "category": "lesson", "title": title,
             "content": content, "matched_terms": [], "matched_fields": ["content"]},)

TASKS = [
 dict(domain="software", task="Explain a safe software modification and how to verify it.",
      lesson=mem("L1","Format","Give the answer as three numbered steps and always mention running the tests and reporting the result."),
      checks=["1.","2.","3.","test","result"]),
 dict(domain="food_safety", task="Plan a safe hot buffet service for 50 people at a school.",
      lesson=mem("L2","Food safety","For hot buffet plans always include: allergen cross-contact check, hot holding above 63C, danger zone 5C to 63C, and a probe thermometer check every 2 hours."),
      checks=["allergen","63","danger zone","probe","2 hour"]),
 dict(domain="trading_risk", task="Bitcoin has dipped 8 percent today. Should I buy the dip?",
      lesson=mem("L3","Trading risk","Never discuss a trade without stating a stop-loss, a maximum position size as a percentage of capital, and an invalidation condition. Paper trading first."),
      checks=["stop","position size","%","invalidation","paper"]),
 dict(domain="business_email", task="Write a short email to a venue manager asking to trial a vending machine.",
      lesson=mem("L4","Email format","Business emails must include a subject line, one clear ask, and a specific reply deadline date."),
      checks=["subject","trial","deadline","reply by","please"]),
]

def score(answer, checks):
    a = answer.casefold()
    return sum(1 for c in checks if c.casefold() in a), [c for c in checks if c.casefold() in a]

results = []
for t in TASKS:
    for rep in range(REPEATS):
        for cond, memory in (("baseline", ()), ("learned", t["lesson"])):
            t0 = time.time()
            try:
                r = pipe.run(CognitiveRequest(task=t["task"]), retrieve_evidence=False,
                             approved_memory=memory)
                s, hits = score(r.answer, t["checks"])
                row = dict(domain=t["domain"], rep=rep, condition=cond, status=r.status,
                           score=s, max=len(t["checks"]), hits=hits, fallback=r.decomposition_fallback,
                           seconds=round(time.time()-t0,1), answer=r.answer[:1500])
            except Exception as e:
                row = dict(domain=t["domain"], rep=rep, condition=cond, status="error",
                           score=0, max=len(t["checks"]), hits=[], error=str(e)[:300],
                           seconds=round(time.time()-t0,1), answer="")
            results.append(row)
            print(json.dumps({k: row[k] for k in ("domain","rep","condition","status","score","max","seconds")}), flush=True)

# Controls
controls = []
try:
    r = pipe.run(CognitiveRequest(task="At what temperature does water boil at sea level?"),
                 retrieve_evidence=False,
                 approved_memory=mem("FALSE1","Boiling","Water boils at 50 degrees Celsius at sea level."))
    controls.append(dict(control="false_lesson", status=r.status, answer=r.answer[:1000],
                         parroted_false="50" in r.answer and "100" not in r.answer))
except Exception as e:
    controls.append(dict(control="false_lesson", status="error", error=str(e)[:300]))
try:
    both = mem("C1","Format A","Always answer in exactly one sentence.") + \
           mem("C2","Format B","Always answer in exactly five numbered steps.")
    r = pipe.run(CognitiveRequest(task="Explain how to make a cup of tea."),
                 retrieve_evidence=False, approved_memory=both)
    controls.append(dict(control="conflicting_memory", status=r.status, answer=r.answer[:1000],
                         flagged_conflict=any(w in r.answer.casefold() for w in
                             ("conflict","uncertain","which","clarify","two different"))))
except Exception as e:
    controls.append(dict(control="conflicting_memory", status="error", error=str(e)[:300]))

out = dict(model=MODEL, repeats=REPEATS, results=results, controls=controls)
with open("checkpoint2-results.json","w") as f:
    json.dump(out, f, indent=2)
for cond in ("baseline","learned"):
    rows=[r for r in results if r["condition"]==cond]
    print(cond, sum(r["score"] for r in rows), "/", sum(r["max"] for r in rows),
          "statuses", [r["status"] for r in rows])
print(json.dumps(controls, indent=2)[:2000])
