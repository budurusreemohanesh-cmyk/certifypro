# How it works

```mermaid
flowchart LR
    Browser["Browser<br/>React"] -->|/api| Web["app/web.py<br/>serves site and API"]
    Web --> Routers["app/routers"]
    Routers --> DB[("PostgreSQL<br/>or SQLite")]
    Routers -->|background task| Draw["pdf_export.py<br/>resvg and PyMuPDF"]
    Draw --> Files[("storage/")]
    Routers -->|background task| Mail["SMTP server"]
```

## Where things are

| Path | What it does |
|---|---|
| `app/web.py` | Serves the built website and the API from one address, with safety headers |
| `app/main.py` | The API and its startup work |
| `app/deps.py` | Works out who is asking and which club they are in |
| `app/routers/` | One file per area: `id_cards`, `batches` (certificates), `templates`, `check_in`, `club`, `auth`, `overview`, `verify` |
| `app/services/` | Work without HTTP: `card_templates`, `photos`, `batch_email`, `clubs`, `security` |
| `pdf_export.py` | Turns finished SVGs into PDF and PNG |
| `frontend/src/api.ts` | The only file that talks to the server |
| `frontend/src/editor/` | The design editor |
| `frontend/src/pages/` | One file per screen |

## Decisions worth knowing

**Every design is an SVG with tags.** The editor saves its own JSON so a design can be edited again, plus the SVG that is really used. The same React component draws the editor and the saved file, so they can't differ.

**Artwork is drawn once.** Everyone in a batch shares the same background. `pdf_export.py` compares a card with an empty one, draws what they have in common a single time, and lays each person's details on top. In merged PDFs the artwork is stored once too: 246 cards take 25 MB instead of 949 MB.

**Generation can be repeated.** Running a batch again keeps cards that still have their files and an up-to-date link, and redraws the rest under the same IDs. That is how missing files are restored.

**Issued work is locked.** Column matching and designs can't change once cards exist, so a restored card always matches the printed one.

**Clubs are separated in every query.** `tests/test_accounts.py` calls every route as a stranger, a volunteer and another club, so a new route without protection fails the tests.

**Uploads are not trusted.** SVGs are checked, shown as images so nothing inside them can run, and never read from paths or addresses in a spreadsheet. Photos are re-encoded, which also removes hidden location data.

## Known limits

- Generation runs inside the web process, so run one copy of the app.
- Login limits are kept in memory.
- New columns are added at startup. Renaming or removing one needs an Alembic migration.
- Text in PDFs is drawn as a picture at 450 DPI, so it can't be selected.
