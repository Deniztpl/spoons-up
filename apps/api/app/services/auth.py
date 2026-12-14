from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config.app import settings
from app.core.config.auth import auth_settings
from app.core.errors import (
    EmailTakenError,
    InvalidCredentialsError,
    InvalidTokenError,
    RegistrationClosedError,
)
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
    verify_password_for_missing_user,
)
from app.models import RefreshToken
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.repositories.users import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services.login_attempts import LoginAttemptLimiter


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str


class AuthService:
    def __init__(
        self,
        session: Session,
        user_repository: UserRepository,
        refresh_token_repository: RefreshTokenRepository,
        login_attempt_limiter: LoginAttemptLimiter,
    ) -> None:
        self.session = session
        self.user_repository = user_repository
        self.refresh_token_repository = refresh_token_repository
        self.login_attempt_limiter = login_attempt_limiter

    def register(self, payload: RegisterRequest) -> TokenPair:
        if not settings.registration_enabled:
            raise RegistrationClosedError

        normalized_email = _normalize_email(str(payload.email))
        password_hash = hash_password(payload.password)

        try:
            with self.session.begin():
                if self.user_repository.get_by_email(normalized_email) is not None:
                    raise EmailTakenError

                user = self.user_repository.create(
                    email=normalized_email,
                    password_hash=password_hash,
                    timezone=payload.timezone,
                )
                tokens, _ = self._issue_token_pair(user.id)
        except IntegrityError as exc:
            raise EmailTakenError from exc

        return tokens

    def login(self, payload: LoginRequest) -> TokenPair:
        normalized_email = _normalize_email(str(payload.email))
        self.login_attempt_limiter.begin_attempt(normalized_email)

        with self.session.begin():
            user = self.user_repository.get_by_email(normalized_email)
            if user is None:
                verify_password_for_missing_user(payload.password)
                raise InvalidCredentialsError
            if not verify_password(payload.password, user.password_hash):
                raise InvalidCredentialsError

            tokens, _ = self._issue_token_pair(user.id)

        self.login_attempt_limiter.clear(normalized_email)
        return tokens

    def refresh(self, token: str | None) -> TokenPair:
        if token is None:
            raise InvalidTokenError

        now = datetime.now(UTC)
        stored_token = self.refresh_token_repository.get_by_hash_for_update(
            hash_refresh_token(token),
        )
        if stored_token is None:
            raise InvalidTokenError

        if stored_token.revoked_at is not None:
            if self._is_retry_after_lost_response(stored_token, now):
                tokens, _ = self._issue_token_pair(stored_token.user_id, now=now)
                self.session.commit()
                return tokens

            unused_replacement = self._unused_replacement(stored_token, now)
            if unused_replacement is not None:
                # The client lost that token, so nobody should hold it. If a
                # thief does, their next refresh is a replay.
                unused_replacement.revoked_at = now
                # Rotated again now, so a second tab presenting the same token
                # moments later falls inside the retry grace instead of revoking
                # this tab's new token.
                stored_token.revoked_at = now
                tokens, replacement = self._issue_token_pair(stored_token.user_id, now=now)
                stored_token.replaced_by_id = replacement.id
                self.session.commit()
                return tokens

            self.refresh_token_repository.revoke_all_active(
                user_id=stored_token.user_id,
                revoked_at=now,
            )
            # Otherwise a token rotated moments ago could still get a new pair.
            self.refresh_token_repository.end_rotation_grace(user_id=stored_token.user_id)
            # committed before raising: the revocation must survive the error
            self.session.commit()
            raise InvalidTokenError

        if stored_token.expires_at <= now:
            stored_token.revoked_at = now
            # committed before raising: the revocation must survive the error
            self.session.commit()
            raise InvalidTokenError

        stored_token.revoked_at = now
        tokens, replacement = self._issue_token_pair(stored_token.user_id, now=now)
        stored_token.replaced_by_id = replacement.id
        self.session.commit()
        return tokens

    def logout(self, *, user_id: int, token: str | None) -> None:
        if token is None:
            return

        with self.session.begin():
            stored_token = self.refresh_token_repository.get_by_hash_for_user_for_update(
                token_hash=hash_refresh_token(token),
                user_id=user_id,
            )
            if stored_token is not None and stored_token.revoked_at is None:
                stored_token.revoked_at = datetime.now(UTC)
            if stored_token is not None:
                # The token this one replaced must not reopen the session.
                self.refresh_token_repository.end_rotation_grace(
                    user_id=user_id,
                    replaced_by_id=stored_token.id,
                )

    @staticmethod
    def _is_retry_after_lost_response(stored_token: RefreshToken, now: datetime) -> bool:
        # A rotation the client never heard back from (a dropped connection, a
        # proxy timeout) leaves it holding the old token. Retrying it shortly
        # after is not a replay, so it gets a new pair instead of ending every
        # session. A token revoked by logout or by replay detection has no
        # replacement and never qualifies.
        if stored_token.replaced_by_id is None or stored_token.revoked_at is None:
            return False
        grace = timedelta(seconds=auth_settings.refresh_reuse_grace_seconds)
        return now - stored_token.revoked_at <= grace

    def _unused_replacement(self, stored_token: RefreshToken, now: datetime) -> RefreshToken | None:
        # A phone browser can lose the cookie a rotation sent it: the response
        # lands while the page is being suspended, or the OS kills the browser
        # before the cookie reaches disk. It comes back minutes later, past the
        # grace, with the token before. While the replacement has never been
        # used, nobody has shown they hold it, so this is the client and not a
        # replay. Once the replacement has been used, presenting this one is.
        if stored_token.replaced_by_id is None or stored_token.expires_at <= now:
            return None
        replacement = self.refresh_token_repository.get_by_id_for_user_for_update(
            token_id=stored_token.replaced_by_id,
            user_id=stored_token.user_id,
        )
        if replacement is None or replacement.revoked_at is not None:
            return None
        if replacement.expires_at <= now:
            return None
        return replacement

    def _issue_token_pair(
        self,
        user_id: int,
        *,
        now: datetime | None = None,
    ) -> tuple[TokenPair, RefreshToken]:
        issued_at = now or datetime.now(UTC)
        raw_refresh_token = generate_refresh_token()
        stored_token = self.refresh_token_repository.create(
            user_id=user_id,
            token_hash=hash_refresh_token(raw_refresh_token),
            expires_at=issued_at + timedelta(days=auth_settings.refresh_token_days),
        )
        access_token = create_access_token(
            user_id,
            auth_settings.jwt_secret.get_secret_value(),
            auth_settings.access_token_minutes,
            now=issued_at,
        )
        return TokenPair(access_token=access_token, refresh_token=raw_refresh_token), stored_token


def _normalize_email(email: str) -> str:
    return email.strip().lower()
