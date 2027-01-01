import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="bookbounty-tests-"))
os.environ.setdefault("CONFIG_DIR", str(_TMP / "config"))
os.environ.setdefault("LOG_ROOT", str(_TMP / "log"))
os.environ.setdefault("TMP_DIR", str(_TMP / "tmp"))
os.environ.setdefault("ENABLE_LOGGING", "false")
os.environ.setdefault("CUSTOM_DNS", "system")
os.environ.setdefault("USE_DOH", "false")
for entry in (ROOT, ROOT / "src", ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import pytest  # noqa: E402

from fake_mirrors import FakeWorld  # noqa: E402


@pytest.fixture()
def world(monkeypatch):
    with FakeWorld() as fake:
        monkeypatch.setenv("AA_ENABLED", "true")
        monkeypatch.setenv("AA_MIRROR_URLS", f"{fake.dead_url},{fake.aa_url}")
        monkeypatch.setenv("LIBGEN_MIRROR_URLS", f"{fake.dead_url},{fake.libgen_url}")
        monkeypatch.setenv("AA_BASE_URL", "auto")
        monkeypatch.setenv("USE_CF_BYPASS", "false")
        from shelfmark.download import network

        network.init_aa(force=True)
        yield fake
