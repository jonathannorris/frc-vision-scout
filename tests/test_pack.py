import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))
import pack  # noqa: E402

pytestmark = pytest.mark.skipif(not Path(pack.BROTLI).exists() and not shutil.which("brotli"), reason="no brotli program")


def test_a_packed_copy_is_smaller_kept_and_belongs_to_one_content(tmp_path, monkeypatch):
    data = b'{"x":[1,2,3]}' * 500
    body = pack.packed(data, tmp_path)
    assert len(body) < len(data) and pack.place(data, tmp_path).read_bytes() == body
    assert not pack.place(data + b" ", tmp_path).exists()
    monkeypatch.setattr(pack.subprocess, "run", lambda *a, **k: pytest.fail("packed again"))
    assert pack.packed(data, tmp_path) == body
