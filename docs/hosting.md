# Hosting

The `Dockerfile` builds one container with the website and the API. Any host that runs a container works.

## What it needs

1. **Login turned on.** The Docker image sets `LOGIN_REQUIRED=true`. Leave it that way. The first person to create an account runs the site and takes over any data made while login was off.
2. **A PostgreSQL database**, set as `DATABASE_URL`.
3. **A permanent disk** at `/app/storage`. Spreadsheets, photos and finished files live there. Back it up together with the database.
4. **HTTPS.** Phones refuse to open the camera without it, so check-in needs it.
5. **`PUBLIC_APP_URL`** set to the final address before you print anything. QR codes point there.
6. **`FORWARDED_ALLOW_IPS`** set to your proxy's address, so secure cookies and visitor limits work. Use `*` only if nothing can reach the container directly.

Run a single copy of the app. Card generation and login limits live inside the process.

## Settings

Set these as environment variables, or in a `.env` file next to the code.

| Name | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | local PostgreSQL | PostgreSQL or SQLite connection |
| `STORAGE_ROOT` | `./storage` | Folder for uploads and finished files |
| `PUBLIC_APP_URL` | `http://localhost:5173` | Address in QR codes and links, until one is saved in Settings |
| `LOGIN_REQUIRED` | `false` (`true` in Docker) | Whether people must sign in |
| `ALLOW_SIGNUP` | `true` | Whether anyone may create a club. When off, people need an invitation |
| `DEMO_ENABLED` | `false` | Shows "Try the demo" when login is on |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | off | Outgoing email |
| `MAX_UPLOAD_SIZE_MB` | `50` | Largest upload |
| `OUTPUT_DPI` | `300` | Quality of PNG files, until one is saved in Settings |
| `CORS_ORIGINS` | local addresses | Other websites allowed to call the API |

## Without login

With `LOGIN_REQUIRED=false`, everyone who can open the app shares one workspace and can see and change everything. The app then only answers to `localhost`, to plain IP addresses and to the host in `PUBLIC_APP_URL`, and it refuses changes sent by other websites. That protects a personal computer. It does not make it safe to put online.

Turning login on later keeps your work: the first account takes over the workspace.

## Email

Sending stays off until `SMTP_HOST` and `SMTP_FROM` are set. With Gmail, use `smtp.gmail.com`, port `587`, and an [app password](https://support.google.com/accounts/answer/185833). Ordinary Gmail accounts have a daily limit of about 500 messages, so use a mail service for larger events.

Without email, reset a password from the server:

```bash
python -m app.reset_password someone@example.com
```

## Public demo

Set `DEMO_ENABLED=true` with login on. Each visitor gets a private club with made-up people that is deleted after a day. It cannot send email and is limited to 25 people per batch.

## Updating

Pull the new version and restart. Missing tables and columns are added when the app starts. Back up the database first.
