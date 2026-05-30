from datetime import date
from backend.models.tables import BondHistory


def test_history_with_data(client, db):
    db.add(BondHistory(id=1, secid="TEST01", boardid="TQOB", trade_date=date(2024, 1, 1), close=100.0))
    db.commit()
    response = client.get("/api/history/TEST01")
    assert response.status_code == 200
    assert len(response.json()["results"]) >= 1
