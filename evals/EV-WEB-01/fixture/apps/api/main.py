from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="EV-WEB-01 Booking")
BOOKINGS: list[dict] = []


class BookingIn(BaseModel):
    customer: str
    slot: str


@app.get("/bookings")
def list_bookings() -> list[dict]:
    return BOOKINGS


@app.post("/bookings")
def create_booking(body: BookingIn) -> dict:
    row = {"id": len(BOOKINGS) + 1, "customer": body.customer, "slot": body.slot}
    BOOKINGS.append(row)
    return row
