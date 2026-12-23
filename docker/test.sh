#!/bin/bash
# Runs gwhipper exactly as compose.example.yaml describes, with two drives that
# Linux simulates. Only the first is shared with the container.
# For automated checks only: it needs sudo and adds pretend drives.
# TEST_IMAGE names an image to test. Without it, this builds one from the source code.
set -euo pipefail
cd "$(dirname "$0")/.."
URL=http://127.0.0.1:8080
JAR=$(mktemp)
FILE=$(mktemp --suffix=.yaml)
trap 'docker logs gwhipper 2>&1 | grep -v "setup code" | tail -20; rm -f "$JAR" "$FILE"' EXIT

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; exit 1; }
expect() { [ "$2" = "$3" ] && pass "$1" || fail "$1: expected '$3', got '$2'"; }
code() { docker logs gwhipper 2>&1 | grep -oP 'setup code: \K[A-Z0-9-]+' | tail -1; }
compose() { docker compose --project-directory . --file "$FILE" "$@"; }

sudo modprobe sr_mod
sudo modprobe scsi_debug ptype=5 add_host=2 dev_size_mb=8
sudo udevadm settle
mapfile -t drives < <(find /sys/bus/pseudo/drivers/scsi_debug/ -path '*/block/sr*' -maxdepth 7 -name 'sr[0-9]*' -printf '%f\n' 2>/dev/null | sort)
[ "${#drives[@]}" -ge 2 ] || mapfile -t drives < <(grep -l scsi_debug /sys/class/block/sr*/device/model | cut -d/ -f5)
echo "Simulated drives: ${drives[*]}"
shared=${drives[0]}; hidden=${drives[1]}

image=${TEST_IMAGE:-}
if [ -z "$image" ]; then
    image=gwhipper:being-tested
    docker build --file docker/Dockerfile --tag "$image" .
fi

python3 - <<'END' || fail "the README shows another configuration than compose.example.yaml"
example = open("compose.example.yaml", encoding="utf-8").read().split("\n\n", 1)[1].strip()
raise SystemExit(f"```yaml\n{example}\n```" not in open("README.md", encoding="utf-8").read())
END
pass "the README shows the example as it is"

# The only changes are the image, and the ones that the example asks people to make.
mkdir -p config music rips
sed -e "s#ghcr.io/jabbo13/gwhipper:latest#$image#" \
    -e "s#1000:1000#$(id -u):$(id -g)#" \
    -e "s#/dev/sr0:/dev/sr0#/dev/$shared:/dev/$shared#" \
    -e "s#\"24\"#\"$(stat -c %g "/dev/$shared")\"#" compose.example.yaml > "$FILE"
grep -q "image: $image\$" "$FILE" || fail "the example uses another image"
compose up --detach --wait --wait-timeout 60
pass "starts and reports that it is healthy"

in_box() { docker exec gwhipper "$@"; }
expect "runs as a normal user" "$(in_box id -u)" "$(id -u)"
status=$(in_box grep -E '^(Uid|CapEff|CapBnd|NoNewPrivs):' /proc/1/status | tr -s '\t' ' ')
expect "has no special privileges" "$(grep -c 0000000000000000 <<<"$status")" 2
in_box gwhipper --version | grep -qE '^gwhipper [0-9]' && pass "says its version" || fail "no version"
in_box grep -q "Meta Platforms" /opt/gwhipper/web/licenses/page.md && pass "comes with the page's licenses" || fail "licenses are missing"
grep -q 'NoNewPrivs: 1' <<<"$status" && pass "can't gain privileges" || fail "$status"
in_box touch /opt/gwhipper/x 2>/dev/null && fail "program files can be changed" || pass "program files can't be changed"
in_box test -e /var/run/docker.sock && fail "Docker's control socket is visible" || pass "no access to Docker"

# whipper needs a folder for its settings, even to say its version. gwhipper gives
# each rip its own.
whipper() { docker exec --env HOME=/tmp/w --workdir /output gwhipper whipper "$@" 2>&1; }
version=$(whipper --version) || fail "whipper doesn't start: $version"
grep -q +g71251a0 <<<"$version" && pass "has the chosen whipper ($version)" || fail "another whipper: $version"
for tool in cd-paranoia cdrdao flac sox eject; do
    in_box sh -c "command -v $tool" >/dev/null || fail "$tool is missing"
done
pass "has every program that whipper needs"
# Every option that gwhipper uses must exist. whipper stops at an unknown one with
# a "usage" message, and otherwise only finds out that there is no audio CD.
output=$(whipper --eject=never \
    --drive-auto-close=no cd "--device=/dev/$shared" rip --offset=6 --max-retries=5 \
    --release-id=none --unknown --cover-art=complete --keep-going --cdr \
    "--track-template=album/%t. %n" "--disc-template=album/%A - %d") || true
grep -qiE 'usage:|unrecognized|invalid|ModuleNotFound|ImportError' <<<"$output" && fail "whipper's options: $output"
pass "whipper accepts gwhipper's options ($(tail -1 <<<"$output"))"
# whipper names the music files. These settings and patterns must do what gwhipper expects.
named=$(in_box sh -c 'mkdir -p /tmp/n/whipper && printf "[main]\npath_filter_vfat = True\n" > /tmp/n/whipper/whipper.conf \
    && XDG_CONFIG_HOME=/tmp/n HOME=/tmp/n /opt/whipper/bin/python -c "
from whipper.common import config, program
p = program.Program(config.Config())
print(p.getPath(\".\", \"album/%t. %n\", \"x\", None, track_number=1), p._filter.filter(\"a?b:c/d\"))"')
expect "whipper names files as gwhipper expects" "$named" "album/01. Unknown Track 1 a_b_c_d"

# gwhipper reads what an analysis found from whipper's settings, and passes it on to each rip.
output=$(whipper drive analyze "--device=/dev/$shared") || true
grep -qiE 'usage:|unrecognized|invalid|ModuleNotFound|ImportError' <<<"$output" && fail "analyzing a drive: $output"
pass "whipper can analyze a drive ($(tail -1 <<<"$output"))"
in_box /opt/gwhipper/bin/python -c '
from pathlib import Path
from gwhipper.settings import RipOptions
from gwhipper.whipper.command import Analyzed, Order, write_settings
drive = Analyzed("ACME ", "100% CD", "1.0", True)
order = Order("/dev/sr0", 6, None, RipOptions(), False, drive=drive)
write_settings(Path("/tmp/a"), order)'
known=$(in_box env XDG_CONFIG_HOME=/tmp/a HOME=/tmp/a /opt/whipper/bin/python -c '
from whipper.common import config
print(config.Config().getDefeatsCache("ACME    ", "100% CD         ", "1.0 "))')
expect "whipper knows what gwhipper tells it about a drive" "$known" True
in_box env XDG_CONFIG_HOME=/tmp/b HOME=/tmp/b /opt/whipper/bin/python -c '
from whipper.common import config
config.Config().setDefeatsCache("ACME", "BD-RE 5", "1.0", False)'
found=$(in_box /opt/gwhipper/bin/python -c '
from pathlib import Path
from gwhipper.whipper.analysis import read_result
print(read_result(Path("/tmp/b")))')
expect "gwhipper reads what whipper found" "$found" False

ask() { curl --silent --show-error --cookie "$JAR" --cookie-jar "$JAR" "$@"; }
http() { ask --output /dev/null --write-out '%{http_code}' "$@"; }
expect "drives need sign-in" "$(http $URL/api/drives)" 401
expect "the page loads" "$(http $URL/)" 200
expect "unknown names are refused" "$(http --header 'Host: evil.example' $URL/)" 421
expect "the log has a size limit" "$(docker inspect --format '{{index .HostConfig.LogConfig.Config "max-size"}}' gwhipper)" 10m
expect "setup works with the code from the log" "$(http --json "{\"code\": \"$(code)\", \"password\": \"a test password\"}" $URL/api/setup)" 204
sleep 3
ask $URL/api/drives | python3 -m json.tool
field() { ask $URL/api/drives | python3 -c "import json, sys; print(next(d['$2'] for d in json.load(sys.stdin) if d['device'] == '/dev/$1'))"; }
[ "$(field "$shared" state)" != cant_open ] && pass "opens the shared drive ($(field "$shared" state))" || fail "the shared drive can't be opened"
expect "says when a drive isn't shared" "$(field "$hidden" state)" cant_open
folders=$(ask $URL/api/folders)
expect "rips can be saved" "$(python3 -c 'import json, sys; print([f["problem"] for f in json.load(sys.stdin).values()])' <<<"$folders")" "[None, None, None]"
grep -q '"path":"/library"' <<<"$folders" && pass "uses the music library" || fail "the library isn't used: $folders"
expect "the database is private" "$(in_box stat -c %a /config/gwhipper.db)" 600
expect "saves a drive" "$(http --request PUT --json '{"name": "Kept", "read_offset": 6}' "$URL/api/drives/$(field "$shared" id)")" 200

[ -f config/gwhipper.db ] && pass "keeps its settings in the folder that people choose" || fail "config is empty"

compose down --timeout 10
compose up --detach --wait --wait-timeout 60
sleep 3
expect "keeps drives and sign-in when the container is replaced" "$(field "$shared" name)" Kept

in_box gwhipper forget-password
docker restart --time 10 gwhipper >/dev/null
for _ in $(seq 30); do [ "$(http $URL/api/health)" = 200 ] && break; sleep 1; done
expect "a forgotten password signs everyone out" "$(http $URL/api/drives)" 401
expect "and allows setup again" "$(http --json "{\"code\": \"$(code)\", \"password\": \"another password\"}" $URL/api/setup)" 204
sleep 3
expect "without losing the drives" "$(field "$shared" name)" Kept
echo "RESULT: PASS"
