"""Start the API the way a single-container host runs it: migrate, then serve.

`python -m app.serve` runs `alembic upgrade head` and then replaces itself with uvicorn, so no shell is needed
(Render's dockerCommand passes a quoted `sh -c "..."` string through as one word). The Alembic advisory lock keeps
overlapping starts safe. PORT defaults to 8000.
"""

import os

from alembic.config import main as alembic


def main() -> None:
    alembic(argv=["upgrade", "head"])
    port = os.environ.get("PORT", "8000")
    os.execvp("uvicorn", ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port, "--proxy-headers"])


if __name__ == "__main__":
    main()
