# 04 — API Contract

> Describes the API as implemented. Base URL: `/api/`. All responses are JSON.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health/` | Service check |
| GET | `/api/destinations/carles/` | Destination profile |
| GET | `/api/listings/` | Local assets, with optional filters |
| GET | `/api/scores/current/` | Latest score snapshot |
| POST | `/api/scores/recalculate/` | Score the current listings and save a new snapshot |
| POST | `/api/ai-advisor/generate/` | Readiness explanation and three LGU actions |

**Not implemented:** `POST /api/listings/` and `PATCH /api/listings/{id}/`. They are optional in `CLAUDE.md`, and the app has no login to protect them. Edit listings in Django admin.

## GET /api/destinations/carles/

The name is matched case-insensitively. Returns `id`, `name`, `province`, `municipality`, `description`, or 404.

## GET /api/listings/

Returns an array (no pagination). Optional exact-match filters:

- `category`: `work_spot`, `accommodation`, `service`, `transport`, `attraction`
- `verification_status`: `draft`, `lgu_verified`, `needs_update`

Each item has `id`, `destination` (id), `name`, `category`, `type`, `address`, `latitude`, `longitude`, `details`, `verification_status`, `created_at`, `updated_at`. Coordinates are decimal strings or null. The keys in `details` depend on the category and are documented at the top of `backend/apps/destinations/management/commands/seed_demo_data.py`.

## GET /api/scores/current/ and POST /api/scores/recalculate/

Both return a snapshot. `current` creates one if none exists (200); `recalculate` always creates one (201). Both return 404 with `error` if Carles has not been seeded.

```json
{
  "id": 1,
  "destination_name": "Carles",
  "overall_score": "68.00",
  "score_label": "Developing NomadReady Destination",
  "internet_work_score": 45,
  "accommodation_score": 70,
  "safety_services_score": 75,
  "transport_score": 70,
  "tourism_lifestyle_score": 100,
  "strongest_category": "Tourism & Lifestyle Appeal",
  "weakest_category": "Internet & Work Readiness",
  "top_gaps": ["Internet & Work Readiness low (45)"],
  "created_at": "2026-07-15T08:00:00+08:00"
}
```

`overall_score` is a decimal string holding a whole number. `top_gaps` lists up to three categories scoring below 50, lowest first.

## POST /api/ai-advisor/generate/

Send `destination_id` or `destination_name`. Returns 400 if neither is given and 404 if the destination does not exist.

```json
{
  "source": "ai | placeholder",
  "summary": "string",
  "strengths": ["string"],
  "weaknesses": ["string"],
  "recommendations": [
    {
      "title": "string",
      "affected_category": "string",
      "priority": "high | medium | low",
      "reason": "string",
      "suggested_next_step": "string"
    }
  ]
}
```

There are always exactly three recommendations. AI advice is saved per snapshot and reused; recalculate the score to get new advice. If the AI provider is missing or fails, the same shape is returned with `source` set to `placeholder` and status 200, and the screens label it "Sample advice".
