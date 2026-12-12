"""Export the OpenAPI schema without starting a server.

`make contract` writes this to docs/openapi.json; `make contract-check` reruns
the export and fails when the committed file is stale. The schema is sorted by
key so the diff is stable across Python and FastAPI patch releases.

Importing `src.main` loads Settings, which refuses to start without credentials.
Exporting the schema never touches Postgres, so placeholders are enough; real
values already in the environment or `.env` win over them.
"""

import json
import os
import sys


def _openapi() -> dict:
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+psycopg://contract:contract@127.0.0.1:5432/contract",
    )
    os.environ.setdefault("SECRET_KEY", "contract-export-only")

    from src.main import create_app

    return create_app().openapi()


def main() -> None:
    text = json.dumps(_openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if len(sys.argv) > 1:
        # Write UTF-8 ourselves; shell redirection on Windows would use the
        # console code page.
        with open(sys.argv[1], "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
