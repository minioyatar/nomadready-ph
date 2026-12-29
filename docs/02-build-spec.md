# 02 — Build Specification

> Summary of what the MVP consists of and where each part is specified. `CLAUDE.md` is the authoritative spec; the original PDFs are in `docs/source-pdfs/`.

| Area | Specified in | Implemented in |
|---|---|---|
| Models | `CLAUDE.md` → Backend Models | `backend/apps/*/models.py` |
| API | `docs/04-api-contract.md` | `backend/apps/*/views.py` |
| Scoring | `CLAUDE.md` → Scoring Rules, `docs/05-scoring-rules.md` | `backend/apps/scoring/services.py` |
| AI advisor | `docs/decisions/003-openai-advisor.md` | `backend/apps/ai_advisor/services.py` |
| Screens | `CLAUDE.md` → Required Frontend Screens | `frontend/src/routes/` |
| Demo data | `CLAUDE.md` → Demo Data, `docs/06-demo-script.md` | `seed_demo_data` management command |
| Local setup | `README.md` | `docker-compose.yml` |

## Differences from CLAUDE.md

- `POST` and `PATCH` for listings (optional) are not implemented.
- `AIRecommendation` has one extra field, `advice_context`, holding the summary, strengths and weaknesses so saved advice can be returned in full.
- Production deployment is not finished (`feature/cicd-deployment`, on hold).
