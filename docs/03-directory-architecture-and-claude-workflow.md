# 03 — Directory Architecture and Claude Code Workflow

> This document describes the monorepo structure, how Claude Code should be used on this project, and which Claude Code skills to invoke for each feature branch.
>
> **Last updated:** 2026-12-29
> **Updated by:** Team Lead (Claude)
> **Reason:** Replaced outdated task and sprint sections with the current branch status.

---

## Directory Structure

See `CLAUDE.md` for the full required directory architecture.

Key locations:

```
backend/apps/scoring/services.py    ← all numeric score logic lives here
backend/apps/ai_advisor/services.py ← all OpenAI logic lives here
frontend/src/services/api.js        ← all frontend API calls go here
frontend/src/lib/constants.js       ← all frontend constants (category keys, colors, endpoints)
```

---

## Claude Code Workflow

```
Spec → graphify query → Task → Branch → Claude Implementation → Human Review (graphify path) → Test → Merge → Deploy
```

Do not use:
```
Prompt Claude → Build Randomly → Debug Chaos
```

### Workflow with graphify at each step

| Step | Action | graphify command |
|---|---|---|
| **Before starting a feature** | Orient on the area before reading any files | `graphify query "<feature area>"` |
| **Understand a concept** | See all callers, edges, and community | `graphify explain "<function or model>"` |
| **During implementation** | Trace how two things connect | `graphify path "<A>" "<B>"` |
| **During PR review** | Check blast radius of changed code | `graphify path "<changed>" "<possibly affected>"` |
| **After every commit** | Graph auto-rebuilds via post-commit hook | *(automatic — no action needed)* |
| **After branch switch** | Graph auto-rebuilds via post-checkout hook | *(automatic — no action needed)* |
| **Broad architecture review** | Read the report | `cat graphify-out/GRAPH_REPORT.md` |

---

## Feature Branch Build Order — Current Status

| # | Branch | Owner | Status | PR |
|---|---|---|---|---|
| 1 | `feature/project-setup` | Both | ✅ Merged | — |
| 2 | `feature/backend-models-seed` | Backend | ✅ Merged | PR #2 |
| 3 | `feature/scoring-engine` | Backend | ✅ Merged | PR #3 |
| 4 | `feature/dashboard-overview` | Frontend | ✅ Merged | PR #4 |
| 5 | `feature/ai-readiness-advisor-backend` | Backend | ✅ Merged | PR #10 |
| 6 | `feature/assets-table-ui` | Frontend | ✅ Merged | PR #5 |
| 7 | `feature/map-view` | Frontend | ✅ Merged | PR #6 |
| 8 | `feature/ai-readiness-advisor-ui` | Frontend | ✅ Merged | PR #7 |
| 9 | `feature/cicd-deployment` | Both | ⏸ On hold | — |
| 10 | `feature/demo-polish` | Both + Team Lead | ✅ Merged | PR #12 |

---

## Complete Task List — Start to Finish

| Order | Task | Branch | Owner | What Gets Built | Done Means |
|---|---|---|---|---|---|
| 1 | Project scaffold | `feature/project-setup` | Both | Django backend, React frontend, Docker Compose, base repo | App starts locally, containers run |
| 2 | Backend models + seed data | `feature/backend-models-seed` | Backend | Destination, Listing, ScoreSnapshot, AIRecommendation; Carles seed data | DB has Carles and 20 demo listings |
| 3 | Scoring engine | `feature/scoring-engine` | Backend | Python scoring logic, weighted formula, score labels | Score returns target output; only lgu_verified count |
| 4 | Score API endpoints | `feature/scoring-engine` | Backend | `GET /api/scores/current/`, `POST /api/scores/recalculate/` | Frontend can fetch and trigger score |
| 5 | Dashboard Overview | `feature/dashboard-overview` | Frontend | Score card, 5 category cards, gaps card, metrics, AI preview | /dashboard renders from real API |
| 6 | AI Advisor backend | `feature/ai-readiness-advisor-backend` | Backend | `generate_readiness_advice()`, OpenAI integration, `POST /api/ai-advisor/generate/` | Returns structured summary, strengths, weaknesses, top actions |
| 7 | Assets Table | `feature/assets-table-ui` | Frontend | /assets page, category tabs, listings table, status badges | Filter tabs map correctly to backend enum, table updates |
| 8 | Map View | `feature/map-view` | Frontend | /map page, Leaflet map, pins, legend, popup details | Map loads, pins clickable, contrast/focus fixed |
| 9 | AI Advisor UI | `feature/ai-readiness-advisor-ui` | Frontend | /ai-advisor screen, generate button, loading, result panels, error state | Calls real API, shows summary/strengths/weaknesses/top 3 actions |
| 10 | CI/CD deployment | `feature/cicd-deployment` | Both | GitHub Actions, docker-compose.prod.yml, nginx.conf, frontend CI step | CI passes on every PR; prod build runs |
| 11 | Demo polish | `feature/demo-polish` | Both + Team Lead | Seed calibration, E2E smoke, accessibility, copy, demo script | Full demo flow works start to finish |
| 12 | Demo prep | docs/demo branch | Team Lead | Demo script, screenshots, backup plan, PR freeze | Team can demo without hesitation |

---

## Team Task Split

### ✅ Done

| Task ID | Task | Branch | Owner |
|---|---|---|---|
| Task 1 | Project Scaffolding | `feature/project-setup` | Both |
| Task 2 | Backend Models & Seed Data | `feature/backend-models-seed` | Backend |
| Task 3 | Scoring Engine Logic | `feature/scoring-engine` | Backend |
| Task 4 | Score API Endpoints | `feature/scoring-engine` | Backend |
| Task F1 | Dashboard Screen | `feature/dashboard-overview` | Frontend |
| Task B1 | AI Advisor Service | `feature/ai-readiness-advisor-backend` | Backend |
| Task B2 | AI Advisor API Endpoint | `feature/ai-readiness-advisor-backend` | Backend |
| Task F2 | Assets Table Screen (PR #5) | `feature/assets-table-ui` | Frontend |
| Task F3 | Map View Screen (PR #6) | `feature/map-view` | Frontend |
| Task F4 | AI Advisor UI Screen (PR #7) | `feature/ai-readiness-advisor-ui` | Frontend |
| Task P1 | Demo Polish (PR #12) | `feature/demo-polish` | Both + Team Lead |
| — | Coastal UI refresh (PR #13) | `feature/ui-refresh-dashboard` | Frontend |

### 🔄 Awaiting Review — merge in this order

Branches 4 to 6 are each built on the one before.

| Order | Branch | What it does |
|---|---|---|
| 1 | `fix/ci-workflow` (PR #20) | Repairs `ci.yml` so CI can start |
| 2 | `docs/review-workflow` (PR #21) | Reviewers, security review steps, optional Graphify |
| 3 | `fix/ci-lint-baseline` (PR #16) | Clears the Ruff and ESLint failures |
| 4 | `feature/ai-advisor-hardening` (PR #17) | Tasks B4 and B5; saves and reuses AI advice |
| 5 | `feature/demo-data-integrity` (PR #18) | Shows AI advice on the dashboard; replaces mock data with error states; labels sample advice |
| 6 | `docs/sync-with-implementation` (PR #19) | Brings the docs in line with the code |

### ⏸ Open

| Item | Status |
|---|---|
| Tasks B3 and F5 — `feature/cicd-deployment` | On hold |
| Tasks B9–B11 — smoke test, security check, final demo check | To run on Docker with PostgreSQL; see `docs/08-backend-tasks.md` |
| Demo screenshots backup | Not started |
| PR #14 — Malay/Boracay | Changes requested; multi-LGU needs scope approval |
| PR #15 — Graphify automation | Draft, frozen |

---

## Gaps Needed Before Demo (Not Originally Planned)

These are not nice-to-have. They protect the demo.

| Gap | Why It Matters | Owner | Priority |
|---|---|---|---|
| Seed data calibration | Score must tell the intended Carles story | Backend + Team Lead | 🔴 High |
| Full demo walkthrough script | Prevents messy live demo | Team Lead | 🔴 High |
| E2E smoke test | Catches broken routes before demo | Both | 🔴 High |
| Error and loading states on all screens | Prevents awkward blank screens | Frontend | 🔴 High |
| AI fallback response | OpenAI may fail or rate-limit during demo | Backend | 🔴 High |
| API contract check | Frontend and backend field names must match | Both | 🔴 High |
| Demo screenshots backup | Needed if internet or API fails live | Team Lead | 🔴 High |
| Security sanity check | API keys must not be exposed in frontend | Backend + Team Lead | 🔴 High |
| Accessibility pass | Judges may notice poor contrast and focus | Frontend | 🟡 Medium |
| Mobile/responsive check | Demo may happen on projector | Frontend | 🟡 Medium |
| .env.example completeness | Dev environment must be repeatable | Backend | 🟡 Medium |

---

## Definition of Done — By Role

### Backend Done Means
- API endpoint returns expected data
- Database query is scoped correctly
- Scoring rules are deterministic
- OpenAI does not calculate the numeric score
- Tests or manual API checks pass
- No API keys exposed
- Seed data supports the demo story

### Frontend Done Means
- Route loads without crash
- API data renders correctly
- Loading, empty, and error states exist
- UI works on laptop or demo screen
- No obvious contrast or focus issues
- No console errors
- Screen matches the demo flow

### Team Lead Done Means
- PR reviewed and acceptance criteria checked
- Scope has not expanded
- Demo story still holds
- main remains stable and deployable
- Team knows what the next task is

---

## Important Rules for All Devs

1. **CI files belong in `feature/cicd-deployment` only.** Do not add `ci.yml`, `scheduled-review.yml`, or `scheduled_review.py` changes to feature/assets-table, feature/map-view, or feature/ai-readiness-advisor branches.
2. **Do not merge `main` into your feature branch mid-development.** This pulls in unrelated files and causes CodeRabbit to review out-of-scope code. If you need to catch up with main, rebase instead.
3. **Category filter values must use singular backend enum values:** `work_spot`, `accommodation`, `service`, `transport`, `attraction`. Do NOT use plural forms.
4. **All frontend constants (category keys, colors, endpoints) must come from `frontend/src/lib/constants.js`.** Do not define duplicate local arrays in route files.
5. **OpenAI must never calculate the numeric score.** The backend Python scoring engine computes all numbers. OpenAI only explains the result and suggests LGU actions.

---

## Claude Code Skills

### Built-in Skills

| Skill | Invoke | Use in this project |
|---|---|---|
| `react-dev` | `/react-dev` | All frontend feature branches |
| `python-testing` | `/python-testing` | Backend scoring and API tests |
| `frontend-testing` | `/frontend-testing` | Dashboard and assets screens |
| `playwright-e2e-testing` | `/playwright-e2e-testing` | `feature/demo-polish` E2E tests |
| `wcag-accessibility-audit` | `/wcag-accessibility-audit` | `feature/demo-polish` accessibility check |
| `security-review` | `/security-review` | `feature/cicd-deployment` before prod |
| `dependency-vulnerability-triage` | `/dependency-vulnerability-triage` | `feature/cicd-deployment` npm audit |
| `simplify` | `/simplify` | Any branch after implementation |
| `review` | `/review` | Every PR before merge |
| `agent-ops-cicd-github` | `$agent-ops-cicd-github` | `feature/cicd-deployment` |

### Installed External Skills

| Skill | Invoke | Use in this project |
|---|---|---|
| `chart-visualization` | `/chart-visualization` | `feature/dashboard-overview` — Recharts score cards and charts |
| `systematic-debugging` | `/systematic-debugging` | Any branch — structured fault isolation |
| `test-driven-development` | `/test-driven-development` | `feature/scoring-engine` — write test first, then implement |
| `graphify` | `/graphify` | Any branch — build a queryable knowledge graph of the codebase instead of grepping raw files |

#### Graphify — Knowledge Graph Skill

Graphify turns the project into a traversable knowledge graph (code + docs) using tree-sitter AST. No API cost for code — fully local. Current graph: **655 nodes, 796 edges, 77 communities**.

**Automation already installed:**

| Hook | Trigger | Effect |
|---|---|---|
| `post-commit` | Every `git commit` | Silently rebuilds graph (AST, ~1s, no API) |
| `post-checkout` | Every `git checkout` | Rebuilds graph for the new branch |
| `PreToolUse:Bash` | Before any Bash search command | Reminds Claude to query graph first |
| `PreToolUse:Read` | Before reading source files | Reminds Claude to query graph first |

**One-time setup per developer:**

```bash
uv tool install graphifyy
graphify install --project   # registers skill + hooks
graphify . --code-only       # build initial graph (no API key needed)
```

**Mandatory workflow steps (enforced by hooks):**

```bash
# Before starting any feature:
graphify query "how does <area> work"
graphify explain "<key model or function>"

# During PR review — check blast radius:
graphify path "<changed thing>" "<thing that might break>"

# Build graph output files to browser (optional, useful for onboarding):
open graphify-out/graph.html
```

**Note:** `graphify-out/` is gitignored. Each developer builds it locally once; the post-commit hook keeps it fresh from that point on.

---

## Claude Code Task Protocol (reminder)

Before coding any feature, Claude responds with:
1. What I understand
2. Files I expect to modify
3. Implementation steps
4. Acceptance criteria
5. Risks or unclear items

**Do not write code until the human approves the plan.**

After completing a feature, Claude responds with:
1. Feature branch name
2. Summary of what was implemented
3. Files changed
4. Tests or checks run
5. Acceptance criteria status
6. Anything not completed
7. Risks or follow-up needed
8. Confirmation that no out-of-scope features were added
