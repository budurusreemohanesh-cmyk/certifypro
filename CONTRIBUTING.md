# Contributing

Thank you for helping. Bug reports, ideas, documentation and code are all welcome.

## Reporting a problem

[Open an issue](https://github.com/budurusreemohanesh-cmyk/certifypro/issues/new/choose) with the steps to repeat it. **Never attach a real spreadsheet, photo or card.** Use made-up people instead. Report security problems [privately](SECURITY.md).

For a larger change, open an issue first so we can agree on the direction before you spend time on it.

## Setting up

You need Python 3.11 and Node.js 20.19 or newer.

```bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
echo "DATABASE_URL=sqlite:///./certifypro.db" > .env
cd frontend && npm install && cd ..
```

Run the two parts in separate terminals, so both reload as you edit:

```bash
uvicorn app.main:app --port 8001 --reload
```

```bash
cd frontend && npm run dev
```

Open http://localhost:5173. Set `BACKEND_URL` if the API runs somewhere else. API documentation is at http://localhost:8001/docs.

## Checks

GitHub runs these on every pull request. Run them first:

```bash
python -m pytest tests
cd frontend && npm run typecheck && npm run lint && npm run build
```

To run the tests on PostgreSQL, point `TEST_DATABASE_URL` at an **empty** database. The tests delete everything in it.

## Guidelines

- Read [How it works](docs/architecture.md) first.
- Add a test for every bug you fix and every route you add.
- Prefer less code. Use what the browser, the standard library or an existing helper already offers before adding a dependency.
- Write interface text in plain words. Name things by what people see, not by how they work inside.
- Everything must work with a keyboard and on a phone.
- Keep one topic per pull request.

By contributing, you agree that your work is released under the [MIT license](LICENSE), and that you follow the [code of conduct](CODE_OF_CONDUCT.md).
