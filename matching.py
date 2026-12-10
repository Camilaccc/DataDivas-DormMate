"""Small nearest-neighbor classifier trained on illustrative, synthetic pairs."""
from datetime import date
from math import dist

# Each pair records 0–1 gaps in budget, sleep schedule, and cleanliness.
EXAMPLES = [
    ((0.05, 0, 0.25), "Strong fit"),
    ((0.20, 0, 0), "Strong fit"),
    ((0.10, 0, 0), "Strong fit"),
    ((0.35, 0, 0.50), "Worth discussing"),
    ((0.15, 1, 0), "Worth discussing"),
    ((0.55, 0, 0.25), "Worth discussing"),
    ((0.85, 0, 0.75), "Lower fit"),
    ((0.45, 1, 0.75), "Lower fit"),
    ((0.10, 1, 1), "Lower fit"),
]

def assess(student, candidate):
    budget_gap = abs(student["budget"] - candidate["budget"])
    same_sleep = student["sleep"] == candidate["sleep"]
    clean_gap = abs(student["cleanliness"] - candidate["cleanliness"])
    features = (min(budget_gap / 400, 1), int(not same_sleep), clean_gap / 4)
    nearest = sorted(EXAMPLES, key=lambda example: dist(features, example[0]))[:3]
    votes = [label for _, label in nearest]
    label = max(dict.fromkeys(votes), key=votes.count)
    details = [
        f"${budget_gap:,} monthly budget difference",
        "Similar schedules" if same_sleep else "Different schedules",
        f"{clean_gap}-point cleanliness difference",
    ]

    room = student.get("room_type")
    other_room = candidate.get("room_type")
    if room and other_room:
        if room.strip().casefold() == other_room.strip().casefold():
            details.append("Same room preference")
        else:
            details.append("Different room preferences")
            if label == "Strong fit":
                label = "Worth discussing"

    move_in_gap = days_apart(student.get("move_in"), candidate.get("move_in"))
    if move_in_gap is not None:
        details.append(f"Move-in gap: {move_in_gap} {'day' if move_in_gap == 1 else 'days'}")
        if move_in_gap > 14 and label == "Strong fit":
            label = "Worth discussing"

    # These answers describe habits. Ask what each student is comfortable with.
    if student.get("smoker") or candidate.get("smoker"):
        details.append("Discuss smoking preferences")
    if student.get("pets") or candidate.get("pets"):
        details.append("Discuss bringing a pet")

    shared = interests(student) & interests(candidate)
    if shared:
        details.append("Shared interests: " + ", ".join(sorted(shared)))

    return {"label": label, "detail": " · ".join(details)}


def days_apart(first, second):
    if not first or not second:
        return None
    try:
        return abs((date.fromisoformat(first) - date.fromisoformat(second)).days)
    except ValueError:
        return None


def interests(student):
    answer = student.get("interests") or ""
    return {item.strip().casefold() for item in answer.split(",") if item.strip()}
