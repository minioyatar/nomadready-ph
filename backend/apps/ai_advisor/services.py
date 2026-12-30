"""OpenAI advisor service.

Explains an existing ``ScoreSnapshot`` and recommends LGU actions. It never
calculates a numeric score. AI results are saved per snapshot and reused by
later requests; recalculating the score creates a new snapshot and therefore
fresh advice. When the model is unavailable, a
deterministic placeholder of the same shape is returned and is not saved.
"""

from typing import Dict, Any
import json
import logging
import re
import time

from django.conf import settings
from django.db import transaction
from openai import BadRequestError, OpenAI, UnprocessableEntityError

from apps.destinations.models import Destination
from apps.listings.models import Listing
from apps.scoring.models import ScoreSnapshot
from apps.scoring.services import calculate_destination_score
from .models import AIRecommendation

logger = logging.getLogger(__name__)

RECOMMENDATION_COUNT = 3
REQUEST_TIMEOUT_SECONDS = 20
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"
CUSTOM_SERVER_DEFAULT_MODEL = "llama2"


def _get_client():
    """Return an OpenAI client, or ``None`` when no provider is configured.

    ``OPENAI_API_KEY`` alone uses the hosted OpenAI API. ``OPENAI_API_URL``
    points at an OpenAI-compatible server (e.g. Ollama) instead, which may not
    need a key; its ``/v1`` suffix is added when missing.
    """
    key = settings.OPENAI_API_KEY.strip()
    base = settings.OPENAI_API_URL.strip().rstrip("/")
    if not key and not base:
        return None
    # Fail over to the placeholder quickly rather than leaving the page loading.
    options = {"timeout": REQUEST_TIMEOUT_SECONDS, "max_retries": 0}
    if base:
        if not base.endswith("/v1"):
            base += "/v1"
        options["base_url"] = base
    return OpenAI(api_key=key or "dummy", **options)


def _get_model_name() -> str:
    """Return the configured model, or the default for the active provider."""
    configured = settings.OPENAI_MODEL.strip()
    if configured:
        return configured
    if settings.OPENAI_API_URL.strip():
        return CUSTOM_SERVER_DEFAULT_MODEL
    return OPENAI_DEFAULT_MODEL


# What scoring looks for in verified listings: category, name, and a check on
# ``details``. Mirrors the additional points in ``apps.scoring.services``.
_EXPECTED_DATA = [
    ("accommodation", "monthly rates", lambda d: d.get("monthly_rate_available")),
    ("accommodation", "accommodation Wi-Fi", lambda d: d.get("has_wifi")),
    (
        "accommodation",
        "desk, kitchen or laundry access at accommodations",
        lambda d: d.get("has_desk") or d.get("has_kitchen") or d.get("has_laundry"),
    ),
    ("service", "clinic or hospital", lambda d: d.get("service_type") in ("clinic", "hospital")),
    ("service", "police or emergency contact", lambda d: d.get("service_type") == "police"),
    ("service", "pharmacy", lambda d: d.get("service_type") == "pharmacy"),
    ("service", "ATM", lambda d: d.get("service_type") == "atm"),
    ("service", "laundry or grocery service", lambda d: d.get("service_type") in ("laundry", "grocery")),
    ("service", "safety notes", lambda d: d.get("has_safety_notes")),
    ("transport", "main access route from Iloilo City", lambda d: d.get("route_from_iloilo")),
    ("transport", "port or terminal", lambda d: d.get("is_port")),
    ("transport", "local transport details", lambda d: d.get("local_transport")),
    ("transport", "transport schedules or fares", lambda d: d.get("schedule_available")),
    ("transport", "travel time", lambda d: d.get("travel_time_hours") is not None),
    ("attraction", "island hopping or beach activity", lambda d: d.get("island_hopping")),
    ("attraction", "tour operator", lambda d: d.get("has_tour_operator")),
    (
        "attraction",
        "food, culture, nature or wellness activity",
        lambda d: d.get("activity_type") in ("food", "culture", "nature", "wellness"),
    ),
    ("attraction", "event or community activity", lambda d: d.get("has_community_event")),
]


def _missing_data(listings: list[Listing]) -> list[str]:
    """Name the scoring inputs that verified listings do not confirm.

    That covers values recorded as ``False`` as well as absent ones, so the
    prompt calls them unconfirmed rather than nonexistent.
    """
    details = {category: [] for category in Listing.Category.values}
    for listing in listings:
        details[listing.category].append(listing.details)

    missing = []
    work_spots = details["work_spot"]
    if not work_spots:
        missing.append("verified work spots")
    for key, name in (
        ("wifi_speed_mbps", "Wi-Fi speed"),
        ("zoom_friendly", "video call suitability"),
        ("power_outlets", "power outlets"),
        ("mobile_data_available", "mobile data coverage"),
    ):
        # Absent means unknown; ``False`` is a recorded answer.
        unknown = sum(item.get(key) is None for item in work_spots)
        if unknown:
            missing.append(f"{name} for {unknown} of {len(work_spots)} work spots")
    if not details["accommodation"]:
        missing.append("verified accommodations")
    missing += [
        name for category, name, is_present in _EXPECTED_DATA
        if not any(is_present(item) for item in details[category])
    ]
    return missing


def _build_prompt(destination: Destination, snapshot: ScoreSnapshot) -> str:
    """Construct the prompt with guardrails, structured data, and a strict JSON schema."""
    # Gather verified listings summary
    verified = Listing.objects.filter(
        destination=destination, verification_status=Listing.VerificationStatus.LGU_VERIFIED
    )
    # Counts are given per category because models misread a bare total.
    listings = list(verified)
    counts = ", ".join(
        f"{label}: {sum(item.category == category for item in listings)}"
        for category, label in Listing.Category.choices
    )
    verified_summary = f"{len(listings)} in total across all categories ({counts})."
    missing = _missing_data(listings)

    schema = (
        '{\n'
        '  "summary": "string, 2-3 sentences",\n'
        '  "strengths": ["string", ...],\n'
        '  "weaknesses": ["string", ...],\n'
        '  "recommendations": [\n'
        '    {\n'
        '      "title": "string",\n'
        '      "affected_category": "string",\n'
        '      "priority": "high|medium|low",\n'
        '      "reason": "string",\n'
        '      "suggested_next_step": "string"\n'
        '    }\n'
        '  ]\n'
        '}'
    )

    category_scores = ", ".join(
        f"{name}: {getattr(snapshot, attr)}" for attr, name in CATEGORY_NAMES.items()
    )
    prompt = (
        "You are an LGU advisor. Respond with a single valid JSON object and "
        "nothing else - no markdown, no code fences, no commentary before or "
        "after. Use only the facts given below. Do not invent places, "
        "counts or other data, and do not modify the numeric score. Mention the "
        "most important unconfirmed data listed below inside the summary or "
        "weaknesses field. Say it is not yet confirmed, not that it does not "
        "exist, and do not describe anything else as missing. "
        "Provide exactly three items in recommendations, each with an "
        f"affected_category copied from this list: {'; '.join(CATEGORY_NAMES.values())}.\n\n"
        f"Required JSON schema:\n{schema}\n\n"
        f"Destination: {destination.name}\n"
        f"Score: {round(snapshot.overall_score)} ({snapshot.score_label})\n"
        f"Category scores: {category_scores}\n"
        f"Strongest: {snapshot.strongest_category}\n"
        f"Weakest: {snapshot.weakest_category}\n"
        f"Top gaps: {', '.join(snapshot.top_gaps)}\n"
        f"Verified listings: {verified_summary}\n"
        f"Unconfirmed data (no verified listing confirms it yet): {'; '.join(missing) or 'none identified'}"
    )
    return prompt


CATEGORY_NAMES = {
    "internet_work_score": "Internet & Work Readiness",
    "accommodation_score": "Long-Stay Accommodation",
    "safety_services_score": "Safety & Essential Services",
    "transport_score": "Transport & Access",
    "tourism_lifestyle_score": "Tourism & Lifestyle Appeal",
}

# Built-in next steps. Each follows the scoring rules for its category and must
# stay true for any destination, so no place names or claims about local data.
CATEGORY_NEXT_STEPS = {
    "internet_work_score": (
        "Survey cafes, guesthouses and public spaces for Wi-Fi speed, power outlets "
        "and call-friendly areas, then publish the verified results."
    ),
    "accommodation_score": (
        "Work with accommodation owners to publish monthly rates and confirm "
        "Wi-Fi, desk, kitchen and laundry access."
    ),
    "safety_services_score": (
        "Check that clinic, police, pharmacy, ATM, laundry and grocery details are "
        "complete, and publish safety notes for long-stay visitors."
    ),
    "transport_score": (
        "Confirm the main access route, terminals and local transport options, "
        "then publish schedules, fares and travel times."
    ),
    "tourism_lifestyle_score": (
        "Update the list of attractions, tour operators, food and community "
        "activities, and promote it to long-stay visitors."
    ),
}


def _category_recommendations(snapshot: ScoreSnapshot) -> list[Dict[str, Any]]:
    """Return one generic recommendation per category, lowest score first.

    They state nothing beyond the snapshot's own scores, so they are safe to
    show next to AI output. Categories listed as top gaps are high priority.
    """
    # Scoring writes "Long\u2011Stay" with a non-breaking hyphen.
    gaps = {gap.split(" low (")[0].strip().replace("\u2011", "-") for gap in snapshot.top_gaps}
    ranked = sorted(CATEGORY_NAMES.items(), key=lambda item: getattr(snapshot, item[0]))
    return [
        {
            "title": f"Strengthen {name}",
            "affected_category": name,
            "priority": "high" if name in gaps else "medium",
            "reason": (
                f"{name} scores {getattr(snapshot, attr)} out of 100. Improving it "
                "would help attract and retain digital nomads."
            ),
            "suggested_next_step": CATEGORY_NEXT_STEPS[attr],
        }
        for attr, name in ranked
    ]


def _placeholder_advice(destination: Destination, snapshot: ScoreSnapshot) -> Dict[str, Any]:
    """Return built-in advice in the required response shape.

    Used when OpenAI is unavailable, and to fill text missing from an AI reply,
    so it states nothing beyond the snapshot's own scores.
    """
    strengths: list[str] = []
    weaknesses: list[str] = []
    for attr, title in CATEGORY_NAMES.items():
        score = getattr(snapshot, attr)
        if score >= 70:
            strengths.append(f"{title} (score: {score})")
        elif score < 60:
            weaknesses.append(f"{title} (score: {score}) — needs improvement")

    lowest_attr, lowest_name = min(CATEGORY_NAMES.items(), key=lambda item: getattr(snapshot, item[0]))
    summary = (
        f"{destination.name} has an overall readiness score of {round(snapshot.overall_score)} "
        f"({snapshot.score_label}). Its lowest-scoring category is {lowest_name}, at "
        f"{getattr(snapshot, lowest_attr)} out of 100, so improvements there should come first."
    )
    return {
        "source": "placeholder",
        "summary": summary,
        "strengths": strengths or ["No strong categories identified."],
        "weaknesses": weaknesses or ["No weak categories identified."],
        "recommendations": _category_recommendations(snapshot)[:RECOMMENDATION_COUNT],
    }


def _extract_json_block(text: str) -> str:
    """Strip markdown code fences and grab the outermost {...} block.

    Models sometimes wrap their JSON in ```json ... ``` fences or add a
    stray sentence before/after the object. This pulls out the most likely
    JSON substring so it can be parsed.
    """
    text = text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]
    return text


# Characters valid in JSON strings that PostgreSQL text columns reject.
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _text(value: Any) -> str:
    """Return a stripped, storable string, or an empty string for any other type."""
    return _UNSTORABLE.sub("", value).strip() if isinstance(value, str) else ""


def _text_list(value: Any) -> list[str]:
    """Return the non-empty strings in ``value``; a bare string becomes a list."""
    items = value if isinstance(value, list) else [value]
    return [text for text in map(_text, items) if text]


def _coerce_advice(
    data: Dict[str, Any], placeholder: Dict[str, Any], snapshot: ScoreSnapshot
) -> Dict[str, Any] | None:
    """Normalize a parsed model response into the documented shape.

    Incomplete recommendations are dropped, unknown priorities become
    ``medium``, ``placeholder`` fills missing text, and generic category
    recommendations pad the list to exactly three. Returns ``None`` when the response
    holds no usable recommendation at all.
    """
    raw_recs = data.get("recommendations")
    recommendations = []
    for rec in raw_recs if isinstance(raw_recs, list) else []:
        if not isinstance(rec, dict):
            continue
        clean = {
            "title": _text(rec.get("title"))[:255],
            # Scoring's labels, which the model may copy, use a non-breaking hyphen.
            "affected_category": _text(rec.get("affected_category")).replace("\u2011", "-")[:100],
            "reason": _text(rec.get("reason")),
            "suggested_next_step": _text(rec.get("suggested_next_step")),
        }
        if not all(clean.values()):
            continue
        priority = _text(rec.get("priority")).lower()
        clean["priority"] = priority if priority in AIRecommendation.Priority.values else "medium"
        recommendations.append(clean)

    if not recommendations:
        return None

    # Prefer padding from categories the model did not already cover.
    covered = {rec["affected_category"].lower() for rec in recommendations}
    padding = sorted(
        _category_recommendations(snapshot),
        key=lambda rec: rec["affected_category"].lower() in covered,
    )
    return {
        "source": "ai",
        "summary": _text(data.get("summary")) or placeholder["summary"],
        "strengths": _text_list(data.get("strengths")) or placeholder["strengths"],
        "weaknesses": _text_list(data.get("weaknesses")) or placeholder["weaknesses"],
        "recommendations": (recommendations + padding)[:RECOMMENDATION_COUNT],
    }


def _saved_rows(snapshot: ScoreSnapshot):
    """Return the rows holding AI advice for ``snapshot``.

    Rows without ``advice_context`` (e.g. from ``seed_ai_recommendations``)
    are not model output and are left out.
    """
    return AIRecommendation.objects.filter(
        score_snapshot=snapshot, advice_context__has_key="summary"
    )


def _load_saved_advice(snapshot: ScoreSnapshot) -> Dict[str, Any] | None:
    """Return previously saved AI advice for ``snapshot``, if it is complete."""
    rows = list(_saved_rows(snapshot).order_by("id")[:RECOMMENDATION_COUNT])
    if len(rows) < RECOMMENDATION_COUNT:
        return None
    return {
        "source": "ai",
        **rows[0].advice_context,
        "recommendations": [
            {
                "title": row.title,
                "affected_category": row.affected_category,
                "priority": row.priority,
                "reason": row.reason,
                "suggested_next_step": row.recommendation,
            }
            for row in rows
        ],
    }


def _save_advice(snapshot: ScoreSnapshot, advice: Dict[str, Any]) -> Dict[str, Any]:
    """Save AI advice for ``snapshot`` and return the advice now on record.

    The row lock means that when two requests race, both return the same advice.
    """
    context = {key: advice[key] for key in ("summary", "strengths", "weaknesses")}
    with transaction.atomic():
        ScoreSnapshot.objects.select_for_update().get(pk=snapshot.pk)
        saved = _load_saved_advice(snapshot)
        if saved:
            return saved
        # Drop what is left of an incomplete set, e.g. after a row was deleted
        # in the admin, so old and new advice are never mixed.
        _saved_rows(snapshot).delete()
        for rec in advice["recommendations"]:
            AIRecommendation.objects.create(
                destination_id=snapshot.destination_id,
                score_snapshot=snapshot,
                title=rec["title"],
                affected_category=rec["affected_category"],
                recommendation=rec["suggested_next_step"],
                priority=rec["priority"],
                reason=rec["reason"],
                advice_context=context,
            )
    return advice


def _request_advice(client: OpenAI, prompt: str) -> Dict[str, Any]:
    """Call the model and return its parsed JSON object.

    Raises on connection errors and on responses that are not a JSON object.
    """
    request_kwargs = dict(
        model=_get_model_name(),
        messages=[
            {"role": "system", "content": "You are a helpful LGU advisor. Always respond with valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=800,
    )
    started = time.monotonic()
    try:
        response = client.chat.completions.create(
            response_format={"type": "json_object"}, **request_kwargs
        )
    except (BadRequestError, UnprocessableEntityError):
        # Some OpenAI-compatible servers reject the response_format argument.
        # Retry without it, within the same overall time limit.
        remaining = REQUEST_TIMEOUT_SECONDS - (time.monotonic() - started)
        if remaining <= 0:
            raise
        response = client.chat.completions.create(timeout=remaining, **request_kwargs)

    content = response.choices[0].message.content or ""
    parsed = json.loads(_extract_json_block(content))
    if not isinstance(parsed, dict):
        raise ValueError("Model response is not a JSON object")
    return parsed


def generate_readiness_advice(destination_id: int, score_snapshot_id: int | None = None) -> Dict[str, Any]:
    """Return readiness advice for a destination's score snapshot.

    Uses the given snapshot, or the latest one (scoring the destination first
    if it has none). Saved AI advice is reused; otherwise the model is called
    and its result saved. Any model failure returns the placeholder instead.
    """
    destination = Destination.objects.get(pk=destination_id)
    snapshots = ScoreSnapshot.objects.filter(destination=destination)
    if score_snapshot_id is not None:
        snapshot = snapshots.get(pk=score_snapshot_id)
    else:
        snapshot = snapshots.order_by("-created_at").first() or calculate_destination_score(destination.id)

    saved = _load_saved_advice(snapshot)
    if saved:
        return saved

    placeholder = _placeholder_advice(destination, snapshot)
    try:
        client = _get_client()
        if client is None:
            return placeholder
        logger.info("AI advice request: destination=%s snapshot=%s", destination.id, snapshot.id)
        advice = _coerce_advice(
            _request_advice(client, _build_prompt(destination, snapshot)), placeholder, snapshot
        )
    except Exception:
        # The demo must keep working whatever the provider does.
        logger.exception("AI advice request failed: snapshot=%s", snapshot.id)
        return placeholder

    if advice is None:
        logger.warning("AI response had no usable recommendations: snapshot=%s", snapshot.id)
        return placeholder
    try:
        return _save_advice(snapshot, advice)
    except Exception:
        # The advice itself is fine, so show it even if it could not be saved.
        logger.exception("Saving AI advice failed: snapshot=%s", snapshot.id)
        return advice
