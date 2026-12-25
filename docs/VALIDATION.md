# Release checks • 0.2.0-alpha.1

Prepared 25 December 2026. This record covers the supplied source, including the standalone offline demo. It records development checks by the project author. No independent assessment or certification has been carried out.

## Results

| Check | Result | Scope |
| --- | --- | --- |
| Python | 30 tests passed, none skipped in the full environment | 1 board-profile check, 13 desktop and distribution tests, 13 relay tests and 3 local installer tests |
| C++ | 4 host suites passed | Client state machine, driver events, stock storage disabled and simulated secure storage gates |
| Memory and undefined behaviour | Passed on those host suites with AddressSanitizer and UndefinedBehaviorSanitizer | Leak detection disabled because this runner does not support it. Microcontroller memory behaviour remains untested. |
| Firmware | Six sketches compiled for ESP32 and ESP32-S3 | Arduino CLI 1.3.1, Arduino-ESP32 3.3.13. Development builds only. No firmware binaries in the ZIP. |
| Signed update tooling | Verified DeskButton packages for both targets with disposable development keys | Tests also reject changed content, mismatched application, wrong signer and truncated packages. All verification here was on the host. |
| Standalone HTML | Passed Chromium checks at 375 and 1320 pixels with browser networking off | Amber, cool white, off and late-reply recovery. Only the local file request was observed. |
| Browser workbench | Passed local tests | Simulated USB, rejected wrong greeting, split startup message, cancellation before upload, local control checks and layouts |
| TLS and serial | Passed local handshake and simulated port checks | Python 3.13 loopback HTTPS with a test certificate, both supplied and automatically selected roots. Synthetic serial settings only. |
| Relay | Passed local Uvicorn exchange and storage tests | Simulated webhook and callback, quotas, ownership, revocation, duplicate suppression, expiry and restart |
| Python packages | No published vulnerability reported by pip-audit 2.10.1 for the 10 pinned runtime packages at the time of review | Includes optional USB and relay packages. Advisory coverage excludes the firmware, Arduino libraries, developer tools, browser, OS and deployment stack. |
| Secret checks | No real credential identified | Project checks plus detect-secrets 1.5.0. Four heuristic hits reviewed individually. Two HTML integrity hashes, the permitted plugin characters and a dummy USB fixture. |
| Python static checks | Bandit 1.9.4 reported zero high, zero medium and 15 low-severity warnings after review | Runtime and build tooling, excluding test files. Remaining warnings cover subprocess imports and calls to local tools. No shell command strings are evaluated. |

## Review changes

- Restricted the setup helper to unambiguous HTTPS destinations and a single public certificate. Added checks that reject extra certificate data before network use. Added confirmation before the Python console requests deletion of saved profiles.
- Replaced construction of two SQL statements from fixed fragments with complete statements and bound values. Kept the existing device scope and permission checks.
- Restricted local tool resolution to executables outside the source tree reached by absolute paths. Kept shell execution disabled. A compromised toolchain, user account or PATH is still a risk. Run only reviewed code under an unprivileged account.
- Added wrong-signer, archive, credential-marker, artwork and offline-browser regression checks. Tightened the release filter for local credentials, SQLite side files and build output.

## Reproduce

Use [the contributor guide](../CONTRIBUTING.md) for prerequisites and builds. After inspection, run `python3 tools/check.py`, `python3 tools/demo.py`, `python3 tools/try_direct.py`, `python3 tools/source_check.py` and `python3 tools/export_demo.py --check`. Use `python3 web/browser_smoke.py` with Playwright and Chromium installed. Review skips before claiming a full pass.

For a separate review environment with trusted scanners already installed, the following commands run from the repository root. The advisory query can send package names and versions to a public advisory service. Run the other checks locally on a clean extraction. Inspect findings privately.

```sh
pip-audit --require-hashes --disable-pip -r tools/requirements.txt -r extras/relay/requirements.txt
detect-secrets scan --all-files --exclude-files '(__pycache__|.pyc$|.png$|^\.git/)'
bandit -r tools web extras/relay -x web/test_installer.py,extras/relay/test_relay.py,extras/relay/test_server.py,web/browser_smoke.py
```

## Still to validate before live use

1. Bench-test the exact board and pinout with Offline, then USB setup on a trusted network. Verify credentials are handled as intended on the actual firmware and partition scheme.
2. Use an isolated, low-privilege account and one harmless question. Check the trigger, permissions, actual callback destination, retention and costs. No live Grok account or smart-home service was used in this review.
3. Test update acceptance, power loss, boot, rollback and recovery on spare hardware. Obtain an independent security review before using sensitive data or exposing any service.
4. Validate the deployed proxy, TLS renewal, service manager, backup handling, dependency advisories and GitHub workflow on the real target. Re-run checks after any change. Public releases and social posts remain the owner's decision.
