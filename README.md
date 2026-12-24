# gwhipper <img src="frontend/public/icon.svg" alt="gwhipper icon" width="36" height="36" align="top">

**Guided Whipper: an unofficial web interface for the
[whipper](https://github.com/whipper-team/whipper) CD ripper.**

whipper is a command-line program for Linux that makes accurate rips of audio CDs. gwhipper lets you
use it from a browser, on several drives at once. Load your drives, press Rip and walk away. gwhipper
tells you when a disc is done or needs you. It runs as one Docker container on your own machine.

> [!IMPORTANT]
> **This project was vibe coded by Claude.** Claude wrote all of
> gwhipper's code, tests, design and documentation. A person who isn't a
> developer decided what to build, approved every merge, provided the real CD drives for testing, and reviewed the public-facing documents (like this README).
> **No human developer has reviewed the code. Its only security audit was also done by AI.**
> [See how it was made](#how-it-was-made).

> [!WARNING]
> **gwhipper is in beta.** Expect changes, and don't put it on the open internet. [Tell us](CONTRIBUTING.md) what works and what doesn't.

![The dashboard with six drives: two ripping, one asking which release its disc is, one finished with its tray open, one ready to rip and one empty](docs/images/dashboard.png)

<sub>The screenshots show simulated drives. Album covers belong to their respective owners, are shown only to illustrate gwhipper, and aren't covered by its license. No artist or label endorses gwhipper.</sub>

## What it does

### The ripping is whipper's work

The quality of your rips comes from [whipper](https://github.com/whipper-team/whipper) and the programs
it uses, not from gwhipper. whipper:

- reads each track twice and compares the results, and tries again if they differ
- checks tracks against [AccurateRip](http://www.accuraterip.com/), a database of other people's rips of
  the same CD
- makes the FLAC files, and names and tags them with details from [MusicBrainz](https://musicbrainz.org/)
- adds the cover art, and writes a log of every rip

If you're comfortable in a terminal, you can do all of this with whipper alone.

### What gwhipper adds

- **A web page instead of a terminal**, made to be functional on your computer or phone.
- **Several drives at once.** It runs a separate whipper instance for each drive and keeps their settings apart, even for identical drives.
- **Additional options for choosing a release.** gwhipper looks the disc up on MusicBrainz first. If the CD could be more than one release, you compare them and choose. You can always choose another release of the album. gwhipper also includes search functionality to find a release.
- **Automatic ripping**, if you turn it on. Put a CD in, and the rip starts by itself. If the CD could be more than one release, gwhipper asks you. You can let it choose by the barcode stored on many CDs and your preferred country instead, but it can choose the wrong release.
- **More cover art.** If a release has no front cover of its own, gwhipper uses the one of its release group (all the releases of the same album), and tells you.
- **CDs that MusicBrainz doesn't recognize.** Search MusicBrainz for the release, add the disc to it yourself, or type the details. gwhipper then names and tags the files.
- **Alerts** when a rip starts, ends or needs you, through any network service that [Apprise](https://github.com/caronc/apprise) supports.
- **Duplicate rip and overwrite protection.** Before starting a rip, gwhipper checks your library to see if you already have a copy of that album. It compares folder names only, so it can miss one or be wrong. gwhipper will never overwrite an album in your library. If you save a duplicate, its folder name gets a number, such as "(2)".
- **Failed rips set aside** until you retry them, keep them anyway or delete them.
- **A history of rips**, with search, the result of every track and a copy of whipper's log. It stays until you remove it, and removing it never touches your music.
- **A player** for listening to ripped tracks in the browser.

gwhipper isn't a library manager. It never changes, moves or overwrites music you already have.

| Choosing between releases | Checking a finished rip |
|---|---|
| ![Three releases to choose from, each with its label, catalog number and barcode](docs/images/releases.png) | ![A track list where every track is accurate, with play buttons and a player](docs/images/tracks.png) |

| Light theme | On a phone |
|---|---|
| ![The same dashboard in the light theme](docs/images/dashboard-light.png) | <img src="docs/images/phone.png" alt="The dashboard on a phone, with one drive below the other" width="260"> |

## Roadmap

- Looking up album details on Discogs

## Install

You need a 64-bit Linux PC (Intel or AMD) with a drive that reads audio CDs, and
[Docker with Compose](https://docs.docker.com/compose/install/). The image is hosted on GHCR. You can also [build it yourself](#build-the-image-yourself).

1. Make a folder for gwhipper, with three folders inside. Then download the
   [example configuration](compose.example.yaml):

   ```sh
   mkdir gwhipper
   cd gwhipper
   mkdir config music rips
   curl -fLo compose.yaml https://raw.githubusercontent.com/jabbo13/gwhipper/main/compose.example.yaml
   ```

2. Open `compose.yaml` and change these to match your machine. [Options](#options) explains each one.

   - `devices`: your drives
   - `group_add`: the group that may use your drives
   - `user`: who your rips belong to
   - `volumes`: your folders. If you already have a music library, use its folder instead of `./music`.

3. Start it:

   ```sh
   docker compose up -d
   ```

4. Read the setup code:

   ```sh
   docker logs gwhipper
   ```

5. Open `http://<your machine's address>:8080`, enter the code and choose a password.

Before its first rip, each drive needs its *read offset*, a small correction that depends on the
model. gwhipper shows your drive's model and links to
[AccurateRip's list](http://www.accuraterip.com/driveoffsets.htm). It then asks for a popular CD
and has whipper analyze the drive's *audio cache*, a memory that can hide reading errors.

### Options

This is the whole example, [`compose.example.yaml`](compose.example.yaml):

```yaml
services:
  gwhipper:
    container_name: gwhipper
    image: ghcr.io/jabbo13/gwhipper:latest
    restart: unless-stopped
    user: "1000:1000"
    group_add:
      - "24"
    devices:
      - /dev/sr0:/dev/sr0
    ports:
      - "8080:8080"
    volumes:
      - ./config:/config
      - ./music:/library
      - ./rips:/output

    init: true
    read_only: true
    tmpfs:
      - /tmp
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    pids_limit: 512
    mem_limit: 2g
    ulimits:
      nofile: 65536
    logging:
      driver: json-file
      options:
        max-size: 10m
        max-file: "3"
```

After changing `compose.yaml`, run `docker compose up -d` again.

#### What to change

| Option | What it does | How to find yours |
|---|---|---|
| `devices` | The drives that gwhipper may use, with one line for each. Write the same name on both sides of the colon | `ls /dev/sr*` |
| `group_add` | The number of the group that may use your drives. It's often 24 | `stat -c %g /dev/sr0` |
| `user` | The user and group that your rips belong to, as `user:group`. This user must be able to write to the three folders below | `id` |
| `ports` | Where you open gwhipper. To use port 9000, write `"9000:8080"` | |

For example, with two drives:

```yaml
    devices:
      - /dev/sr0:/dev/sr0
      - /dev/sr1:/dev/sr1
```

#### Folders

Each line under `volumes` connects a folder on your machine to one that gwhipper sees. Change only the
part before the colon.

| Folder | What gwhipper keeps there |
|---|---|
| `./config:/config` | Its settings, history and covers. Keep this folder private: it has your alert address |
| `./music:/library` | Your music library. Finished rips go here. It may already hold other music, which gwhipper never changes |
| `./rips:/output` | Everything else: rips that are still running (`working`), failed rips (`failed`) and albums that still need track titles (`pending`) |

- `./` means the folder that `compose.yaml` is in, so `./music` is the `music` folder next to it. Don't
  leave out the `./`, or Docker looks for something else and doesn't start.
- A folder somewhere else needs its full path, such as `/mnt/media/music:/library`.
- Make each folder before you start gwhipper. Otherwise Docker makes it, and gwhipper can't write to it.
- To back up your settings, run `docker compose stop`, copy the `config` folder, then run
  `docker compose start`.

#### Extra settings

None of these are needed for normal use. To use one, add an `environment` part next to `ports`:

```yaml
    environment:
      GWHIPPER_ALLOWED_HOSTS: "cds.example.com"
```

| Setting | What it does |
|---|---|
| `GWHIPPER_ALLOWED_HOSTS` | Your own domain name, if you open gwhipper with one. Separate several with commas |
| `GWHIPPER_TRUSTED_PROXIES` | The IP address of your reverse proxy, as gwhipper sees it, such as `"172.18.0.2"`. Without it, wrong passwords from one device can make every new device wait |
| `GWHIPPER_DISABLE_LOGIN` | `"true"` turns sign-in off. Anyone on your network can then use gwhipper |
| `GWHIPPER_SIMULATED_DRIVES` | The number of pretend drives, for [demo mode](#try-it-without-a-drive) |

#### What to leave as it is

| Option | What it does |
|---|---|
| `image` | Where the ready-made image comes from. `latest` is the newest release |
| `container_name` | The name used in commands such as `docker logs gwhipper` |
| `restart` | Starts gwhipper again after a restart of your machine, unless you stopped it |
| `init` | Cleans up after programs that whipper leaves behind |
| `read_only`, `tmpfs` | Nothing in the container can be changed, except your three folders and a temporary one |
| `cap_drop`, `security_opt` | Take away special privileges, and stop gwhipper from gaining any |
| `pids_limit`, `mem_limit`, `ulimits` | Stop gwhipper from using up your machine. With many drives, `mem_limit` may need to be higher |
| `logging` | Keeps gwhipper's log from filling your disk |

### Update

In the same folder, run `docker compose pull`, then `docker compose up -d`. Your drives, settings and
history are kept. A running rip would be interrupted, so wait until your drives are done.

Back up your `config` folder first, as described under [Folders](#folders), if you may want to go back. An
older version may not start with a database that a newer one has used. For example, 0.1.1 doesn't start with
one from 0.1.2. To go back, put your copy of `config` back and set the version in `compose.yaml`, such as
`image: ghcr.io/jabbo13/gwhipper:0.1.1`. Then run `docker compose up -d`.

[Releases](https://github.com/jabbo13/gwhipper/releases) lists what changed. To see which version you have,
run `docker exec gwhipper gwhipper --version`.

### Build the image yourself

Do this instead of step 1 above, then continue with step 2:

```sh
git clone https://github.com/jabbo13/gwhipper.git
cd gwhipper
docker build --file docker/Dockerfile --tag ghcr.io/jabbo13/gwhipper:latest .
mkdir config music rips
cp compose.example.yaml compose.yaml
```

Docker uses the image you built, until you run `docker compose pull`. To update, run `git pull`, the
`docker build` line again and `docker compose up -d`.

### Other Tips and Reminders

- gwhipper needs the internet to look discs up on MusicBrainz, get covers from the Cover Art Archive
  and compare tracks with AccurateRip. Your music never leaves your machine.
- Connect your drives before you start gwhipper. After adding or reconnecting one, restart it.
- Finished rips go to your music library. Rips that still need track titles wait in
  `rips/pending`, and failed rips in `rips/failed`.
- If you forget your password, run `docker exec gwhipper gwhipper forget-password`, then
  `docker restart gwhipper`. The log then shows a new setup code. Your drives and settings are kept.

## Try it without a drive

Demo mode simulates drives and discs, so you can try everything without any hardware. In
`compose.yaml`, remove the `devices` and `group_add` parts, and add:

```yaml
    environment:
      GWHIPPER_SIMULATED_DRIVES: "3"
```

Real drives aren't used while demo mode is on. Its "rips" are short test tones.

## Security

- The container runs as a normal user, without special privileges or access to Docker, and its program
  files can't be changed. It can only use the drives and folders you list.
- Sign-in is on by default. Alert addresses are never shown again after you save them.
- gwhipper is meant for a home network. It doesn't provide HTTPS itself.
- It only answers to IP addresses and local names. To use your own domain name, add it to
  `GWHIPPER_ALLOWED_HOSTS`. Behind a reverse proxy, also set `GWHIPPER_TRUSTED_PROXIES`. Both are
  [extra settings](#extra-settings).

Before the first release, Claude audited the code with Cloudflare's security-audit skill. It found no
problems of critical or high severity, two of medium severity and several of low severity. All of them are
fixed. This isn't a guarantee: it was AI checking code that AI wrote, and it read the code without
attacking a running gwhipper. To report a problem privately, see [SECURITY.md](SECURITY.md). The [threat model](THREAT-MODEL.md) lists what gwhipper protects against.

## Accessibility

The goal is WCAG 2.2 AA, a widely used standard. On every pull request, axe-core checks the pages, and
tests do some of the tasks with only a keyboard. Automatic checks can't find every problem, and nobody
has tested gwhipper by hand with a screen reader. If something doesn't work for you, please
[open an issue](https://github.com/jabbo13/gwhipper/issues).

## How it was made

Claude Opus 5.6 wrote gwhipper in [Claude Code](https://claude.com/claude-code). The maintainer isn't a
developer. They answered questions about how it should work, tried it and gave feedback, approved every
merge, and loaded the discs.

**How it's checked:** automated tests run on every pull request. They cover the server, the page at
desktop and phone sizes, accessibility, and the container with drives that Linux simulates. Two real CDs
were also ripped at the same time on two drives. whipper reported that all 31 tracks matched AccurateRip.

These tools helped Claude. They aren't part of gwhipper, and you don't need them to use it.

### Skills

| Skill | Used for |
|---|---|
| [Superpowers](https://github.com/obra/superpowers) | Writing the plans, and guidance for building, testing and debugging |
| [Matt Pocock's skills](https://github.com/mattpocock/skills): `grilling`, `domain-modeling`, `setup-matt-pocock-skills` | Interviewing the maintainer, the glossary and the decision records |
| [Impeccable](https://github.com/pbakaus/impeccable) | The visual design, with its review and documentation agents |
| [good-readme](https://github.com/adewale/good-readme) | This page |
| [security-audit](https://github.com/cloudflare/security-audit-skill) by Cloudflare | The security audit |

### MCP servers

| Server | Used for |
|---|---|
| [Context7](https://github.com/upstash/context7) | Current documentation of the libraries |
| [GitHub](https://github.com/github/github-mcp-server) | Reading the repository and its issues |
| [Playwright](https://github.com/microsoft/playwright-mcp) | Opening pages in a browser |
| [Axe](https://www.deque.com/blog/axe-mcp-server-now-has-a-free-plan/) | Checking a page's accessibility |

### Development tools

| Area | Tools |
|---|---|
| Server | Python, FastAPI, SQLite, uv, pytest, Ruff, mypy |
| Page | TypeScript, React, Vite, oxlint |
| Browser and accessibility tests | Playwright, [axe-core](https://github.com/dequelabs/axe-core) |
| Building and checking | Docker, GitHub Actions, GitHub CLI |

## Development

You need [uv](https://docs.astral.sh/uv/) and Node.js 26, but no CD drive. Build the page:

```sh
cd frontend
npm ci
npm run build
```

Then start the server from the top folder. It prints a setup code:

```sh
cd backend
GWHIPPER_DATA_DIR=.data GWHIPPER_OUTPUT_DIR=.data/output GWHIPPER_HOST=127.0.0.1 \
  GWHIPPER_WEB_DIR=../frontend/dist GWHIPPER_SIMULATED_DRIVES=3 uv run gwhipper
```

Open <http://localhost:8080>. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to take part. Before opening a pull request, run these checks:

| Folder | Commands |
|---|---|
| `backend` | `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`, `uv run pytest` |
| `frontend` | `npm run lint`, `npm run build`, `npx playwright install chromium` (once), `npm run e2e` |

To learn how gwhipper works, start with these:

- [What it's for](PRODUCT.md) and [how it looks](DESIGN.md)
- [Words it uses](GLOSSARY.md)
- [Agreed behavior](docs/specs) and [decisions](docs/adr)
- [Instructions for Claude](CLAUDE.md)

## Credits and license

gwhipper would be nothing without [whipper](https://github.com/whipper-team/whipper) and the people who
make it. It also depends on the programs whipper uses, such as cd-paranoia, cdrdao, FLAC and SoX, and on
the volunteers behind MusicBrainz and the Cover Art Archive.

gwhipper is a separate project that isn't made or endorsed by the whipper team. The container includes
whipper, built without changes from
[this version of its source code](https://github.com/whipper-team/whipper/tree/71251a0b86dcb623301f572689a8e2b0b95643ad)
and licensed under the GNU General Public License, version 3.

gwhipper is free software, licensed under the GNU General Public License, version 3 or (at your option)
any later version. See [LICENSE](LICENSE).
