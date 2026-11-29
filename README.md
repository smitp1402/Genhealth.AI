# DME Order Intake

A small service that reads a faxed medical equipment order (PDF), extracts five fields with source evidence, checks them with fixed rules, and saves an order for a person to review.

## Live demo

- **Web app:** https://frontend-production-d1a14d0f.up.railway.app
- **API:** https://backend-production-318d5418.up.railway.app
- **API docs (try every endpoint here):** https://backend-production-318d5418.up.railway.app/docs

Upload a PDF with `curl`:

```bash
curl --form "file=@order.pdf;type=application/pdf" \
  https://backend-production-318d5418.up.railway.app/api/orders/upload
```

## What it extracts

- Patient first name, last name and date of birth
- Ordering provider name and NPI

It also lists the ordered items (code, description, side, quantity) and the diagnosis codes.

Each field comes back with its value, the exact text it was read from, the page, a confidence level (`high`, `medium`, `low`) and a status. A field that is not in the document is `null`. It is never guessed.

## Setup and run

You need Docker, or Python 3.12+ with [uv](https://docs.astral.sh/uv/) and Node 22.

1. Get the code and create your settings file:

   ```bash
   git clone https://github.com/smitp1402/Genhealth.AI.git
   cd Genhealth.AI
   cp .env.example .env
   ```

2. In `.env`, set `OPENAI_API_KEY` and `INTAKE_EXTRACTOR=openai`. With `INTAKE_EXTRACTOR=fake` the app runs without a key and returns empty fields.

3. Start everything:

   ```bash
   docker compose up --build
   ```

4. Open http://localhost:3010 (web app) or http://localhost:8020/docs (API docs).

The ports can be changed in `.env` (`WEB_PORT`, `API_PORT`, `DB_PORT`).

**Without Docker for the apps** (database still in Docker):

```bash
docker compose up -d db
cd backend && uv sync && uv run alembic upgrade head
uv run uvicorn app.main:app --port 8020 --reload
# in a second terminal
cd frontend && npm install && npm run dev -- --port 3010
```

## Tech stack

- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic
- **Agent:** OpenAI Agents SDK, one agent with five read-only tools
- **PDF:** pypdfium2
- **Database:** PostgreSQL
- **Frontend:** Next.js (TypeScript), Tailwind CSS, shadcn/ui
- **Hosting:** Railway, Docker

### Trade-offs

- **A fixed pipeline with one agent, not a free agent.** The agent only reads. File checks, validation, the order status and saving are plain code, so the same values always give the same result.
- **An agent with tools, not one model call.** Tools let it look at pages one by one and test what it reads. It costs several model calls per document.
- **Two order statuses.** `valid` or `incomplete`. A missing field and a failed check both give `incomplete`; the per-field status says which.
- **pypdfium2, not PyMuPDF.** PyMuPDF is easier to use but has an AGPL license.
- **JSON column for field results.** Simple to store and return; harder to query by field than a separate table.
- **Processing inside the upload request.** No queue to run. A page limit and a timeout keep requests short.

## Architecture

```mermaid
flowchart TB
  subgraph Frontend
    UI[Next.js: landing, intake, review, workbench]
  end
  subgraph Backend
    API[FastAPI routes + Pydantic validation]
    PIPE[Intake pipeline, fixed steps in code]
    RULES[Evidence checks and validation rules]
    REPO[Order repository]
  end
  subgraph AI
    AGENT[Intake agent, read-only tools]
    OAI[OpenAI API]
  end
  subgraph Data
    DB[(PostgreSQL)]
  end
  UI --> API
  API --> PIPE
  PIPE --> AGENT
  AGENT --> OAI
  PIPE --> RULES
  PIPE --> REPO
  API --> REPO
  REPO --> DB
```

### The intake pipeline

1. **File validation:** real PDF, size limit, page limit, not damaged or password protected.
2. **Preprocessing:** read each page; mark it as text, scanned or blank.
3. **Agent:** reads text pages with `get_page_text` and scanned pages with `view_page`. It also has `find_in_document`, `check_npi` and `check_date`. It returns one fixed Pydantic model.
4. **Evidence verification (code):** the value must match the text it quotes as whole words, and on text pages the quote must be on that page. Otherwise the value becomes `null`. An item or diagnosis code that is not on its text page is dropped.
5. **Validation (code):** NPI has 10 digits and a correct check digit; the date of birth is a real date with a four-digit year, not in the future.
6. **Status (code):** `valid` only when all five fields pass.
7. **Save:** the order is stored with review state `pending`.
8. **Human review:** a person checks each field next to its evidence, corrects it and confirms.

The agent has no tool that writes data, and it is told to report a value exactly as written even when a check fails. If it changes a value, step 4 catches it.

## What's built

**From the brief**

- CRUD on orders, saved in PostgreSQL
- PDF upload that extracts the five fields from digital, scanned, mixed and multi-page PDFs
- Checks before saving, and `null` for missing fields
- Public deployment with a working upload endpoint

**Extras**

- Source evidence, page and confidence for every field
- Consistency: a different value elsewhere in the document marks the field as a conflict
- Human review state, separate from the order status
- Ordered items and diagnosis codes, shown on the review screen
- A limit on how many uploads are read at the same time
- Web app: landing page, intake, review screen and a CRUD workbench
- A fake reader, so tests and local runs need no API key

## API

- `GET /health`
- `POST /api/orders/upload`: upload a PDF, get the saved order
- `POST /api/orders`: create an order by hand
- `GET /api/orders?page=1&limit=20`
- `GET /api/orders/{id}`
- `PATCH /api/orders/{id}`: correct fields; the checks run again
- `POST /api/orders/{id}/confirm`: mark as reviewed by a person
- `DELETE /api/orders/{id}`

Every reply has the same shape: `success`, `data`, `error`, `meta`.

## Testing

```bash
docker compose up -d db
cd backend && uv run pytest --cov=app
```

- **Result:** 146 passed, 1 skipped, 97% coverage (measured on 2026-11-29).
- **Covered:** validation rules, evidence checks, PDF handling (digital, scanned, mixed, blank pages, bad files), the orders API, the upload API with the fake reader, agent tools and agent failures, and regression tests for every defect found in code review.
- **Skipped by default:** one test that runs the real model on a sample fax. Run it with `RUN_REAL_AGENT=1`.
- **Frontend:** type check, lint and build pass. There are no frontend unit tests.

**Real run on the sample fax** (4 scanned pages, production, 2026-11-29): all five values were read correctly, the NPI `9182734556` was kept as written and marked invalid because its check digit is wrong, and the order was saved as `incomplete`. Both item rows and all five diagnosis codes were listed. The request took about 11 seconds. Three more local runs gave the same result.

## AI cost

One measured run on the 4-page scanned sample, including items and diagnosis codes: 3 model requests, 19,679 input tokens and 556 output tokens, with the SDK's default model. The cost in dollars depends on the model's current price and is not calculated here.

## Limits and next steps

- **No authentication.** The brief asks for authentication so each user sees only their own orders. This is not built: anyone with the URL can read, change and delete every order. The fastest fix is a token per user and an owner column on orders.
- **Scanned pages have no independent evidence check.** The quote cannot be searched in a text layer, so confidence is capped at `medium` and items are marked as scanned. A scanned order can still become `valid` on the agent's reading alone; it stays `pending` until a person confirms it. A second reader (OCR) would close this gap.
- **Conflicts between pages are reported by the agent.** Code compares the values the agent lists; it does not search every page itself.
- **No rate limit per client.** Only the number of uploads read at once is limited.
- **Handwriting is not tested.** The agent can view page images, but no handwritten sample was available.
- **Only one sample document was tested with the real model.**
- **No patient data protection for real use.** The pages are sent to the OpenAI API. Real use needs a HIPAA agreement with the provider, authentication and audit logs. Do not upload real patient documents to the demo.
- **Deploys are manual** (`railway up`), not triggered by a push.
- **The uploaded PDF is not stored.** Only the extracted data and the quoted evidence are kept.

## How AI helped

The project was built with Claude Code in one session; the exported session is part of the submission.

- **Planning:** requirements, a one-page PRD and a phased plan were written before any code.
- **Verifying facts:** the OpenAI Agents SDK and Railway docs were read before the design was fixed, and the installed SDK was inspected to confirm that a tool can return a page image.
- **A real problem solved:** the first database test run hung. Measuring both host names showed `localhost` took 8 seconds to connect on this machine (IPv6 first) and `127.0.0.1` took 0.03 seconds.
- **A review that found real bugs:** a separate review agent read the code and showed that the evidence check accepted a short name inside another word ("Tom" in "customer"). Each finding got a failing test first, then a fix.
- **A production bug found by using the app:** the second upload failed with "Event loop is closed", and the browser showed it as "cannot reach the server". The log gave the cause: each run opened and closed its own event loop while the model client kept its connections on the first one. The agent now runs on one long-lived loop, and error replies keep their CORS headers. Earlier local runs had missed it because each was a fresh process.
- **A mistake caught:** an API key was placed in the tracked example file and committed. It was detected by a scan before the next step, moved to the ignored `.env`, and replaced with a new key.
