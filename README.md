# Clinic Booking API

REST API (+ small web UI) for a clinic with 5 doctors and 30-minute slots. **FastAPI + SQLAlchemy**, Postgres (Neon) in production, SQLite for local/tests.

| | |
|---|---|
| **Live app (UI)** | https://clinic.oscar.co.ke |
| **Interactive API docs (Swagger)** | https://clinic.oscar.co.ke/docs |
| **OpenAPI schema** | https://clinic.oscar.co.ke/openapi.json |
| **Backup URL (same app)** | https://clinic-booking-af5i.onrender.com |
| **Deploy branch** | `main` (auto-deploys after tests pass) |

> Free hosting sleeps when idle; a keep-warm job pings it, but the very first request after a long gap can take ~30-50 s.

## Quick start for reviewers
1. Open `/docs`, run `POST /auth/register`, copy the `token`, click **Authorize**, paste it. Every endpoint below is then callable from the browser.
2. Or use curl (the date helper picks next Monday, when Dr. Amina works 08:00-12:00 and 14:00-17:00):

```bash
URL=https://clinic.oscar.co.ke
DAY=$(python3 -c "import datetime as d;t=d.date.today();print(t+d.timedelta(days=(7-t.weekday())%7 or 7))")

# 1. get a token (patient account)
TOKEN=$(curl -s -X POST $URL/auth/register -H 'content-type: application/json' \
  -d '{"name":"Jane Doe","phone":"0712345678","email":"jane.'$RANDOM'@example.com","password":"supersecret1"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
AUTH="authorization: Bearer $TOKEN"

# 2. free slots (public)
curl "$URL/doctors/1/availability?date=$DAY"

# 3. book 09:00
curl -X POST $URL/appointments -H "$AUTH" -H 'content-type: application/json' \
  -d '{"doctor_id":1,"start_time":"'$DAY'T09:00:00"}'

# 4. my upcoming appointments (use your patient id from step 1's response)
curl $URL/patients/<PATIENT_ID>/appointments -H "$AUTH"

# 5. reschedule, then cancel (use the appointment id from step 3)
curl -X PATCH $URL/appointments/<ID>/reschedule -H "$AUTH" -H 'content-type: application/json' -d '{"start_time":"'$DAY'T10:30:00"}'
curl -X PATCH $URL/appointments/<ID>/cancel     -H "$AUTH" -H 'content-type: application/json' -d '{"reason":"Feeling better"}'
```

**Demo access for reviewers:** the submission email contains a single demo token. Paste it into **Authorize** in `/docs` (without the word `Bearer`) and every endpoint works with no sign-up. It is enabled only when the server has a `DEMO_TOKEN` environment variable (24+ characters) and authenticates as two fake accounts, **Demo Patient** and **Dr. Demo**, so you can book as the patient and see it on the doctor's schedule (`GET /doctors/me/appointments`). It is not an admin key: ownership checks still apply, it can't touch anyone else's data, and those accounts have no password. Remove the variable to switch it off instantly. (`scripts/make_token.py` can also mint per-account tokens.)

## Brief -> implementation (all paths and methods exactly as specified)
| Requirement in the brief | Endpoint |
|---|---|
| Book a slot (valid hours, not past, not taken) | `POST /appointments` |
| Available 30-min slots for a doctor on a date | `GET /doctors/{id}/availability?date=YYYY-MM-DD` |
| Cancel with a reason; error if already cancelled; slot becomes bookable | `PATCH /appointments/{id}/cancel` |
| Reschedule; old slot freed; new slot validated like a booking; error if cancelled | `PATCH /appointments/{id}/reschedule` |
| **Bonus:** patient's upcoming appointments sorted by date | `GET /patients/{id}/appointments` |
| **Bonus:** no bookings within 1 hour of now | enforced in `POST` and `reschedule`, and hidden from availability |

`{id}` in the brief is `{doctor_id}`, `{appointment_id}` and `{patient_id}` in the OpenAPI schema. A test (`tests/test_contract.py`) fails if any brief endpoint is missing or any route is undocumented in this README.

**One deliberate deviation - authentication.** Booking, cancelling, rescheduling and listing appointments require a bearer token (see [Roles & security](#roles--security)). Availability and the doctor list are public. Reason: an open `PATCH /appointments/{id}/cancel` lets anyone cancel anyone's visit by guessing ids, which is unacceptable for medical data. Getting a token is one request (`POST /auth/register`).

---

## Section 1 - System design

### Components
| Component | Responsibility |
|---|---|
| `routers/` | HTTP only: parse/validate input, authorize, call a service, shape the response |
| `services/booking.py` | All booking rules (hours, past, lead time, taken, cancel, reschedule). No HTTP knowledge |
| `models.py` | `Doctor`, `WorkingHours`, `Patient`, `Appointment` |
| `deps.py`, `security.py`, `ratelimit.py` | Authentication, token/password handling, abuse limits |
| `errors.py` + handlers | Domain errors -> `{detail, code}` with the right status code |
| `clock.py` | Single source of "now" so time rules are testable |
| `static/` | Single-page UI (patient booking + doctor dashboard, animated hospital background), served by the same app |

### Data model
- **Doctor** (id, name, specialty, email/password when claimed)
- **WorkingHours** (doctor, weekday, start, end) - *blocks*, so a doctor can have several per day (lunch break) and different days
- **Patient** (id, name, phone, email, password hash)
- **Appointment** (doctor, patient, start, end, status `booked|cancelled`, cancel_reason, cancelled_at)

Seeded doctors and hours (clinic time):

| id | Doctor | Specialty | Days | Hours |
|---|---|---|---|---|
| 1 | Dr. Amina Wanjiru | General practice | Mon-Fri | 08:00-12:00, 14:00-17:00 |
| 2 | Dr. Brian Otieno | Paediatrics | Mon-Fri | 09:00-13:00, 14:00-18:00 |
| 3 | Dr. Cynthia Mutua | Gynaecology | Mon, Wed, Fri | 08:00-16:00 |
| 4 | Dr. David Kimani | Dermatology | Tue, Thu | 10:00-18:00 |
| 5 | Dr. Esther Njeri | Dentistry | Mon-Sat | 08:00-13:00 |

### Key decisions & trade-offs
1. **Slots are computed, not stored.** Availability = working-hour blocks sliced into 30-min steps minus `booked` appointments. No slot table to generate or keep in sync; changing a doctor's hours just works. Trade-off: a little work per availability request (fine at this scale; cacheable later).
2. **Double booking is prevented by the database**, not just an app-level check: a *partial unique index* on `(doctor_id, start_time) WHERE status='booked'`. The app check gives friendly errors; the index guarantees correctness under concurrent requests (the loser gets `409`). Works on Postgres and SQLite.
3. **Cancelled rows are kept** (history/audit) and don't block the slot because the index only covers `booked`. Re-booking a cancelled slot creates a new row.
4. **Reschedule updates the same appointment** (same id) and runs the same validation as a fresh booking, ignoring itself. A failed move leaves the original untouched. Optional `doctor_id` moves it to another doctor.
5. **Time zone:** clinic-local (`Africa/Nairobi`) naive datetimes are stored; timezone-aware input is converted. One clinic = one zone, which avoids DST/UTC bugs. Multi-clinic would store UTC plus a timezone per clinic.
6. **Status codes:** `401` not signed in, `403` wrong role, `404` unknown/not yours, `409` conflicts (slot taken, already cancelled, reschedule cancelled), `422` rule violations (past, outside hours, misaligned, too soon, bad input), `429` rate limited.
7. **Bonus:** upcoming list sorted by date; 60-minute minimum lead time (`MIN_LEAD_MINUTES`). Availability applies the same rule, so it never offers a slot booking would reject.
8. **Assumptions:** accounts and roles go beyond the brief; `create_all` plus a tiny additive upgrade on startup instead of migrations (Alembic for real schema evolution); cancelling is allowed at any time; a patient may hold at most 20 upcoming appointments.

### Growth path
Doctor-managed working hours (new doctors currently get a default weekday schedule), Alembic migrations, a `Clinic` table (multi-clinic + timezone), notifications (SMS/email via a queue), Redis for rate limits and an availability cache, doctor time-off table, read replicas.

---

## API reference

### Conventions
- **Base URL:** `https://clinic.oscar.co.ke` (local: `http://localhost:8000`). JSON in, JSON out.
- **Auth:** `Authorization: Bearer <token>`. Tokens come from the `/auth/*` endpoints, last 24 h, and carry the role.
- **Times:** ISO 8601, clinic local time (`Africa/Nairobi`). `2030-01-07T09:00:00` is read as local; `...Z` or `+03:00` is converted. Responses are local, without offset.
- **Slots:** 30 minutes, starting on `:00` or `:30`.
- **Errors:** every error is `{"detail": "<human message>", "code": "<machine code>"}` (see [Error codes](#error-codes)).
- **Ids:** positive integers up to 2,147,483,647.

### Auth

#### `POST /auth/register`
Create a **patient** account. Public. Returns a token.
```json
// request
{"name": "Jane Doe", "phone": "0712345678", "email": "jane@example.com", "password": "supersecret1"}
// 201
{"token": "<signed-token>", "user": {"role": "patient", "id": 1, "name": "Jane Doe", "email": "jane@example.com", "phone": "0712345678", "specialty": null}}
```
Rules: name 1-120 chars, phone 5-32, valid email, password 8-128. Errors: `409 email_taken`, `422 validation_error`, `429 rate_limited`.

#### `POST /auth/register-doctor`
Doctor sign-up. Public, but gated by the clinic's invite code (`DOCTOR_INVITE_CODE` env var; if unset, doctor sign-up is disabled). A **new doctor enters their own name and specialty** and gets a fresh profile (default hours Mon-Fri 09:00-13:00 and 14:00-17:00; `Dr.` is added to the name if missing).
```json
// request
{"name": "Jane Mwangi", "specialty": "Cardiology", "invite_code": "<given by the clinic>", "email": "jane@clinic.example", "password": "doctorpass1"}
// 201
{"token": "<signed-token>", "user": {"role": "doctor", "id": 6, "name": "Dr. Jane Mwangi", "email": "jane@clinic.example", "phone": null, "specialty": "Cardiology"}}
```
Optional: send `"doctor_id": 1` (instead of name/specialty) to **claim one of the 5 seeded profiles**, e.g. Dr. Amina Wanjiru.
Errors: `403 doctor_signup_disabled | bad_invite_code`, `404 doctor_not_found` (claim), `409 doctor_claimed | email_taken`, `422 validation_error` (name/specialty missing), `429 rate_limited` (5 wrong codes -> 15 min lockout).

#### `POST /auth/login`
Patients and doctors use the same endpoint. `role` is optional (`"patient"` or `"doctor"`): when sent, only that kind of account can sign in (the web UI sends it from its Patient/Doctor toggle).
```json
// request
{"email": "jane@example.com", "password": "supersecret1", "role": "patient"}
// 200 -> same shape as register
```
Errors: `401 bad_credentials` (same message whether the email exists, the password is wrong, or the role doesn't match), `422` (unknown role), `429 rate_limited` (5 failures per email -> 15 min lockout; 30 requests/min per IP).

#### `GET /auth/me`
Current user (`role`, `id`, `name`, `email`, ...). Any signed-in user. `401` otherwise.

### Doctors

#### `GET /doctors`
Public. List of doctors: `[{"id": 1, "name": "Dr. Amina Wanjiru", "specialty": "General practice", "claimed": false}, ...]`.

#### `GET /doctors/{doctor_id}/availability`
**Brief: availability.** Public. Query: `date=YYYY-MM-DD` (required, at most 365 days ahead). Returns every free 30-minute slot that day, i.e. inside working hours, not booked, and at least 60 minutes from now. Non-working days return an empty list.
```json
// GET /doctors/1/availability?date=2026-12-28  -> 200
{"doctor_id": 1, "date": "2026-12-28", "slots": [
  {"start_time": "2026-12-28T08:00:00", "end_time": "2026-12-28T08:30:00"},
  {"start_time": "2026-12-28T08:30:00", "end_time": "2026-12-28T09:00:00"}
]}
```
Errors: `404 doctor_not_found`, `422 validation_error` (bad date) or `date_too_far`.

#### `GET /doctors/me/appointments`
**Doctor only.** The signed-in doctor's own schedule, with patient name and phone. Query: `scope=upcoming` (default; booked, from now, soonest first) or `scope=earlier` (finished or cancelled, newest first).
```json
// 200
[{"id": 2, "doctor_id": 1, "patient_id": 1, "start_time": "2026-12-28T09:30:00", "end_time": "2026-12-28T10:00:00",
  "status": "booked", "cancel_reason": null, "cancelled_at": null,
  "patient": {"id": 1, "name": "Jane Doe", "phone": "0712345678"}}]
```
Errors: `401`, `403 doctor_only`, `422` (bad scope).

### Appointments

#### `POST /appointments`
**Brief: book a slot.** Patient only. The patient is taken from the token; `patient_id` is optional and, if sent, must be your own.
```json
// request
{"doctor_id": 1, "start_time": "2026-12-28T09:00:00"}
// 201
{"id": 1, "doctor_id": 1, "patient_id": 1, "start_time": "2026-12-28T09:00:00", "end_time": "2026-12-28T09:30:00",
 "status": "booked", "cancel_reason": null, "cancelled_at": null}
```
Validation, in order: slot starts on `:00`/`:30` -> not in the past -> at least 60 min ahead -> inside the doctor's working hours -> not already taken -> patient has fewer than 20 upcoming appointments.

| Status | `code` | When |
|---|---|---|
| 401 | `login_required`, `invalid_token` | missing/bad token |
| 403 | `patient_only`, `not_your_account` | doctor token, or someone else's `patient_id` |
| 404 | `doctor_not_found` | unknown doctor |
| 409 | `slot_taken` | slot already booked (also when you lose a race) |
| 409 | `too_many_active` | 20 upcoming appointments already |
| 422 | `misaligned_slot` | not on a 30-minute boundary |
| 422 | `slot_in_past` | start time is not in the future |
| 422 | `too_soon` | less than 60 minutes from now |
| 422 | `outside_working_hours` | outside the doctor's hours that weekday (includes lunch breaks) |
| 422 | `validation_error` | missing/invalid fields |

#### `PATCH /appointments/{appointment_id}/cancel`
**Brief: cancel.** The owning patient or the appointment's doctor. The slot becomes bookable again immediately.
```json
// request
{"reason": "Feeling better"}      // 1-500 chars, required
// 200
{"id": 1, "doctor_id": 1, "patient_id": 1, "start_time": "2026-12-28T10:30:00", "end_time": "2026-12-28T11:00:00",
 "status": "cancelled", "cancel_reason": "Feeling better", "cancelled_at": "2026-12-20T04:56:49.933569"}
```
Errors: `401`, `404 appointment_not_found` (also for appointments that aren't yours), `409 already_cancelled`, `422` (missing/empty/too long reason).

#### `PATCH /appointments/{appointment_id}/reschedule`
**Brief: reschedule.** Owning patient only. Moves the same appointment to a new slot; the old slot is freed, and the new slot passes the same validation as a fresh booking (`start_time` rules from `POST /appointments`). If validation fails, nothing changes.
```json
// request
{"start_time": "2026-12-28T10:30:00", "doctor_id": 1}   // doctor_id optional: move to another doctor
// 200 -> the updated appointment (same shape as booking)
```
Errors: `401`, `403 doctor_cannot_reschedule` (a doctor calling it on their own appointment), `404 appointment_not_found`, `409 appointment_cancelled` | `slot_taken`, `422 same_slot | slot_in_past | too_soon | outside_working_hours | misaligned_slot | validation_error`.

### Patients

#### `GET /patients/{patient_id}/appointments`
**Brief bonus.** The patient's *upcoming booked* appointments, soonest first (cancelled and past ones excluded). Patients can only read their own list; any other id returns `404 patient_not_found`.
```json
// 200
[{"id": 1, "doctor_id": 1, "patient_id": 1, "start_time": "2026-12-28T09:00:00", "end_time": "2026-12-28T09:30:00",
  "status": "booked", "cancel_reason": null, "cancelled_at": null}]
```
Errors: `401`, `403 patient_only`, `404 patient_not_found`.

### Meta

#### `GET /health`
Liveness probe used by the pipeline: `{"status": "ok"}`.

### Error codes
| HTTP | Meaning | Codes |
|---|---|---|
| 401 | Not signed in / bad token | `login_required`, `invalid_token`, `bad_credentials` |
| 403 | Signed in, wrong role | `patient_only`, `doctor_only`, `not_your_account`, `doctor_cannot_reschedule`, `bad_invite_code`, `doctor_signup_disabled` |
| 404 | Not found (or not yours) | `doctor_not_found`, `appointment_not_found`, `patient_not_found` |
| 409 | Conflict | `slot_taken`, `already_cancelled`, `appointment_cancelled`, `too_many_active`, `email_taken`, `doctor_claimed` |
| 413 | Body over 16 KB | `payload_too_large` |
| 422 | Rule/validation failure | `validation_error`, `misaligned_slot`, `slot_in_past`, `too_soon`, `outside_working_hours`, `same_slot`, `date_too_far` |
| 429 | Rate limited (see `Retry-After` header) | `rate_limited` |

---

## Roles & security
**Roles:** `patient` (self sign-up) and `doctor` (creates their own profile with the clinic invite code). The role comes from the signed token, never from request bodies.

| Threat | Control |
|---|---|
| **IDOR / BOLA** | Every object access is checked against the token (patient owns it, or doctor is its doctor). Non-owners get the *same 404* as a missing id, so ids can't be probed. `patient_id` in the booking body is validated against the token. `/doctors/me/appointments` is scoped by token, not a path id. No endpoint returns another user's PII. |
| **Privilege escalation** | Role is only set server-side. Doctor sign-up needs the invite code (constant-time compare, 5 bad codes -> 15 min lockout); claiming a seeded profile also needs it to be unclaimed. Doctors can't book or reschedule; they can cancel only *their own* appointments. Explicit schemas prevent mass-assignment. |
| **SQL injection** | SQLAlchemy ORM with bound parameters everywhere; the only raw SQL is constant DDL at startup. Tests fire injection payloads at login, path ids, query params and bodies. |
| **Brute force / credential stuffing** | scrypt password hashes; 5 failed logins per email -> 429 (15 min); 30 auth requests/min per IP; unknown emails still burn a hash (no timing oracle); generic error message. |
| **Token abuse** | HMAC-SHA256 signed, 24 h expiry, role inside the signature. Trade-off: bearer token in `localStorage` is readable by XSS - mitigated by strict CSP, escaping, and no inline scripts. No server-side revocation until expiry (would add a token-version column). |
| **XSS / clickjacking** | CSP `script-src 'self'`, escaped output, `X-Frame-Options: DENY`, `nosniff`, HSTS, `Referrer-Policy`, `Cache-Control: no-store` on API responses. |
| **Input abuse / DoS** | Max lengths on all fields, ids bounded to int32 (a 20-digit id caused a 500 in my own test - fixed), 16 KB body cap, 365-day date window, 20-upcoming-appointments cap (slot hoarding). |
| **Info leakage** | Validation errors never echo input (passwords!), generic 500s without stack traces, no CORS (same-origin only). |

**Decision - authentication is mandatory** on the booking endpoints (see top). Known gaps: in-memory rate limiter (use Redis for >1 instance), no email verification/password reset, no audit log, no doctor MFA.

---

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                          # 50+ tests: booking rules, auth, IDOR, injection, contract
uvicorn app.main:app --reload      # SQLite clinic.db, auto-seeded; http://localhost:8000 and /docs
```
Environment variables: `DATABASE_URL` (default SQLite file; Postgres in prod), `SECRET_KEY` (token signing; derived from `DATABASE_URL` if unset), `DOCTOR_INVITE_CODE` (enables doctor sign-up), `MIN_LEAD_MINUTES` (default 60), `CLINIC_TZ` (default `Africa/Nairobi`), `MAX_ACTIVE_APPOINTMENTS` (default 20).
Docker: `docker build -t clinic . && docker run -p 8000:8000 clinic`.

## CI/CD and hosting
File: `.github/workflows/ci-cd.yml`
- **Every pull request:** installs dependencies and runs `pytest`.
- **Push/merge to `main`:** runs the tests and, only if they pass, calls the Render deploy hook (`RENDER_DEPLOY_HOOK_URL` secret), then smoke-tests `/health` on the live URL (`APP_URL` repository variable).
- Render auto-deploy is **off** (`render.yaml`), so nothing ships without passing tests.
- `keep-warm.yml` pings `/health` every 10 minutes because Render's free tier sleeps when idle.

**Hosting (free, no card):** Render free web service (Docker) + Neon free Postgres. The container runs as a non-root user. `clinic.oscar.co.ke` is a Cloudflare DNS `CNAME` to the Render service (TLS issued by Render; Cloudflare proxy optional).

## Section 4 - AI reflection
See [AI_REFLECTION.md](AI_REFLECTION.md).
