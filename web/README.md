# Grok ’n’ Roll workbench

Run this from the project root with Python 3.10 or newer.

```sh
python3 web/installer.py
```

Open the **exact local URL** printed in the terminal. Keep the terminal open until you finish. Use Ctrl+C to stop the server. On Windows, substitute `py -3` for `python3`.

## 1. Try a virtual device

Choose **Wi-Fi bulb**, select **Sunset** and press the orange button. The on-screen bulb glows amber at 40%. Switch to Reading and press again, or select Switch off. This is a simulation with scripted replies. It never scans your network, contacts a real bulb or calls Grok.

- **TwoWay** simulates a relay returning text. Choose Late reply and use Check again to retrieve the result without sending another message.
- **Direct** shows a receipt on the device and a sample answer in Activity.
- **Offline** echoes your input. Custom messages use a local echo.

You can also open `web/index.html` directly for the simulator alone. The installer and USB controls require the local server.

## 2. Build or upload

1. Read the [project guide](../README.md) and [security notes](../SECURITY.md). Use a trusted, unmodified source tree, a trusted local toolchain and an ordinary user account.
2. Install Arduino CLI and the Espressif ESP32 core using [CONTRIBUTING.md](../CONTRIBUTING.md). The reference core is 3.3.13. Put `arduino-cli` on PATH or set `ARDUINO_CLI` to the absolute path of a trusted CLI executable before starting the server.
3. To list ports, install pyserial using `python3 -m pip install --require-hashes -r tools/requirements.txt` in your activated virtual environment. Restart the server in that environment. The workbench offers no dependency downloads.
4. Choose **Installer**, your board and **Offline**. Choose **Build only** first. The CLI checks the selected source and discards the temporary output. It may keep its normal toolchain cache outside the project. A failed build displays a concise message. Use the CLI commands from CONTRIBUTING.md to see detailed diagnostics.
5. Check the [wiring guide](../docs/HARDWARE.md) before using DeskButton, StatusPanel or Workshop. The generic targets are ESP32 and ESP32-S3, with an extra USB CDC on boot option on S3. Select the correct board manually. A port name does not identify the chip.
6. To replace existing firmware, back up your board, disconnect serial monitors and select its port. Choose **Review upload**, inspect the board, port and sketch, then **Build and upload**. This builds again, checks the port and flashes the board. Keep it connected. Closing the browser does not cancel a started upload. No automatic retries.

## 3. Connect over USB

Use a desktop browser with Web Serial support, such as Chrome or Edge. Open **USB console**, select the installed example, choose your trusted USB device and press RESET if needed. Start with Offline and type `Hello`. Workshop is a read-only hardware monitor.

| Example | What you need |
| --- | --- |
| Direct, DeskButton | Your routine’s HTTPS webhook URL and raw key from the [Direct instructions](../README.md) |
| TwoWay, StatusPanel | The bare HTTPS origin of your [relay](../extras/relay/README.md) and its device token |

For live use, add your protected Wi-Fi credentials and a single trusted public root CA certificate in PEM format, up to 4,096 bytes. Check the destination host before selecting a port. The browser checks the file shape. The device validates the TLS connection. If you do not know the correct root or your browser lacks Web Serial, use `tools/connect.py` with Python 3.13+ as described in the project guide.

- Session-only settings are the default. The browser sends a configuration only after a complete, matching serial greeting. This detects the mode, without authenticating the board. Enter credentials only on a trusted, private computer. Decline password saving. Settings travel as clear text over USB.
- Saving requires an already provisioned compatible build with secure boot, release-mode flash encryption and encrypted NVS. Ordinary development boards should stay in session mode. This installer never provisions keys or changes eFuses. To reuse saved settings, choose the saved option and reset the board. Session-only mode leaves older saved credentials intact.
- Use `/capabilities` to see the device features, `/cancel` to stop polling or `/resume ID` to check a retained relay job without another trigger. `/forget` requests erasure of saved sessions after confirmation. Verify the result in the monitor. Disconnect, clear the monitor and unplug the board when finished.

## Local boundaries and tests

This is a single-user development tool. Keep it on loopback. Do not proxy, publish or share the local server. Only fixed UI assets and control routes are available. The installer accepts preselected targets and enumerated ports, with a separate one-use upload confirmation. The UI sends device credentials directly over Web Serial. It does not send them to the Python service, log them, or write them to browser storage. Host software and extensions are outside this protection.

Run `python3 -B -m unittest discover -s web -v` for the local HTTP and build-selection tests. With Python Playwright and Chromium already installed, run `python3 -B web/browser_smoke.py` for interactive checks. Set `CHROMIUM` to a local Chromium executable if needed. The tests simulate USB and replace build and upload commands with mocks. They do not verify live hardware.
