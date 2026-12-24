"""Builds the database a new server starts from, with the study library already indexed.

    python -m learnmate.library

The Docker build runs this once. Without the file, a server builds the library when it first starts.
"""

from pathlib import Path
import shutil
import tempfile

from . import app, db as database
from .config import ROOT, settings

PREBUILT = ROOT / "library.db"


def start_from_prebuilt() -> None:
    target = Path(settings.database_path)
    if PREBUILT.is_file() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PREBUILT, target)


def build() -> None:
    with tempfile.TemporaryDirectory() as folder:
        # "test" leaves out the demonstration account.
        for name, value in {"database_path": str(Path(folder) / "build.db"), "environment": "test", "firestore_credentials": "", "bootstrap_admin_email": "", "bootstrap_admin_password": ""}.items():
            object.__setattr__(settings, name, value)
        app.load_content()
        PREBUILT.unlink(missing_ok=True)
        connection = database.connect()
        try:
            connection.execute("VACUUM INTO ?", (str(PREBUILT),))
        finally:
            connection.close()


if __name__ == "__main__":
    build()
