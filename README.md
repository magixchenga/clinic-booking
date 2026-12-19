# Clinic Booking API

REST API for a small clinic (5 doctors, 30-minute slots) built with **FastAPI + SQLAlchemy**, Postgres in production (Neon), SQLite locally/tests.

- **Live URL:** https://clinic-booking-af5i.onrender.com (UI at `/`, API docs at `/docs`)
- **Deploys:** every merge/push to `main` that passes tests (see [CI/CD](#cicd))

## Section 1 - System design

### Components
| Component | Responsibility |
|---|---|
| `routers/` | HTTP only: parse/validate input, call a service, shape the response |
| `services/booking.py` | All booking rules (hours, past, lead time, taken, cancel, reschedule). No HTTP knowledge |
| `models.py` | `Doctor`, `WorkingHours`, `Patient`, `Appointment` |
| `errors.py` + handler | Domain errors -> `{detail, code}` with the right status code |
| `clock.py` | Single source of "now" so time rules are testable |

### Data model
- **Doctor** (id, name, specialty)
- **WorkingHours** (doctor, weekday, start, end) - *blocks*, so a doctor can have several per day (lunch break) and different days.
- **Patient** (id, name, phone, email)
- **Appointment** (doctor, patient, start, end, status `booked|cancelled`, cancel_reason, cancelled_at)

### Key decisions & trade-offs
1. **Slots are computed, not stored.** Availability = working-hour blocks sliced into 30-min steps minus `booked` appointments. No slot table to generate/maintain, and changing a doctor's hours just works. Trade-off: availability does a little work per request (fine at this scale; cacheable later).
2. **Double booking is prevented by the database**, not just an app-level check: a *partial unique index* on `(doctor_id, start_time) WHERE status='booked'`. The app check gives friendly errors; the index guarantees correctness under concurrent requests (loser gets `409`). Works on Postgres and SQLite.
3. **Cancelled rows are kept** (audit/history) and don't block the slot because the index only covers `booked`. Rebooking a cancelled slot just creates a new row.
4. **Reschedule updates the same appointment** (same ID) and runs the same validation as a fresh booking, ignoring itself. Failed moves leave the original untouched. Optional `doctor_id` allows moving to another doctor.
5. **Time zone:** clinic-local (`Africa/Nairobi`) naive datetimes are stored; timezone-aware input is converted. One clinic = one zone, so this avoids DST/UTC bugs. For multiple clinics: store UTC + a timezone per clinic.
6. **Status codes:** `404` unknown resource, `422` rule violations (past, outside hours, misaligned, too soon), `409` conflicts (slot taken, already cancelled, reschedule cancelled). Errors look like `{"detail": "...", "code": "slot_taken"}`.
7. **Bonus implemented:** `GET /patients/{id}/appointments` (upcoming, booked only, sorted) and a **60-minute minimum lead time** (`MIN_LEAD_MINUTES`). Availability uses the same rule so it never offers a slot booking would reject.
8. **Assumptions:** no auth (out of scope; would add JWT + patient-owns-appointment checks), patients are created via `POST /patients`, `create_all` on startup instead of migrations (would use Alembic for real schema evolution), cancelling is allowed any time before/after, seed data = 5 doctors with varied hours.

### Growth path
Add auth, Alembic, a `Clinic` table (multi-clinic + timezone), notifications (SMS/email via a queue), Redis cache for availability, doctor time-off table, read replicas.

## Accounts (extra, additive)
The brief's endpoints are unauthenticated, so they **stay open** (graders can call them directly). Accounts layer on top:
- `POST /auth/register`, `POST /auth/login` -> signed bearer token (stdlib HMAC, 7-day expiry; passwords hashed with scrypt). `GET /auth/me`.
- **If a token is sent**, ownership is enforced: you can only book/cancel/reschedule/list *your own* appointments (`403` otherwise). **No token** = original open behaviour.
- The web UI requires sign-in and always sends the token.
- Trade-off: in production I'd make auth mandatory and drop the anonymous path; kept optional here so the specified API contract is unchanged.
- Set `SECRET_KEY` in Render. Without it, a key is derived from `DATABASE_URL` so tokens survive restarts.

## API
| Method | Path | Notes |
|---|---|---|
| GET | `/doctors` | list seeded doctors |
| GET | `/doctors/{id}/availability?date=YYYY-MM-DD` | free slots |
| POST | `/patients` | `{name, phone, email?}` |
| POST | `/appointments` | `{doctor_id, patient_id, start_time}` -> 201 |
| PATCH | `/appointments/{id}/cancel` | `{reason}` |
| PATCH | `/appointments/{id}/reschedule` | `{start_time, doctor_id?}` |
| GET | `/patients/{id}/appointments` | upcoming, sorted |
| POST | `/auth/register`, `/auth/login` | `{name,phone,email,password}` / `{email,password}` -> `{token, patient}` |
| GET | `/auth/me` | current patient (token required) |
| GET | `/health` | liveness |

```bash
curl -X POST $URL/patients -H 'content-type: application/json' -d '{"name":"Jane","phone":"0712345678"}'
curl "$URL/doctors/1/availability?date=2030-01-07"
curl -X POST $URL/appointments -H 'content-type: application/json' -d '{"doctor_id":1,"patient_id":1,"start_time":"2030-01-07T09:00:00"}'
```

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
uvicorn app.main:app --reload      # SQLite file clinic.db, auto-seeded; http://localhost:8000/docs
```
Set `DATABASE_URL` for Postgres. Docker: `docker build -t clinic . && docker run -p 8000:8000 clinic`.

## CI/CD
File: `.github/workflows/ci-cd.yml`
- **Every pull request:** installs deps and runs `pytest`.
- **Push/merge to `main`:** runs tests, and only if green calls the Render deploy hook (`RENDER_DEPLOY_HOOK_URL` secret), then smoke-tests `/health` on the live URL (repo variable `APP_URL`).
- Render auto-deploy is **off** (`render.yaml`) so nothing ships without passing tests.
- `keep-warm.yml` pings `/health` every 10 min because Render's free tier sleeps when idle.

**Hosting (all free, no card):** Render free web service (Docker) + Neon free Postgres.

## Section 4 - AI reflection
See [AI_REFLECTION.md](AI_REFLECTION.md).
