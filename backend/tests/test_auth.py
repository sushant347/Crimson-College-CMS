"""Authentication: registration, login, throttling, refresh tokens, RBAC."""

import pytest

from tests.conftest import PASSWORD


# ═════════════════════════════════════════════════════════════════════════════
class TestRegistration:
    def test_creates_account(self, client):
        response = client.post("/api/auth/register", json={
            "email": "new@test.np", "password": PASSWORD, "role": "Admin",
        })
        assert response.status_code == 201
        assert response.json()["email"] == "new@test.np"

    def test_creates_student_with_profile_atomically(self, client, db):
        from app.models import StudentProfile
        response = client.post("/api/auth/register", json={
            "email": "s@test.np", "password": PASSWORD, "role": "Student",
            "full_name": "A Student", "roll_no": "24080111",
            "semester": 3, "department": "BCA",
        })
        assert response.status_code == 201
        assert db.query(StudentProfile).filter_by(roll_no="24080111").one_or_none()

    def test_email_is_lowercased(self, client):
        client.post("/api/auth/register", json={
            "email": "MiXeD@Test.NP", "password": PASSWORD, "role": "Admin"})
        # Logging in with a different case must still work.
        assert client.post("/api/auth/login", json={
            "email": "mixed@test.np", "password": PASSWORD}).status_code == 200

    def test_rejects_duplicate_email(self, client, register):
        register("dup@test.np", "Admin")
        assert register("dup@test.np", "Admin").status_code == 409

    def test_rejects_duplicate_roll_number(self, client, register):
        kwargs = dict(full_name="X", roll_no="24080999", semester=3, department="BCA")
        register("a@test.np", "Student", **kwargs)
        assert register("b@test.np", "Student", **kwargs).status_code == 409

    @pytest.mark.security
    @pytest.mark.parametrize("password,reason", [
        ("short1", "under 8 characters"),
        ("abcdefghij", "no digit"),
        ("1234567890", "no letter"),
    ])
    def test_rejects_weak_passwords(self, client, password, reason):
        response = client.post("/api/auth/register", json={
            "email": "weak@test.np", "password": password, "role": "Admin"})
        assert response.status_code == 422, reason

    @pytest.mark.security
    def test_never_returns_the_password_hash(self, client, register):
        response = register("hash@test.np", "Admin")
        assert "password_hash" not in response.text
        assert PASSWORD not in response.text

    @pytest.mark.security
    def test_a_role_supplied_by_the_client_is_ignored(self, client):
        """
        The public endpoint must not accept a role at all — every self-
        registered account is a Student, regardless of what is sent.
        """
        response = client.post("/api/auth/register", json={
            "email": "escalate@test.np", "password": PASSWORD, "role": "Admin"})
        assert response.status_code == 201
        assert response.json()["role"] == "Student"

    @pytest.mark.security
    def test_self_registration_cannot_reach_admin_only_routes(self, client):
        client.post("/api/auth/register", json={
            "email": "escalate2@test.np", "password": PASSWORD, "role": "Admin"})
        token = client.post("/api/auth/login", json={
            "email": "escalate2@test.np", "password": PASSWORD}).json()["access_token"]
        response = client.get("/api/users", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


# ═════════════════════════════════════════════════════════════════════════════
class TestLogin:
    def test_returns_a_token_pair(self, client, register):
        register("l@test.np", "Admin")
        body = client.post("/api/auth/login",
                           json={"email": "l@test.np", "password": PASSWORD}).json()
        assert body["access_token"] and body["refresh_token"]
        assert body["token_type"] == "bearer"
        assert body["expires_in"] > 0

    @pytest.mark.security
    def test_wrong_password_and_unknown_email_are_indistinguishable(self, client, register):
        """The two responses must match, or the endpoint enumerates accounts."""
        register("real@test.np", "Admin")
        wrong = client.post("/api/auth/login",
                            json={"email": "real@test.np", "password": "Wrong@123"})
        unknown = client.post("/api/auth/login",
                              json={"email": "ghost@test.np", "password": "Wrong@123"})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json()["detail"] == unknown.json()["detail"]

    @pytest.mark.security
    def test_deactivated_account_cannot_log_in(self, client, register, auth_header):
        register("admin@test.np", "Admin")
        register("victim@test.np", "Teacher")
        admin = auth_header("admin@test.np")
        client.put("/api/users/2", headers=admin, json={"is_active": False})
        response = client.post("/api/auth/login",
                               json={"email": "victim@test.np", "password": PASSWORD})
        assert response.status_code == 403


# ═════════════════════════════════════════════════════════════════════════════
@pytest.mark.security
class TestLoginThrottle:
    """Brute-force protection. Without this, bcrypt only slows an attacker down."""

    def _fail(self, client, email="target@test.np"):
        return client.post("/api/auth/login",
                           json={"email": email, "password": "Wrong@123"})

    def test_locks_after_the_configured_number_of_failures(self, client, register):
        from app.core.config import settings
        register("target@test.np", "Admin")

        for attempt in range(settings.LOGIN_MAX_ATTEMPTS):
            assert self._fail(client).status_code == 401, f"attempt {attempt + 1}"

        locked = self._fail(client)
        assert locked.status_code == 429
        assert "Retry-After" in locked.headers

    def test_lockout_blocks_even_the_correct_password(self, client, register):
        """Otherwise an attacker who guesses on the last allowed try still wins."""
        from app.core.config import settings
        register("target@test.np", "Admin")
        for _ in range(settings.LOGIN_MAX_ATTEMPTS):
            self._fail(client)

        response = client.post("/api/auth/login",
                               json={"email": "target@test.np", "password": PASSWORD})
        assert response.status_code == 429

    def test_unknown_accounts_are_throttled_identically(self, client):
        """A different response for unknown emails would leak which exist."""
        from app.core.config import settings
        for _ in range(settings.LOGIN_MAX_ATTEMPTS):
            self._fail(client, "nosuchuser@test.np")
        assert self._fail(client, "nosuchuser@test.np").status_code == 429

    def test_success_resets_the_counter(self, client, register):
        """A user who fumbles then succeeds must not carry a grudge."""
        from app.core.config import settings
        register("target@test.np", "Admin")

        for _ in range(settings.LOGIN_MAX_ATTEMPTS - 1):
            self._fail(client)
        assert client.post("/api/auth/login", json={
            "email": "target@test.np", "password": PASSWORD}).status_code == 200

        # Budget is restored, so the next failures do not immediately lock.
        for _ in range(settings.LOGIN_MAX_ATTEMPTS - 1):
            assert self._fail(client).status_code == 401

    def test_attempts_are_recorded(self, client, register, db):
        from app.models import LoginAttempt
        register("target@test.np", "Admin")
        self._fail(client)
        client.post("/api/auth/login", json={"email": "target@test.np", "password": PASSWORD})

        rows = db.query(LoginAttempt).order_by(LoginAttempt.attempt_id).all()
        assert [row.successful for row in rows] == [False, True]

    @pytest.mark.security
    def test_password_is_never_stored_in_the_attempt_log(self, client, register, db):
        from app.models import LoginAttempt
        register("target@test.np", "Admin")
        self._fail(client)
        for row in db.query(LoginAttempt).all():
            assert PASSWORD not in str(row.__dict__)


# ═════════════════════════════════════════════════════════════════════════════
class TestRefreshToken:
    def _tokens(self, client, register, email="r@test.np"):
        register(email, "Admin")
        return client.post("/api/auth/login",
                           json={"email": email, "password": PASSWORD}).json()

    def test_exchanges_a_refresh_token_for_a_new_access_token(self, client, register):
        tokens = self._tokens(client, register)
        response = client.post("/api/auth/refresh",
                               json={"refresh_token": tokens["refresh_token"]})
        assert response.status_code == 200
        assert response.json()["access_token"]

    def test_rotates_the_refresh_token(self, client, register):
        """A captured refresh token must have a bounded useful life."""
        tokens = self._tokens(client, register)
        new = client.post("/api/auth/refresh",
                          json={"refresh_token": tokens["refresh_token"]}).json()
        assert new["refresh_token"] != tokens["refresh_token"]

    def test_the_new_access_token_actually_works(self, client, register):
        tokens = self._tokens(client, register)
        new = client.post("/api/auth/refresh",
                          json={"refresh_token": tokens["refresh_token"]}).json()
        me = client.get("/api/auth/me",
                        headers={"Authorization": f"Bearer {new['access_token']}"})
        assert me.status_code == 200

    @pytest.mark.security
    def test_an_access_token_cannot_be_used_to_refresh(self, client, register):
        """Otherwise a stolen access token could renew itself indefinitely."""
        tokens = self._tokens(client, register)
        response = client.post("/api/auth/refresh",
                               json={"refresh_token": tokens["access_token"]})
        assert response.status_code == 401

    @pytest.mark.security
    def test_garbage_is_rejected(self, client):
        assert client.post("/api/auth/refresh",
                           json={"refresh_token": "not-a-real-token"}).status_code == 401

    @pytest.mark.security
    def test_deactivating_a_user_revokes_their_refresh(self, client, register, auth_header):
        """A refresh must re-check the account, not trust the week-old token."""
        register("admin@test.np", "Admin")
        tokens = self._tokens(client, register, "victim@test.np")
        client.put("/api/users/2", headers=auth_header("admin@test.np"),
                   json={"is_active": False})
        response = client.post("/api/auth/refresh",
                               json={"refresh_token": tokens["refresh_token"]})
        assert response.status_code == 403


# ═════════════════════════════════════════════════════════════════════════════
@pytest.mark.security
class TestAccessControl:
    def test_unauthenticated_requests_are_rejected(self, client):
        assert client.get("/api/auth/me").status_code == 401

    def test_a_forged_token_is_rejected(self, client):
        response = client.get("/api/auth/me",
                              headers={"Authorization": "Bearer forged.token.value"})
        assert response.status_code == 401

    def test_a_token_signed_with_the_wrong_key_is_rejected(self, client, register):
        from jose import jwt
        register("x@test.np", "Admin")
        forged = jwt.encode({"sub": "1", "type": "access"}, "wrong-key", algorithm="HS256")
        response = client.get("/api/auth/me",
                              headers={"Authorization": f"Bearer {forged}"})
        assert response.status_code == 401

    def test_role_hierarchy_is_enforced(self, client, users):
        """A Student must not reach an endpoint guarded for staff."""
        assert client.get("/api/users", headers=users["student"]).status_code == 403
        assert client.get("/api/users", headers=users["admin"]).status_code == 200

    def test_me_returns_the_profile_without_the_hash(self, client, users):
        response = client.get("/api/auth/me", headers=users["student"])
        assert response.status_code == 200
        assert "password_hash" not in response.text
        assert response.json()["student_profile"]["roll_no"] == "24080001"


# ═════════════════════════════════════════════════════════════════════════════
class TestPasswordChange:
    def test_changes_the_password(self, client, users):
        response = client.put("/api/auth/password", headers=users["student"], json={
            "current_password": PASSWORD, "new_password": "Brand@New456"})
        assert response.status_code == 200
        assert client.post("/api/auth/login", json={
            "email": "student1@test.np", "password": "Brand@New456"}).status_code == 200

    @pytest.mark.security
    def test_requires_the_current_password(self, client, users):
        response = client.put("/api/auth/password", headers=users["student"], json={
            "current_password": "Wrong@123", "new_password": "Brand@New456"})
        assert response.status_code == 400
