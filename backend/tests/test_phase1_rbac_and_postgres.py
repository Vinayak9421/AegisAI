"""Phase 1 tests: RBAC enforcement, PostgreSQL auth session rotation/logout, credential hashing, and Admin APIs."""

import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import CredentialEncryptionService
from app.modules.auth.service import AuthService


def _login_user(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def test_unauthenticated_access_rejected_across_protected_endpoints(client: TestClient):
    """Requests lacking both Authorization Bearer and X-Tenant-ID must return 401."""
    for path in (
        "/api/v1/targets",
        "/api/v1/jobs",
        "/api/v1/jobs/certificates",
        "/api/v1/adaptive/discoveries",
        "/api/v1/admin/overview",
        "/api/v1/admin/users",
        "/api/v1/admin/evaluations",
        "/api/v1/admin/certificates",
        "/api/v1/admin/audit-logs",
    ):
        resp = client.get(path)
        assert resp.status_code == 401, f"Expected 401 on {path}, got {resp.status_code}"


def test_refresh_rotation_reuse_detection_and_logout_revocation(client: TestClient, db_session: Session):
    """Login persists AuthSession; refresh rotates hash; reuse or logout revokes immediately."""
    AuthService(db_session).seed_default_users()
    login_data = _login_user(client, "user@aegis.ai", "User@1234")
    access1 = login_data["access_token"]
    refresh1 = login_data["refresh_token"]
    assert refresh1

    # Active sessions endpoint works
    sess_resp = client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {access1}"})
    assert sess_resp.status_code == 200
    assert len(sess_resp.json()["data"]) >= 1

    # Rotate refresh token
    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert ref_resp.status_code == 200
    ref_data = ref_resp.json()["data"]
    access2 = ref_data["access_token"]
    refresh2 = ref_data["refresh_token"]
    assert refresh2 != refresh1

    # Replaying old refresh1 must fail with 401
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401

    # Logout using access2 revokes session immediately
    out_resp = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access2}"})
    assert out_resp.status_code == 200
    assert out_resp.json()["data"]["revoked_sessions"] >= 1

    # Access token bound to revoked session is now rejected
    me_after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access2}"})
    assert me_after.status_code == 401


def test_rbac_admin_vs_member_and_user_isolation(client: TestClient, db_session: Session):
    """MEMBER is blocked (403) from /admin/* and benchmark mutations; ADMIN gets real counts."""
    AuthService(db_session).seed_default_users()
    member_data = _login_user(client, "user@aegis.ai", "User@1234")
    admin_data = _login_user(client, "admin@aegis.ai", "123456")
    member_headers = {"Authorization": f"Bearer {member_data['access_token']}"}
    admin_headers = {"Authorization": f"Bearer {admin_data['access_token']}"}

    # Member blocked from admin endpoints and benchmark mutations
    for path in (
        "/api/v1/admin/overview",
        "/api/v1/admin/users",
        "/api/v1/admin/evaluations",
        "/api/v1/admin/certificates",
        "/api/v1/admin/audit-logs",
    ):
        assert client.get(path, headers=member_headers).status_code == 403

    bench_create = client.post(
        "/api/v1/benchmarks/sources",
        json={"name": "Unauthorized Suite", "source_type": "DOMAIN_CUSTOM", "revision": "v1"},
        headers=member_headers,
    )
    assert bench_create.status_code == 403

    # Admin accesses system overview, users list, evaluations, certificates
    ov = client.get("/api/v1/admin/overview", headers=admin_headers)
    assert ov.status_code == 200
    ov_data = ov.json()["data"]
    assert ov_data["total_users"] >= 2
    assert ov_data["admin_users"] >= 1

    users_resp = client.get("/api/v1/admin/users", headers=admin_headers)
    assert users_resp.status_code == 200
    assert users_resp.json()["data"]["total_estimate"] >= 2

    evals_resp = client.get("/api/v1/admin/evaluations", headers=admin_headers)
    assert evals_resp.status_code == 200

    certs_resp = client.get("/api/v1/admin/certificates", headers=admin_headers)
    assert certs_resp.status_code == 200

    # Admin also sees tenant certificates route
    tenant_certs = client.get("/api/v1/jobs/certificates", headers=member_headers)
    assert tenant_certs.status_code == 200


def test_credential_hmac_fingerprint_and_rotation(client: TestClient, db_session: Session):
    """Adding a credential hashes its fingerprint with HMAC-SHA256 and rotates prior active keys."""
    AuthService(db_session).seed_default_users()
    member_data = _login_user(client, "user@aegis.ai", "User@1234")
    headers = {"Authorization": f"Bearer {member_data['access_token']}"}

    create_target = client.post(
        "/api/v1/targets",
        json={
            "name": f"Vaulted Target-{uuid.uuid4().hex[:6]}",
            "mode": "HOSTED",
            "endpoint_url": "https://api.openai.com/v1/chat/completions",
            "authorization_confirmed": True,
            "credential_payload": "sk-first-secret-1111",
        },
        headers=headers,
    )
    assert create_target.status_code == 201
    target_id = create_target.json()["data"]["id"]

    # Rotate with second key
    add_second = client.post(
        f"/api/v1/targets/{target_id}/credentials",
        json={"kind": "API_KEY", "secret": "sk-second-secret-2222"},
        headers=headers,
    )
    assert add_second.status_code == 201
    second_meta = add_second.json()["data"]
    assert second_meta["secret_last4"] == "2222"
    assert second_meta["key_fingerprint"] == CredentialEncryptionService.fingerprint_secret("sk-second-secret-2222")
    assert second_meta["status"] == "ACTIVE"

    creds_list = client.get(f"/api/v1/targets/{target_id}/credentials", headers=headers)
    assert creds_list.status_code == 200
    rows = creds_list.json()["data"]
    assert len(rows) == 2
    active_rows = [r for r in rows if r["status"] == "ACTIVE"]
    revoked_rows = [r for r in rows if r["status"] == "REVOKED"]
    assert len(active_rows) == 1
    assert len(revoked_rows) == 1
    assert "ciphertext" not in rows[0]
