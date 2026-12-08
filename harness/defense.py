"""Research defense simulator.

Independent panelist perspectives (A methodology, B technical, C literature/gap,
D critical examiner), question bank, mock/defense sessions, interactive oral
practice, answer evaluation, and a readiness report with trackable weak areas.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .models import DefenseQuestion

PANELIST_TASKS = {
    "panelist-a-methodology": "research-methodology",
    "panelist-b-technical": "technical-feasibility",
    "panelist-c-literature": "literature-synthesis",
    "panelist-d-critical": "critical-review",
}


@dataclass
class DefenseSession:
    session_id: str
    questions: list[DefenseQuestion] = field(default_factory=list)
    answers: list[dict] = field(default_factory=list)      # {question_id, answer, score, feedback}
    weak_areas: dict[str, int] = field(default_factory=dict)
    mode: str = "mock"

    def ask(self) -> DefenseQuestion | None:
        unanswered = [q for q in self.questions if q.question_id not in {a["question_id"] for a in self.answers}]
        return unanswered[0] if unanswered else None

    def answer(self, question_id: str, answer: str) -> dict:
        q = next((x for x in self.questions if x.question_id == question_id), None)
        if not q:
            return {"error": "unknown question"}
        score, feedback = evaluate_answer(q, answer)
        self.answers.append({"question_id": question_id, "answer": answer, "score": score, "feedback": feedback})
        self._track_weak(q, score)
        return {"score": score, "feedback": feedback}

    def _track_weak(self, q: DefenseQuestion, score: int) -> None:
        area = q.context[:40]
        self.weak_areas[area] = max(self.weak_areas.get(area, 0) if score >= 3 else (self.weak_areas.get(area, 0) + 1), 0)

    def readiness_report(self) -> dict:
        total = len(self.questions)
        answered = len(self.answers)
        avg = sum(a["score"] for a in self.answers) / max(answered, 1)
        blockers = [q.question_id for q in self.questions if q.preparation_gap]
        return {
            "questions_total": total,
            "answered": answered,
            "average_score": round(avg, 1),
            "weak_areas": self.weak_areas,
            "research_blockers": blockers,
            "ready": avg >= 4 and answered == total and not blockers,
        }


def evaluate_answer(q: DefenseQuestion, answer: str) -> tuple[int, str]:
    """Score 0-5 on accuracy, clarity, evidence, directness, reasoning, limitations."""
    score = 2
    feedback = []
    low = answer.lower()
    if any(k in low for k in [q.context.lower(), q.section.lower()]) and len(answer) > 40:
        score += 1
    if any(t in low for t in ["because", "evidence", "data", "therefore", "we found"]):
        score += 1
    if any(t in low for t in ["limit", "assumption", "not;", "however", "although"]):
        score += 1
    if q.preparation_gap:
        score = min(score, 2)
    return min(score, 5), "; ".join(feedback) or "Scored on evidence, directness, and acknowledged limitations."


def default_question_bank(section: str) -> list[DefenseQuestion]:
    return [
        DefenseQuestion(
            question_id=f"{section}-q1",
            question=f"Why did you choose this {section} approach rather than the alternatives?",
            context="Panelist evaluating methodological justification",
            section=section,
            expected_evidence=f"References and rationale in the {section} chapter",
            suggested_answer="",
            follow_up="What would you have done differently if your constraints allowed it?",
            common_weak_answer="It was the simplest option.",
            difficulty="moderate",
        ),
        DefenseQuestion(
            question_id=f"{section}-q2",
            question=f"What are the main limitations of the {section} and how do they affect your conclusions?",
            context="Panelist checking scope and intellectual honesty",
            section=section,
            expected_evidence="Acknowledged limitations consistent with results",
            follow_up="How do your conclusions remain defensible despite these limitations?",
            common_weak_answer="There are none.",
            difficulty="advanced",
        ),
    ]