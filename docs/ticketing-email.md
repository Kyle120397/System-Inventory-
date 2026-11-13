# Local ticketing email (Mailpit)

Ticket email is captured on this machine. Nothing is sent to the public internet.

## What you get

- SMTP listener: `127.0.0.1:1025`
- Inbox UI: <http://127.0.0.1:8025>
- Any address is valid (`it@local.test`, a Django user's email, and so on)

Assign the **Ticketing Viewer**, **Ticketing Editor**, or **Ticketing Manager** group (from `python manage.py setup_module_roles --legacy`), or a business role after `python manage.py setup_module_roles --sync`. Superusers already see the portal card.

## Everyday start

From the project root (the directory with `manage.py`):

```bash
python manage.py runlocal
```

or

```bash
./scripts/linux/start_local.sh
```

`runlocal` starts Mailpit when port 1025 is free, then starts Django. If this process started Mailpit, stopping the command stops Mailpit too.

Windows: install the Mailpit Windows binary, put it on PATH or at `tools/mailpit.exe`, then run `python manage.py runlocal`.

## Install Mailpit

Download a release binary and keep it in `tools/` (gitignored):

```bash
curl -sL https://github.com/axllent/mailpit/releases/latest/download/mailpit-linux-amd64.tar.gz | tar xz
mkdir -p tools
mv mailpit tools/mailpit
chmod +x tools/mailpit
```

On Arch Linux you can also install a `mailpit` package if it is available, so the binary is on PATH.

If Mailpit is missing, `runlocal` still starts Django and prints install steps. Ticket create still works; mail is skipped if SMTP is down.

## Django settings

`EMAIL_BACKEND` defaults to SMTP at `127.0.0.1:1025`. Tests use the in-memory backend automatically. Override with environment variables if needed: `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `DEFAULT_FROM_EMAIL`.
