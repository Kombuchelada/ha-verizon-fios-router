# Releasing

Pushing a `v<version>` tag runs the [Release workflow](../.github/workflows/release.yml). It:

1. Checks that the tag is `v` + `version` from `custom_components/fios_router/manifest.json`,
   and that `CHANGELOG.md` has a section with notes for that version
   (`scripts/release_notes.py`).
2. Runs the [tests](../.github/workflows/tests.yml) on the pinned and the oldest supported
   Home Assistant release.
3. Builds `fios_router.zip` from `custom_components/fios_router/`, with the integration's files
   at the zip's root.
4. Creates the GitHub release, titled `v<version>`, with the zip attached. The notes are the
   version's `CHANGELOG.md` section, install steps and the zip's SHA-256. This publish job is
   the only one that can write to the repo, and it runs only for a pushed tag.

HACS offers the new version as soon as the release is up.

## Cutting a release

1. In a pull request:
   - In `custom_components/fios_router/manifest.json`, set `version` to the new version.
   - In `CHANGELOG.md`, rename `## [Unreleased]` to `## [<version>] - <date>` (date in
     `YYYY-MM-DD`), start a new empty `## [Unreleased]` above it, and update the compare links
     at the bottom. Write each entry on one line: GitHub shows every newline in release notes
     as a line break.
2. The pull request runs the Release workflow as a dry run, because it changes `CHANGELOG.md`
   and `manifest.json`. It checks the changelog, runs the tests and builds the zip, which it
   keeps as the run's artifact. The run summary shows the release notes it would publish.
   The publish job is skipped, so nothing is published. To dry-run any branch by hand: **Actions > Release > Run workflow**
   (or `gh workflow run release.yml --ref <branch>`).
3. Merge to `main`, then tag that commit and push the tag:

   ```sh
   git switch main && git pull
   git tag v0.2.0
   git push origin v0.2.0
   ```

Agents never push a tag unless the user asks them to: the tag is what publishes.

If the workflow fails before the publish job's "Publish the GitHub release" step, nothing has
been published: fix the problem, then move the tag (`git push --delete origin v0.2.0`,
`git tag -f v0.2.0`, `git push origin v0.2.0`).

To check a version by hand before tagging, from the repo root:

```sh
python3 scripts/release_notes.py --tag v0.2.0
```

It prints the notes the release would get, or says why the tag doesn't match `manifest.json` or
which changelog section is missing, and exits 1.

## HACS installs from the source, not the zip

`hacs.json` doesn't set `zip_release`, so HACS downloads the tag's source archive and installs
`custom_components/fios_router/` from it. Switching would gain nothing (that is already one
download) and would break installing 0.1.0: HACS reads `hacs.json` at the newest release's tag
and applies it to every version it offers, so once a release turned `zip_release` on, choosing
0.1.0 under **Redownload** would look for a `fios_router.zip` that the 0.1.0 release doesn't
have. The zip on each release is for manual installs.
