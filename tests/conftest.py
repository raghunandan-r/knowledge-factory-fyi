import pytest


@pytest.fixture(autouse=True)
def _no_smoke_model(monkeypatch):
    """`make test` exports .env; a smoke model there must not switch the tests' model."""
    monkeypatch.delenv("KF_SMOKE_MODEL", raising=False)


@pytest.fixture(autouse=True)
def _no_bronze_pin(monkeypatch, tmp_path):
    """Test warehouses are toys; the real eval/bronze_pin.json must not apply to them."""
    import eval.grader

    monkeypatch.setattr(eval.grader, "PIN_PATH", tmp_path / "no_pin.json")
