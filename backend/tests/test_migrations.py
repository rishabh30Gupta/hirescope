"""The Alembic migrations must build exactly the schema the models describe."""

from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND = Path(__file__).resolve().parents[1]


def test_migrations_match_models(tmp_path):
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{tmp_path}/migrated.db")
    command.upgrade(cfg, "head")
    command.check(cfg)          # raises if a model change has no migration
    command.downgrade(cfg, "base")
