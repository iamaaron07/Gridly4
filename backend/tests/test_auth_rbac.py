from datetime import UTC, datetime, timedelta

from tests.conftest import make_community, register


def test_register_login_me(client):
    h, user = register(client, "alice@example.com", "Alice")
    assert user["email"] == "alice@example.com" and user["memberships"] == []
    r = client.post("/api/auth/login", json={"email": "ALICE@example.com", "password": "Passw0rd!x"})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=h).json()["full_name"] == "Alice"


def test_duplicate_and_weak_password_and_bad_login(client):
    register(client, "bob@example.com")
    assert client.post("/api/auth/register", json={"email": "bob@example.com", "full_name": "B",
                                                   "password": "Passw0rd!x"}).status_code in (409, 422)
    assert client.post("/api/auth/register", json={"email": "c@example.com", "full_name": "Carl",
                                                   "password": "onlyletters"}).status_code == 422
    assert client.post("/api/auth/login", json={"email": "bob@example.com", "password": "wrong-pass1"}).status_code == 401


def test_password_is_hashed(client, db):
    from app.models import User
    register(client, "hash@example.com")
    u = db.query(User).filter_by(email="hash@example.com").one()
    assert u.password_hash.startswith("$2") and "Passw0rd" not in u.password_hash


def test_requires_auth(client):
    assert client.get("/api/communities").status_code == 401
    assert client.get("/api/communities", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_creator_becomes_admin_and_rbac(client):
    h_admin, _ = register(client, "admin@example.com")
    c = make_community(client, h_admin, "Alpha Society", demo=False)
    me = client.get("/api/auth/me", headers=h_admin).json()
    assert me["memberships"][0]["role"] == "community_admin"

    h_out, _ = register(client, "outsider@example.com")
    assert client.get(f"/api/communities/{c['id']}/dashboard", headers=h_out).status_code == 403

    h_view, _ = register(client, "viewer@example.com")
    assert client.post(f"/api/communities/{c['id']}/members", json={"email": "viewer@example.com", "role": "viewer"},
                       headers=h_admin).status_code == 201
    assert client.get(f"/api/communities/{c['id']}", headers=h_view).status_code == 200
    now = datetime.now(UTC)
    body = {"community_id": c["id"], "energy_kwh": 100, "price_per_kwh": 6,
            "window_start": (now + timedelta(hours=2)).isoformat(), "window_end": (now + timedelta(hours=6)).isoformat()}
    assert client.post("/api/marketplace/offers", json=body, headers=h_view).status_code == 403
    assert client.patch(f"/api/communities/{c['id']}", json={"name": "Hacked"}, headers=h_view).status_code == 403
    # promote to energy manager -> can publish
    assert client.patch(f"/api/communities/{c['id']}/members/{me['id'] + 2}", json={"role": "energy_manager"},
                        headers=h_admin).status_code == 200
    assert client.post("/api/marketplace/offers", json=body, headers=h_view).status_code == 201


def test_last_admin_cannot_be_removed(client):
    h, user = register(client, "solo@example.com")
    c = make_community(client, h, "Solo", demo=False)
    assert client.delete(f"/api/communities/{c['id']}/members/{user['id']}", headers=h).status_code == 400


def test_admin_endpoints_require_platform_admin(client):
    h, _ = register(client, "nonadmin@example.com")
    assert client.get("/api/admin/stats", headers=h).status_code == 403
