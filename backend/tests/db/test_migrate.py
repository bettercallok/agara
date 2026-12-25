import psycopg
import pytest

from app.db.migrate import is_up_to_date, migrate


def test_every_migration_runs_once_and_in_order(empty_database_url):
    assert not is_up_to_date(empty_database_url)
    ran = migrate(empty_database_url)
    assert ran == sorted(ran) and ran[0] == "0001_thoughts.sql"
    assert is_up_to_date(empty_database_url)
    assert migrate(empty_database_url) == []


def test_a_broken_file_leaves_nothing_behind(empty_database_url, tmp_path):
    (tmp_path / "0001_fine.sql").write_text("create table fine (id int)")
    broken = tmp_path / "0002_broken.sql"
    broken.write_text("create table half (id int); select nonsense")
    with pytest.raises(psycopg.errors.UndefinedColumn):
        migrate(empty_database_url, tmp_path)
    with psycopg.connect(empty_database_url) as db:
        assert db.execute("select to_regclass('fine'), to_regclass('half')").fetchone() == (
            "fine",
            None,
        )

    broken.write_text("create table half (id int)")
    assert migrate(empty_database_url, tmp_path) == ["0002_broken.sql"]
