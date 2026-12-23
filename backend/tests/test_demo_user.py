"""The seed also creates the demo account, on databases with or without employees."""

import pytest
from sqlalchemy import Connection, Engine, text

from app import seed
from app.settings import Settings
from tests.conftest import EMAIL, PASSWORD

ACCOUNTS = text("SELECT email, password_hash FROM app_user")


@pytest.fixture
def seed_command(
    clean_accounts: None, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> pytest.MonkeyPatch:
    """Make `seed.main()` safe to run here, whatever the developer's own .env says."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.delenv("DEMO_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    # Act as if employees exist, as on the live site. main() commits, and 10,000
    # committed employees would leak into other tests.
    monkeypatch.setattr(seed, "seed", lambda connection: 0)
    return monkeypatch


def test_an_existing_account_is_left_alone(connection: Connection) -> None:
    seed.ensure_demo_user(connection, EMAIL, PASSWORD)
    before = connection.execute(ACCOUNTS).all()

    seed.ensure_demo_user(connection, EMAIL, "a different password")

    assert len(before) == 1
    assert connection.execute(ACCOUNTS).all() == before


def test_the_seed_command_creates_the_account_when_employees_already_exist(
    engine: Engine,
    seed_command: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seed_command.setenv("DEMO_PASSWORD", PASSWORD)

    seed.main()

    with engine.connect() as connection:
        assert [row.email for row in connection.execute(ACCOUNTS)] == [EMAIL]
    assert PASSWORD not in capsys.readouterr().out


@pytest.mark.parametrize("password", [None, ""], ids=["unset", "blank"])
def test_without_a_password_the_seed_command_creates_no_account_and_says_so(
    engine: Engine,
    seed_command: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    password: str | None,
) -> None:
    if password is not None:
        seed_command.setenv("DEMO_PASSWORD", password)

    seed.main()

    assert "DEMO_PASSWORD" in capsys.readouterr().out
    with engine.connect() as connection:
        assert connection.execute(ACCOUNTS).all() == []
