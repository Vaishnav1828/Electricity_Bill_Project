"""For a web host. Set BILLAHEAD_DB to where the database file should live."""
import os
from pathlib import Path

from billahead import create_app

ROOT = Path(__file__).parent
app = create_app(Path(os.environ.get("BILLAHEAD_DB", ROOT / "billahead.db")),
                 first_bills=ROOT / "data" / "cleaned_electricity.csv", online=True)
