# List each drive in the Docker configuration

Each drive is listed under `devices` in the Docker configuration. A new drive
must be added there, and gwhipper must be restarted after a drive is added or
plugged back in.

We considered giving the container access to any optical drive instead (a Docker
rule for type 11 devices, plus a read-only view of the host's `/dev`), so that
drives could be plugged in at any time. We tested it with simulated drives and
dropped it:

- `/dev/net/tun` could be opened too, because Docker's built-in rules allow it.
  gwhipper's user was still refused when it tried to create a network interface.
- Covering the host's `/dev/net` folder blocked it, but might stop the container
  starting on a machine without that folder.
- whipper only finds drives under `/dev`, so it would have needed adapting.
