from pathlib import Path

from alembic import command
from alembic.config import Config


def run_migrations() -> None:
    project_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(project_root / "alembic.ini")
    command.upgrade(alembic_cfg, "head")
