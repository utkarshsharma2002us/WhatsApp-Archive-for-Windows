import os, sys, time
from pathlib import Path

# Ensure project root is in sys.path for direct script execution
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    from app.db import Base, engine
    from app.importer import scan_inbox
except ImportError:
    from .db import Base, engine
    from .importer import scan_inbox

Base.metadata.create_all(engine)
interval = int(os.getenv("POLL_SECONDS", "30"))
print(f"Watching import folder every {interval}s", flush=True)
while True:
    scan_inbox()
    time.sleep(interval)
