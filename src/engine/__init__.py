import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ["PYTHONPATH"] = os.pathsep.join(
    part for part in (str(ROOT), os.environ.get("PYTHONPATH", "")) if part
)

from .direct import Candidate, download, find  # noqa: E402
from .matching import Wanted, rank  # noqa: E402

__all__ = ["Candidate", "Wanted", "download", "find", "rank"]
