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
| `OPENAI_API_URL` and `OPENAI_API_KEY` | OpenRouter, at `https://openrouter.ai/api/v1` | None: set `OPENAI_MODEL`, e.g. `openai/gpt-4o-mini` |
| `OPENAI_API_URL` (key optional) | Other OpenAI-compatible server, e.g. Ollama | `llama2` |
| Neither | None: placeholder advice | — |

The Tech Lead approved OpenRouter on 2026-12-30. It serves the same OpenAI model through the same API format, so the code is unchanged.

`OPENAI_MODEL` overrides the default. Requests time out after 20 seconds, so a slow provider cannot stall the demo. The only retry is for servers that reject `response_format` (status 400 or 422), and it shares the same 20 seconds.

**Prompt.** Built only from the destination, its score snapshot, the current number of verified listings in each category and the scoring data that verified listings do not confirm yet (for example travel time), never from user input. The model is told to use only these facts.

**Saved advice.** The database is the cache. AI advice is saved as three `AIRecommendation` rows per `ScoreSnapshot` and reused, so a snapshot is not sent again once its advice is saved. Recalculating the score creates a new snapshot and therefore new advice. `advice_context` on each row holds the summary, strengths and weaknesses. If a saved set is incomplete, the next successful AI reply replaces it.

**Validation.** Incomplete recommendations are dropped, unknown priorities become `medium`, and generic recommendations for the lowest-scoring categories fill any gap, so there are always exactly three. The generic ones use only the snapshot's scores and name no places.

**Failure.** If the provider is missing, fails, or returns nothing usable, the endpoint returns placeholder advice of the same shape with `source` set to `placeholder`. The screens label it "Sample advice". Placeholder advice is not saved, so the next request tries the provider again. Failures are logged and never exposed to the frontend.
