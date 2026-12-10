# SAP Self-Service Account Unlock & Password Reset

Starter implementation of the portal described in
`SAP Self-Service Account Unlock & Password Reset.docx`.

- **Frontend:** React 19 + TypeScript + Vite
- **Backend:** FastAPI (Python 3.12 target for BTP)
- **SAP integration:** mock adapter today, RFC/OData adapter later
- **Hosting target:** SAP BTP Cloud Foundry

## Flow

1. User enters **SAP client** and **user ID**.
2. A one-time code is emailed to the address registered in SAP.
3. After the code is verified, the backend:
   - unlocks the SAP account if it is locked,
   - resets the password to the configured initial password
     (`INITIAL_PASSWORD`, default `Welcome@12345678`),
   - emails that initial password to the user,
   - writes an audit record.
4. The UI shows a confirmation. The password is **never shown in the browser**.

> **Security note:** a shared default password sent by email is weaker than a
> user-chosen password. If this model is accepted, enforce “change password at
> next logon” in SAP and treat the mailbox as a credential. The initial
> password is configurable per environment and is never logged by the app.

---

## What works today

- 3-step wizard: identify → verify → done, with accessible, responsive UI
- Two portal URLs: `/dev` (client dropdown `100`/`200`/`400`) and `/prd`
  (client fixed at `100`, read-only)
- OTP challenge with hashed storage, expiry, attempt limit, resend cooldown
- Identity lookup through a `SapClient` interface (mock implementation included)
- Drychem logo in the header (served from `frontend/public/DC_LOGO.png`)
- Automatic unlock + reset to the initial password after OTP verification
- Initial password emailed through the notifier (console or SMTP)
- Startup check that the configured initial password meets the policy
- Generic responses that do not reveal whether a SAP user/client exists
- Per-IP / per-user sliding-window rate limiting
- JSON audit log that rejects any field containing `password`/`otp`
- Security headers, CORS allow-list, no-store on API responses
- Tests covering the happy path and the important failure paths

---

## Project layout

```
sap-password-reset/
├── backend/
│   ├── app/
│   │   ├── api.py          # endpoints + flow
│   │   ├── audit.py        # JSON audit logger
│   │   ├── config.py       # settings (env vars)
│   │   ├── main.py         # app factory, middleware, error handlers
│   │   ├── notifier.py     # OTP + initial-password email (console/SMTP)
│   │   ├── policy.py       # password rules (validates INITIAL_PASSWORD)
│   │   ├── rate_limit.py   # in-process limiter
│   │   ├── sap/            # SapClient contract + mock
│   │   ├── schemas.py      # request/response models
│   │   ├── security.py     # OTP hashing, email masking
│   │   └── store.py        # in-memory challenge store
│   ├── tests/
│   ├── manifest.yml        # BTP Cloud Foundry manifest
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/     # identify / OTP / success
    │   ├── lib/            # API client, types
    │   ├── App.tsx
    │   └── styles.css
    ├── manifest.yml        # staticfile buildpack manifest
    └── package.json
```

---

## Run locally

### 1. Backend

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env      # first time only
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API docs: <http://127.0.0.1:8000/docs>

Email is configured for Gmail SMTP. Put a **Google App Password** in
`SMTP_PASSWORD` (see [Gmail setup](#gmail-setup)) — the account password will
not work. Until it is set, sending fails; the demo OTP box still lets you test
the flow, and the success screen warns that the email was not sent.

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

The app exposes two environment routes:

| URL | Client field |
|---|---|
| <http://localhost:5173/dev> | Dropdown: `100`, `200`, `400` |
| <http://localhost:5173/prd> | Fixed at `100`, read-only |

Any other path (including `/`) redirects to `/dev`. Vite proxies `/api` to the
backend.

### Demo data (mock SAP)

Dev clients: `100`, `200`, `400`. Production route uses client `100` only.

| SAP user ID | Status | What happens |
|---|---|---|
| `10001` | Locked | Unlock + reset + email initial password |
| `10002` | Password expired | Reset + email |
| `10003` | Active | Reset + email |
| `10004` | Locked by admin | Rejected (contact Helpdesk) |
| `10009` | SAP unavailable | Communication failure |
| `99999` | Does not exist | Generic verification failure |
| any other 5-digit ID | Active | Reset + email |

Try client `100`, user `10001`. The OTP appears in the “Demo mode” box (and is
emailed once SMTP is configured). After verification, the initial password is
emailed to the address registered in SAP.

### Gmail setup

1. Open <https://myaccount.google.com/apppasswords> (2-Step Verification must be
   on).
2. Create an app password for “Mail”.
3. Paste it into `backend/.env` as `SMTP_PASSWORD` (16 characters, no spaces).
4. Restart the backend.

```env
NOTIFICATION_MODE=smtp
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=adityaparkhe442@gmail.com
SMTP_PASSWORD=<google-app-password>
SMTP_FROM=adityaparkhe442@gmail.com
SMTP_STARTTLS=true

# Development only: deliver all mail to a real inbox
DEV_EMAIL_OVERRIDE=adityaparkhe442@gmail.com
```

The mock users have `@example.com` addresses, which Gmail cannot deliver to.
`DEV_EMAIL_OVERRIDE` redirects every notification to a real mailbox while
developing; remove it in production so mail goes to the address returned by the
real SAP lookup.

---

## Configuration

Key environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `INITIAL_PASSWORD` | `Welcome@12345678` | Applied after OTP verification |
| `OTP_HMAC_SECRET` | dev value | Must be changed in production |
| `NOTIFICATION_MODE` | `console` | `console`, `smtp`, `disabled` |
| `SMTP_HOST` / `SMTP_PORT` | – / `587` | SMTP relay for real email |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | – | SMTP credentials |
| `SMTP_FROM` | `no-reply@drychem.example` | Sender; set to `adityaparkhe442@gmail.com` |
| `DEV_EMAIL_OVERRIDE` | unset | Dev-only: send all mail to this inbox |
| `SAP_MODE` | `mock` | `mock`, `rfc`, `odata` |
| `ALLOWED_CLIENTS` | `["100"]` in prod / unset in dev | Restricts accepted SAP clients on the backend |
| `EXPOSE_DEV_OTP` | `false` | Return OTP in API (dev only, blocked in production) |
| `AUDIT_LOG_PATH` | unset | Optional JSONL audit file |

The app refuses to start if `INITIAL_PASSWORD` fails the configured policy.

---

## Security decisions worth knowing

| Requirement | Implementation |
|---|---|
| OTP/MFA before reset | OTP required; reset happens only inside the verify request |
| OTP validity | 5 minutes, configurable |
| Max OTP attempts | 5 attempts per challenge, then the challenge is destroyed |
| Rate limiting | IP and user-ID limits (use API Management for distributed enforcement) |
| HTTPS only | HSTS emitted when behind TLS; terminate TLS at BTP/API Management |
| No password stored | Password comes from config and is never persisted by the portal |
| No password in logs | Audit logger hard-rejects sensitive field names; no request-body logging |
| No password in URL | Password is never sent to or rendered by the browser |
| OTP single use | Challenge deleted as soon as the code is verified |
| Audit logging | JSON lines with client, user, status before, unlock/reset outcome, category, IP |
| Minimal SAP auth | Real adapter must use a technical user restricted to unlock/reset |
| No user enumeration | Same message and status for existing/non-existing users and clients |

### Deliberate gaps for the next iteration

1. **Shared state** — OTP challenges are in memory. Move to Redis before
   running more than one instance.
2. **Real SAP connector** — `app/sap/` contains the interface and mock only.
3. **Persistent audit** — file/console output only. Forward JSON logs to the BTP
   Audit Log service (or your SIEM).
4. **Confirmation email** — the initial-password email is implemented; a separate
   “reset completed” notification is not.
5. **Forced password change** — handled automatically by SAP when setting an
   initial password, so no extra portal setup is required.

---

## API summary

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/policy` | Password rules used to validate the initial password |
| `POST` | `/api/v1/challenges` | Start flow with `client` and `user_id` |
| `POST` | `/api/v1/challenges/{id}/resend` | Resend OTP (cooldown + cap) |
| `POST` | `/api/v1/challenges/{id}/verify` | Verify OTP, unlock/reset, email initial password |
| `GET` | `/healthz` | BTP health check |

Error shape:

```json
{
  "detail": {
    "code": "invalid_code",
    "message": "The verification code is incorrect or has expired."
  }
}
```

---

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

The suite builds isolated apps with a capturing notifier and covers: reset to
the configured initial password, email delivery failure, token/OTP replay,
unknown user, unknown client, attempt lockout,
admin-locked rejection, SAP outage, resend invalidation, required client field,
weak initial password at startup, and the policy endpoint.

---

## Deploy to SAP BTP (Cloud Foundry)

### Backend

```powershell
cd backend
cf push
cf set-env sap-pwdreset-api OTP_HMAC_SECRET "<random-48-bytes>"
cf set-env sap-pwdreset-api INITIAL_PASSWORD "<initial-password>"
cf set-env sap-pwdreset-api CORS_ORIGINS '["https://<ui-route>"]'
cf set-env sap-pwdreset-api NOTIFICATION_MODE smtp
cf set-env sap-pwdreset-api SMTP_HOST smtp.gmail.com
cf set-env sap-pwdreset-api SMTP_USERNAME adityaparkhe442@gmail.com
cf set-env sap-pwdreset-api SMTP_PASSWORD "<google-app-password>"
cf set-env sap-pwdreset-api SMTP_FROM adityaparkhe442@gmail.com
cf restage sap-pwdreset-api
```

Generate secrets:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The manifest starts with `SAP_MODE=mock` and `NOTIFICATION_MODE=disabled` so it
boots without external dependencies. Replace both before go-live, and keep
`instances: 1` until Redis is in place.

### Frontend

```powershell
cd frontend
$env:VITE_API_BASE_URL = "https://sap-pwdreset-api.<region>.cfapps.<domain>"
npm run build
cf push
```

`frontend/manifest.yml` uses the staticfile buildpack and pushes `dist/`.
`VITE_API_BASE_URL` is baked in at build time, so rebuild when the API route
changes. `public/Staticfile` enables `pushstate`, so direct visits to `/dev` and
`/prd` work after deployment.

> The `/prd` client lock is a UI control. In `ENVIRONMENT=production`, the
> backend also enforces `ALLOWED_CLIENTS=["100"]` by default (configurable via
> `ALLOWED_CLIENTS`).

### Production checklist

- [ ] Put SAP API Management (or your WAF) in front of the API, with rate limits
      and IP allow-listing where appropriate.
- [ ] Use a custom domain + TLS certificate.
- [ ] Bind secrets and `INITIAL_PASSWORD` from the BTP Credential Store.
- [ ] Replace in-memory stores with Redis.
- [ ] Implement the real `SapClient` (Cloud Connector + RFC wrapper, or
      S/4HANA user-management OData APIs).
- [ ] Configure SMTP and confirm delivery to real mailboxes.
- [x] SAP automatically enforces “change password at next logon” for initial passwords.
- [ ] Forward audit logs to the BTP Audit Log service / SIEM.
- [ ] Align password policy settings with the real SAP profile parameters.
- [ ] Run a penetration test, including user-enumeration and OTP-bruteforce
      checks.
