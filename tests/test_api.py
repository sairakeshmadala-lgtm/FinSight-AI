
from fastapi.testclient import TestClient
from api import app

client = TestClient(app)


def test_home():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["database"] is True


def test_financial_summary():
    response = client.get("/summary")
    assert response.status_code == 200

    data = response.json()

    assert data["total_transactions"] == 10
    assert data["total_credit"] == 42000
    assert data["total_debit"] == 16600
    assert data["net_balance"] == 25400


def test_transactions():
    response = client.get("/transactions?limit=100")
    assert response.status_code == 200
    assert response.json()["count"] == 10


def test_category_filter():
    response = client.get("/transactions?category=Shopping")
    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_anomalies():
    response = client.get("/anomalies")
    assert response.status_code == 200

    data = response.json()

    assert data["total_anomalies"] == 1
    assert data["results"][0]["transaction_id"] == "TXN006"
    assert data["results"][0]["anomaly_status"] == "Potential Anomaly"
