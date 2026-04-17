"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str | None
    model: str
    project_root: Path
    db_path: Path
    reports_dir: Path
    snapshots_dir: Path
    seed_path: Path
    concurrency: int
    http_timeout: float
    user_agent: str

    @classmethod
    def load(cls) -> "Settings":
        root = Path(os.getenv("PIDFORMHI_ROOT", Path.cwd())).resolve()
        db_path = Path(os.getenv("PIDFORMHI_DB_PATH", root / "data" / "pidformhi.db"))
        reports_dir = Path(os.getenv("PIDFORMHI_REPORTS_DIR", root / "reports"))
        snapshots_dir = Path(os.getenv("PIDFORMHI_SNAPSHOTS_DIR", root / "snapshots"))
        seed_path = Path(
            os.getenv(
                "PIDFORMHI_SEED_PATH",
                Path(__file__).parent / "data" / "competitors_seed.json",
            )
        )
        for p in (db_path.parent, reports_dir, snapshots_dir):
            p.mkdir(parents=True, exist_ok=True)
        return cls(
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            model=os.getenv("PIDFORMHI_MODEL", "claude-opus-4-7"),
            project_root=root,
            db_path=db_path,
            reports_dir=reports_dir,
            snapshots_dir=snapshots_dir,
            seed_path=seed_path,
            concurrency=int(os.getenv("PIDFORMHI_CONCURRENCY", "5")),
            http_timeout=float(os.getenv("PIDFORMHI_HTTP_TIMEOUT", "30")),
            user_agent=os.getenv(
                "PIDFORMHI_USER_AGENT",
                "Mozilla/5.0 (compatible; PIDforMHI/0.1; +https://magnoliahomeinspection.com)",
            ),
        )
