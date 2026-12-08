"""Defense simulator tests."""
from harness.defense import DefenseSession, default_question_bank, evaluate_answer


def test_question_bank_fields(settings):
    bank = default_question_bank("methodology")
    assert all(q.question and q.section for q in bank)
    assert all(q.expected_evidence != "" or q.suggested_answer or q.preparation_gap for q in bank)


def test_interactive_answer_evaluated():
    bank = default_question_bank("literature")
    session = DefenseSession(session_id="s1", questions=bank)
    q = session.ask()
    assert q is not None
    res = session.answer(q.question_id, "We chose the survey because it aligns with our objectives, and we acknowledge the small sample as a limitation.")
    assert 3 <= res["score"] <= 5


def test_weak_answer_scores_low():
    q = default_question_bank("methodology")[0]
    score, _ = evaluate_answer(q, "It was easiest.")
    assert score <= 2


def test_readiness_blocks_unresolved():
    bank = default_question_bank("results")
    bank[0].preparation_gap = "unresolved outcome measures"
    session = DefenseSession(session_id="r1", questions=bank)
    report = session.readiness_report()
    assert len(report["research_blockers"]) >= 1
    assert report["ready"] is False