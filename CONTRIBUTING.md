# Contributing to Grok ’n’ Roll

Start with a small change and a repeatable test. Good first contributions include a board profile with a manufacturer pinout, a new local sensor driver, clearer setup messages and an accessible simulator example. Preserve a hardware-free route.

## Run the checks

From the project root with Python 3.10+, run the following in a clean, unprivileged environment. The first four need only Python. The full test runner uses a C++11 compiler, temporary files and loopback sockets. Signed-package tests need the OpenSSL CLI.

```sh
python3 tools/source_check.py
python3 tools/export_demo.py --check
python3 tools/demo.py
python3 tools/try_direct.py
python3 tools/check.py
```

For all relay tests use Linux with CPython 3.11+. The following setup downloads only the version-locked packages and checks hashes. Check the output for skips.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r tools/requirements.txt -r extras/relay/requirements.txt
.venv/bin/python -m pip check
.venv/bin/python tools/check.py
```

With Python Playwright and Chromium available, `python3 web/browser_smoke.py` tests the standalone demo with networking disabled and the local installer with mock USB. Set `CHROMIUM` to a trusted browser executable if required. After simulator edits run `python3 tools/export_demo.py`, inspect the generated diff and repeat the browser checks.

## Build all six examples for both targets

With [Arduino CLI](https://arduino.github.io/arduino-cli/) installed, the first two commands download the reference core and tools. The loop compiles without flashing. Use Bash.

```sh
index=https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core update-index --additional-urls "$index"
arduino-cli core install esp32:esp32@3.3.13 --additional-urls "$index"
for board in esp32 esp32s3; do
  for sketch in examples/*; do
    arduino-cli compile --fqbn "esp32:esp32:$board" --library . "$sketch" || exit 1
  done
done
```

## Where to change things

| Area | Files | Behaviour to preserve |
| --- | --- | --- |
| Job state and wire format | [Client](src/BotLink.cpp), [interface](src/BotLink.h) | One job, bounded UTF-8, fresh ID, no silent repeat of a POST. Resume uses GET. |
| ESP32 and USB | [HTTPS](src/BotLinkESP32.cpp), [USB session](src/botlink/UsbSession.h), [helper](tools/connect.py) | TLS verification, explicit destination, matching greeting and session-only default |
| Plugins and boards | [Drivers](src/botlink/plugins/), [profiles](profiles/boards.json), [gallery](docs/HARDWARE.md) | Declare capabilities after initialisation. Keep outputs local and treat replies as display data. |
| Reply relay | [Service and tests](extras/relay/) | Device and owner scope, single-use callbacks, expiry, restart behaviour and quotas |
| Browser | [Workbench](web/), [exporter](tools/export_demo.py) | No credentials to the local server. No network or USB in the standalone demo. |

## Before opening a pull request

- Work on a branch from a reviewed commit. Use synthetic data. Keep private config, identifiers, logs, signing keys, database files and device backups out of Git.
- Explain what changed, the test environment, results and what was simulated. For hardware, name the exact board, pinout, core version and any untested steps. Add a regression test for each fix.
- Retain the [MIT licence](LICENSE) and attribution. Contribute code you can license on those terms. Use [private reporting](SECURITY.md) for security concerns.
- The [workflow](.github/workflows/check.yml) runs tests, firmware builds and a Python advisory check. Review dependency updates, including transitive packages, hashes, the Arduino core, external tools and action revisions. Run `python3 tools/release.py` only from a reviewed clean local commit. It makes a new local ZIP and prints the checksum. It never publishes.
