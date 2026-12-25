# Security and trust boundaries

**Experimental alpha.** Use the [offline simulator](START_HERE.md) first. No independent audit, guarantee of security or production assurance is implied. Use non-sensitive test data and accounts with minimal privileges. Keep this away from locks, payments, heaters, mains circuits, vehicles and safety-critical systems.

## Decide what to trust

| Component | What it does | What the operator controls |
| --- | --- | --- |
| Standalone simulator | One local HTML file. The content policy blocks connections and allows only the included script and style by hash. No credentials, USB or device access. | Open a trusted copy in a current browser. A modified file can change its own policy. |
| Local workbench | Binds to 127.0.0.1 on a random port. Checks Host, Origin and a session token for control requests. Uploads require a one-use confirmation. The browser sends device settings over Web Serial. | Use a private computer without untrusted extensions or users. Review the code and toolchain. Never expose or proxy the server. Stop it with Ctrl+C. |
| USB and Wi-Fi | Session-only settings by default. Wi-Fi driver persistence disabled. The host checks a matching device greeting. | USB settings travel in clear text. A greeting cannot establish device identity. Use trusted firmware, board, port, cable and computer. Anyone with access to a running console may submit questions. |
| Internet | Board checks the supplied CA and uses HTTPS without redirects. Public NTP sets time. One bounded question at a time. | Verify the hostname independently. The helper trusts the local OS roots unless a CA is supplied. Use a trusted network and reliable time. Keep Core Debug Level at None. |
| Direct | The board holds the trigger URL and key. It sends text, a request ID and optional device labels. Local limit of 200 attempts per rolling hour per client since boot. | The key can trigger the routine. Rebooting resets local accounting. Shared provider quotas and charges still apply. HTTP 200 confirms receipt only. |
| Relay | Separate tokens and fixed device assignments, rate limits, repeat detection, scoped callbacks and device revocation. Jobs survive restart. | Operate a private device route behind a maintained HTTPS proxy. Expose only the scoped callback route. Secure the host, SQLite files, backups, service config and operator access. |
| Bot | Replies are displayed as text. A callback bearer token permits one accepted reply for its job during the ten-minute window. | A token holder could submit false text. Prompts cannot enforce permissions. Never convert text to shell commands, code, actuator commands or authorisations. |

## Credentials and retention

- Never paste secrets into a Bot, issue, screenshot, terminal command, log or source file. Keep device, routine and signing credentials separate. Review the destination against the trigger panel before entering anything. Leave tool approvals enabled. Bots under one account can share a computer and files. Isolate sensitive accounts.
- The Bot service can retain questions, replies, IDs and callback credentials in its history. The relay sees message content. Device tokens and reply tokens are stored as digests in SQLite. Routine keys remain readable to the service in the private configuration. Jobs expire after ten minutes. Quota metadata can remain for an hour and backups may last longer. See [relay operations](extras/relay/README.md).
- Do not rely on memory erasure. Values can survive in RAM copies, swap, crash reports, serial capture or previous storage. Closing a terminal can leave the device operational. Remove power after testing.
- Default builds decline persistent settings. The `--save` option requires a custom IDF setup configured for encrypted NVS, secure boot and flash encryption with runtime secure boot and release-mode flash encryption enabled. The checks rely on correct IDF and partition provisioning. They cannot attest the board. Verify encryption independently. This project provisions no eFuses or hardware keys.
- On a supported protected device, saved settings auto-connect after a five-second override window. A RAM session leaves older saved profiles intact. While connected, `/forget` clears both stored profiles and restarts. If old Wi-Fi no longer works, start a trusted RAM session with working Wi-Fi first. Confirm the erase message. Logical deletion cannot guarantee physical erasure. Revoke credentials if erasure is uncertain.
- [Signed USB packages](docs/UPDATES.md) add application-level verification on explicitly prepared builds. Standard development flashing can replace firmware. Protect physical access, the initial image and signing key. Verify recovery and rollback behaviour independently.

## If a device or secret is lost

Pause the routine and review Bot history. Revoke the affected relay identity and rotate exposed webhook keys and Wi-Fi credentials. Recreate the trigger if necessary. Stopping the relay alone leaves jobs on disk. Review queued work before restarting, and remember that in-flight work may finish. For a compromised signing key, stop distribution and use a separately trusted recovery path to replace the embedded trust key.

## Reporting

Use private vulnerability reporting on the repository when enabled, or the private channel that supplied the archive. Share version, affected component, impact and a minimal synthetic example. If no private channel exists, request one without disclosing details publicly.

[Validation and exclusions](docs/VALIDATION.md) · [Grok Bot computer access](https://docs.grok.com/grok-bot/computer-and-apps) · [Espressif security overview](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/security/security.html)
