"""Read the answers a person gave to an interview round, and spell them out for the interviewer.

The answers a page sends back are checked against the round they answer (`interview_ui_round`): an
answer can only name a question, an option, an item, or a row that round asked about, and only a
complete answer carries a value.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TypedDict, cast

from interview_ui_fields import Labelled, Problems, text_of
from interview_ui_round import (
    ANSWERS_FORMAT,
    CORE,
    MAX_NOTE_CHARS,
    MAX_TEXT_CHARS,
    NEXT,
    SCHEMA_VERSION,
    STATUSES,
    AllocateValue,
    AnswerStatus,
    AnswerValue,
    ChoiceValue,
    ConfirmValue,
    InterviewRound,
    MatrixValue,
    NextStep,
    Question,
    QuestionKind,
    RankValue,
    ScaleValue,
    TextValue,
    check_value,
    ids_of,
)


class Answer(TypedDict):
    """One question's answer. `value` is None unless the status is "answered"."""

    id: str
    status: AnswerStatus
    value: AnswerValue | None
    note: str


class RoundAnswers(TypedDict):
    """The checked answers to one round, as they are saved: one per question, in the round's order."""

    format: str
    schemaVersion: int
    session: str
    round: int
    fingerprint: str
    submittedAt: str | None
    next: NextStep
    note: str
    answers: list[Answer]


class _DescribedAnswer(TypedDict):
    id: str
    question: str
    kind: QuestionKind
    status: AnswerStatus
    answer: str | None
    value: AnswerValue | None
    note: str


class DescribedAnswer(_DescribedAnswer, total=False):
    """An answer in words. `matchesRecommendation` is left out when there was no pick or no answer to compare."""

    matchesRecommendation: bool


class DescribedAnswers(TypedDict):
    session: str
    round: int
    next: NextStep
    note: str
    counts: dict[AnswerStatus, int]
    answers: list[DescribedAnswer]


def read_answers(round_: InterviewRound, raw: object) -> tuple[RoundAnswers | None, list[str]]:
    """The answers to `round_` as a checked dictionary, or the problems that make them unusable.

    Answers to another round, or to an earlier version of this one, are refused before any is read.
    """
    problems = Problems()
    if not isinstance(raw, dict):
        return None, ["answers: must be a JSON object"]
    if raw.get("format") != ANSWERS_FORMAT or raw.get("schemaVersion") != SCHEMA_VERSION:
        return None, [f'answers: must have "format": "{ANSWERS_FORMAT}" and "schemaVersion": {SCHEMA_VERSION}']
    if raw.get("session") != round_["session"]["id"] or raw.get("round") != round_["number"]:
        return None, [
            f"answers: are for round {raw.get('round')!r} of {raw.get('session')!r}, "
            f"not round {round_['number']} of {round_['session']['id']!r}"
        ]
    if raw.get("fingerprint") != round_["fingerprint"]:
        return None, ["answers: were given to an earlier version of this round; reload the page and answer again"]
    next_step = raw.get("next", "continue")
    if next_step not in NEXT:
        problems.add("next", f"must be one of {', '.join(NEXT)}")
    entries = raw.get("answers")
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return None, ["answers.answers: must be a list of objects"]
    if not all(isinstance(entry.get("id"), str) for entry in entries):
        return None, ["answers.answers: each entry must have a string id"]
    by_id = {entry["id"]: entry for entry in entries}
    known = ids_of(round_["questions"])
    if len(by_id) != len(entries) or set(by_id) != set(known):
        return None, ["answers.answers: must hold exactly one entry for every question of the round"]
    answers: list[Answer] = []
    for question in round_["questions"]:
        entry = by_id[question["id"]]
        where = f"answers[{question['id']}]"
        status = entry.get("status")
        if status not in STATUSES:
            problems.add(f"{where}.status", f"must be one of {', '.join(STATUSES)}")
            continue
        value = check_value(question, entry.get("value"), f"{where}.value", problems) if status == "answered" else None
        answers.append(
            {
                "id": question["id"],
                "status": status,
                "value": value,
                "note": text_of(entry.get("note"), f"{where}.note", problems, limit=MAX_NOTE_CHARS, required=False),
            }
        )
    note = text_of(raw.get("note"), "note", problems, limit=MAX_TEXT_CHARS, required=False)
    if problems.items:
        return None, problems.items
    submitted = raw.get("submittedAt")
    return {
        "format": ANSWERS_FORMAT,
        "schemaVersion": SCHEMA_VERSION,
        "session": round_["session"]["id"],
        "round": round_["number"],
        "fingerprint": round_["fingerprint"],
        "submittedAt": submitted if isinstance(submitted, str) else None,
        "next": next_step,
        "note": note,
        "answers": answers,
    }, []


def _labels(entries: Sequence[Labelled]) -> dict[str, str]:
    return {entry["id"]: entry["label"] for entry in entries}


def _in_words(question: Question, value: AnswerValue) -> str:
    """One answer in the words the person saw on the page."""
    # `check_value` gave the value the shape of its question's kind, which each cast below names.
    if question["kind"] == "choice":
        choice = cast("ChoiceValue", value)
        labels = _labels(question["options"])
        parts = [labels[entry] for entry in choice["selected"]]
        if choice["other"]:
            parts.append(f"their own answer: {choice['other']}")
        return "; ".join(parts)
    if question["kind"] == "rank":
        labels = _labels(question["items"])
        order = cast("RankValue", value)["order"]
        return " > ".join(f"{place}. {labels[entry]}" for place, entry in enumerate(order, 1))
    if question["kind"] == "scale":
        step = cast("ScaleValue", value)["value"]
        return f"{step} of {question['steps']} (1 = {question['low']}, {question['steps']} = {question['high']})"
    if question["kind"] == "allocate":
        labels = _labels(question["items"])
        ordered = sorted(cast("AllocateValue", value)["amounts"].items(), key=lambda pair: -pair[1])
        return "; ".join(f"{labels[entry]}: {amount} {question['unit']}" for entry, amount in ordered)
    if question["kind"] == "matrix":
        rows, columns = _labels(question["rows"]), _labels(question["columns"])
        cells = cast("MatrixValue", value)["cells"]
        return "; ".join(f"{rows[row]}: {columns[column]}" for row, column in cells.items())
    if question["kind"] == "confirm":
        checked = cast("ConfirmValue", value)
        return "confirmed" if checked["verdict"] == "confirm" else f"corrected: {checked['correction']}"
    return cast("TextValue", value)["text"]


def describe_answers(round_: InterviewRound, answers: RoundAnswers) -> DescribedAnswers:
    """Checked answers with each one spelled out, for the interviewer to read.

    Expects what `read_answers` returned for this same round. An answer in the person's own words never
    counts as matching the recommendation.
    """
    by_id = {entry["id"]: entry for entry in answers["answers"]}
    described: list[DescribedAnswer] = []
    for question in round_["questions"]:
        entry = by_id[question["id"]]
        value = entry["value"]
        row: DescribedAnswer = {
            "id": question["id"],
            "question": question["title"],
            "kind": question["kind"],
            "status": entry["status"],
            "answer": _in_words(question, value) if value is not None else None,
            "value": value,
            "note": entry["note"],
        }
        recommendation = question["recommendation"]
        if value is not None and recommendation is not None and recommendation["pick"] is not None:
            fields: Mapping[str, object] = value
            own_words = question["kind"] == "choice" and bool(fields["other"])
            row["matchesRecommendation"] = fields[CORE[question["kind"]]] == recommendation["pick"] and not own_words
        described.append(row)
    return {
        "session": answers["session"],
        "round": answers["round"],
        "next": answers["next"],
        "note": answers["note"],
        "counts": {status: sum(1 for entry in described if entry["status"] == status) for status in STATUSES},
        "answers": described,
    }
