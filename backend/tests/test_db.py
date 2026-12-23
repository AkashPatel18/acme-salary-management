import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import ProgrammingError


def test_database_errors_do_not_reveal_the_values_sent(engine: Engine) -> None:
    query = text("SELECT * FROM missing_table WHERE amount = :amount")

    with engine.connect() as connection, pytest.raises(ProgrammingError) as error:
        connection.execute(query, {"amount": 74300})

    assert "74300" not in str(error.value)
