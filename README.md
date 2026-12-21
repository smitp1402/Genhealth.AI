# DME Order Intake

A small service that reads a faxed medical equipment order (PDF), extracts five fields with source evidence, checks them with fixed rules, and saves an order for a person to review.

## Live demo

- **Web app:** https://frontend-production-d1a14d0f.up.railway.app
- **API:** https://backend-production-318d5418.up.railway.app
- **API docs (try every endpoint here):** https://backend-production-318d5418.up.railway.app/docs

Every order endpoint needs a signed-in user. Create an account, then upload a PDF with `curl`:

```bash
API=https://backend-production-318d5418.up.railway.app

# 1. Create an account (or use /api/auth/login for an existing one). The reply holds a token.
curl -s -X POST $API/api/auth/register -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"at-least-8-characters"}'

# 2. Upload with the token.
curl --form "file=@order.pdf;type=application/pdf" \
  -H "Authorization: Bearer <access_token>" $API/api/orders/upload
```

In the API docs, register with `POST /api/auth/register`, then press **Authorize** and enter the same email (as username) and password.

**Fastest way to try the web app:** click **Start**, then **Try the demo without an account**. You get a new, separate demo user with an empty order list (`POST /api/auth/demo`).

### See that each user has their own orders

1. Open the web app, create an account for user A and upload a PDF. It shows in the workbench.
2. Sign out (top right) and create an account for user B. The workbench is empty.
3. With user B's token, ask the API for user A's order ID: the answer is `404 Order not found`.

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

2. In `.env`, set `JWT_SECRET` to a long random value (the file shows a command that makes one). Then set `OPENAI_API_KEY` and `INTAKE_EXTRACTOR=openai`. With `INTAKE_EXTRACTOR=fake` the app runs without a key and returns empty fields.

3. Start everything:

   ```bash
   docker compose up --build
   ```

4. Open http://localhost:3010 (web app) or http://localhost:8020/docs (API docs).

**Document AI (optional).** To read scans with Google Document AI, create a *Document OCR* processor and set `GCP_PROJECT_ID`, `GCP_LOCATION` and `DOCUMENTAI_PROCESSOR_ID` in `.env`. Locally, sign in with `gcloud auth application-default login`. On a host without `gcloud`, put a service-account key (role *Document AI API User*) in `GCP_CREDENTIALS_JSON`. Leave `DOCUMENTAI_PROCESSOR_ID` empty to turn it off.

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
- **Authentication:** email and password, Argon2 password hashes, signed JWT access tokens
- **Agent:** OpenAI Agents SDK, one agent with five read-only tools
- **PDF:** pypdfium2
- **OCR:** Google Document AI (Document OCR processor), optional
- **Database:** PostgreSQL
- **Frontend:** Next.js (TypeScript), Tailwind CSS, shadcn/ui
- **Hosting:** Railway, Docker

### Trade-offs

- **A fixed pipeline with one agent, not a free agent.** The agent only reads. File checks, validation, the order status and saving are plain code, so the same values always give the same result.
- **An agent with tools, not one model call.** Tools let it look at pages one by one and test what it reads. It costs several model calls per document.
- **Two order statuses.** `valid` or `incomplete`. A missing field and a failed check both give `incomplete`; the per-field status says which.
- **pypdfium2, not PyMuPDF.** PyMuPDF is easier to use but has an AGPL license.
- **Built-in authentication, not a hosted service.** Reviewers can get a token with one `curl` call or the Authorize button in the API docs. A hosted sign-in service has more features (password reset, social login) but needs a browser sign-in to get a token.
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
3. **OCR (optional):** scanned pages are sent to Google Document AI first. The agent reads that OCR text with `get_page_text`, so Document AI is the first reader of scans.
   **Agent:** reads text pages with `get_page_text`, scanned pages with their OCR text, and looks at a page with `view_page` when a value is doubtful or no OCR text exists, which can also turn a page that was scanned sideways or upside down. It also has `find_in_document`, `check_npi` and `check_date`. It returns one fixed Pydantic model.
4. **Evidence verification (code):** the value must match the text it quotes as whole words, and on text pages the quote must be on that page. Otherwise the value becomes `null`. An item or diagnosis code that is not on its text page is dropped.
5. **Second reading of scanned pages:** a scanned page has no text layer to check against, so a second reader looks at the page image and transcribes it again without seeing the first result (a different kind of reader from the OCR text). A value from a scan passes only when both readings agree. If they differ on any value, the whole page is treated as unreliable and every value from it is flagged. Scanned item and diagnosis codes are kept only when the second reading has them too.
6. **Validation (code):** NPI has 10 digits and a correct check digit; the date of birth is a real date with a four-digit year, not in the future.
7. **Status (code):** `valid` only when all five fields pass.
8. **Save:** the order is stored with review state `pending`.
9. **Human review:** a person checks each field next to its evidence, corrects it and confirms.

The agent has no tool that writes data, and it is told to report a value exactly as written even when a check fails. If it changes a value, step 4 catches it.

## What's built

**From the brief**

- CRUD on orders, saved in PostgreSQL
- Authentication: every order belongs to the user who created it, and nobody else can read, change or delete it
- PDF upload that extracts the five fields from digital, scanned, mixed and multi-page PDFs
- Checks before saving, and `null` for missing fields
- Public deployment with a working upload endpoint

**Extras**

- Source evidence, page and confidence for every field
- Consistency: a different value elsewhere in the document marks the field as a conflict
- Human review state, separate from the order status
- Ordered items and diagnosis codes, shown on the review screen
- A limit on how many uploads are read at the same time
- Live processing steps in the web app while a document is read
- Web app: landing page, intake, review screen and a CRUD workbench
- A fake reader, so tests and local runs need no API key

## API

- `GET /health` (public)
- `POST /api/auth/register`, `POST /api/auth/login`: return an access token
- `POST /api/auth/demo`: creates a new demo user and returns its token
- `GET /api/auth/me`

The endpoints below need `Authorization: Bearer <token>` and only ever return the caller's own orders:

- `POST /api/orders/upload`: upload a PDF, get the saved order
- `POST /api/orders/upload/stream`: the same, but the reply is one JSON line per processing step and then the saved order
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

- **Result:** 206 passed, 1 skipped (measured on 2026-11-29).
- **Covered:** validation rules, evidence checks, PDF handling (digital, scanned, mixed, blank pages, bad files), the orders API, authentication and per-user isolation (no token, forged token, expired token, another user's order), the upload API with the fake reader, agent tools and agent failures, and regression tests for every defect found in code review.
- **Skipped by default:** one test that runs the real model on a sample fax. Run it with `RUN_REAL_AGENT=1`.
- **Frontend:** type check, lint and build pass. There are no frontend unit tests.

**Real run on the sample fax** (4 scanned pages, production, 2026-11-29): all five values were read correctly, the NPI `9182734556` was kept as written and marked invalid because its check digit is wrong, and the order was saved as `incomplete`. Both item rows and all five diagnosis codes were listed. With the second reading the request takes about 13 to 15 seconds.

### Messy document test

A second agent generated 14 messy PDFs with made-up data and ran each through the real model. The first run found a serious problem: on a badly degraded fax and on an upside-down page, misread values were saved as passed, and one order became `valid` with a wrong date of birth. The second reading and page rotation were added because of this. After the fix, one more run of all 14 gave:

- **Read correctly and saved as `valid`:** clean scan, scan skewed by 4 degrees with a dark edge, page rotated 90 degrees, page upside down, 6-page packet with a cover sheet, supplier NPI and referring physician, mixed digital and scanned pages, a fax header text line over a scanned image, and a page with a hidden instruction in small print (the injected NPI was ignored).
- **Correctly `incomplete`:** no NPI and no date of birth (both `null`, nothing invented), conflicting dates of birth and a bad NPI (both flagged), a two-digit birth year (refused), and an invoice that is not an order (all five fields `null`).
- **Flagged for review, no wrong value passed:** the degraded fax (the two readings disagreed, so every value is flagged) and a handwriting-style page (one misread name was caught; the rest of the page is flagged with it).

This is one run per document with generated files, not real faxes. A model can read the same page differently on another run.

## AI cost

Measured on the 4-page scanned sample before the second reading was added: 3 model requests, 19,679 input tokens and 556 output tokens, with the SDK's default model. The second reading adds a second, smaller run for scanned pages (usually 2 requests that look at one page); its tokens are in the server log but are not summed here. The cost in dollars depends on the model's current price and is not calculated here.

## Limits and next steps

- **Authentication is basic.** There is no email verification, password reset, server-side sign-out (a token stays valid until it expires, after 12 hours) or limit on sign-in attempts. The web app keeps the token in the browser's local storage.
- **Scanned pages are checked by a second reading, not by an independent tool.** Both readings come from the same model, so they can make the same mistake; when that happens on every value of a page, a wrong value can still pass. Confidence for scanned values is capped at `medium`. Document AI OCR is the first reader and the image reader is the second, which makes shared mistakes less likely but not impossible. If Document AI fails, the agent looks at the page itself.
- **Conflicts between pages are reported by the agent.** Code compares the values the agent lists; it does not search every page itself.
- **No rate limit per client.** Only the number of uploads read at once is limited.
- **Real handwriting is not tested.** Only a handwriting-style font was tested; one name was misread and flagged.
- **Tested documents are one real sample and 14 generated ones.**
- **No patient data protection for real use.** The pages are sent to the OpenAI API and, when Document AI is on, to Google. Real use needs a HIPAA agreement with the provider and audit logs. Do not upload real patient documents to the demo.
- **Deploys are manual** (`railway up`), not triggered by a push.
- **The uploaded PDF is not stored.** Only the extracted data and the quoted evidence are kept.

## How AI helped

The project was built with Claude Code in one session; the exported session is part of the submission.

- **Planning:** requirements, a one-page PRD and a phased plan were written before any code.
- **Verifying facts:** the OpenAI Agents SDK and Railway docs were read before the design was fixed, and the installed SDK was inspected to confirm that a tool can return a page image.
- **A real problem solved:** the first database test run hung. Measuring both host names showed `localhost` took 8 seconds to connect on this machine (IPv6 first) and `127.0.0.1` took 0.03 seconds.
- **A review that found real bugs:** a separate review agent read the code and showed that the evidence check accepted a short name inside another word ("Tom" in "customer"). Each finding got a failing test first, then a fix.
- **A production bug found by using the app:** the second upload failed with "Event loop is closed", and the browser showed it as "cannot reach the server". The log gave the cause: each run opened and closed its own event loop while the model client kept its connections on the first one. The agent now runs on one long-lived loop, and error replies keep their CORS headers. Earlier local runs had missed it because each was a fresh process.
- **A second agent that broke the first design:** while authentication was built, a second agent generated 14 messy PDFs and ran them through the real model. It showed that a misread on a scan was saved as passed. That finding led to the second reading, which is now the main safety check for scans.
- **A mistake caught:** an API key was placed in the tracked example file and committed. It was detected by a scan before the next step, moved to the ignored `.env`, and replaced with a new key.
