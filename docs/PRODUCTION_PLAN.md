# Production plan: from capstone to product

Status: approved 24 Nov 2026. P1a and P1b done; P2 next.

This plan describes what Beyond the Search Bar needs before many companies can use it at
once. The target load is about 10,000 users. It compares the product with what is on the
market, lists the gaps found in the current code, and splits the work into phases. As
CLAUDE.md requires, the phases are built one at a time.

---

## 1. Where we stand in the market

The GEO / AI-visibility category is crowded and well funded. The main tools, from public
sources (pricing changes often, so treat these figures as indicative):

| Product | Positioning | Notable capabilities | Indicative price |
|---|---|---|---|
| Profound | Enterprise | Prompt Volumes and Conversation Explorer (a large consented panel of real user prompts); Agent Analytics (AI crawler visits from CDN or server logs); SSO, SCIM, SOC 2 Type II | Demo-gated, $2,000+/mo enterprise |
| Scrunch | Enterprise | Citations by source type; Responses API with full answers, citations and sentiment; Agent Experience Platform that serves AI-optimised pages to bots; Looker Studio; SSO | Not public |
| Peec AI | Mid-market (EU) | Multi-engine, multi-country tracking; source gap analysis by domain and URL; Looker Studio. Collects most data through the engines' web interfaces | about €89/mo and up |
| Otterly AI | Small teams | Simple prompt tracking and citation monitoring | about $29/mo and up |
| Semrush, Ahrefs Brand Radar, Uberall, Writesonic | Add-ons to existing suites | AI visibility as one module beside SEO or listings | $49–$109/mo starter tiers |

Sources: [Profound features](https://www.tryprofound.com/features),
[Profound AI instructions](https://www.tryprofound.com/ai-instructions),
[Profound user guide](https://help.tryprofound.com/articles/9085149197-user-guide),
[Scrunch products](https://scrunch.com/faqs/what-products-does-scrunch-offer-for-ai-search-optimization),
[Scrunch data collection](https://scrunch.com/faqs/category/features),
[AirOps: Scrunch vs Peec](https://www.airops.com/blog/scrunch-vs-peec-comparison),
[Superlines comparison](https://www.superlines.io/articles/best-ai-visibility-tools),
[Rework: best AEO tools 2026](https://resources.rework.com/tools/aeo-ai-visibility/best-aeo-tools-2026),
[Uberall GEO Studio pricing](https://uberall.com/en-us/pricing-geo-studio).

### Feature comparison

| Capability | Us today | Market |
|---|---|---|
| Multi-engine answer tracking | Yes: Perplexity, ChatGPT and Gemini through their APIs | Everyone |
| Mentions, share of voice, list position | Yes | Everyone |
| Citations and source analysis | Yes | Everyone; Peec and Scrunch go deeper by URL |
| Sentiment and accuracy labelling | Yes, LLM-labelled | Most |
| Evidence-linked gap list with priority | Yes | Partial in most tools |
| Grounded content drafting with approval | Yes: drafts use only approved facts and need a person's sign-off | Some tools; few ground drafts in approved facts |
| Agent that runs the loop, stopping for approval | Yes (LangGraph, checkpointed) | Rare |
| Noise-aware re-tests (repeat baseline, intervals) | Yes | Rare; most show raw deltas |
| Measurement accuracy against human labels | Yes, published on the Check page | Rare |
| ML model of what drives visibility, with a baseline gate | Yes | Not seen |
| Accounts, teams, many brands | **No** | Everyone |
| Scheduled daily or weekly tracking | **No** | Everyone |
| Alerts (email, Slack) | **No** | Most |
| Public API, CSV, Looker or BI export | **No** (internal API and PDF only) | Most mid-market and up |
| Real prompt volumes | **No** | Profound (large consumer panel) |
| AI crawler and bot analytics | **No** | Profound, Scrunch |
| SSO, audit log, SOC 2 | **No** | Enterprise tier |

### What sets us apart

Most tools in this market show movement but cannot tell you whether it is real. Our
strength is measurement you can defend:

- re-tests compared against a measured noise baseline,
- confidence intervals on every rate,
- published accuracy of the automatic labelling,
- a drivers model that is only used when it beats a simple baseline,
- every gap and draft traceable to the stored answers behind it.

Pitch: *"The GEO platform that tells you whether a change actually worked."* Pair it with
a regional focus (India first, many languages) that the US- and EU-centred tools serve
poorly.

### Honest limitations to keep visible

- **API answers are not consumer-app answers.** We use official APIs (compliant and
  repeatable). Some competitors drive the consumer web interfaces instead. API answers can
  differ from what a shopper sees in the app. Say so in the product, and measure the
  difference on a sample before claiming parity.
- **No prompt-volume data.** We cannot see what real users ask, and we must not estimate
  it without a data source. Proxies such as Search Console queries or a customer's own
  site-search logs can be imported later, clearly labelled as proxies.

---

## 2. Gaps in the current code (production blockers)

From a review of `src/api/main.py`, `src/api/jobs.py`, `src/config.py` and `db/migrations/`:

| # | Gap | Why it blocks production |
|---|---|---|
| 1 | **No authentication.** All 40+ endpoints are open | Anyone who can reach the API can read data, spend money on engine calls and approve drafts |
| 2 | **Single tenant.** Brands come from one YAML file (`configs/beauty_india.yaml`); no table has a workspace or owner | One brand per deployment; customers' data cannot be separated |
| 3 | **Jobs run in memory** (`ThreadPoolExecutor` inside the API process) | A restart or deploy loses running jobs; jobs cannot spread across machines; one heavy customer can starve the rest |
| 4 | **No provider rate limiting or retries.** Failed calls are stored, but bursts hit 429s (seen in our Gemini runs) | At scale most calls would fail during peaks |
| 5 | **No spending limits.** Cost is recorded per run, never enforced | A single click can run up an unbounded bill |
| 6 | **No scheduling** | Tracking over time, the core of the product, depends on someone clicking |
| 7 | **CORS hard-coded to localhost**; reports written to local disk | Cannot be deployed as is |
| 8 | **Approvals record typed initials**, not a signed-in user | No real audit trail |
| 9 | **No packaging, CI or environments** (no Dockerfile, CI workflow or staging) | Cannot release safely |
| 10 | **Raw tables grow without limit**; dashboards aggregate on every read | Slows down after a few months of daily tracking |
| 11 | **Two UIs** (legacy Streamlit `app/` and the Next.js `web/`) | Twice the surface to secure and maintain |

---

## 3. Sizing for about 10,000 users

All figures are planning assumptions, not measurements, and must be checked with a load
test in Phase P3.

- 10,000 users is about 500–1,000 workspaces (brands), at 10–20 users each.
- A typical workspace tracks 100 prompts on 3 engines daily: 300 engine calls a day, plus
  about 300 labelling calls.
- Total: about 300,000–600,000 calls a day, averaging 4–7 calls a second, with peaks
  several times higher if schedules bunch up. Spread schedules over the day, and limit
  each provider globally.
- Raw answers at about 5 KB each: roughly 1.5–3 GB a day. Partition by month and archive
  old raw text to object storage (Supabase Storage), keeping the derived records.
- Dashboard reads are cheap if they come from daily roll-up tables. 10,000 users reading
  pre-computed aggregates is a modest load for Postgres with a connection pooler.
- The largest cost is engine and LLM calls, not infrastructure. Budgets and quotas
  (Phase P2) matter more than raw compute.

---

## 4. Target architecture

```
 Browser ── Next.js web (auth session, org switcher)
                │  HTTPS, JWT
                ▼
          FastAPI  /v1  (stateless, horizontally scaled)
                │ enqueue                          ▲ read roll-ups
                ▼                                  │
   Postgres (Supabase): tenants, RLS, job queue, results, roll-ups, pgvector
                ▲ claim (FOR UPDATE SKIP LOCKED)
                │
          Worker processes (N): discovery · diagnose · draft · agent · retest · report
                │  per-provider rate limiter, retries, budget check
                ▼
          Perplexity / OpenAI / Gemini APIs
   Scheduler (pg_cron or worker tick) ── enqueues scheduled tracking runs
   Object storage (Supabase Storage) ── PDFs, archived raw answers
```

Principles:

- The engines in `src/<engine>/` stay plain Python modules with pydantic inputs and
  outputs. Every one gains a `workspace_id` input; none of them learns about HTTP or auth.
- One database, Supabase only. Tenant isolation is enforced in Postgres (row-level
  security), not just in application code.
- API and web processes are stateless. All long work goes through the durable queue.
- Every external call is rate-limited, retried with backoff, budget-checked and metered.

---

## 5. Phases (built one at a time; each ends with tests, docs and a commit)

### P1 — Accounts and tenancy (foundation)

Split in two:

- **P1a (done).** Supabase Auth sign-in; a role check on every route (enforced by a test);
  workspaces, memberships, invitations and an audit log; Team page; approvals record the
  signed-in user; CORS from settings. RLS turned on for every table, which closed a live
  Data API exposure (see DECISION_LOG). Only one workspace may exist.
- **P1b (done 27 Nov 2026).** Everything below that was not yet done: `workspace_id` on the data tables,
  brand config in the database, more than one workspace.

Full scope:
- Tables `organizations`, `workspaces` (one per tracked brand), `memberships` (roles:
  owner, editor, viewer). Add `workspace_id` to every data table, and backfill the
  current Sephora data into a "Sephora India pilot" workspace.
- Move brand, competitor, alias, market and engine settings from YAML into the database.
  The YAML stays as a seed file, versioned as now.
- Supabase Auth sign-in. FastAPI verifies the JWT and resolves workspace and role on every
  request. Postgres RLS policies act as a second line of defence.
- Approvals store the user ID instead of typed initials.
- CORS origins, the public URL and the like come from settings.
- Web: sign-in page, workspace switcher, members page.
- Tests: tenancy isolation (user A can never read workspace B), role checks, migration
  backfill.

### P2 — Durable jobs, rate limits, budgets, schedules
- `job_queue` table and a separate `worker` process (Postgres `SKIP LOCKED`; no new
  service). Jobs survive restarts and have retries with backoff, idempotency keys, and
  per-workspace concurrency caps.
- Per-provider token-bucket rate limiter shared by all workers, which handles 429s.
- Usage metering (calls, tokens, cost per workspace per day) and monthly budgets checked
  before a job is queued and again during it.
- Scheduled tracking (daily or weekly per workspace), spread over the day.

### P3 — Ship it
- Dockerfiles for api, worker and web; GitHub Actions CI (ruff, pytest, tsc, eslint,
  build, migration check); staging and production environments.
- Structured JSON logs with `request_id`, `job_id` and `workspace_id`; health and
  readiness endpoints; basic metrics; error tracking.
- Database backups and point-in-time recovery; a migration runner with a version table.
- Load test against the sizing in section 3; set SLOs (for example 99.5% API
  availability, and 95% of scheduled runs done within 2 hours).
- Retire the Streamlit UI.

### P4 — Product surface
- Onboarding wizard: add brand, competitors and aliases, pick engines, get suggested
  starter questions, run the first measurement.
- Alerts: email and Slack when visibility drops beyond the noise band, or a competitor
  overtakes.
- Versioned public API (`/v1`) with workspace API keys, pagination and rate limits; CSV
  export; webhooks.
- Settings: members, API keys, budgets, schedules, bring-your-own engine keys.

### P5 — Scale and model operations
- Partition raw answer tables by month; daily roll-up tables; retention and archiving.
- ML: retrain the drivers model per workspace on a schedule once there is enough data,
  keeping the baseline gate. Register models in MLflow; monitor drift and labelling
  accuracy. Pooling data across customers would be opt-in only.
- Agent: per-run cost and step caps, tool allow-list, eval suite (`evals/`) run in CI as
  a release gate.
- Optional new data: AI crawler analytics from uploaded server or CDN logs; prompt-volume
  proxies from Search Console, clearly labelled.

### P6 — Enterprise
- SSO (SAML), an audit log UI, data-retention controls and a DPA.
- Billing (plans and quotas mapped to the P2 metering).
- SOC 2 readiness.

---

## 6. Decisions

| Decision | Choice | Status |
|---|---|---|
| Sign-in | Supabase Auth (`@supabase/supabase-js` in the web app; API checks tokens with `httpx`) | Decided 24 Nov 2026 |
| Job queue | Postgres table plus our own worker | Decided 24 Nov 2026 |
| Hosting | Vercel (web) plus Render (api, worker) | Decided 24 Nov 2026 |
| Error tracking | Sentry free tier, or logs only for now | Open; a new external service needs approval |
| Billing | Leave until P6 | Open |
