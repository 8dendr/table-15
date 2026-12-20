"""On-device XREAL Air 2 Pro captions and optional external display overlay."""

import argparse
import json
import math
import queue
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont

import numpy as np
from recognize import BLOCK, RATE, recognizer

MIC = "XREAL Air 2 Pro"


def input_index(devices):
    for index, device in enumerate(devices):
        if device["name"] == MIC and device["max_input_channels"] >= 1:
            return index
    raise RuntimeError("XREAL mic unavailable. Reconnect the glasses and relaunch.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Display a brief sample caption without microphone access",
    )
    args = parser.parse_args()
    htext = hstatus = hfont = hwidth = None
    bg = "#10151d"
    fg = "#f1f5fb"
    accent = "#6df1c0"
    grey = "#abbccf"
    app = tk.Tk()
    app.title("Live captions   •   XREAL Air 2 Pro")
    app.configure(bg=bg)
    app.geometry("708x458+90+86")
    app.minsize(560, 350)
    app.option_add("*Font", ("Helvetica Neue", 15))
    app.columnconfigure(0, weight=1)
    app.rowconfigure(1, weight=1)

    def label(parent, text, size=14, col=fg, **kwargs):
        return tk.Label(
            parent, text=text, bg=bg, fg=col, font=("Helvetica Neue", size), **kwargs
        )

    bar = tk.Frame(app, bg=bg)
    bar.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 12))
    status = label(bar, "●   STARTING", 13, accent)
    status.pack(side="left")
    label(bar, "XREAL Air 2 Pro", 15, grey).pack(side="left", padx=16)
    meter = tk.Canvas(bar, width=100, height=18, bg=bg, bd=0, highlightthickness=0)
    meter.pack(side="right")
    bars = [
        meter.create_rectangle(i * 7, 3, i * 7 + 4, 15, fill="#324352", width=0)
        for i in range(14)
    ]
    display = tk.Text(
        app,
        wrap="word",
        state="disabled",
        highlightthickness=0,
        border=0,
        relief="flat",
        bg="#161e29",
        fg=fg,
        selectbackground="#29537a",
        selectforeground=fg,
        padx=18,
        pady=12,
        font=("Helvetica Neue", 22),
        spacing1=4,
        spacing2=4,
        spacing3=6,
        undo=False,
        exportselection=False,
    )
    display.grid(row=1, column=0, sticky="nsew", padx=20)
    display.tag_configure("live", foreground=accent)
    display.tag_configure("quiet", foreground=grey)
    note = label(
        app,
        "On-device transcription    •    Nothing saved automatically",
        13,
        grey,
        anchor="w",
    )
    note.grid(row=2, column=0, sticky="ew", padx=24, pady=(9, 5))
    bottom = tk.Frame(app, bg=bg)
    bottom.grid(row=3, column=0, sticky="ew", padx=20, pady=(3, 16))
    hud = None

    def glasses():
        nonlocal hud, htext, hstatus, hfont, hwidth
        script = """ObjC.import("AppKit");let a=$.NSScreen.screens;let s=[];for(let i=0;i<a.count;i++){let b=a.objectAtIndex(i);s.push([b.localizedName.js,b.frame]);}JSON.stringify(s)"""
        try:
            screens = json.loads(
                subprocess.check_output(
                    ["osascript", "-l", "JavaScript", "-e", script], timeout=3
                )
            )
            screen = next(b for n, b in screens if "air 2 pro" in n.lower())
            w = int(screen["size"]["width"])
            h = int(screen["size"]["height"])
            x = int(screen["origin"]["x"])
            y = int(screens[0][1]["size"]["height"] - screen["origin"]["y"] - h)
            hud = tk.Toplevel(app)
            hud.configure(bg="black")
            hud.overrideredirect(True)
            hud.geometry(f"{w}x{h}+{x}+{y}")
            hwidth = int(w * 0.75)
            hfont = tkfont.Font(
                family="Helvetica Neue", size=max(24, int(h * 0.043)), weight="bold"
            )
            htext = tk.Label(
                hud, bg="black", fg="white", justify="center", font=hfont, anchor="s"
            )
            htext.place(relx=0.5, rely=0.82, anchor="s", width=hwidth + 30)
            hstatus = tk.Label(
                hud,
                bg="black",
                fg=accent,
                font=("Helvetica Neue", max(17, int(h * 0.021)), "bold"),
            )
            hstatus.place(relx=0.5, rely=0.86, anchor="n")
            hud.update_idletasks()
            print("Display:", hud.winfo_geometry(), flush=True)
        except Exception as err:
            if hud:
                hud.destroy()
            hud = None
            print("Mac display only:", type(err).__name__, flush=True)

    glasses()
    history = []
    live = ""
    state = "Starting"
    level = 0.0
    stop = threading.Event()
    events = queue.Queue()
    generation = 0
    worker = None

    def showmode(msg):
        nonlocal state
        state = msg
        color = accent if msg == "Live" else "#ffcc84"
        status.config(text="●   " + msg.upper(), fg=color)
        if hud:
            hstatus.config(text="●   " + msg.upper() + "    /    XREAL", fg=color)

    def render():
        follow = display.yview()[1] > 0.98
        display.configure(state="normal")
        display.delete("1.0", "end")
        if history:
            display.insert("end", "\n".join(history) + ("\n" if live else ""))
        if live:
            display.insert("end", live, "live")
        elif not history:
            display.insert(
                "end",
                "Speak to see captions here." if state == "Live" else state + "…",
                "quiet",
            )
        display.configure(state="disabled")
        if follow:
            display.see("end")
        if hud:
            lines = []
            chunk = ""
            for word in " ".join(history[-3:] + [live]).split()[-64:]:
                for token in [word] if hfont.measure(word) < hwidth else list(word):
                    new = (
                        (chunk + " " + token).strip()
                        if len(token) > 1 or token.isascii()
                        else chunk + token
                    )
                    if hfont.measure(new) > hwidth:
                        lines.append(chunk)
                        chunk = token
                    else:
                        chunk = new
            if chunk:
                lines.append(chunk)
            htext.config(
                text="\n".join(lines[-3:])
                or ("Listening…" if state == "Live" else state)
            )

    def button(title, action, side="left", color=fg):
        b = tk.Label(
            bottom,
            text=title,
            fg=color,
            bg="#243140",
            font=("Helvetica Neue", 15, "bold"),
            padx=15,
            pady=9,
            cursor="pointinghand",
        )
        b.pack(side=side, padx=4)
        b.bind("<Button-1>", lambda e: action())
        b.bind("<Enter>", lambda e: b.config(bg="#34485e"))
        b.bind("<Leave>", lambda e: b.config(bg="#243140"))
        return b

    def capture(token, halt):
        def push(kind, value=""):
            events.put((token, kind, value))

        try:
            import sounddevice as sd

            device = input_index(sd.query_devices())
            r = recognizer()
            stream = r.create_stream()
            if halt.is_set():
                return
            q = queue.Queue(60)

            def collect(data, n, clock, flags):
                if not halt.is_set() and not q.full():
                    q.put_nowait(data[:, 0].copy())

            last = ""
            samples = 0
            peak = 0
            count = 0
            with sd.InputStream(
                device=device,
                channels=1,
                samplerate=RATE,
                dtype="float32",
                blocksize=BLOCK,
                callback=collect,
            ) as source:
                if sd.query_devices(source.device)["name"] != MIC:
                    raise RuntimeError("XREAL input changed. Relaunch to reconnect.")
                push("ready")
                while not halt.is_set():
                    try:
                        a = q.get(timeout=1.8)
                    except queue.Empty:
                        raise RuntimeError(
                            "No audio from XREAL. Check USB-C, then relaunch."
                        )
                    peak = max(peak, float(np.max(np.abs(a))))
                    push("meter", float(np.sqrt(np.mean(a * a))))
                    samples += len(a)
                    if samples == 96000:
                        print(
                            "XREAL input: 48000 Hz, 1 channel. Signal:",
                            peak > 0.0002,
                            flush=True,
                        )
                    stream.accept_waveform(RATE, a)
                    while r.is_ready(stream) and not halt.is_set():
                        r.decode_stream(stream)
                        s = r.get_result(stream).strip()
                        if s != last:
                            push("caption", s)
                            last = s
                            if s and count == 0:
                                print("First speech recognized locally.", flush=True)
                                count += 1
                        if r.is_endpoint(stream):
                            if s:
                                push("commit", s)
                            last = ""
                            r.reset(stream)
        except Exception as exc:
            push("error", str(exc)[:150])

    def start():
        nonlocal generation, worker, stop
        if worker and worker.is_alive():
            if stop.is_set():
                app.after(100, start)
            return
        if args.check:
            return
        generation += 1
        stop = threading.Event()
        showmode("Starting")
        render()
        pause.config(text="Pause")
        worker = threading.Thread(target=capture, args=(generation, stop), daemon=True)
        worker.start()

    def commit(s):
        nonlocal live
        if s.strip():
            history.append(s.strip())
        live = ""

    def toggle():
        nonlocal generation, level
        if args.check:
            return
        if state in ["Paused", "Offline"]:
            start()
            return
        generation += 1
        stop.set()
        level = 0
        commit(live)
        showmode("Paused")
        pause.config(text="Resume")
        render()
        note.config(text="Mic off    •    Close to discard, or copy the transcript.")

    def clear():
        nonlocal live
        history.clear()
        live = ""
        render()

    def copy_text():
        value = "\n".join(history + [live]).strip()
        if value:
            app.clipboard_clear()
            app.clipboard_append(value)
            note.config(text="Transcript copied to clipboard.")

    def close(*_):
        stop.set()
        if worker:
            worker.join(0.45)
        app.destroy()

    pause = button("Pause", toggle, color=accent)
    button("Copy text", copy_text)
    button("Clear", clear)
    button("Stop & close", close, "right", "#ffb7ab")
    app.protocol("WM_DELETE_WINDOW", close)
    app.bind_all("<Escape>", close)
    app.bind_all("<space>", lambda e: toggle())
    app.createcommand("tk::mac::Quit", close)

    def poll():
        nonlocal level, live
        dirty = False
        while not events.empty():
            token, k, v = events.get()
            if token != generation:
                continue
            if k == "meter":
                level = max(level * 0.84, v)
                continue
            if k == "ready":
                showmode("Live")
                note.config(
                    text="On device   •   Space to pause   •   Esc to close   •   No automatic saving"
                )
            if k == "error":
                level = 0
                commit(live)
                showmode("Offline")
                note.config(text=v)
                pause.config(text="Retry")
                print("Audio issue:", v, flush=True)
            if k == "caption":
                live = v
            if k == "commit":
                commit(v)
            dirty = True
        if dirty:
            render()
        for i, b in enumerate(bars):
            meter.itemconfig(
                b,
                fill=accent
                if i < (20 * math.log10(level + 1e-8) + 65) / 4.5
                else "#324352",
            )
        app.after(60, poll)

    if args.check:
        showmode("Preview")
        live = "This is a test"
        render()
        app.after(450, close)
    else:
        app.after(100, start)
        app.after(50, poll)
    app.lift()
    app.focus_force()
    app.mainloop()


if __name__ == "__main__":
    main()
