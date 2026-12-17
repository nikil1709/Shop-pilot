"""Apply migrations only on an explicitly configured production Vercel build."""

import os
import sys

from alembic import command
from alembic.config import Config

if __name__ == "__main__":
    if (
        os.getenv("VERCEL_ENV") == "production"
        and os.getenv("SHOPPILOT_MIGRATE_ON_BUILD") == "true"
    ):
        try:
            command.upgrade(Config("alembic.ini"), "head")
        except Exception as exc:
            original = getattr(exc, "orig", exc)
            sqlstate = getattr(original, "sqlstate", None)
            category = type(original).__name__
            if sqlstate:
                category += f" (SQLSTATE {sqlstate})"
            # Driver messages can include connection details or SQL parameter values.
            sys.exit(f"ShopPilot database migration failed: {category}")
