# Releasing ExoRad 2

The full guide is `docs/source/contributing/releasing.rst`, also rendered at
<https://exorad2-public.readthedocs.io/> under Releasing. This page is the short
version.

## In short

- **The version** comes from the git tags (`setuptools-scm`), so there is nothing
  to bump by hand. Every commit on `develop` is `X.Y.(Z+1).devN`.
- **The changelog** is built from fragments in `changelog.d/`. When a piece of
  work is done, run `nox -s changelog-fragment` and describe it.
- **A release** is cut from a clean, up-to-date `develop`:

  ```console
  nox -s release
  ```

  It asks for major, minor or patch and a short release name (or take it from
  `--title "..."`). Then it folds the changelog fragments into `CHANGELOG.md`
  under `## [X.Y.Z] - <name>`, updates `CITATION.cff`, commits
  (`docs: release X.Y.Z — <name>`), fast-forwards `master` and pushes the
  `vX.Y.Z` tag.

- The tag starts `.github/workflows/release.yml`, which builds the package,
  publishes it on TestPyPI, verifies the install, publishes it on PyPI, makes
  the GitHub Release and mirrors the tag, the release and the wheels into
  `ExoRad2-public`. `sync-to-public.yml` mirrors the `master` code on every
  push.

## One-time setup

- Add a **PyPI trusted publisher** to the `exorad` project on both
  <https://pypi.org> and <https://test.pypi.org>, with owner `ExObsSim`, repo
  `ExoRad2.0`, workflow `release.yml` and the environment left **blank**. GitHub
  environments are not available for private repositories on the free plan,
  and OIDC works without them.
- Add the `PUBLIC_REPO_TOKEN` repository secret (fine-grained PAT with
  `contents: write` on `ExObsSim/ExoRad2-public`).
- Make sure the release author can fast-forward `master` (branch protection).
