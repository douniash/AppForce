from fastapi.testclient import TestClient

from main import BOOKINGS, app

client = TestClient(app)


def test_customer_can_create_and_list_a_booking() -> None:
    BOOKINGS.clear()
    created = client.post("/bookings", json={"customer": "Ada", "slot": "10:00"})
    assert created.status_code == 200
    listed = client.get("/bookings")
    assert listed.status_code == 200
    assert listed.json()[0]["customer"] == "Ada"
