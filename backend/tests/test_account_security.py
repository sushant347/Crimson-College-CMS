"""
Session revocation, password reset, and data retention.

These are the "boring but necessary" features that separate a demo from
something that could run in a department, and every one of them is a security
control — so the tests are written as adversary questions rather than happy
paths.
"""

import datetime as dt

import pytest

from tests.conftest import PASSWORD

NEW_PASSWORD = "Brand@New456"


# ═════════════════════════════════════════════════════════════════════════════
@pytest.mark.security
class TestSessionRevocation:
    """
    A JWT cannot be un-issued. `token_version` is the kill switch that makes
    "change your password" actually end a thief's session.
    """

    def _tokens(self, client, email="revoke@test.np"):
        return client.post("/api/auth/login",
                           json={"email": email, "password": PASSWORD}).json()

    @pytest.fixture
    def session(self, client, register):
        register("revoke@test.np", "Admin")
        return self._tokens(client)

    def test_a_fresh_token_works(self, client, session):
        response = client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {session['access_token']}"})
        assert response.status_code == 200

    def test_changing_the_password_revokes_other_sessions(self, client, session):
        """The whole point: the attacker's access token stops working."""
        stolen = {"Authorization": f"Bearer {session['access_token']}"}

        client.put("/api/auth/password", headers=stolen, json={
            "current_password": PASSWORD, "new_password": NEW_PASSWORD})

        assert client.get("/api/auth/me", headers=stolen).status_code == 401

    def test_a_revoked_refresh_token_cannot_mint_a_new_access_token(self, client, session):
        """Otherwise revocation would only last until the next refresh."""
        stolen_refresh = session["refresh_token"]
        client.put("/api/auth/password",
                   headers={"Authorization": f"Bearer {session['access_token']}"},
                   json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})

        response = client.post("/api/auth/refresh", json={"refresh_token": stolen_refresh})
        assert response.status_code == 401
        assert "revoked" in response.json()["detail"].lower()

    def test_signing_in_again_produces_a_working_session(self, client, session):
        client.put("/api/auth/password",
                   headers={"Authorization": f"Bearer {session['access_token']}"},
                   json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})

        fresh = client.post("/api/auth/login", json={
            "email": "revoke@test.np", "password": NEW_PASSWORD}).json()
        assert client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {fresh['access_token']}"}).status_code == 200

    def test_logout_everywhere_revokes_without_a_password_change(self, client, session):
        """What a user does when they suspect theft but keep their password."""
        header = {"Authorization": f"Bearer {session['access_token']}"}
        assert client.post("/api/auth/logout-everywhere", headers=header).status_code == 200
        assert client.get("/api/auth/me", headers=header).status_code == 401

    def test_the_version_increments(self, client, db, session):
        from app.models import User
        header = {"Authorization": f"Bearer {session['access_token']}"}
        before = db.get(User, 1).token_version
        client.post("/api/auth/logout-everywhere", headers=header)
        db.expire_all()
        assert db.get(User, 1).token_version == before + 1

    def test_one_users_revocation_does_not_affect_another(self, client, register, session):
        register("bystander@test.np", "Admin")
        bystander = self._tokens(client, "bystander@test.np")

        client.post("/api/auth/logout-everywhere",
                    headers={"Authorization": f"Bearer {session['access_token']}"})

        assert client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {bystander['access_token']}"}).status_code == 200

    def test_a_token_without_a_version_claim_still_works(self, client, register):
        """
        Tokens issued before this feature existed carry no `tv` claim. Treating
        a missing claim as 0 avoids logging out every user the moment it ships.
        """
        from jose import jwt
        from app.core.config import settings

        register("legacy@test.np", "Admin")
        legacy = jwt.encode(
            {"sub": "1", "type": "access", "role": "Admin",
             "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)},
            settings.SECRET_KEY, algorithm=settings.ALGORITHM,
        )
        assert client.get("/api/auth/me",
                          headers={"Authorization": f"Bearer {legacy}"}).status_code == 200

    def test_reusing_the_current_password_is_refused(self, client, session):
        response = client.put("/api/auth/password", headers={
            "Authorization": f"Bearer {session['access_token']}"}, json={
            "current_password": PASSWORD, "new_password": PASSWORD})
        assert response.status_code == 400


# ═════════════════════════════════════════════════════════════════════════════
@pytest.mark.security
class TestPasswordReset:
    @pytest.fixture
    def account(self, register):
        register("forgot@test.np", "Admin")
        return "forgot@test.np"

    def _request_reset(self, client, email):
        return client.post("/api/auth/forgot-password", json={"email": email})

    def _token_from_email(self, captured_email):
        """Pull the plaintext token out of the link, as a user would."""
        mail = next(e for e in captured_email if "Reset your" in e["subject"])
        line = next(l for l in mail["text"].splitlines() if "reset-password?token=" in l)
        return line.split("token=")[1].strip()

    def test_a_link_is_sent(self, client, account, captured_email):
        assert self._request_reset(client, account).status_code == 200
        assert any("Reset your" in e["subject"] for e in captured_email)

    def test_an_unknown_address_gets_the_same_answer(self, client, account, captured_email):
        """Otherwise the endpoint is an oracle for which addresses are registered."""
        known = self._request_reset(client, account)
        unknown = self._request_reset(client, "nobody@test.np")

        assert known.status_code == unknown.status_code == 200
        assert known.json()["detail"] == unknown.json()["detail"]
        # ...and nothing was actually sent to the unknown address.
        assert not any(e["to"] == "nobody@test.np" for e in captured_email)

    def test_the_plaintext_token_is_never_stored(self, client, account, captured_email, db):
        """A database leak must not hand over working reset links."""
        from app.models import PasswordResetToken

        self._request_reset(client, account)
        plaintext = self._token_from_email(captured_email)

        stored = db.query(PasswordResetToken).one()
        assert stored.token_hash != plaintext
        assert len(stored.token_hash) == 64          # sha256 hex
        assert plaintext not in str(stored.__dict__)

    def test_the_token_resets_the_password(self, client, account, captured_email):
        self._request_reset(client, account)
        token = self._token_from_email(captured_email)

        response = client.post("/api/auth/reset-password",
                               json={"token": token, "new_password": NEW_PASSWORD})
        assert response.status_code == 200
        assert client.post("/api/auth/login", json={
            "email": account, "password": NEW_PASSWORD}).status_code == 200

    def test_a_token_works_only_once(self, client, account, captured_email):
        self._request_reset(client, account)
        token = self._token_from_email(captured_email)
        client.post("/api/auth/reset-password",
                    json={"token": token, "new_password": NEW_PASSWORD})

        again = client.post("/api/auth/reset-password",
                            json={"token": token, "new_password": "Another@999"})
        assert again.status_code == 400

    def test_an_expired_token_is_refused(self, client, account, captured_email, db):
        from app.core.clock import now
        from app.models import PasswordResetToken

        self._request_reset(client, account)
        token = self._token_from_email(captured_email)

        permit = db.query(PasswordResetToken).one()
        permit.expires_at = now() - dt.timedelta(minutes=1)
        db.commit()

        response = client.post("/api/auth/reset-password",
                               json={"token": token, "new_password": NEW_PASSWORD})
        assert response.status_code == 400

    def test_a_forged_token_is_refused(self, client, account):
        response = client.post("/api/auth/reset-password", json={
            "token": "x" * 43, "new_password": NEW_PASSWORD})
        assert response.status_code == 400

    def test_every_failure_gives_the_same_message(self, client, account, captured_email, db):
        """Distinguishing them would tell an attacker a guessed token was real."""
        from app.core.clock import now
        from app.models import PasswordResetToken

        forged = client.post("/api/auth/reset-password",
                             json={"token": "y" * 43, "new_password": NEW_PASSWORD})

        self._request_reset(client, account)
        token = self._token_from_email(captured_email)
        db.query(PasswordResetToken).one().expires_at = now() - dt.timedelta(minutes=1)
        db.commit()
        expired = client.post("/api/auth/reset-password",
                              json={"token": token, "new_password": NEW_PASSWORD})

        assert forged.json()["detail"] == expired.json()["detail"]

    def test_resetting_revokes_every_existing_session(self, client, account, captured_email):
        """If the reset was prompted by a compromise, the attacker must be ejected."""
        stolen = client.post("/api/auth/login", json={
            "email": account, "password": PASSWORD}).json()

        self._request_reset(client, account)
        token = self._token_from_email(captured_email)
        client.post("/api/auth/reset-password",
                    json={"token": token, "new_password": NEW_PASSWORD})

        assert client.get("/api/auth/me", headers={
            "Authorization": f"Bearer {stolen['access_token']}"}).status_code == 401

    def test_a_second_outstanding_link_is_invalidated(self, client, account, captured_email):
        """Two live links means two ways in; using one must kill the other."""
        self._request_reset(client, account)
        first = self._token_from_email(captured_email)
        captured_email.clear()

        self._request_reset(client, account)
        second = self._token_from_email(captured_email)

        client.post("/api/auth/reset-password",
                    json={"token": second, "new_password": NEW_PASSWORD})

        assert client.post("/api/auth/reset-password", json={
            "token": first, "new_password": "Third@1234"}).status_code == 400

    def test_outstanding_links_are_capped(self, client, account, db):
        """Repeatedly asking must not accumulate unbounded valid links."""
        from app.core.clock import now
        from app.models import PasswordResetToken

        for _ in range(6):
            self._request_reset(client, account)

        live = db.query(PasswordResetToken).filter(
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now(),
        ).count()
        assert live <= 3

    def test_a_weak_new_password_is_refused(self, client, account, captured_email):
        """A reset must not be a route to weakening a password."""
        self._request_reset(client, account)
        token = self._token_from_email(captured_email)
        response = client.post("/api/auth/reset-password",
                               json={"token": token, "new_password": "alllettersonly"})
        assert response.status_code == 422

    def test_a_deactivated_account_gets_no_link(self, client, register, auth_header,
                                                captured_email):
        register("admin@test.np", "Admin")
        register("disabled@test.np", "Teacher")
        client.put("/api/users/2", headers=auth_header("admin@test.np"),
                   json={"is_active": False})
        captured_email.clear()

        assert self._request_reset(client, "disabled@test.np").status_code == 200
        assert not any(e["to"] == "disabled@test.np" for e in captured_email)

    def test_requesting_is_throttled(self, client, account):
        """Otherwise this endpoint is a way to flood someone's mailbox."""
        from app.core.config import settings
        for _ in range(settings.LOGIN_MAX_ATTEMPTS):
            client.post("/api/auth/forgot-password", json={"email": "spam@test.np"})
        response = client.post("/api/auth/forgot-password", json={"email": "spam@test.np"})
        assert response.status_code == 429

    def test_the_request_is_audited_without_the_token(self, client, account,
                                                      captured_email, db):
        from app.models import AuditLog
        self._request_reset(client, account)
        plaintext = self._token_from_email(captured_email)

        entries = db.query(AuditLog).filter(
            AuditLog.action == "PASSWORD_RESET_REQUESTED").all()
        assert len(entries) == 1
        assert all(plaintext not in str(e.__dict__) for e in entries)


# ═════════════════════════════════════════════════════════════════════════════
class TestRetention:
    def _age_rows(self, db, model, column, days):
        from app.core.clock import now
        for row in db.query(model).all():
            setattr(row, column, now() - dt.timedelta(days=days))
        db.commit()

    def test_dry_run_deletes_nothing(self, client, users, db):
        from app.core import retention
        from app.models import AuditLog

        self._age_rows(db, AuditLog, "timestamp", 400)
        before = db.query(AuditLog).count()
        assert before > 0

        result = retention.purge_audit_logs(db, days=365, dry_run=True)
        assert result.expired_rows == before
        assert result.deleted_rows == 0
        assert db.query(AuditLog).count() == before

    def test_old_rows_are_removed(self, client, users, db):
        from app.core import retention
        from app.models import AuditLog

        self._age_rows(db, AuditLog, "timestamp", 400)
        result = retention.purge_audit_logs(db, days=365)
        assert result.deleted_rows > 0
        assert db.query(AuditLog).count() == 0

    def test_recent_rows_are_kept(self, client, users, db):
        from app.core import retention
        from app.models import AuditLog

        before = db.query(AuditLog).count()
        result = retention.purge_audit_logs(db, days=365)
        assert result.deleted_rows == 0
        assert db.query(AuditLog).count() == before

    def test_login_attempts_have_a_shorter_window(self, client, register, db):
        from app.core import retention
        from app.models import LoginAttempt

        register("x@test.np", "Admin")
        client.post("/api/auth/login", json={"email": "x@test.np", "password": PASSWORD})
        self._age_rows(db, LoginAttempt, "attempted_at", 45)

        assert retention.purge_login_attempts(db, days=30).deleted_rows > 0

    def test_running_twice_is_safe(self, client, users, db):
        from app.core import retention
        from app.models import AuditLog

        self._age_rows(db, AuditLog, "timestamp", 400)
        retention.purge_audit_logs(db, days=365)
        second = retention.purge_audit_logs(db, days=365)
        assert second.deleted_rows == 0

    def test_run_all_covers_every_growing_table(self, db):
        from app.core import retention
        results = retention.run_all(db, dry_run=True)
        assert set(results) == {"audit_logs", "login_attempts", "password_reset_tokens"}

    @pytest.mark.security
    def test_the_status_endpoint_is_admin_only(self, client, users):
        for role in ("faculty", "teacher", "student"):
            assert client.get("/api/admin/retention",
                              headers=users[role]).status_code == 403
        assert client.get("/api/admin/retention", headers=users["admin"]).status_code == 200

    def test_the_status_endpoint_never_deletes(self, client, users, db):
        """Destructive work belongs in a scheduled job, not one click away."""
        from app.models import AuditLog
        self._age_rows(db, AuditLog, "timestamp", 400)
        before = db.query(AuditLog).count()

        body = client.get("/api/admin/retention", headers=users["admin"]).json()

        assert db.query(AuditLog).count() == before
        assert any(t["expired_rows"] > 0 for t in body["tables"])
        assert "never deletes" in body["note"]
