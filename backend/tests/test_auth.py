import pytest

from gwhipper.auth.service import (
    SESSION_SECONDS,
    AuthService,
    PasswordTooShort,
    SetupNotAllowed,
    TooManyTries,
    WrongSecret,
    forget_password,
)
from gwhipper.database import Database

GOOD = "correct horse battery"


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def database():
    database = Database(":memory:")
    yield database
    database.close()


@pytest.fixture
def auth(database, clock):
    return AuthService(database, clock)


def test_setup_needs_the_code(auth):
    with pytest.raises(WrongSecret):
        auth.set_up("AAAA-AAAA-AAAA", GOOD, "a")
    assert auth.setup_needed


def test_setup_code_can_be_typed_loosely_and_works_once(auth):
    code = auth.setup_code
    token = auth.set_up(f" {code.lower().replace('-', ' ')} ", GOOD, "a")
    assert auth.is_signed_in(token)
    with pytest.raises(SetupNotAllowed):
        auth.set_up(code, GOOD, "a")


def test_short_password_is_refused_and_setup_stays_open(auth):
    with pytest.raises(PasswordTooShort):
        auth.set_up(auth.setup_code, "elevenchars", "a")
    assert auth.setup_needed
    assert auth.set_up(auth.setup_code, "twelve chars", "a")


def test_nothing_readable_is_stored(auth, database):
    token = auth.set_up(auth.setup_code, GOOD, "a")
    stored = str([tuple(r) for r in database.rows("SELECT * FROM settings")])
    stored += str([tuple(r) for r in database.rows("SELECT * FROM sessions")])
    assert GOOD not in stored and token not in stored and "$argon2id$" in stored


def test_waits_grow_and_apply_even_to_the_right_password(auth, clock):
    auth.set_up(auth.setup_code, GOOD, "a")
    for _ in range(5):
        with pytest.raises(WrongSecret):
            auth.sign_in("wrong", "a")
    with pytest.raises(TooManyTries) as first:
        auth.sign_in(GOOD, "a")
    assert 29 <= first.value.seconds <= 31
    assert auth.sign_in(GOOD, "b")  # someone else isn't locked out
    clock.now += 31
    with pytest.raises(WrongSecret):
        auth.sign_in("wrong", "a")
    with pytest.raises(TooManyTries) as second:
        auth.sign_in(GOOD, "a")
    assert second.value.seconds > first.value.seconds
    clock.now += 61
    assert auth.sign_in(GOOD, "a")


def test_sessions_end(auth, clock):
    token = auth.set_up(auth.setup_code, GOOD, "a")
    other = auth.sign_in(GOOD, "a")
    auth.sign_out(other)
    assert auth.is_signed_in(token) and not auth.is_signed_in(other)
    clock.now += SESSION_SECONDS
    assert not auth.is_signed_in(token)


def test_changing_the_password_signs_out_everywhere_else(auth):
    old = auth.set_up(auth.setup_code, GOOD, "a")
    with pytest.raises(WrongSecret):
        auth.change_password("wrong", "another good one", "a")
    new = auth.change_password(GOOD, "another good one", "a")
    assert auth.is_signed_in(new) and not auth.is_signed_in(old)
    with pytest.raises(WrongSecret):
        auth.sign_in(GOOD, "a")


def test_forgotten_password(auth, database):
    token = auth.set_up(auth.setup_code, GOOD, "a")
    forget_password(database)
    again = AuthService(database)
    assert again.setup_needed and again.setup_code
    assert not again.is_signed_in(token)
