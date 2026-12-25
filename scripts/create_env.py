#!/usr/bin/env python3
"""Create .env with fresh random secrets. Never overwrites an existing one.

    python3 scripts/create_env.py                             # on this computer only
    python3 scripts/create_env.py --domain pflege.example.de  # with HTTPS, for phones

Keep a copy of PV_ENCRYPTION_KEYS somewhere safe and separate from the database
backups. Without the key, the records cannot be read again.
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / ".env"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--domain", help="public name of this server, starts the HTTPS proxy")
    args = parser.parse_args()
    lines = [
        "# Encrypts the care records. Losing it means losing them. Back it up separately.",
        f"PV_ENCRYPTION_KEYS={base64.urlsafe_b64encode(os.urandom(32)).decode()}",
        f"PV_DB_PASSWORD={secrets.token_hex(24)}",
    ]
    if args.domain:
        lines += [f"PV_DOMAIN={args.domain}", "COMPOSE_PROFILES=https", "PV_COOKIE_SECURE=true"]
    else:
        lines += ["# Plain http://localhost. Set to true as soon as HTTPS is in front.", "PV_COOKIE_SECURE=false"]
    try:
        # Readable by the owner only, from the first byte.
        with os.fdopen(os.open(TARGET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            file.write("\n".join(lines) + "\n")
    except FileExistsError:
        raise SystemExit(f"{TARGET} already exists and was left unchanged.") from None
    print(f"Created {TARGET}")


if __name__ == "__main__":
    main()
