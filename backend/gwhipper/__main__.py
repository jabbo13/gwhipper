"""Starts gwhipper, or clears a forgotten password."""

import argparse
import logging
import sys

import uvicorn

from gwhipper import __version__
from gwhipper.api.app import create_app
from gwhipper.api.connections import LimitedConnection
from gwhipper.auth.service import forget_password
from gwhipper.config import BadSetting, Config
from gwhipper.database import Database, DatabaseTooNew


def main() -> int:
    parser = argparse.ArgumentParser(prog="gwhipper")
    parser.add_argument(
        "command",
        nargs="?",
        default="serve",
        choices=["serve", "forget-password"],
        help="'forget-password' clears the password, so it can be chosen again",
    )
    parser.add_argument(
        "--version", action="version", version=f"gwhipper {__version__}"
    )
    command = parser.parse_args().command
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        config = Config.from_environment()
        config.data_dir.mkdir(parents=True, exist_ok=True)
        file = config.data_dir / "gwhipper.db"
        file.touch(mode=0o600)  # it holds secrets, such as the alert service
        database = Database(file)
    except (BadSetting, DatabaseTooNew) as error:
        print(f"gwhipper can't start. {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(
            f"gwhipper can't start. It can't write to its data folder: {error}",
            file=sys.stderr,
        )
        return 1
    if command == "forget-password":
        forget_password(database)
        print("The password was cleared. Restart gwhipper to see a new setup code.")
        return 0
    uvicorn.run(
        create_app(config, database),
        host=config.host,
        port=config.port,
        log_level="info",
        access_log=False,
        http=LimitedConnection,
        server_header=False,
        # Only these may say who a request really comes from.
        forwarded_allow_ips=["127.0.0.1", "::1", *config.trusted_proxies],
        timeout_graceful_shutdown=3,  # live pages would otherwise hold it open
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
