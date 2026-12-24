"""A pretend whipper, for demo mode and automated tests.

It prints the same messages as the real one and writes the same kind of log, but the
music files are only a few words of text. Start it with the same options.
"""

import argparse
import configparser
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

from mutagen.flac import FLAC, Picture

from gwhipper.library.names import fill_in

log = logging.getLogger("whipper.command.cd")
_TONE = Path(__file__).with_name("pretend.flac")  # four quiet seconds
_STEPS = 10


def _show(text: str) -> None:
    print(text, end="\r", flush=True)


def _read_track(what: str, seconds: float) -> None:
    for number, action in ((1, "Reading"), (3, "Verifying")):
        for step in range(_STEPS + 1):
            _show(f"{action} {what} ({number} of 9) ... {step * 10:3d} %")
            time.sleep(seconds / 2 / (_STEPS + 1))


def _accuraterip(disc: dict[str, Any], number: int) -> str:
    if number in disc["absent"]:
        return "Track not present in AccurateRip database"
    match = "NO exact match" if number in disc["mismatched"] else "exact match"
    return f"Found, {match}"


def _options() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eject")
    parser.add_argument("--drive-auto-close")
    parser.add_argument("cd")
    parser.add_argument("--device")
    parser.add_argument("rip")
    parser.add_argument("--offset", type=int, required=True)
    parser.add_argument("--max-retries", type=int)
    parser.add_argument("--release-id")
    parser.add_argument("--cover-art")
    parser.add_argument("--track-template", required=True)
    parser.add_argument("--disc-template", required=True)
    for name in ("--unknown", "--keep-going", "--cdr"):
        parser.add_argument(name, action="store_true")
    return parser.parse_args()


def _settings() -> Path:
    return Path(os.environ["XDG_CONFIG_HOME"]) / "whipper" / "whipper.conf"


def _analyze() -> int:
    """Like "whipper drive analyze", which saves what it found in its settings."""
    disc = json.loads(os.environ["GWHIPPER_PRETEND"])
    time.sleep(float(disc["track_seconds"]) * 3)
    if disc["unreadable"]:
        log.critical("cannot analyze the drive: is there a CD in it?")
        return 0
    found = {"vendor": "SIMULAT", "model": "Drive", "release": "1.0"}
    # So that both answers can be seen, it depends on the disc.
    settings = configparser.ConfigParser()
    settings["drive:Pretend"] = found | {"defeats_cache": str(not disc["mismatched"])}
    _settings().parent.mkdir(parents=True, exist_ok=True)
    with _settings().open("w", encoding="utf-8") as file:
        settings.write(file)
    return 0


def _defeats_cache() -> str:
    settings = configparser.ConfigParser()
    settings.read(_settings(), encoding="utf-8")
    return settings.get("drive:gwhipper", "defeats_cache", fallback="null")


def _embed_cover(file: Path) -> None:
    picture = Picture()
    picture.data = b"A pretend cover."
    music = FLAC(file)
    music.add_picture(picture)
    music.save()


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    if sys.argv[1:3] == ["drive", "analyze"]:
        return _analyze()
    options = _options()
    disc = json.loads(os.environ["GWHIPPER_PRETEND"])
    seconds = float(disc["track_seconds"])
    release = disc["releases"].get(options.release_id)
    print(f"MusicBrainz disc id {disc['id']}")
    if release:
        print("\nMatching releases:")
    else:
        log.warning("continuing without metadata")
        if not options.unknown:
            log.critical("unable to retrieve disc metadata, --unknown not passed")
            return 255
        values = {"A": "Unknown Artist", "d": disc["id"]}
        titles = [f"Unknown Track {n}" for n in range(1, disc["tracks"] + 1)]
        release = {"values": values, "tracks": titles, "cover": False}
    if disc["cdr"] and not options.cdr:
        log.critical("inserted disc seems to be a CD-R, --cdr not passed")
        return 255
    for step in range(_STEPS):
        _show(f"Reading TOC {step * 10:3d} %")
        time.sleep(seconds / 2 / _STEPS)

    values = release["values"]
    disc_path = Path(fill_in(options.disc_template, values, windows=True))
    album = disc_path.parent
    album.mkdir(parents=True)
    if release["cover"] and options.cover_art in ("file", "complete"):
        (album / "cover.jpg").write_text("A pretend cover.")
    count = disc["tracks"]
    skipped = []
    for number, title in enumerate(release["tracks"], start=1):
        track = values | {"t": f"{number:02d}", "n": title, "a": values["A"]}
        file = fill_in(options.track_template, track, windows=True) + ".flac"
        file = Path(file).name
        attempt = 1
        while True:
            extra = f" (try {attempt})" if attempt > 1 else ""
            log.info("ripping track %d of %d%s: %s", number, count, extra, file)
            (album / f"{file}.part").touch()
            _read_track(f"track {number} of {count}{extra}", seconds)
            if number not in disc["unreadable"]:
                (album / f"{file}.part").replace(album / file)
                (album / file).write_bytes(_TONE.read_bytes())
                if release["cover"] and options.cover_art == "embed":
                    _embed_cover(album / file)
                log.info("CRCs match for track %d", number)
                break
            if attempt == options.max_retries:
                log.critical("giving up on track %d after %d times", number, attempt)
                if not options.keep_going:
                    print("track can't be ripped.")
                    return 1
                skipped.append(number)
                break
            attempt += 1

    lines = ["Log created by: a pretend whipper", ""]
    lines += ["Ripping phase information:"]
    lines += [f"  Defeat audio cache: {_defeats_cache()}", "", "Tracks:"]
    for number in range(1, count + 1):
        result = _accuraterip(disc, number)
        status = "Track not ripped (skipped)" if number in skipped else "Copy OK"
        lines += [f"  {number}:"]
        for version in ("v1", "v2"):
            lines += [f"    AccurateRip {version}:", f"      Result: {result}"]
        lines += [f"    Status: {status}", ""]
    log_file = album / f"{disc_path.name}.log"
    log_file.write_text("\n".join(lines), encoding="utf-8")
    return 5 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
