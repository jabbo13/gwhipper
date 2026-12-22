#!/bin/sh
# Checks that both versions of whipper start. Needs no CD drive.
set -eu
echo "user: $(id)"
[ "$(id -u)" -ne 0 ]
for version in whipper-release whipper-dev; do
    echo "== $version"
    "$version" --version
    "$version" cd rip --help >/dev/null
    "$version" offset find --help >/dev/null
    echo "commands load"
done
echo "== libraries"
for python in /usr/bin/python3 /opt/whipper-dev/bin/python; do
    "$python" -c 'import accuraterip, cdio, musicbrainzngs, mutagen, ruamel.yaml, whipper; print(whipper.__file__)'
done
echo "== tools"
for tool in cd-paranoia cdrdao flac sox eject; do command -v "$tool"; done
touch /output/.write-test && rm /output/.write-test
echo "All checks passed."
