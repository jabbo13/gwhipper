#!/bin/sh
# Checks that both versions of whipper start. Needs no CD drive.
set -eu
echo "user: $(id)"
[ "$(id -u)" -ne 0 ]
for version in whipper-release whipper-dev; do
    echo "== $version"
    "$version" --version
    "$version" drive list --help >/dev/null
    "$version" mblookup --help >/dev/null
    # whipper looks for a drive even for "cd rip --help". Without one, this
    # exact message shows that its ripping code loaded and ran.
    if [ -z "$(ls /dev/sr* 2>/dev/null)" ]; then
        output=$("$version" cd rip --help 2>&1) || true
        case $output in
            *"No CD-DA drives found!"*) ;;
            *) echo "$output"; exit 1 ;;
        esac
    fi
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
