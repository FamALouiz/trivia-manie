def supplied(question_id: str) -> dict[str, object]:
    return {
        "id": question_id,
        "type": "multiple_choice",
        "prompt": "Which number is even?",
        "choices": ["3", "5", "8", "9"],
        "correct_choice": "C",
    }
