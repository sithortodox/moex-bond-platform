from backend.services.moex_client import _parse_columns


def test_parse_columns():
    data = {
        "columns": ["SECID", "SHORTNAME"],
        "data": [["SU1", "Bond 1"], ["SU2", "Bond 2"]],
    }
    result = _parse_columns(data)
    assert len(result) == 2
    assert result[0]["SECID"] == "SU1"
    assert result[1]["SHORTNAME"] == "Bond 2"


def test_parse_columns_empty():
    result = _parse_columns({})
    assert result == []
