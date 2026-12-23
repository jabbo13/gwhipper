"""Settings that come from the Docker configuration."""

import ipaddress
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

_YES = {"1", "true", "yes", "on"}
_LIBRARY = Path("/library")
_NO = {"", "0", "false", "no", "off"}


class BadSetting(Exception):
    pass


def _switch(env: Mapping[str, str], name: str) -> bool:
    value = env.get(name, "").strip().lower()
    if value in _YES:
        return True
    if value in _NO:
        return False
    raise BadSetting(f"{name} must be true or false, not {value!r}.")


def _number(env: Mapping[str, str], name: str, default: int, top: int) -> int:
    value = env.get(name, "").strip() or str(default)
    if not value.isdecimal() or int(value) > top:
        raise BadSetting(f"{name} must be a number from 0 to {top}, not {value!r}.")
    return int(value)


def _addresses(env: Mapping[str, str], name: str) -> tuple[str, ...]:
    values = env.get(name, "").replace(",", " ").split()
    for value in values:
        try:
            network = ipaddress.ip_network(value)
        except ValueError:
            network = None
        if not network or not network.prefixlen:  # that would be every address
            raise BadSetting(f"{name} must be IP addresses, not {value!r}.")
    return tuple(values)


@dataclass(frozen=True)
class Config:
    data_dir: Path = Path("/config")
    output_dir: Path = Path("/output")
    library_dir: Path | None = None  # None means a folder inside the output folder
    web_dir: Path | None = None
    sys_dir: Path = Path("/sys")
    device_dir: Path = Path("/dev")
    whipper: str = "whipper"
    simulated_drives: int = 0
    simulated_track_seconds: float = 5.0
    disable_login: bool = False
    allowed_hosts: frozenset[str] = field(default_factory=frozenset)
    trusted_proxies: tuple[str, ...] = ()
    host: str = "0.0.0.0"  # noqa: S104 - a container must listen on its network
    port: int = 8080
    check_interval: float = 2.0

    @classmethod
    def from_environment(cls, env: Mapping[str, str] = os.environ) -> "Config":
        web = env.get("GWHIPPER_WEB_DIR", "")
        library = env.get("GWHIPPER_LIBRARY_DIR", "")
        if not library and _LIBRARY.is_dir():  # it is there if someone shared it
            library = str(_LIBRARY)
        hosts = env.get("GWHIPPER_ALLOWED_HOSTS", "").replace(",", " ").split()
        return cls(
            data_dir=Path(env.get("GWHIPPER_DATA_DIR") or "/config"),
            output_dir=Path(env.get("GWHIPPER_OUTPUT_DIR") or "/output"),
            library_dir=Path(library) if library else None,
            web_dir=Path(web) if web else None,
            device_dir=Path(env.get("GWHIPPER_DEVICE_DIR") or "/dev"),
            simulated_drives=_number(env, "GWHIPPER_SIMULATED_DRIVES", 0, 16),
            simulated_track_seconds=_number(
                env, "GWHIPPER_SIMULATED_TRACK_MS", 5000, 600_000
            )
            / 1000,
            disable_login=_switch(env, "GWHIPPER_DISABLE_LOGIN"),
            allowed_hosts=frozenset(h.lower() for h in hosts),
            trusted_proxies=_addresses(env, "GWHIPPER_TRUSTED_PROXIES"),
            host=env.get("GWHIPPER_HOST") or "0.0.0.0",  # noqa: S104
            port=_number(env, "GWHIPPER_PORT", 8080, 65535),
        )
