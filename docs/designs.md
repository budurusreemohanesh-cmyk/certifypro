# Making designs

The design editor (**Designs, New design**) is the easy way. To use artwork from another program, upload an SVG.

## Preparing an SVG

Type these tags where each person's details should go, then export as SVG. Keep text as text, not outlines, and embed images instead of linking them.

| Tag | Filled with | Works on |
|---|---|---|
| `{{NAME}}`, `{{TEAM_NAME}}`, or any name you choose | A spreadsheet column | Both |
| `{{EVENT_NAME}}` | The event name | Both |
| `{{QR_CODE}}` | QR code. Use it as the `href` of an `<image>` | Both |
| `{{PHOTO}}` | The person's photo. Use it as the `href` of an `<image>` | ID cards |
| `{{PARTICIPANT_ID}}` | The card's ID | ID cards |
| `{{CERTIFICATE_ID}}`, `{{ISSUED_DATE}}`, `{{VERIFICATION_URL}}` | Certificate details | Certificates |

**Long names.** Add `data-max-width="200"` to a `<text>` element and its text shrinks until it fits.

**No back side?** ID cards uploaded without one get a plain back with the QR code.

Two samples to start from: [ID card](../frontend/public/samples/id-card-template.svg) and [certificate](../frontend/public/samples/certificate-template.svg).

## What is refused

Files with scripts, event handlers, `foreignObject`, XML entities or linked images are refused, because designs can come from people you don't know.

## Fonts

The editor offers fonts that look the same on Windows, macOS and Linux. An uploaded SVG can use any font, but it has to be installed on the server. Otherwise a standard one is used.
