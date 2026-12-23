# Contributing to gwhipper

Thank you for helping. You don't have to write code: a clear bug report is just as useful.

Please know how this project works first. **Claude, an AI model, wrote gwhipper, and the maintainer isn't
a developer.** They decide what gwhipper does, try it on real drives and approve every change, with
Claude's help. Answers can take a while, and reviews from people who do know the code are very welcome.

## Report a problem

[Open an issue](https://github.com/jabbo13/gwhipper/issues/new/choose) and choose "Something doesn't
work". The form asks for what's needed. Leave out passwords, setup codes and alert addresses.

- **Accessibility problems count as bugs.** Nobody has tested gwhipper by hand with a screen reader, so
  your experience matters a lot.
- **Security problems** don't belong in an issue. See [SECURITY.md](SECURITY.md).
- **Problems with whipper itself**, such as how it reads a disc, are best reported to
  [the whipper team](https://github.com/whipper-team/whipper/issues), but only if they also happen when you
  use whipper without gwhipper. The whipper team doesn't make or support gwhipper. If you aren't sure, ask
  here first.

## Suggest an idea

Open an issue and choose "Idea". Describe what you're trying to do, not only the button you'd like. A few
things are decided:

- gwhipper isn't a library manager. It never changes, moves or overwrites music you already have.
- It uses whipper to rip, and whipper's and MusicBrainz's own words ([glossary](GLOSSARY.md)).
- It's for everyone, not for one person's drives, folders or way of working.
- It runs without special privileges or access to Docker.

## Change the code or the documentation

1. For anything bigger than a small fix, open an issue first, so that your work isn't wasted.
2. Make your change on a branch of your own copy (a *fork*).
3. Follow [Development](README.md#development) in the README to run gwhipper and its checks. You don't need
   a CD drive.
4. Open a pull request against `main`. The same checks run on GitHub, and they must pass.

Good to know:

- Add a test for what you change. If you change a screen, check it with a keyboard, at phone size and in
  both themes. The tests check accessibility, too.
- [Agreed behavior](docs/specs), [decisions](docs/adr) and [the design](DESIGN.md) are written down. If your
  change makes one of them wrong, change it as well.
- New dependencies need a license that fits GPL-3.0-or-later.
- Using AI is fine. Say so, and make sure that you understand and have tried what you send.

By sending a change, you agree that it's licensed like the rest of gwhipper, under GPL-3.0-or-later.

## Be kind

Be patient and respectful, and assume that others mean well. The maintainer may remove comments, or block
people, that make this an unpleasant place.
