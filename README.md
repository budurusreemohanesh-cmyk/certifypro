<div align="center">

# CertifyPro

**Event ID cards and certificates from one spreadsheet. Design them, print or email them, and check people in at the door.**

[![CI](https://github.com/budurusreemohanesh-cmyk/certifypro/actions/workflows/ci.yml/badge.svg)](https://github.com/budurusreemohanesh-cmyk/certifypro/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-0f2142)](LICENSE)
![Python 3.11](https://img.shields.io/badge/python-3.11-0f2142)
![React 19](https://img.shields.io/badge/react-19-0f2142)

[Quick start](#quick-start) · [Hosting](docs/hosting.md) · [Making designs](docs/designs.md) · [How it works](docs/architecture.md) · [Contributing](CONTRIBUTING.md)

![Overview page with issued cards, recent batches and attendance](docs/images/overview.jpg)

</div>

## Why

Clubs, colleges and hackathons end up making hundreds of badges and certificates by hand, then have no way to tell a real one from a copy. CertifyPro makes them all in one go from the spreadsheet you already have, and gives each one a page that proves it is genuine.

It runs on your own computer or server. Your participants' details never go to anyone else.

## What it does

| | |
|---|---|
| **Design** | Drag names, photos, logos and QR codes into place, or upload an SVG from Canva, Figma, Illustrator or Inkscape |
| **Make** | ID cards and certificates for everyone at once, with columns matched and every row checked first |
| **Photos** | Upload hundreds together. They are matched to people by file name |
| **Hand out** | One merged PDF, A4 print sheets, separate files, or everyone's own copy by email |
| **Verify** | Anyone who scans the QR code sees whether the card or certificate is genuine |
| **Check in** | Scan cards with a phone at the door. Repeat scans are caught, and you get an attendance list |
| **Find** | Press Ctrl K to jump to any person, batch or design |
| **Share** | Optional accounts give each club a private space with owners, organisers and volunteers |

<table>
<tr>
<td width="50%"><img src="docs/images/editor.jpg" alt="Design editor with a photo selected on an ID card"></td>
<td width="50%"><img src="docs/images/check-in.jpg" alt="Check-in page scanning a card and welcoming its owner"></td>
</tr>
<tr>
<td align="center">Design editor</td>
<td align="center">Check-in at the door</td>
</tr>
</table>

## Quick start

### With Docker

```bash
git clone https://github.com/budurusreemohanesh-cmyk/certifypro.git
cd certifypro
docker compose up --build
```

Open http://localhost:8000 and choose **Add a sample event** to look around.

### Without Docker

You need Python 3.11 and Node.js 20.19 or newer.

```bash
git clone https://github.com/budurusreemohanesh-cmyk/certifypro.git
cd certifypro

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
echo "DATABASE_URL=sqlite:///./certifypro.db" > .env

cd frontend && npm install && npm run build && cd ..
uvicorn app.web:app --port 8000
```

> [!WARNING]
> Login is off by default when you run it this way, so **everyone who can open the app sees every participant**. That is fine on your own computer. Before other people can reach it, set `LOGIN_REQUIRED=true` and read [Hosting](docs/hosting.md).

## Before you print

Open **Settings** and set the web address to where people will reach the app. QR codes point there, so with the default `localhost` address phones can't open them.

## Built with

FastAPI and SQLAlchemy on the server, React and Tailwind CSS in the browser, [resvg](https://github.com/linebender/resvg) for drawing and PyMuPDF for PDFs. It stores data in PostgreSQL or SQLite.

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up the project and run the checks. Please report security problems [privately](SECURITY.md).

## License

[MIT](LICENSE)
