import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.exc import IntegrityError

VALID_ROWS = """
INSERT INTO currency (code, minor_units, usd_rate, rate_date)
    VALUES ('EUR', 2, 1.08, '2026-01-01');
INSERT INTO country (code, name, currency_code) VALUES ('DE', 'Germany', 'EUR');
INSERT INTO department (id, name) VALUES (1, 'Engineering');
INSERT INTO job_title (id, name) VALUES (1, 'Engineer');
INSERT INTO employee
    (id, employee_code, full_name, country_code, department_id, job_title_id, hired_on)
    VALUES (1, 'E1', 'Test Person', 'DE', 1, 1, '2020-01-01');
INSERT INTO salary_record (employee_id, amount, currency_code, effective_on, reason)
    VALUES (1, 50000, 'EUR', '2020-01-01', 'Starting salary');
"""


SALARY_TABLES = {
    "alembic_version",
    "currency",
    "country",
    "department",
    "job_title",
    "employee",
    "salary_record",
}
LOGIN_TABLES = {"app_user", "session"}


def test_migrations_build_every_table_from_an_empty_database(engine: Engine) -> None:
    assert set(inspect(engine).get_table_names()) == SALARY_TABLES | LOGIN_TABLES


def test_login_tables_are_added_to_a_database_already_in_use(
    engine: Engine,
    alembic_config: Config,
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The live database is already at 0001, so changing that migration is no use."""
    monkeypatch.setenv("DATABASE_URL", database_url)

    command.downgrade(alembic_config, "0001")
    before = set(inspect(engine).get_table_names())
    command.upgrade(alembic_config, "head")
    after = set(inspect(engine).get_table_names())

    assert before == SALARY_TABLES
    assert after >= SALARY_TABLES | LOGIN_TABLES


def test_models_and_migrations_agree(
    engine: Engine,
    alembic_config: Config,
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)

    command.check(alembic_config)  # raises if a migration is missing


def test_current_salary_has_a_supporting_index(connection: Connection) -> None:
    definitions = connection.scalars(
        text("SELECT indexdef FROM pg_indexes WHERE tablename = 'salary_record'")
    )

    assert any(
        "(employee_id, effective_on DESC, id DESC)" in definition
        for definition in definitions
    )


@pytest.mark.parametrize(
    ("bad_statement", "constraint"),
    [
        ("UPDATE salary_record SET amount = 0", "salary_record_amount_positive"),
        ("UPDATE salary_record SET amount = -1", "salary_record_amount_positive"),
        (
            "UPDATE salary_record SET employee_id = 99",
            "salary_record_employee_id_fkey",
        ),
        (
            "UPDATE salary_record SET currency_code = 'XXX'",
            "salary_record_currency_code_fkey",
        ),
        ("UPDATE country SET currency_code = 'XXX'", "country_currency_code_fkey"),
        ("UPDATE employee SET country_code = 'XX'", "employee_country_code_fkey"),
        ("UPDATE employee SET department_id = 99", "employee_department_id_fkey"),
        ("UPDATE employee SET job_title_id = 99", "employee_job_title_id_fkey"),
        (
            "UPDATE employee SET deactivated_on = '2019-12-31'",
            "employee_deactivated_after_hired",
        ),
        (
            "INSERT INTO employee (employee_code, full_name, country_code,"
            " department_id, job_title_id, hired_on)"
            " VALUES ('E1', 'Someone Else', 'DE', 1, 1, '2021-01-01')",
            "employee_employee_code_key",
        ),
    ],
)
def test_the_database_rejects_bad_rows(
    connection: Connection, bad_statement: str, constraint: str
) -> None:
    for statement in filter(str.strip, VALID_ROWS.split(";")):
        connection.execute(text(statement))
    # Step past the id used above, so only the constraint under test can fail.
    connection.execute(text("SELECT setval('employee_id_seq', 1)"))

    with pytest.raises(IntegrityError) as error:
        connection.execute(text(bad_statement))

    assert constraint in str(error.value.orig)


@pytest.mark.parametrize(
    ("bad_statement", "constraint"),
    [
        (
            "INSERT INTO app_user (id, email, password_hash)"
            " VALUES (2, 'one@acme.example', 'x')",
            "app_user_email_key",
        ),
        (
            "INSERT INTO session (token_hash, user_id, expires_at)"
            " VALUES ('x', 99, '2026-01-01T00:00:00Z')",
            "session_user_id_fkey",
        ),
        ("UPDATE salary_record SET created_by = 99", "salary_record_created_by_fkey"),
    ],
)
def test_the_database_rejects_bad_account_references(
    connection: Connection, bad_statement: str, constraint: str
) -> None:
    for statement in filter(str.strip, VALID_ROWS.split(";")):
        connection.execute(text(statement))
    connection.execute(
        text(
            "INSERT INTO app_user (id, email, password_hash)"
            " VALUES (1, 'one@acme.example', 'x')"
        )
    )

    with pytest.raises(IntegrityError) as error:
        connection.execute(text(bad_statement))

    assert constraint in str(error.value.orig)


def test_someone_can_leave_on_the_day_they_joined(connection: Connection) -> None:
    for statement in filter(str.strip, VALID_ROWS.split(";")):
        connection.execute(text(statement))

    connection.execute(text("UPDATE employee SET deactivated_on = hired_on"))
