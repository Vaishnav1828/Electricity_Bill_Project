"""For a web host. Set BILLAHEAD_DB to where the database file should live."""
import os
from pathlib import Path

from billahead import create_app

app = create_app(Path(os.environ.get("BILLAHEAD_DB", Path(__file__).parent / "billahead.db")),
                 secure_cookies=True)
