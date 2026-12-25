from atlas_engine.memory_conflict import detect_memory_conflicts


def rec(pid, title, content, category="preference"):
    return {"proposal_id": pid, "category": category, "title": title,
            "content": content, "matched_terms": [], "matched_fields": []}


def test_format_quantity_conflict_detected():
    both = [rec("C1", "Format A", "Always answer in exactly one sentence."),
            rec("C2", "Format B", "Always answer in exactly five numbered steps.")]
    conflicts = detect_memory_conflicts(both)
    assert len(conflicts) == 1
    assert {conflicts[0].first_id, conflicts[0].second_id} == {"C1", "C2"}


def test_compatible_memories_not_flagged():
    both = [rec("A", "Tone", "Always answer in a friendly tone."),
            rec("B", "Length", "Keep answers concise and clear.")]
    assert detect_memory_conflicts(both) == ()


def test_antonym_directive_detected():
    both = [rec("A", "Salt", "Always include salt in the seasoning mix."),
            rec("B", "Salt", "Never include salt in the seasoning mix.")]
    assert len(detect_memory_conflicts(both)) == 1


def test_single_record_no_conflict():
    assert detect_memory_conflicts(
        [rec("A", "Format", "Always answer in exactly one sentence.")]) == ()
