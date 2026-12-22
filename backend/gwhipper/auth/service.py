"""The one admin password, first-time setup and signed-in sessions."""

import hashlib
import hmac
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from gwhipper.database import Database

MIN_PASSWORD = 12
MAX_PASSWORD = 1024
SESSION_SECONDS = 30 * 24 * 60 * 60
_CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # none that look alike
_FREE_TRIES = 5
_FIRST_WAIT = 30
_LONGEST_WAIT = 15 * 60
_CLIENTS_REMEMBERED = 10_000


class SetupNotAllowed(Exception):
    pass


class WrongSecret(Exception):
    pass


class PasswordTooShort(Exception):
    pass


class TooManyTries(Exception):
    def __init__(self, seconds: int) -> None:
        super().__init__(seconds)
        self.seconds = seconds


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _plain_code(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())


class _Waits:
    """Makes each client wait longer after repeated wrong answers."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._failures: OrderedDict[str, tuple[int, float]] = OrderedDict()

    def check(self, client: str) -> None:
        _, until = self._failures.get(client, (0, 0.0))
        left = until - self._clock()
        if left > 0:
            raise TooManyTries(int(left) + 1)

    def failed(self, client: str) -> None:
        count = self._failures.pop(client, (0, 0.0))[0] + 1
        wait = 0.0
        if count >= _FREE_TRIES:
            doublings = min(count - _FREE_TRIES, 10)
            wait = min(_FIRST_WAIT * 2**doublings, _LONGEST_WAIT)
        self._failures[client] = (count, self._clock() + wait)
        if len(self._failures) > _CLIENTS_REMEMBERED:
            self._failures.popitem(last=False)

    def succeeded(self, client: str) -> None:
        self._failures.pop(client, None)


class AuthService:
    def __init__(
        self, database: Database, clock: Callable[[], float] = time.time
    ) -> None:
        self._database = database
        self._clock = clock
        self._hasher = PasswordHasher()
        self._waits = _Waits(clock)
        # Checking a password uses a lot of memory, so do one at a time.
        self._one_at_a_time = threading.Lock()
        self.setup_code: str | None = None
        if self.setup_needed:
            letters = [secrets.choice(_CODE_LETTERS) for _ in range(12)]
            self.setup_code = "-".join(
                "".join(letters[i : i + 4]) for i in range(0, 12, 4)
            )

    @property
    def setup_needed(self) -> bool:
        return self._password_hash() is None

    def _password_hash(self) -> str | None:
        rows = self._database.rows(
            "SELECT value FROM settings WHERE key = 'password_hash'"
        )
        return str(rows[0]["value"]) if rows else None

    def set_up(self, code: str, password: str, client: str) -> str:
        """Choose the first password. Returns a session token."""
        with self._one_at_a_time:
            if not self.setup_needed or self.setup_code is None:
                raise SetupNotAllowed
            self._waits.check(client)
            expected = _plain_code(self.setup_code).encode()
            if not hmac.compare_digest(_plain_code(code).encode(), expected):
                self._waits.failed(client)
                raise WrongSecret
            self._save_password(password)
            self.setup_code = None
            self._waits.succeeded(client)
            return self._new_session()

    def sign_in(self, password: str, client: str) -> str:
        with self._one_at_a_time:
            self._waits.check(client)
            if not self._matches(password):
                self._waits.failed(client)
                raise WrongSecret
            self._waits.succeeded(client)
            return self._new_session()

    def change_password(self, current: str, new: str, client: str) -> str:
        """Change the password and sign out everywhere. Returns a new session."""
        with self._one_at_a_time:
            self._waits.check(client)
            if not self._matches(current):
                self._waits.failed(client)
                raise WrongSecret
            self._waits.succeeded(client)
            self._save_password(new)
            return self._new_session()

    def is_signed_in(self, token: str | None) -> bool:
        if not token:
            return False
        return bool(
            self._database.rows(
                "SELECT 1 FROM sessions WHERE token_hash = ? AND expires_at > ?",
                _hash(token),
                int(self._clock()),
            )
        )

    def sign_out(self, token: str) -> None:
        with self._database.change() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))

    def _matches(self, password: str) -> bool:
        saved = self._password_hash()
        if saved is None or len(password) > MAX_PASSWORD:
            return False
        try:
            return self._hasher.verify(saved, password)
        except (VerificationError, InvalidHashError):
            return False

    def _save_password(self, password: str) -> None:
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            raise PasswordTooShort
        hashed = self._hasher.hash(password)
        with self._database.change() as db:
            db.execute(
                "INSERT OR REPLACE INTO settings VALUES ('password_hash', ?)",
                (hashed,),
            )
            db.execute("DELETE FROM sessions")

    def _new_session(self) -> str:
        token = secrets.token_urlsafe(32)
        now = int(self._clock())
        with self._database.change() as db:
            db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            db.execute(
                "INSERT INTO sessions VALUES (?, ?)",
                (_hash(token), now + SESSION_SECONDS),
            )
        return token


def forget_password(database: Database) -> None:
    """Clear a forgotten password. The next start prints a new setup code."""
    with database.change() as db:
        db.execute("DELETE FROM settings WHERE key = 'password_hash'")
        db.execute("DELETE FROM sessions")
