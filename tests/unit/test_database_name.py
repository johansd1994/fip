import pytest

from tests.integration.test_quota_ledger import database_name


def test_default(monkeypatch):
    monkeypatch.delenv("FIP_TEST_DATABASE", raising=False)
    assert database_name() == "football_test"


def test_another_test_database(monkeypatch):
    monkeypatch.setenv("FIP_TEST_DATABASE", "football_part2_test")
    assert database_name() == "football_part2_test"


@pytest.mark.parametrize("name", ["football", "", "test_football"])
def test_anything_else_is_refused(monkeypatch, name):
    monkeypatch.setenv("FIP_TEST_DATABASE", name)
    with pytest.raises(RuntimeError):
        database_name()
