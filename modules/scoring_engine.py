from decimal import Decimal, ROUND_HALF_UP
from config import RATING_PERCENTAGES, TOTAL_MARKS

def _round2(value) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

def validate_rating(rating: str):
    if rating not in RATING_PERCENTAGES:
        raise ValueError(f"Invalid rating: {rating}")

def calculate_awarded_points(max_points: float, rating: str) -> float:
    validate_rating(rating)
    pct = RATING_PERCENTAGES[rating]
    awarded = (float(max_points) * pct) / 100.0
    # clamp for safety
    if awarded < 0:
        awarded = 0.0
    if awarded > float(max_points):
        awarded = float(max_points)
    return _round2(awarded)

def calculate_total(criterion_scores: list[dict]) -> dict:
    """
    criterion_scores: list of dicts with keys: maximum_points, rating
    Returns dict with total_score, max_score, percentage.
    """
    total = 0.0
    max_total = 0.0
    for item in criterion_scores:
        max_points = float(item["maximum_points"])
        rating = item["rating"]
        awarded = calculate_awarded_points(max_points, rating)
        total += awarded
        max_total += max_points
    total = _round2(total)
    max_total = _round2(max_total)
    if max_total <= 0:
        pct = 0.0
    else:
        pct = _round2((total / max_total) * 100.0)
    # hard guard
    if max_total > TOTAL_MARKS + 0.001:
        # allow non-35 only when rubric is custom but spec requires 35; enforce at rubric level
        pass
    if total > max_total:
        total = max_total
    return {"total_score": total, "max_score": max_total, "percentage": pct}

def validate_submission_payload(criteria_rows: list[dict], ratings_by_criterion_id: dict) -> list[str]:
    """
    criteria_rows: list of dicts with keys id, criterion_name, maximum_points
    ratings_by_criterion_id: {criterion_id: rating}
    Returns list of error messages.
    """
    errors = []
    seen = set()
    total_max = 0.0
    for c in criteria_rows:
        cid = c["id"]
        if cid in seen:
            errors.append(f"Duplicate criterion detected: {c.get('criterion_name', cid)}.")
        seen.add(cid)
        max_points = float(c["maximum_points"])
        if max_points <= 0:
            errors.append(f"Criterion '{c.get('criterion_name')}' must have positive maximum points.")
        total_max += max_points
        rating = ratings_by_criterion_id.get(cid)
        if rating is None or str(rating).strip() == "":
            errors.append(f"Rating is required for '{c.get('criterion_name')}'.")
        elif rating not in RATING_PERCENTAGES:
            errors.append(f"Invalid rating for '{c.get('criterion_name')}'.")
    total_max = _round2(total_max)
    if abs(total_max - float(TOTAL_MARKS)) > 0.01:
        errors.append(f"Course rubric total must be {TOTAL_MARKS} points. Current total: {total_max}.")
    return errors

def build_score_rows(criteria_rows: list[dict], ratings_by_criterion_id: dict, comments_by_criterion_id: dict = None) -> list[dict]:
    comments_by_criterion_id = comments_by_criterion_id or {}
    rows = []
    for c in criteria_rows:
        cid = c["id"]
        rating = ratings_by_criterion_id[cid]
        max_points = float(c["maximum_points"])
        awarded = calculate_awarded_points(max_points, rating)
        rows.append({
            "criterion_id": cid,
            "criterion_name_snapshot": c["criterion_name"],
            "selected_rating": rating,
            "rating_percentage": float(RATING_PERCENTAGES[rating]),
            "maximum_points": _round2(max_points),
            "awarded_points": awarded,
            "comments": (comments_by_criterion_id.get(cid) or "").strip() or None,
        })
    return rows
