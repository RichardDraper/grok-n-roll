# Prepare Grok ’n’ Roll for GitHub

## Copy this with the ZIP

> Inspect the attached archive and read GROK.md, GROK_HANDOVER.md and SECURITY.md. Prepare a local grok-n-roll repository for review. Inspect the scripts before running the offline checks in a clean, isolated workspace without credentials. Show me the file list, test results, remaining risks, proposed GitHub destination and the draft tweet. Don't access devices or accounts, install packages, send webhooks, upload, publish or post anything. Wait for my approval.

## 1. Check the source

- Review archive paths and sizes before extraction. Require one `GrokNRoll/` root, ordinary files and directories, unique relative paths, no traversal or links. Extract into a fresh directory. Never merge it into another checkout.
- Use the directory containing `README.md` and `library.properties` as the repository root. Keep hidden `.github/` and `.gitignore` files. Use the name **Grok ’n’ Roll**, slug **grok-n-roll**, library **GrokNRoll**, version **0.2.0-alpha.1**. Retain both copyright notices.
- Suggested description — “Arduino framework for Grok Bot routines on ESP32, with an offline simulator, plug-in drivers and an optional reply relay.”
- Inspect the scripts, workflow, source and deployment examples. Check for private URLs, tokens, personal metadata, build products, archives, private keys, credentials and database files. Include only the public artwork, code, offline HTML, tests and documentation. Keep all infrastructure and account settings external.
- Use a disposable workspace. Keep the Bot's normal home directory, cloud credentials, GitHub sessions and personal files out of the test environment. If you have only a text interface, return a review and the local commands.

## 2. Verify without hardware

Run from the extracted root after inspection. No dependency downloads are needed for the first four commands. The full test suite needs a C++11 compiler, OpenSSL CLI and the optional locked Python environment. Record missing dependencies or skipped checks.

```sh
python3 tools/source_check.py
python3 tools/export_demo.py --check
python3 tools/demo.py
python3 tools/try_direct.py
python3 tools/check.py
```

Check the virtual bulb as described in [START_HERE.md](START_HERE.md). If installed, use `python3 web/browser_smoke.py`. Compile the twelve [board and sketch combinations](CONTRIBUTING.md) only with a trusted installed toolchain. Never add `--live`, flash a board or start a public service. Follow [the validation record](docs/VALIDATION.md) when reporting results. Dependency advisory refreshes and new installations are separate network operations.

## 3. Prepare a local candidate and stop

1. Work in a fresh directory without an inherited Git repository, hooks, remotes or user-specific author details. Use `git init -b main`. Preview with `git add --dry-run .`. Stage only the files you reviewed. Check `git diff --cached --check`, `git diff --cached --stat`, `git ls-files` and the full staged diff privately. Run the source check again. Do not use fake identities for a public commit.
2. Propose the owner's **personal** GitHub account, named repository, branch `main`, intended visibility and an alpha prerelease. Leave the account unresolved if unknown. Include the workflow permissions, tests, skipped steps, risks and the [draft post](docs/TWEET.md). The proposed URL is a placeholder until verified.
3. **Stop here.** The supplied ZIP is private. No external write is authorised by this document. Obtain the owner's explicit destination, visibility and scope of approval, including permission for Actions runs and release assets, before proceeding. A social post is a separate decision.

## 4. Only after explicit permission

Use an authorised GitHub integration or the owner's existing GitHub CLI session. Use the normal sign-in flow if needed. Never request a token in chat. Confirm the signed-in identity, exact owner, approved commit author and visibility. Check for a name collision and stop on any existing repository or tag. Never overwrite history.

- For the confirmed destination, set `url` in `library.properties` to the final repository URL. Replace `[REPO_URL]` in the draft only for a public repository. If the owner prefers a clean public tree, review any proposed removal of handover or launch material with them first. Rerun checks and review the staged changes.
- Commit the reviewed tree on `main` with the approved author. Create only a new, empty repository under the confirmed owner using the approved visibility. Verify the remote before pushing `main`. No force push, no deployment and no repository secrets. Confirm README links and artwork render.
- Review all workflow results for the exact remote commit. Request or enable private vulnerability reporting, secret scanning, push protection and branch review if available and authorised. Do not bypass a failing check.
- With release permission and a clean checkout of that same commit, run `python3 tools/release.py`. Record its commit, ZIP path and SHA-256. Verify that the archive extracts and the tests still pass. Upload the generated ZIP as a **prerelease** asset for `v0.2.0-alpha.1` targeting the exact tested commit. Include checksum and limitations. GitHub's autogenerated source archive can use a different root folder.
- Verify the release asset, tag, visibility and CI. Return links, checksum, open issues and the final draft tweet. Keep the tweet unsent unless separately instructed.
