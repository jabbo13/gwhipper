# Security

## Report a problem

**Please don't open a public issue for a security problem.** Use GitHub's private form instead:
[Report a vulnerability](https://github.com/jabbo13/gwhipper/security/advisories/new). Only the maintainer
can read it.

Tell us what someone could do, how to repeat it, and your version of gwhipper
(`docker exec gwhipper gwhipper --version`). Please only test on your own installation, and leave out
passwords, setup codes and alert addresses.

The maintainer isn't a developer and does this in their free time, with help from Claude, an AI model.
There's no promised response time and no reward, but security problems come first. When a problem is fixed,
the release notes say so, and name you if you like.

## Versions that get fixes

Only the newest release. gwhipper is in beta, so please [update](README.md#update) before you report
something.

## What gwhipper protects against

gwhipper is made for a home network, not for the open internet. The [threat model](THREAT-MODEL.md) lists
what it protects against and what it doesn't. A problem in whipper itself, or in another program that
gwhipper uses, is best reported to the people who make it. Tell us as well if gwhipper makes it worse.

No person has audited gwhipper's security. [The README](README.md#security) says what was checked, and how.
