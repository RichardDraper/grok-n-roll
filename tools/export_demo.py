#!/usr/bin/env python3
"""Build a network-free HTML file with only the interactive simulator."""
from pathlib import Path
import base64
import hashlib
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def csp_hash(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def generate():
    html = (ROOT / "web/index.html").read_text(encoding="utf8")
    style = (ROOT / "web/style.css").read_text(encoding="utf8")
    script, delim, _ = (ROOT / "web/app.js").read_text(encoding="utf8").partition(
        "// Only fixed installation selections")
    if not delim or re.search(r"fetch\(|XMLHttpRequest|navigator\.serial|WebSocket|localStorage|sessionStorage", script):
        raise ValueError("Review the simulator isolation boundary")
    script += "\ndocument.querySelector('[data-prompt=\"3\"]').click();\n"
    body = html[html.index("<header>"):html.index("<nav ")]
    body += '<main class="wrap">' + html[html.index('<section id="sim">'):].split("</section>", 1)[0]
    body += '</section></main><footer class="wrap">Independent project · Offline simulation only</footer>'
    if re.search(r"<(?:iframe|script|link|form)\b", body, re.I):
        raise ValueError("Unexpected interactive content")
    csp = (f"default-src 'none'; connect-src 'none'; script-src {csp_hash(script)}; "
           f"style-src {csp_hash(style)}; base-uri 'none'; form-action 'none'")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<title>Grok ’n’ Roll · Offline simulator</title>
<style>{style}</style>
</head><body>{body}
<script>{script}</script>
</body></html>
"""


if __name__ == "__main__":
    dest = ROOT / "GrokNRoll-Simulator.html"
    if "--check" in sys.argv:
        if dest.read_text(encoding="utf8") != generate():
            raise SystemExit("Regenerate the offline file with python3 tools/export_demo.py")
    else:
        dest.write_text(generate(), encoding="utf8")
