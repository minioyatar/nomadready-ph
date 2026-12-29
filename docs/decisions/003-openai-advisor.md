# Decision 003 — OpenAI Advisor

**Status:** Approved

## Decision

OpenAI is used only to generate a natural language readiness summary and LGU action recommendations. It receives structured data from the backend and returns structured JSON.

## What OpenAI May Do

- Explain the readiness score in plain language.
- Highlight strengths and weaknesses.
- Recommend practical LGU actions based on top gaps.

## What OpenAI Must Never Do

- Calculate the numeric score.
- Invent places, statistics, or data not in the payload.
- Change or override the verified numeric score.

## Guardrails

- Tone must be professional, constructive, and government-friendly.
- OpenAI must mention missing data clearly.
- Recommendations must be practical for an LGU to act on.

---

## Implementation

All AI logic lives in `backend/apps/ai_advisor/services.py`. Numeric scoring stays in `scoring/services.py` and HTTP handling in `views.py`.

**Provider.** Set in `.env`; the key stays server-side.

| Settings | Provider | Default model |
|---|---|---|
| `OPENAI_API_KEY` only | Hosted OpenAI | `gpt-4o-mini` |
| `OPENAI_API_URL` (key optional) | OpenAI-compatible server, e.g. Ollama | `llama2` |
| Neither | None: placeholder advice | — |

`OPENAI_MODEL` overrides the default. Requests time out after 20 seconds and are not retried, so a slow provider cannot stall the demo.

**Prompt.** Built only from the destination and its score snapshot, never from user input.

**Saved advice.** The database is the cache. AI advice is saved as three `AIRecommendation` rows per `ScoreSnapshot` and reused, so a snapshot is not sent again once its advice is saved. Recalculating the score creates a new snapshot and therefore new advice. `advice_context` on each row holds the summary, strengths and weaknesses.

**Validation.** Incomplete recommendations are dropped, unknown priorities become `medium`, and placeholder recommendations fill any gap, so there are always exactly three.

**Failure.** If the provider is missing, fails, or returns nothing usable, the endpoint returns placeholder advice of the same shape. Placeholder advice is not saved, so the next request tries the provider again. Failures are logged and never exposed to the frontend.
