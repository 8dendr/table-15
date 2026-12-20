"use strict";
const $ = (id) => document.getElementById(id);
const paths = {
  scout:
    '<rect x="3" y="7" width="18" height="13" rx="5"/><path d="M12 7V3m-2 0h4M8.5 12v3m7-3v3M1 12v3m22-3v3" stroke-width="2.3"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/>',
  layers: "M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5",
  activity: "M2 12h5l3-9 4 18 3-9h5",
  cloud: "M7 18h11a4.5 4.5 0 1 0-.1-9 6 6 0 0 0-11.6-1A5 5 0 1 0 7 18Z",
  synced: "M7 19a5 5 0 0 1-1-10 6 6 0 0 1 12-1 5 5 0 0 1 1 10M9 15l3 3 6-7",
  down: "m6 9 6 6 6-6",
  desktop: '<rect x="2.5" y="3.5" width="19" height="13" rx="2"/><path d="M12 17v3m-4 0h8"/>',
  cube: "m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5",
  refresh: "M4 11a8 8 0 1 1 2 6M4 5v6h6",
  stop: '<rect x="3" y="3" width="18" height="18" rx="3" fill="currentColor"/>',
  chat: "M21 14a4 4 0 0 1-4 4H9l-6 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4zM8 9h8M8 13h5",
  record: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4" fill="currentColor"/>',
  arrow: "M4 12h16m-6-6 6 6-6 6",
  sort: "M4 6h13m-4-3 4 3-4 3M20 18H7l4-3m-4 3 4 3",
  back: "M4 9h10a6 6 0 0 1 0 12H9M9 4 4 9l5 5",
  send: "M12 20V4m-7 7 7-7 7 7",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12m0-12L6 18",
  pen: '<path d="m3 21 1-5L17 3q1-1 2 0l2 2q1 1 0 2L8 20zM14 6l4 4M4 16l4 4" fill="currentColor" fill-opacity=".22"/>',
  mic: '<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8"/>',
  camera: '<path d="M2 8h5l2-3h6l2 3h5v12H2z"/><circle cx="12" cy="13.5" r="3.3"/>',
  preference: "M12 21C10 18 2 14 2 8a5 5 0 0 1 10-1 5 5 0 0 1 10 1c0 6-8 10-10 13Z",
  alias: '<path d="M3 4h9l9 9-8 8-10-10z"/><circle cx="8" cy="9" r="1"/>',
  routine: "M5 4v16l14-8z",
  check: "m4 12 5 5L20 6",
  trash: "M4 6h16M9 6V3h6v3m3 0-1 15H7L6 6m4 5v6m4-6v6",
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
};
function icon(key) {
  const d = Object.hasOwn(paths, key) ? paths[key] : paths.layers;
  return (
    '<svg viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round">' +
    (d.startsWith("<") ? d : '<path d="' + d + '"/>') +
    "</svg>"
  );
}
document.querySelectorAll("[data-icon]").forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const cap = (value) =>
  String(value || "")
    .charAt(0)
    .toUpperCase() + String(value || "").slice(1);
const clock = (ts) =>
  new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const tile = (key, tone = "") => '<span class="tile ' + tone + '">' + icon(key) + "</span>";
function html(id, content) {
  if ($(id)._content !== content) {
    $(id).innerHTML = content;
    $(id)._content = content;
    return true;
  }
}
let state,
  page,
  requestId = 0,
  applied = 0,
  toastTimer,
  sheet,
  target,
  preview;
const dialog = $("dialog");
function notify(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 4000);
}
function navigate() {
  page = ["memory", "activity"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "overview";
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("selected", a.hash === "#" + page));
  $("overview").hidden = $("controls").hidden = $("mode").hidden = page !== "overview";
  $("title").textContent = { overview: "Robot workspace", memory: "Memory", activity: "Activity" }[
    page
  ];
  $("library").classList.toggle("full", page !== "overview");
  $("memoryPanel").hidden = page === "activity";
  $("metrics").hidden = page !== "activity";
  $("activityPanel").hidden = page === "memory";
  $("moreRuns").hidden = page !== "overview";
  $("historyTitle").textContent = page === "overview" ? "Recent activity" : "Team history";
  if (page !== "overview" && !$("cameraPanel").hidden) toggleCameras(false);
  if (state) render(state);
  window.scrollTo(0, 0);
}
function render(data) {
  state = data;
  const { sync, scene, recording, cards, counts, activity, suggestion } = data;
  const good = sync.state === "synced";
  $("cloud").dataset.state = sync.state;
  $("connection").textContent = {
    synced: "Supabase synced",
    local: "Local memory",
    error: "Sync error",
    offline: "Offline",
    pending: "Syncing…",
  }[sync.state];
  html(
    "syncInfo",
    "<b>" +
      esc(sync.workspace) +
      "</b> · " +
      esc(sync.node) +
      "<br>" +
      (sync.mode === "local"
        ? "Saved only on this computer."
        : sync.pending +
          " pending · " +
          (sync.last_sync ? "Last sync " + clock(sync.last_sync) : "Waiting for first sync") +
          "<br>" +
          esc(sync.error)),
  );
  $("cloud").querySelector("summary i").innerHTML = icon(good ? "synced" : "cloud");
  $("node").textContent = sync.node;
  window.drawTable($("scene"), scene);
  $("phase").textContent =
    ($("cameraPanel").hidden ? "" : "Simulation · ") +
    scene.action +
    (data.current?.steps.length > 1
      ? " · Step " + (data.current.completed + 1) + " of " + data.current.steps.length
      : "");
  $("phase").parentElement.className = "line " + (data.stopped ? "stopped" : data.busy ? "busy" : "");
  $("stop").disabled = data.stopped;
  $("reset").disabled = data.busy || !!recording;
  $("record").disabled = data.stopped || data.busy;
  $("record").hidden = !!recording;
  $("camera").hidden = !data.camera;
  const mic = data.microphone;
  $("micRow").hidden = !mic;
  if (mic) {
    const busy = mic.active || browserMic.active();
    $("inputMode").hidden = data.browser_active === undefined || busy;
    $("sendPhrase").hidden = !data.browser_active || !browserMic.active();
    $("sendPhrase").disabled = data.voice !== "Listening";
    $("inputMode").disabled = busy;
    $("micLabel").textContent = busy ? "Stop mic" : "Start mic";
    if (mic.active && !data.browser_active) $("level").value = Math.min(1, (data.mic_level || 0) * 5);
    $("level").hidden = !mic.active;
    $("micSwitch").setAttribute("aria-pressed", String(busy));
    $("micInfo").textContent = mic.active
      ? data.voice + " · " + mic.seconds + "s"
      : busy
        ? "Check microphone permission…"
        : "30 seconds · Speech sent to OpenAI";
    $("micSwitch").disabled = data.stopped;
  }
  $("voice").hidden =
    !data.voice || mic?.active || data.voice === "Mic off." || data.voice === "Time is up. Mic off.";
  $("voice").textContent = data.voice ? "Mic · " + data.voice : "";
  html(
    "inventory",
    Object.keys(scene.layout)
      .map((color) => {
        const p = scene.pens[color];
        const pos =
          scene.held === color
            ? "In gripper"
            : !p
              ? "Out of view"
              : p[0] === 200
                ? "Toolbox"
                : {
                    0: "Left slot",
                    60: "Middle slot",
                    120: "Right slot",
                    180: "Buffer",
                    240: "Output tray",
                  }[p[1]] || "Off tray";
        return (
          '<div class="pen"><i class="' +
          color +
          '">' +
          icon("pen") +
          "</i><div><b>" +
          cap(color) +
          " pen</b><small>" +
          pos +
          "</small></div></div>"
        );
      })
      .join(""),
  );
  $("examples").hidden = !!data.messages.length;
  const changed = html(
    "messages",
    data.messages
      .map(
        (m) =>
          '<div class="bubble ' +
          (m.role === "user" ? "user" : "") +
          '">' +
          (m.role === "user" ? "" : '<span class="bot">' + icon("scout") + "</span>") +
          "<div>" +
          esc(m.text) +
          "</div></div>",
      )
      .join(""),
  );
  if (changed) $("chatbody").scrollTop = $("chatbody").scrollHeight;
  $("recording").hidden = !recording;
  if (recording)
    html(
      "recording",
      "<span><b>" +
        esc(recording.name) +
        " · " +
        recording.steps.length +
        "/12</b><br>" +
        (recording.steps.map(esc).join(" → ") || "Waiting for first step") +
        '</span><button data-action="cancel">Cancel</button><button data-action="save" class="primary" ' +
        (!recording.steps.length || data.busy ? "disabled" : "") +
        ">Save</button>",
    );
  html(
    "suggestion",
    suggestion.length
      ? '<div class="item"><div><b>Save a repeated sequence?</b><small>' +
          esc(suggestion.join(" → ")) +
          '</small></div><button data-open="suggest">Name routine</button></div>'
      : "",
  );
  $("memoryCount").textContent = cards.length;
  const full = page !== "overview";
  $("moreCards").hidden = full || cards.length <= 3;
  html(
    "cards",
    cards
      .slice(0, full ? undefined : 3)
      .map(
        (c) =>
          '<div class="item">' +
          tile(c.kind, "warm") +
          "<div><b>" +
          esc(cap(c.name)) +
          "</b> · " +
          esc(c.value) +
          "<small>" +
          esc(cap(c.kind)) +
          " · " +
          esc(c.node) +
          (c.runs ? " · " + c.verified + "/" + c.runs + " verified" : "") +
          '</small></div><button data-use="' +
          esc(c.id) +
          '">' +
          icon("routine") +
          "Run</button>" +
          '<button class="bare" aria-label="Forget ' +
          esc(c.name) +
          '" data-forget="' +
          esc(c.id) +
          '">' +
          icon("trash") +
          "</button></div>",
      )
      .join("") ||
      '<div class="empty">' +
        tile("preference", "warm") +
        "<div><b>Teach Scout your first preference</b><small>Pair a pen with a task, give it a nickname or save a routine.</small></div></div>",
  );
  html(
    "metrics",
    [
      [counts.runs, "Simulations"],
      [counts.verified, "Verified"],
      [counts.runs - counts.verified, "Paused or interrupted"],
    ]
      .map(([n, s]) => '<div class="panel metric"><b>' + n + "</b><small>" + s + "</small></div>")
      .join(""),
  );
  html(
    "runs",
    activity
      .slice(0, full ? 100 : 3)
      .map((e) => {
        const p = e.payload,
          sim = e.kind === "simulation",
          ok = p.status === "verified";
        const title =
          sim && Array.isArray(p.steps)
            ? cap(p.steps.join(" → "))
            : (e.kind === "forget" ? "Forgot " : "Learned ") + String(p.name || "");
        return (
          '<div class="item">' +
          (sim
            ? tile(ok ? "check" : "activity", ok ? "green" : "bad")
            : tile(e.kind === "forget" ? "trash" : "layers")) +
          "<div><b>" +
          esc(title) +
          "</b><small>" +
          esc(sim ? "Simulation · " + p.status : cap(p.kind)) +
          " · " +
          esc(e.node) +
          '</small></div><span class="time">' +
          (full ? new Date(e.ts * 1000).toLocaleDateString() + " · " : "") +
          clock(e.ts) +
          "</span></div>"
        );
      })
      .join("") ||
      '<div class="empty">' +
        tile("clock") +
        "<div><b>No activity yet</b><small>Completed requests and memory changes will appear here.</small></div></div>",
  );
}
async function update(action, text = "") {
  const id = ++requestId;
  try {
    const res = await fetch(
      action ? "/api/control" : "/api/state",
      action
        ? {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Scout": "1" },
            body: JSON.stringify({ action, text }),
          }
        : {},
    );
    const data = await res.json();
    if (!res.ok) throw Error(data.error || "Request failed.");
    if (id > applied) {
      applied = id;
      render(data);
      $("connectionError").hidden = true;
    }
    return true;
  } catch (e) {
    if (!action) $("connectionError").hidden = false;
    else if (dialog.open) {
      $("modalError").hidden = false;
      $("modalError").textContent = e.message;
    } else notify(e.message);
    return false;
  }
}
async function poll() {
  await update();
  setTimeout(poll, document.hidden ? 4000 : state?.busy || state?.microphone?.active ? 220 : 1000);
}
const field = (title, placeholder) =>
  "<label>" +
  title +
  '<input name="name" placeholder="' +
  placeholder +
  '" maxlength="64" required></label>';
function openForm(kind, item) {
  sheet = kind;
  target = item;
  $("modalError").hidden = true;
  $("dialogTitle").textContent = {
    teach: "Teach Scout",
    record: "Record a routine",
    forget: "Forget memory?",
    suggest: "Save as a routine",
  }[kind];
  $("confirm").textContent = {
    teach: "Save memory",
    record: "Start recording",
    forget: "Forget",
    suggest: "Save routine",
  }[kind];
  const box = $("fields");
  if (kind === "teach") {
    box.innerHTML =
      "<p>Choose what Scout should remember. Anyone with this shared workspace can use it.</p>" +
      '<label>Memory type<select name="type"><option value="preference">Task preference</option><option value="alias">Pen nickname</option><option value="favorite">Favorite pen</option><option value="routine">Routine</option></select></label>' +
      '<div id="subject"></div><label id="colorField">Pen<select name="color"><option>red</option><option>blue</option><option>black</option></select></label>';
    const type = box.querySelector("select");
    type.onchange = () => {
      $("subject").innerHTML = {
        preference: field("Task", "marking homework"),
        alias: field("Nickname", "ocean"),
        favorite: "",
        routine:
          field("Routine name", "morning setup") +
          '<label>Steps, separated by commas<input name="steps" placeholder="arrange, get blue, return" required maxlength="380"></label>',
      }[type.value];
      $("colorField").hidden = type.value === "routine";
    };
    type.onchange();
  }
  if (kind === "forget")
    box.innerHTML =
      "<p>Remove “" +
      esc(item.name) +
      "” for everyone in this workspace? Event history will remain.</p>";
  if (kind === "record")
    box.innerHTML =
      "<p>Demonstrate up to 12 steps on the simulator. Only verified commands are recorded.</p>" +
      field("Routine name", "morning setup");
  if (kind === "suggest")
    box.innerHTML =
      "<p>You've repeated this sequence twice.</p><b>" +
      item.map(esc).join(" → ") +
      "</b>" +
      field("Routine name", "desk reset");
  dialog.showModal();
}

let feedEpoch = 0,
  nextFrame,
  selectedCamera = "",
  staleFrame;
function clearFrame(message) {
  clearTimeout(staleFrame);
  if (preview) URL.revokeObjectURL(preview);
  preview = null;
  $("frame").hidden = true;
  $("frame").removeAttribute("src");
  $("waiting").hidden = false;
  $("waiting").textContent = message;
}
function toggleCameras(show) {
  $("scene").hidden = show;
  $("cameraPanel").hidden = !show;
  $("camera").innerHTML = icon(show ? "cube" : "camera") + (show ? "Show table" : "RUA cameras");
  clearTimeout(nextFrame);
  clearFrame("Looking for cameras…");
  $("frameTime").textContent = "Checking assigned robot…";
  const epoch = ++feedEpoch;
  if (state) render(state);
  if (show && !document.hidden) fetchFrame(epoch);
}
async function cameraRequest(path, payload) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Scout": "1" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(11000),
  });
  if (!res.ok) throw Error((await res.json()).error || "Camera unavailable");
  return res;
}
async function fetchFrame(epoch) {
  if (epoch !== feedEpoch || document.hidden) return;
  let delay = 5500;
  try {
    const { names } = await (await cameraRequest("/api/cameras", {})).json();
    if (epoch !== feedEpoch) return;
    const source = $("source");
    if (!selectedCamera) {
      const overhead = names.filter((n) => /overhead/i.test(n));
      if (overhead.length === 1) selectedCamera = overhead[0];
    }
    const chosen = selectedCamera;
    const available = names.includes(chosen);
    const options =
      (available ? "" : '<option value="">Select source</option>') +
      names.map((n) => '<option value="' + esc(n) + '">' + esc(n) + "</option>").join("");
    html("source", options);
    source.value = available ? chosen : "";
    source.hidden = !names.length;
    if (!available) {
      clearFrame(
        chosen
          ? chosen + " is offline."
          : names.length
            ? "Select the camera to preview."
            : "Waiting for the overhead or RealSense camera to appear on RUA Cloud.",
      );
      $("frameTime").textContent = "Watching for non-wrist sources · Retrying automatically";
      return;
    }
    const blob = await (await cameraRequest("/api/camera", { name: chosen })).blob();
    if (epoch !== feedEpoch) return;
    const url = URL.createObjectURL(blob);
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
    } catch {
      URL.revokeObjectURL(url);
      throw Error("Unreadable camera image.");
    }
    if (epoch !== feedEpoch) {
      URL.revokeObjectURL(url);
      return;
    }
    clearFrame("");
    preview = url;
    $("frame").src = url;
    $("frame").alt = chosen + " · Read-only RUA snapshot";
    $("frame").hidden = false;
    $("waiting").hidden = true;
    $("frameTime").textContent =
      "Snapshot received " + new Date().toLocaleTimeString() + " · Inventory below is simulated";
    delay = 2400;
    staleFrame = setTimeout(() => {
      if (epoch === feedEpoch) {
        clearFrame("Waiting for a fresh frame…");
        $("frameTime").textContent = "Preview paused · No fresh image";
      }
    }, 5500);
  } catch (e) {
    if (epoch === feedEpoch) {
      clearFrame(e.message);
      $("frameTime").textContent = "No fresh image · Retrying automatically";
    }
  } finally {
    if (epoch === feedEpoch && !document.hidden)
      nextFrame = setTimeout(() => fetchFrame(epoch), delay);
  }
}
$("source").onchange = () => {
  selectedCamera = $("source").value;
  toggleCameras(true);
};
document.addEventListener("visibilitychange", () => {
  if (!$("cameraPanel").hidden) toggleCameras(true);
});
$("sendPhrase").onclick = () => {
  $("sendPhrase").disabled = true;
  browserMic.submit();
};
$("micSwitch").onclick = async () => {
  if (!state?.microphone) return;
  $("micSwitch").disabled = true;
  try {
    if (browserMic.active() || state.microphone.active) {
      browserMic.stop();
      await update("mic-stop");
    } else if (!$("inputMode").hidden && $("inputMode").value === "browser") {
      await browserMic.start(notify);
      await update();
    } else {
      await update("mic-start");
    }
  } finally {
    $("micSwitch").disabled = !!state.stopped;
  }
};
dialog.onclose = () => {
  $("fields").replaceChildren();
};
$("modalForm").onsubmit = async (event) => {
  event.preventDefault();

  const { type, name, color, steps } = Object.fromEntries(new FormData(event.target));
  let action = "teach",
    message = "";
  if (sheet === "forget") {
    action = "forget";
    message = target.id;
  }
  if (sheet === "record") {
    action = "record";
    message = name;
  }
  if (sheet === "suggest") message = "Teach " + name + ": " + target.join(", ");
  if (sheet === "teach")
    message = {
      preference: "I use " + color + " for " + name,
      alias: "Call " + color + " " + name,
      favorite: "My favorite pen is " + color,
      routine: "Teach " + name + ": " + steps,
    }[type];
  if (!["forget", "record"].includes(sheet) && name && !/^[a-z][a-z0-9 -]*$/i.test(name)) {
    $("modalError").hidden = false;
    $("modalError").textContent = "Use English words, numbers, spaces or hyphens.";
    return;
  }
  $("confirm").disabled = true;
  const done = await update(action, message);
  $("confirm").disabled = false;
  if (done) {
    dialog.close();
    if (sheet === "record" && page !== "overview") location.hash = "overview";
  }
};
$("compose").onsubmit = async (event) => {
  event.preventDefault();
  const input = $("text"),
    text = input.value;
  input.value = "";
  input.focus();
  if (!(await update("say", text)) && !input.value) input.value = text;
};
document.addEventListener("click", async (e) => {
  if (!$("cloud").contains(e.target)) $("cloud").open = false;
  const button = e.target.closest("button");
  if (!button || !state) return;
  const d = button.dataset;
  if (d.action === "stop") browserMic.stop();
  if (d.action) await update(d.action);
  if (d.say) await update("say", d.say);
  if (d.use && (await update("use", d.use))) {
    if (page !== "overview") location.hash = "overview";
    else window.scrollTo(0, 0);
  }
  if (d.forget)
    openForm(
      "forget",
      state.cards.find((c) => c.id === d.forget),
    );
  if (d.open) openForm(d.open, state.suggestion);
  if (button.id === "camera") toggleCameras($("cameraPanel").hidden);
  if ("close" in d) dialog.close();
});
window.addEventListener("hashchange", navigate);
navigate();
poll();
