"""Create a local configuration without passing secrets through shell history."""

from getpass import getpass
import os
import secrets

from app.core.config import ROOT


def main():
    path = ROOT / ".env"
    if path.exists():
        raise SystemExit("The root .env already exists. Edit it to change your settings.")
    password = getpass("Password you assigned to PostgreSQL role scamshield_app: ")
    if not password:
        raise SystemExit("A database password is required.")
    escaped = password.replace("\\", "\\\\").replace("'", "\\'")
    values = {
        "SCAMSHIELD_DB_PASSWORD": "'" + escaped + "'",
        "SCAMSHIELD_SECRET": secrets.token_urlsafe(48),
    }
    template = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    lines = []
    for line in template:
        key, _, _ = line.partition("=")
        lines.append(key + "=" + values[key] if key in values else line)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            target.write("\n".join(lines) + "\n")
    except OSError:
        path.unlink(missing_ok=True)
        raise
    print("Local configuration created.")


if __name__ == "__main__":
    main()
