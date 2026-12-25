import pytest

from sidecar import gods_eye


@pytest.fixture(autouse=True)
def no_real_globe(monkeypatch, tmp_path):
    """Tests never reach a globe that happens to be running on this Mac."""
    monkeypatch.setenv("GODS_EYE_VIEW_API_BASE", "http://127.0.0.1:9")
    monkeypatch.setenv("GODS_EYE_VIEW_DIR", str(tmp_path / "no-globe"))
    monkeypatch.setattr(gods_eye, "_CATALOG", None)
    monkeypatch.setattr(gods_eye, "_LAST", None)
    monkeypatch.setattr(gods_eye, "_VIEW", None)
    monkeypatch.setattr(gods_eye, "_TOPIC", False)
