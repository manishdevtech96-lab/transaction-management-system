import pytest
import uuid

pytestmark = pytest.mark.asyncio


async def create_account(client, name, account_number, balance):
    response = await client.post("/accounts/", json={
        "name": name,
        "account_number": account_number,
        "balance": str(balance),
    })
    assert response.status_code == 201
    return response.json()


async def create_transaction(client, from_id, to_id, amount, key=None):
    key = key or str(uuid.uuid4())
    response = await client.post("/transactions/", json={
        "from_account_id": from_id,
        "to_account_id": to_id,
        "amount": str(amount),
        "description": "test payment",
    }, headers={"idempotency-key": key})
    return response, key


async def test_happy_path(client):
    sender = await create_account(client, "Manish", f"ACC-{uuid.uuid4()}", 10000)
    receiver = await create_account(client, "Gautam", f"ACC-{uuid.uuid4()}", 5000)

    response, _ = await create_transaction(client, sender["id"], receiver["id"], 3000)
    assert response.status_code == 201
    txn = response.json()
    assert txn["status"] == "PENDING"

    approve = await client.post(f"/transactions/{txn['id']}/approve")
    assert approve.json()["status"] == "APPROVED"

    post = await client.post(f"/transactions/{txn['id']}/post")
    assert post.json()["status"] == "POSTED"

    sender_check = await client.get(f"/accounts/{sender['id']}")
    receiver_check = await client.get(f"/accounts/{receiver['id']}")
    assert float(sender_check.json()["balance"]) == 7000.0
    assert float(receiver_check.json()["balance"]) == 8000.0


async def test_idempotency(client):
    sender = await create_account(client, "Mohan", f"ACC-{uuid.uuid4()}", 10000)
    receiver = await create_account(client, "Raju", f"ACC-{uuid.uuid4()}", 5000)
    key = str(uuid.uuid4())

    r1, _ = await create_transaction(client, sender["id"], receiver["id"], 1000, key)
    r2, _ = await create_transaction(client, sender["id"], receiver["id"], 1000, key)

    assert r1.status_code == 201
    assert r2.status_code == 409
    assert "idempotency" in r2.json()["detail"].lower()


async def test_insufficient_balance(client):
    sender = await create_account(client, "Raju", f"ACC-{uuid.uuid4()}", 500)
    receiver = await create_account(client, "Shyam", f"ACC-{uuid.uuid4()}", 1000)

    response, _ = await create_transaction(client, sender["id"], receiver["id"], 1000)
    txn = response.json()

    await client.post(f"/transactions/{txn['id']}/approve")
    post = await client.post(f"/transactions/{txn['id']}/post")
    assert post.status_code == 400
    assert "insufficient" in post.json()["detail"].lower()


async def test_double_approve_blocked(client):
    sender = await create_account(client, "Amit", f"ACC-{uuid.uuid4()}", 10000)
    receiver = await create_account(client, "Vijay", f"ACC-{uuid.uuid4()}", 5000)

    response, _ = await create_transaction(client, sender["id"], receiver["id"], 500)
    txn = response.json()

    await client.post(f"/transactions/{txn['id']}/approve")
    second = await client.post(f"/transactions/{txn['id']}/approve")
    assert second.status_code == 400
    assert "APPROVED" in second.json()["detail"]
