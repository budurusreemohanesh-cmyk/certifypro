# CertifyPro

Turn a spreadsheet of people into event ID cards or certificates, hand them out, and check people in at the door.

- **Design editor:** drag names, photos, logos and QR codes into place, or upload an SVG
- **ID cards and certificates:** made for everyone at once, each with a page that proves it is genuine
- **Photos:** upload hundreds at once, matched to people by file name
- **Printing and email:** one merged PDF, A4 sheets, separate files, or everyone's own copy by email
- **Check-in:** scan cards with a phone, with a warning for repeat scans and an attendance list
- **Clubs:** private workspaces with owners, organisers and volunteers

Built with FastAPI, SQLAlchemy, React and Tailwind CSS.

---

## Run it on your computer

You need Python 3.11 and Node.js 20.19 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # set DATABASE_URL=sqlite:///./certifypro.db to skip PostgreSQL

cd frontend
npm install
npm run build
cd ..

uvicorn app.web:app --port 8000
```

Open http://localhost:8000 and create a club. **The first account runs the site**: it can change the web address used in QR codes, and it takes over any data made before accounts existed.

### While changing the code

Run the two parts separately, so the website reloads as you edit:

```bash
uvicorn app.main:app --port 8001 --reload
cd frontend && npm run dev       # http://localhost:5173, uses BACKEND_URL or port 8001
```

### Docker

```bash
docker compose up --build        # http://localhost:8000, with PostgreSQL
```

---

## Put it online

The `Dockerfile` builds one container with the website and API. Any host that runs a container works. It needs:

1. **A PostgreSQL database**, set as `DATABASE_URL`.
2. **A permanent disk** at `/app/storage`. Spreadsheets, photos and finished files live there.
3. **HTTPS.** Phones refuse to open the camera without it, so check-in needs it. Most hosts provide it.
4. **`PUBLIC_APP_URL`** set to the final address before you print anything. QR codes point there.
5. **`FORWARDED_ALLOW_IPS`** set to your host's proxy address (`*` only if nothing can reach the container directly), so secure cookies and visitor limits work.

Run a single copy of the app. Card generation and login limits live inside the process.

For a public demo, set `DEMO_ENABLED=true`. Each visitor gets a private club with made-up people that is deleted after a day. It cannot send email.

---

## Email

Sending stays off until `SMTP_HOST` and `SMTP_FROM` are set. With Gmail, use `smtp.gmail.com`, port `587`, and an [app password](https://support.google.com/accounts/answer/185833). Ordinary Gmail accounts have a daily limit of about 500 messages, so use a mail service for larger events.

Without email, reset a password from the server:

```bash
python -m app.reset_password someone@example.com
```

---

## Uploading your own SVG

The design editor is the easy way. To use artwork from another program, type these tags where each person's details should go and export as SVG. Keep text as text (not outlines) and embed images.

| Tag | Filled with |
|---|---|
| `{{NAME}}`, `{{TEAM_NAME}}`, or any name you choose | A spreadsheet column |
| `{{EVENT_NAME}}` | The event name |
| `{{QR_CODE}}` | QR code, used as the `href` of an `<image>` |
| `{{PHOTO}}`, `{{PARTICIPANT_ID}}` | Photo (as an image `href`) and card ID, on ID cards |
| `{{CERTIFICATE_ID}}`, `{{ISSUED_DATE}}`, `{{VERIFICATION_URL}}` | Certificate details |

Add `data-max-width="200"` to a `<text>` element to shrink long names until they fit.

---

## Settings in `.env`

See `.env.example`, which explains each one.

---

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests
cd frontend && npm run typecheck && npm run lint
```
