# Release procedure (hardened fork)

This fork is not published to npm (`package.json` has `"private": true`), and it has no remote one-line installers. A release is a reviewed git tag that users clone.

1. Review the complete diff. Run the checks in TESTING.md and complete the live Resolve checklist before claiming live compatibility.
2. Keep `package.json`, `package-lock.json`, `pyproject.toml`, `bridge/operations.py:AGENT_VERSION` and `agent/lua/rpc.lua:VERSION` synchronized. `tests/test_setup.py` enforces this.
3. If dependencies change, regenerate the locks with the commands at the top of `requirements.lock` / `requirements-ffmpeg.lock`, review the version diff, and rerun the tests.
4. Turn the top **Unreleased** section in RELEASE_NOTES.md into the release.
5. Review `git diff --check` and `git status`. Exclude tokens, installed runtimes, generated media, dependency folders and client configuration backups.
6. Commit, push without force, and create an annotated tag.

To merge upstream changes, review them against docs/HARDENING.md. Upstream code that reintroduces remote installers, unpinned dependencies, global client configuration, or new generated Lua shapes must be adapted, not taken as is.
