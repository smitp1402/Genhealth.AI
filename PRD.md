# PRD: DME Order Intake Service

- **Status:** Draft (not approved)
- **Date:** 2026-11-29
- **Owner:** Smit Panchal
- **Source:** GenHealth take-home brief, the sample fax, and decisions made by the owner in the working session

Labels used below: **[Brief]** = written in the brief. **[Owner]** = decided by the owner. **[Suggested]** = proposed by the assistant, not approved. **[Open]** = needs the owner's decision.

## 1. Problem

A durable medical equipment (DME) supplier receives faxed, scanned orders from doctors. A person types the patient and provider details into a system by hand. A wrong value can cause a denied claim or a delayed patient. [Brief]

## 2. Goal

A small REST API that reads an uploaded order PDF, extracts the key fields with evidence, checks them, and saves an order. It never guesses a missing field. [Brief]

## 3. Users

- **Intake staff at a DME supplier:** upload order PDFs and manage their own orders. [Brief, implied]
- **GenHealth reviewers:** test the public API with PDFs we have never seen, including scanned faxes and messy multi-page files. [Brief]

## 4. Functional requirements

### Must-have

- **FR-1 Order CRUD [Brief]:** create, read, update and delete an Order, saved in a database.
  - Accept: each operation works through the API and the data survives a restart.
- **FR-2 PDF upload and extraction [Brief]:** accept a PDF and extract patient first name, last name, date of birth, ordering provider name and NPI.
  - The intake agent handles digital, scanned, mixed-format and multi-page PDFs. [Owner]
  - Accept: works on a digital PDF (pages with a text layer).
  - Accept: works on a scanned PDF with no text layer (the sample fax).
  - Accept: works on a mixed-format PDF, where some pages have a text layer and some are scans. The reliable-text check is made for each page.
  - Accept: works on a multi-page PDF.
- **FR-3 Intake pipeline [Owner]:** the upload runs these steps in order:
  1. File validation
  2. PDF preprocessing
  3. Check for reliable text
  4. Text extraction (reliable text found) or vision extraction (no reliable text)
  5. LLM structured extraction
  6. Evidence verification
  7. Deterministic validation (fixed rules in code)
  8. Order marked valid or incomplete
  9. Structured JSON output
  10. Store in PostgreSQL
  - Steps 4 and 5 are done by an intake agent that uses read-only tools: read page text, view page image, search the document, check an NPI, check a date. [Owner]
  - Steps 6 and 7 run again in code after the agent. Code, not the agent, decides the final status and what is saved. [Owner]
  - The agent reports values as read and never corrects a value that fails a check. [Owner]
  - Accept: the agent stops after a fixed maximum number of tool calls.
- **FR-4 Field output [Owner]:** during LLM structured extraction, each field is returned with its value, its source evidence and a confidence score.
  - Confidence is a level: `high`, `medium` or `low`. [Owner]
  - Accept: the JSON output holds value, evidence and confidence for each of the five fields.
- **FR-5 Consistency [Owner]:** during extraction, each field is checked for consistency across the whole document.
  - Accept: when the same field has different values on different pages, the output reports it.
- **FR-6 No guessing [Brief]:** a field that is not in the document stays empty.
  - The agent returns structured output with source evidence, and an explicit `null` value for every missing or unsupported field. A field is never left out of the output. "Unsupported" means the agent cannot point to source evidence for the value in the document. [Owner]
  - Accept: the output always contains all five fields; a missing or unsupported one has the value `null`.
  - Accept: a PDF without an NPI gives an empty NPI and an incomplete order, never an invented number.
- **FR-7 Validation before saving [Brief]:** extracted values are checked by rules in code before they are saved.
  - A value that is present but fails a rule is kept as read, marked invalid with the reason, and the order is `incomplete`. [Owner]
  - Accept: the sample fax NPI (9182734556) fails the check-digit rule; the order is saved as `incomplete`, with the NPI value kept and the reason stored.
  - Accept: an impossible date is not accepted as a valid date.
- **FR-8 Save both results [Owner]:** valid and incomplete orders are both saved in PostgreSQL as structured JSON output of the pipeline.
- **FR-9 Authentication [Brief]: removed by the owner on 2026-11-29.** The brief asks that the API requires authentication and that each user sees only their own orders. The owner decided to build no authentication. This is a known gap against the brief (see Risks).
- **FR-10 Public deployment [Brief]:** the API is reachable at a public URL with a working upload endpoint.
- **FR-11 Handwritten text [Owner]:** handwritten values of the five fields are read in the LLM structured extraction step. Note: the sample fax has no handwritten field values, so there is no test file yet.
- **FR-16 API docs page [Owner]:** reviewers can try every endpoint, including upload, from the API's interactive docs page.
- **FR-17 Web app [Owner]:** a modern web frontend with a landing page and a Start button (no login), PDF upload, and a view of the orders with each field's value, evidence and confidence.
  - Accept: a visitor clicks Start, uploads the sample fax in the browser and sees the saved order with its status.
  - The web app has two interfaces. [Owner]
    - **Intake:** upload a document, watch the agent extract it, review each field next to its evidence, correct it, and confirm.
    - **Workbench:** a healthcare user lists, creates, edits and deletes orders.
- **FR-19 Human in the loop [Owner]:** the upload saves the order at once with review state `pending`. A person checks the fields, corrects them and confirms; the review state becomes `confirmed`. The review state is separate from the order status (`valid` or `incomplete`), which only code decides.
  - Accept: an uploaded order is saved as `pending` before any person acts.
  - Accept: confirming an order sets `confirmed` and the time of review, and does not change a failed check into a passed one.
  - Accept: an order created by hand is `confirmed` from the start.

### Should-have

- **FR-12 Order items and diagnosis codes [Owner]:** the item table and the diagnosis codes are extracted in the LLM structured extraction step and stored in the database.

### Later

- **FR-18 Other tables [Owner]:** tables such as vitals.

### Suggested, not approved

- **FR-13 [Suggested]:** the user can correct flagged fields through the order update endpoint (covered partly by FR-1).
- **FR-14 [Suggested]:** code lowers a field's confidence when evidence verification or validation fails.
- **FR-15 [Suggested]: dropped,** because there is no authentication (see FR-9).

## 5. Non-functional requirements

All are [Suggested] unless marked. The brief says only "production-ready MVP".

- **NFR-1 Accuracy:** an unverified value is never saved as correct.
- **NFR-8 Agent boundary [Owner]:** database writes and final validation are outside the agent's control. The agent has no tool that writes data, and its output is only a proposal. Fixed rules in code decide the order status and what is saved, so the same extracted values always give the same result.
  - Accept: no agent tool can create, change or delete an order.
  - Accept: if the agent's output says a value is valid but the code rule fails, the saved order is `incomplete`.
- **NFR-2 Security:** upload size and page limits, secrets in environment variables. (No passwords, tokens or owner checks, because authentication was removed; see FR-9.)
- **NFR-3 Privacy:** no patient data in logs.
- **NFR-4 Reliability:** clear errors for broken, oversized or non-PDF files and for AI failures.
- **NFR-5 Untrusted input:** text inside a PDF is treated as data, never as instructions to the model.
- **NFR-6 Testing:** automated tests for validation rules, user isolation and the pipeline, runnable without an AI key.
- **NFR-7 Maintainability:** small, clear code, because it is changed live in the 90-minute pair session.

## 6. Constraints [Brief]

- The API is written in Python. A frontend, if built, uses JavaScript or TypeScript.
- One consecutive 3-hour block, with commits along the way.
- The exported agent sessions are included in the submission.
- The public URL and the repository link are emailed to the two addresses in the brief.

## 7. Out of scope

- Claim assembly, claim submission, insurance eligibility, prior authorization and billing. [Owner agreed scope is extract, check and save]

## 8. Decisions

Decided by the owner on 2026-11-29:

- **O-1 Failed check:** the order is `incomplete`, the value is kept and the reason is saved. Two statuses only: `valid` and `incomplete`.
- **O-2 Data scope:** five fields and handwriting are Must; order items and diagnosis codes are Should; other tables are later.
- **O-3 Confidence format:** levels (`high`, `medium`, `low`).
- **O-4 Interface:** API docs page and a web frontend with a landing page are both Must (changed by the owner; the frontend was first "only if time allows").

Still open:

- **O-5 For the plan step:** AI provider, hosting platform, and how reviewers get an account.

## 9. Risks

- **No authentication (owner decision):** the brief lists authentication and per-user orders as a requirement. Without it, anyone with the public URL can read, change and delete every order, and reviewers may mark the requirement as failed.
- **Scans with no text layer:** evidence cannot be checked against document text, only against a second reading.
- **Model confidence:** a score from the model itself is not a measured probability.
- **Several providers in one file:** the sample has a prescriber and a referring physician; the wrong one could be picked as ordering provider.
- **Time:** tables and handwriting add work beyond the five required fields.
- **Handwriting:** no handwritten sample is available to test.
