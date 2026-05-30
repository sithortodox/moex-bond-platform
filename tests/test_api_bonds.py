from backend.models.tables import BondDescription


def test_search_bonds_empty(client):
    response = client.get("/api/bonds")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["results"] == []


def test_search_bonds_with_data(client, db):
    db.add(BondDescription(secid="TEST01", shortname="Test Bond", bond_type="Exchange"))
    db.commit()
    response = client.get("/api/bonds?q=TEST")
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_filters_endpoint(client):
    response = client.get("/api/filters")
    assert response.status_code == 200


def test_history_not_found(client):
    response = client.get("/api/history/NONEXIST")
    assert response.status_code == 200
    assert response.json()["results"] == []
