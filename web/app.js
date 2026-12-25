// SPDX-License-Identifier: MIT
"use strict";
const $ = id => document.getElementById(id);
const all = selector => Array.from(document.querySelectorAll(selector));
const set = (id, text) => { $(id).textContent = text; };
const value = id => $(id).value;
const utf8 = new TextEncoder();
// This stand-alone simulator never calls the server or a remote model.
const scenes = {
  warm:["Set the desk lamp to warm amber at 40%.", "Sample lamp · amber at 40%"],
  cool:["Set the desk lamp to cool white at 90%.", "Sample lamp · cool white at 90%"],
  off:["Switch the desk lamp off.", "Sample lamp · off"]
};
let lampScene = "off", requestedScene = null;
function paintLamp(scene) {
  lampScene = scene;
  $("lamp").dataset.scene = scene;
  set("watt", {warm:"Amber 40%",cool:"White 90%",off:"Off"}[scene]);
}
function applyScene() {
  if (requestedScene) paintLamp(requestedScene);
}
const samples = [
  ["Is there enough wind to go foiling?", "14 knots forecast. Your target is 12."],
  ["Give me one surprising fact about the ocean in a sentence.", "An octopus has three hearts."],
  ["Plant sensor reads 24%. My threshold is 30%.", "The soil is 6 points below your threshold."],
  scenes.warm
];
let simTimers = [], simId = "", lateReply = "";
function lamps(sent, waiting, reply) {
  for (const [id, state] of Object.entries({sent, wait:waiting, reply}))
    $(id).classList.toggle("on", state);
}
function trace(code, message) {
  const row = document.createElement("li");
  const prefix = document.createElement("span");
  prefix.textContent = code;
  row.append(prefix, message);
  $("activity").append(row);
  if ($("activity").children.length > 4) $("activity").firstChild.remove();
}
function display(state, message, note, indicator) {
  set("simState", state);
  set("screen", message);
  $("screen").classList.toggle("compact", message.length > 35);
  set("caption", note);
  set("indicator", indicator);
}
function idle() {
  simTimers.forEach(clearTimeout);
  simTimers = [];
  $("fire").disabled = false;
  $("stopSim").disabled = true;
  $("stopSim").hidden = Boolean(lateReply);
  $("resumeSim").hidden = !lateReply;
  for (const el of all("#question, #route, [data-prompt]")) el.disabled = false;
  $("scene").disabled = false;
  $("scenario").disabled = value("route") === "Offline";
}
function resetSim() {
  lateReply = "";
  idle();
  const route = value("route");
  $("scenario").querySelector('[value="timeout"]').disabled = route !== "TwoWay";
  if (route === "Offline" || (route === "Direct" && value("scenario") === "timeout"))
    $("scenario").value = "ok";
  set("aboutRoute", {
    Direct:"The board receives an acknowledgement. Open Grok Bot chat to see the answer.",
    TwoWay:"A relay accepts the message. The board checks for a reply and shows it on the display.",
    Offline:"The board echoes the exact message over USB. No Wi-Fi or Bot required."
  }[route]);
  set("simRoute", {TwoWay:"TWO WAY", Direct:"DIRECT", Offline:"OFFLINE"}[route]);
  display("READY", "Press to send", route === "Direct" ? "Look for receipt confirmation." : "The reply will appear here.", "System idle");
  const cursor = document.createElement("span");
  cursor.className = "cursor";
  $("screen").append(cursor);
  lamps(false, false, false);
  $("activity").replaceChildren();
  trace("00", "Simulator ready");
}
function later(ms, callback) { simTimers.push(setTimeout(callback, ms)); }
function runSim() {
  const q = value("question").trim(), route = value("route"), result = value("scenario");
  if (!q || utf8.encode(q).length > 1024 || q.includes("\0")) {
    display("CHECK INPUT", "Edit your message", "Use 1 to 1,024 bytes of text.", "Not sent");
    return;
  }
  const answer = samples.find(pair => pair[0] === q)?.[1] || "Echo: " + q;
  requestedScene = route !== "Offline" && q === samples[3][0] ? value("scene") : null;
  lateReply = "";
  $("resumeSim").hidden = true;
  $("stopSim").hidden = false;
  for (const el of all("#question, #route, #scenario, #scene, #fire, [data-prompt]")) el.disabled = true;
  simId = crypto.getRandomValues(new Uint32Array(1))[0].toString(16).padStart(8, "0");
  $("activity").replaceChildren();
  trace("01", route === "Offline" ? "Local echo started" : "POST · sample job " + simId);
  lamps(true, false, false);
  display("SENDING", "Message sent", "Simulated request " + simId, "Transmitting");
  later(500, () => {
    if (result === "fail") {
      lamps(false,false,false);
      trace("02", "Connection lost · no automatic resend");
      display("FAILED", "No connection", "Check chat before trying again.", "Network error");
      return idle();
    }
    if (route === "Direct") {
      trace("02", "200 · received by routine");
      trace("03", "Mock chat · " + answer);
      applyScene();
      display("ACCEPTED", "Check Bot chat", "200 confirms receipt only.", "No device reply");
      return idle();
    }
    lamps(true, true, false);
    trace("02", route === "Offline" ? "Waiting for local echo" : "202 · relay accepted");
    display("WAITING", "Waiting…", "Job " + simId, "Checking status");
    if (route === "TwoWay") lateReply = answer;
    $("stopSim").disabled = false;
    if (route === "TwoWay") later(600, () => trace("03", "GET · 202 pending"));
    later(route === "Offline" ? 1000 : 1800, () => {
      if (result === "timeout") {
        trace("04", "Simulated timeout · polling stopped");
        lamps(true,false,false);
        display("TIMED OUT", "Still pending", "A late reply may arrive at the relay.", "Polling stopped");
      } else {
        lateReply = "";
        trace("04", route === "Offline" ? "Local echo received" : "GET · 200 reply received");
        lamps(true,false,true);
        applyScene();
        display("REPLIED", route === "Offline" ? "Echo: " + q : answer, "Sample result • " + simId, "Complete");
      }
      idle();
    });
  });
}
$("fire").onclick = runSim;
$("stopSim").onclick = () => {
  idle(); lamps(true,false,false);
  trace("—", "Stopped local polling");
  display("CANCELLED", "Wait cancelled", "The remote job could still finish.", "Polling stopped");
};
$("resumeSim").onclick = () => {
  if (!lateReply) return;
  trace("05", "GET · 200 late reply for " + simId);
  lamps(true,false,true);
  applyScene();
  display("REPLIED", lateReply, "Resumed • " + simId, "No repeat POST");
  lateReply = "";
  idle();
};
all("[data-prompt]").forEach(el => el.onclick = () => {
  if (el.dataset.prompt === "3") {
    $("route").value = "TwoWay";
    $("scenario").value = "ok";
  }
  $("question").value = samples[el.dataset.prompt][0];
  $("question").oninput();
  resetSim();
});
$("question").oninput = () => {
  all("[data-prompt]").forEach(el =>
    el.setAttribute("aria-pressed", String(value("question") === samples[el.dataset.prompt][0])));
  const lamp = value("question") === samples[3][0];
  $("bulbControls").hidden = $("lamp").hidden = !lamp;
  $("vents").hidden = lamp;
  if (lamp) paintLamp(lampScene);
};
$("scene").onchange = () => {
  samples[3] = scenes[value("scene")];
  $("question").value = samples[3][0];
  resetSim();
};
$("route").onchange = $("scenario").onchange = resetSim;
$("reset").onclick = () => {
  $("route").value = "TwoWay";
  $("scenario").value = "ok";
  $("scene").value = "warm";
  samples[3] = scenes.warm;
  paintLamp("off");
  idle();
  all("[data-prompt]")[0].click();
};
resetSim();

// Only fixed installation selections cross the loopback boundary.
const local = location.protocol === "http:" && location.hostname === "127.0.0.1"
  && /^[a-f0-9]{64}$/.test(document.querySelector('meta[name="workbench"]').content);

function show(page) {
  all("main section").forEach(el => el.hidden = el.id !== page);
  all("[data-page]").forEach(el => el.setAttribute("aria-pressed", String(el.dataset.page === page)));
  if (page === "install" && !working) check();
  if (page !== "usb") clearSettings();
  window.scrollTo(0, 0);
}
all("[data-page]").forEach(el => el.onclick = () => show(el.dataset.page));

function confirmAction(title, detail, label) {
  const dialog = $("confirmBox");
  set("dialogTitle", title);
  set("detail", detail);
  set("approve", label);
  return new Promise(resolve => {
    dialog.onclose = () => resolve(dialog.returnValue === "yes");
    $("approve").onclick = () => dialog.close("yes");
    $("decline").onclick = () => dialog.close("no");
    dialog.returnValue = "";
    dialog.showModal();
    $("decline").focus();
  });
}

const examples = {
  Offline: ["Offline", "Serial echo over USB. No wiring, credentials or account."],
  Direct: ["Direct", "Type a question. The answer appears in your Grok Bot chat."],
  TwoWay: ["TwoWay", "Display a reply over USB using your own HTTPS relay."],
  DeskButton: ["Direct", "Press a wired button to request an ocean fact in chat. Check docs/HARDWARE.md first."],
  StatusPanel: ["TwoWay", "A wired button requests a space fact via your relay. Optional OLED. Check docs/HARDWARE.md."],
  Workshop: ["Workshop", "Read a dial with the button and LED. Check docs/HARDWARE.md before connecting peripherals."]
};
let working = false, hasCLI = false, session = null;
async function api(action, args = {}) {
  if (!local) throw new Error("Run python3 web/installer.py and open its printed URL.");
  const response = await fetch("/api/" + action, {
    method:"POST", credentials:"omit", mode:"same-origin", redirect:"error",
    headers:{"Content-Type":"application/json", "X-Local-Session":document.querySelector('meta[name="workbench"]').content},
    body:JSON.stringify(args)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Local session unavailable. Restart the installer.");
  return data;
}
function lock(active) {
  working = active;
  for (const id of ["board", "sketch", "port", "scan", "refresh"]) $(id).disabled = active;
  $("build").disabled = active || !hasCLI;
  $("upload").disabled = active || !hasCLI || !value("port") || Boolean(session);
  $("connect").disabled = active || !local || !navigator.serial || Boolean(session);
}
async function check() {
  lock(true); hasCLI = false;
  $("port").replaceChildren(new Option("Choose a port", ""));
  try {
    const data = await api("status");
    hasCLI = data.cli;
    set("tools", "Arduino CLI " + (hasCLI ? "found" : "missing") + " · pyserial " + (data.serial ? "found" : "missing"));
    for (const item of data.ports) $("port").add(new Option(item, item));
    set("installStatus", session ? "Disconnect the USB console before uploading." :
      !hasCLI ? "Install Arduino CLI and the ESP32 core first." :
      !data.serial ? "Build only available. Install pyserial for uploads." :
      !data.ports.length ? "No ports detected. Connect your board and rescan." :
      "Select your port. Verify that it belongs to the correct board.");
  } catch (error) {
    set("installStatus", error.message);
  } finally { lock(false); }
}
async function install(upload) {
  if (working || (upload && session)) return;
  const args = {board:value("board"), sketch:value("sketch")};
  lock(true);
  try {
    if (upload) {
      args.port = value("port");
      const {confirmation} = await api("prepare", args);
      if (!await confirmAction("Replace firmware?", args.sketch + " on " +
          $("board").selectedOptions[0].text + " at " + args.port +
          ". This replaces existing firmware and may affect stored data. Verify the board and port before proceeding.",
          "Build and upload")) {
        set("installStatus", "Cancelled. No upload started.");
        return;
      }
      args.confirmation = confirmation;
    }
    set("installStatus", upload ? "Building and uploading… Keep the board connected." : "Building locally… This can take several minutes.");
    await api(upload ? "upload" : "build", args);
    set("installStatus", args.sketch + (upload ? " uploaded. Open the USB console." : " built successfully. Nothing was uploaded."));
    if (upload) { $("mode").value = args.sketch; changeMode(); }
  } catch (error) {
    set("installStatus", error.message + (upload ? " Check the device before retrying." : ""));
  } finally { lock(false); }
}
$("board").onchange = $("port").onchange = () => lock(false);
$("sketch").onchange = () => set("description", examples[value("sketch")][1]);
$("sketch").onchange();
$("scan").onclick = $("refresh").onclick = check;
$("build").onclick = () => install(false);
$("upload").onclick = () => install(true);
$("openUsb").onclick = () => show("usb");

// Provisioning and console traffic stay in this tab and the user's selected USB device.
function clearSettings() {
  for (const id of ["ssid","password","endpoint","token","ca"]) $(id).value = "";
}
function changeMode() {
  clearSettings();
  const [mode, hint] = examples[value("mode")];
  const live = mode === "Direct" || mode === "TwoWay";
  set("modeHint", hint);
  $("setupStatus").hidden = true;
  $("config").hidden = !live;
  $("startup").value = "once";
  $("startup").onchange();
  set("targetLabel", mode === "Direct" ? "Routine HTTPS URL" : "Relay HTTPS origin");
  set("keyLabel", mode === "Direct" ? "Routine key" : "Device token");
  set("consoleHint", mode === "Workshop" ? "Read-only. Press the board’s external button for a reading." :
    mode === "TwoWay" ? "Use /cancel to stop polling, or /resume followed by a 32-digit hex job ID to resume." :
    mode === "Direct" ? "A 200 response acknowledges receipt. Look in Bot chat for the result." :
    "Try typing Hello to run a local echo.");
}
$("startup").onchange = () => {
  $("fields").hidden = value("startup") === "open";
  $("saveHint").hidden = value("startup") !== "save";
  if ($("fields").hidden) clearSettings();
};
$("mode").onchange = changeMode;
changeMode();

class SetupError extends Error {}
function frame(mode, save, name, password, url, token, pem) {
  if (!["Direct", "TwoWay"].includes(mode)) throw new SetupError("Select a live sketch.");
  let target;
  try { target = new URL(url); } catch { throw new SetupError("Enter a valid HTTPS address."); }
  if (!/^https:\/\/[A-Za-z0-9.-]+(?::[1-9][0-9]{0,4})?(?:\/[^\s]*)?$/.test(url)
      || /[^\x21-\x7e]|[#@\\]/.test(url) || !target.hostname || target.username || target.password)
    throw new SetupError("Use the exact HTTPS endpoint without username, fragment or spaces.");
  if (mode === "TwoWay") {
    if (!/^https:\/\/[A-Za-z0-9.-]+(?::\d+)?\/?$/.test(url))
      throw new SetupError("Use just the HTTPS origin of the relay.");
    url = target.origin;
  }
  if (!/^[\x21-\x7e]+$/.test(token)) throw new SetupError("Use the key without the Bearer prefix.");
  if (!/^-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+\r?\n-----END CERTIFICATE-----\s*$/.test(pem))
    throw new SetupError("Select a single public CA certificate in PEM format.");
  const parts = [utf8.encode("BL" + (save ? "2" : "1") + (mode === "Direct" ? "D" : "R"))];
  for (const [label, text, max] of [["Wi-Fi name",name,32],["Wi-Fi password",password,64],
       ["Endpoint",url,1024],["Key",token,512],["Certificate",pem,4096]]) {
    const data = utf8.encode(text);
    if (!data.length || data.length > max || data.includes(0))
      throw new SetupError(label + " must contain 1 to " + max + " bytes without NUL.");
    parts.push(Uint8Array.of(data.length >> 8, data.length & 255), data);
  }
  const bytes = new Uint8Array(parts.reduce((n, a) => n + a.length, 0));
  let offset = 0;
  for (const data of parts) { bytes.set(data, offset); offset += data.length; }
  return {bytes, host:target.host};
}

function log(text) {
  const area = $("log");
  area.textContent = (area.textContent + text.replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f]/g, "") + "\n").slice(-12000);
  area.scrollTop = area.scrollHeight;
}
function updateUSB() {
  const ready = session?.ready;
  const writable = ready && session.mode !== "Workshop";
  for (const id of ["mode", "startup", "ssid", "password", "token", "ca", "endpoint"])
    $(id).disabled = Boolean(session);
  set("connected", ready ? "Connected" : session ? "Connecting" : "Disconnected");
  $("disconnect").disabled = !session || session.closing;
  $("line").disabled = $("send").disabled = !writable;
  lock(working);
}
async function closeUSB(current, reason) {
  if (!current || current.closing) return;
  current.closing = true;
  clearTimeout(current.timer);
  current.data?.fill(0);
  updateUSB();
  try { await current.reader?.cancel(); } catch {}
  try { current.reader?.releaseLock(); } catch {}
  try { await current.port?.close(); } catch {}
  if (session !== current) return;
  session = null;
  $("line").value = "";
  clearSettings();
  set("usbStatus", reason);
  updateUSB();
}
function supervise(current, ms) {
  clearTimeout(current.timer);
  current.timer = setTimeout(() => closeUSB(current,
    "Board timed out. Check the sketch, credentials and network. Reset and try again."), ms);
}
async function write(current, bytes) {
  if (current !== session || current.closing || !current.port.writable)
    throw new SetupError("USB port unavailable.");
  const writer = current.port.writable.getWriter();
  try { await writer.write(bytes); } finally { writer.releaseLock(); }
}
function online(current) {
  clearTimeout(current.timer);
  current.ready = true;
  set("usbStatus", "Connected at 115200 baud. Only send non-sensitive messages.");
  updateUSB();
}
async function receiveLine(current, line) {
  if (current.closing || current !== session) return;
  if (current.ready) {
    log(line);
    if (line === "Saved sessions erased. Restarting.")
      await closeUSB(current, "Saved sessions erased. Reconnect after restart.");
    else if (/^BotLink\/1 (Direct|TwoWay) (READY|SAVED)$/.test(line))
      await closeUSB(current, "Board restarted. Reconnect to resume.");
    return;
  }
  // Never print board output during setup. Only complete, exact greetings are valid.
  const greeting = /^BotLink\/1 (Direct|TwoWay) (READY|SAVED)$/.exec(line);
  if (greeting && greeting[1] !== current.mode)
    throw new SetupError("Wrong sketch. Select the matching example and reconnect.");
  if (/Storage unavailable|Storage failed/.test(line))
    throw new SetupError("Cannot save settings. Choose session-only mode and reset the board.");
  if (/Bad USB|Wi-Fi failed|Clock sync failed/.test(line))
    throw new SetupError("Setup failed. Check storage support, Wi-Fi and clock access. Reset to try again.");
  if (greeting && greeting[2] === "SAVED") {
    if (current.openSaved) {
      current.awaitOK = true;
      set("usbStatus", "Using the board’s saved configuration…");
      supervise(current, 60000);
    } else if (!current.interrupted && !current.awaitOK) {
      current.interrupted = true;
      await write(current, utf8.encode("!"));
    }
  } else if (greeting && (!current.awaitOK || current.openSaved)) {
    if (current.openSaved || !current.data)
      throw new SetupError("No saved settings detected. Connect with session settings first.");
    current.awaitOK = true;
    set("usbStatus", "Sending settings over USB. Waiting for Wi-Fi and clock sync…");
    supervise(current, 60000);
    try { await write(current, current.data); } finally { current.data.fill(0); current.data = null; }
  } else if (line === "BotLink/1 OK" && current.awaitOK) {
    online(current);
  }
}
async function pump(current) {
  const decoder = new TextDecoder("utf-8", {ignoreBOM:true});
  let line = "", over = false;
  while (!current.closing && current === session) {
    const chunk = await current.reader.read();
    if (chunk.done) break;
    for (const ch of decoder.decode(chunk.value, {stream:true})) {
      if (ch === "\n") {
        if (!over) await receiveLine(current, line.replace(/\r$/, ""));
        line = ""; over = false;
      } else if (line.length < 2300) line += ch;
      else over = true;  // Discard an entire oversized line including any READY suffix.
    }
  }
}
async function connect() {
  if (session || working || !local || !navigator.serial) return;
  const mode = examples[value("mode")][0];
  const live = mode === "Direct" || mode === "TwoWay";
  const openSaved = value("startup") === "open";
  const save = value("startup") === "save";
  const current = {mode, openSaved};
  try {
    $("setupStatus").hidden = true;
    $("connect").disabled = true;
    if (live && !openSaved) {
      const file = $("ca").files[0];
      if (!file || file.size > 4096) throw new SetupError("Choose a public root CA PEM up to 4,096 bytes.");
      const packet = frame(mode, save, value("ssid"), value("password"), value("endpoint"),
                           value("token"), await file.text());
      current.data = packet.bytes;
      const confirmed = await confirmAction("Confirm " + mode + " setup",
        "Check the destination host: " + packet.host + ". Choose only your trusted board. " +
        (save ? "The board will try to save these settings to encrypted storage." :
          "These settings are for this session only. Existing saved settings may return after restart."),
        "Choose port");
      if (!confirmed) { current.data.fill(0); return; }
    }
    current.port = await navigator.serial.requestPort();
    clearSettings();
    session = current;
    updateUSB();
    set("log", "");
    set("usbStatus", "Waiting for board greeting. Press RESET if needed.");
    await current.port.open({baudRate:115200, bufferSize:8192});
    current.reader = current.port.readable.getReader();
    if (live) supervise(current, 25000);
    else online(current);
    await pump(current);
    await closeUSB(current, "USB connection closed.");
  } catch (error) {
    const text = error instanceof SetupError ? error.message :
      error.name === "NotFoundError" ? "No port selected." : "USB unavailable. Check the cable, permissions and serial port.";
    current.data?.fill(0);
    set("setupStatus", text);
    $("setupStatus").hidden = false;
    if (session === current) await closeUSB(current, text);
    else set("usbStatus", text);
  } finally { updateUSB(); }
}
async function sendLine() {
  const text = value("line"), current = session;
  if (!current?.ready || current.mode === "Workshop" || !text.length) return;
  if (utf8.encode(text).length > 1024 || /[\0\r\n]/.test(text)) return log("Use one line of up to 1,024 bytes.");
  if (text === "/forget" && !await confirmAction("Erase saved settings?",
      "The board will erase its stored configuration and restart.", "Erase settings")) return;
  if (text.startsWith("/resume") && text !== "/resume" && !/^\/resume [0-9a-f]{32}$/.test(text))
    return log("Use /resume followed by a space and 32 lowercase hex digits.");
  $("line").value = "";
  try {
    await write(current, utf8.encode(text + "\n"));
    if (text === "/forget") set("usbStatus", "Check the monitor for confirmation. Reconnect if the board restarts.");
  } catch { await closeUSB(current, "USB write failed. Check the board before retrying."); }
}
$("connect").onclick = connect;
$("disconnect").onclick = () => closeUSB(session, "Disconnected. Unplug the board to power down.");
$("line").onkeydown = e => { if (e.key === "Enter" && !e.isComposing) sendLine(); };
$("send").onclick = sendLine;
$("clear").onclick = () => set("log", "");
window.addEventListener("pagehide", () => { clearSettings(); closeUSB(session, "Disconnected."); });
if (!local || !navigator.serial)
  set("browser", "Open the installer URL in desktop Chrome or Edge for Web Serial. Alternatively use tools/connect.py in the project README.");
updateUSB();
