# gwhipper

**Guided Whipper, an unofficial interface for [whipper](https://github.com/whipper-team/whipper).**

gwhipper is a web app for ripping audio CDs accurately on Linux, including from
several drives at once. It runs as a Docker container.

> **Status: early development.** Ripping works, but there is no release yet, and
> no guide for installing it.

gwhipper is a separate project. It isn't made or endorsed by the whipper team.

## Development

You need [uv](https://docs.astral.sh/uv/) and Node.js 26. No drive is needed:
gwhipper can simulate them.

Build the page:

```sh
cd frontend
npm ci
npm run build
```

Then start the server, which prints a setup code:

```sh
cd backend
GWHIPPER_DATA_DIR=.data GWHIPPER_OUTPUT_DIR=.data/output GWHIPPER_HOST=127.0.0.1 \
  GWHIPPER_WEB_DIR=../frontend/dist GWHIPPER_SIMULATED_DRIVES=3 uv run gwhipper
```

Open <http://localhost:8080>.

Before opening a pull request, run these checks:

| Folder | Commands |
|---|---|
| `backend` | `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`, `uv run pytest` |
| `frontend` | `npm run lint`, `npm run build`, `npm run e2e` |

## Whipper

The container includes whipper, built from
[this version of its source code](https://github.com/whipper-team/whipper/tree/71251a0b86dcb623301f572689a8e2b0b95643ad)
without changes. whipper is licensed under the GNU General Public License, version 3.

## License

gwhipper is free software, licensed under the GNU General Public License,
version 3 or (at your option) any later version. See [LICENSE](LICENSE).
