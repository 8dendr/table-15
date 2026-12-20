"use strict";

// The browser has no API credentials. A random ID scopes audio to one short local session.
window.browserMic = (() => {
  let live;
  const meter = document.getElementById("level");
  async function post(action, id = "", data = "") {
    const res = await fetch("/api/microphone", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Scout": "1" },
      body: JSON.stringify({ action, id, data }),
      signal: AbortSignal.timeout(6000),
    });
    if (!res.ok) throw Error((await res.json()).error || "Microphone session ended.");
    return res.json();
  }
  function close(session) {
    clearTimeout(session.timeout);
    if (live === session) {
      live = null;
      meter.hidden = true;
    }
    if (session.node) session.node.port.onmessage = null;
    session.stream?.getTracks().forEach((track) => track.stop());
    if (session.ctx?.state !== "closed") session.ctx?.close().catch(() => {});
    if (session.id) post("stop", session.id).catch(() => {});
    session.queue = [];
  }
  async function send(session) {
    if (session.busy) return;
    session.busy = true;
    try {
      while (session === live && session.queue.length) {
        const next = session.queue.shift();
        if (next === "submit") {
          try {
            await post("submit", session.id);
          } catch (e) {
            session.report(e.message);
          }
          continue;
        }
        const pcm = btoa(String.fromCharCode(...new Uint8Array(next)));
        await post("feed", session.id, pcm);
      }
    } catch (e) {
      if (session === live) {
        close(session);
        session.report(e.message);
      }
    } finally {
      session.busy = false;
    }
  }
  async function start(report) {
    if (live) return;
    const session = { queue: [], report };
    live = session;
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
        throw Error("Open this local URL in Chrome or Safari to use the browser mic.");
      }
      session.ctx = new AudioContext({ sampleRate: 24000 });
      if (session.ctx.sampleRate !== 24000) throw Error("Use the Mac mic for this browser.");
      const ready = session.ctx.resume();
      session.stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
        video: false,
      });
      if (live !== session) return close(session);
      session.timeout = setTimeout(() => close(session), 30000);
      await ready;
      await session.ctx.audioWorklet.addModule("/pcm.js");
      const source = session.ctx.createMediaStreamSource(session.stream);
      session.node = new AudioWorkletNode(session.ctx, "scout-pcm", { numberOfOutputs: 0 });
      if (live !== session) return close(session);
      session.id = (await post("start")).id;
      if (live !== session) return close(session);
      meter.hidden = false;
      session.node.port.onmessage = ({ data }) => {
        if (live !== session) return;
        meter.value = Math.min(1, data.peak * 5);
        if (session.queue.length >= 5) {
          close(session);
          return report("Audio interrupted. Start a fresh request.");
        }
        session.queue.push(data.buffer);
        send(session);
      };
      source.connect(session.node);
    } catch (e) {
      close(session);
      report(
        e.name === "NotAllowedError"
          ? "Allow microphone access for this page or open it in Chrome."
          : e.message,
      );
    }
  }
  function submit() {
    if (!live?.id || live.queue.includes("submit")) return;
    live.queue.push("submit");
    send(live);
  }
  function stop() {
    if (live) close(live);
  }
  window.addEventListener("pagehide", stop);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
  });
  return { start, stop, submit, active: () => !!live };
})();
