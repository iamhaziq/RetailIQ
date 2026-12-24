"""Load a CSV into the database:  python -m app.seed [path/to/file.csv]"""

import sys
from pathlib import Path

from .db import Base, SessionLocal, engine
from .services import importer

DEFAULT = Path(__file__).resolve().parents[2] / "data" / "sample_sales.csv"

if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        print(importer.load(session, importer.parse(path.read_bytes())))
