# Security

CertifyPro handles people's names, photos and contact details, so we take problems seriously.

## Reporting a problem

Please **don't open a public issue**. Use [Report a vulnerability](https://github.com/budurusreemohanesh-cmyk/certifypro/security/advisories/new), which only the maintainers can see. Include the steps to repeat it, using made-up data.

You can expect a first answer within a week. We'll tell you what we plan to do, and credit you in the fix if you like.

## Supported versions

Only the latest version on the `main` branch gets security fixes.

## Running it safely

- Turn login on (`LOGIN_REQUIRED=true`) before anyone else can reach the app.
- Use HTTPS.
- Never commit `.env`, the database or the `storage` folder. The included `.gitignore` leaves them out.
- Delete a batch when you no longer need it. That also deletes its people, photos and files.

More in [Hosting](docs/hosting.md).
