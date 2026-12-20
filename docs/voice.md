# Scout hands-free controls

Start with the mock arm. Wear a headset and choose the headset mic and output as your system defaults. Use a quiet space with one speaker. The assistant cannot authenticate voices. People nearby can issue commands. Only enable voice if everyone in microphone range consents to streaming speech to OpenAI. The app sends live audio and tool results, and keeps no local voice recording. The controller persists accepted commands.

## 1. First run

Use the same Python environment you use for Scout, with `OPENAI_API_KEY` set privately in the shell. Keep credentials out of source and screen recordings. The Python client runs on your own machine. No browser token is needed.

```sh
python -m pip install -r requirements-voice.txt
python -m scout --voice
```

With uv-managed environments, replace `python -m pip install` with `uv pip install`. On Linux, install PortAudio if the system lacks it. On macOS allow your terminal to access the mic. Wait for the listening message. The computer needs a working default input and output that support mono PCM at 24 kHz.

Default mode uses [OpenAI Realtime](https://developers.openai.com/api/docs/guides/realtime-conversations/) with `gpt-realtime-2.1`, server voice activity detection and function calls. To run [GPT-Live](https://developers.openai.com/api/docs/guides/live-delegation/) with its separate Responses backend instead, run this from the same shell.

```sh
OPENAI_VOICE_MODEL=gpt-live-1.2 OPENAI_LIVE_BACKEND=gpt-6-luna python -m scout --voice
```

Both modes require API access to the selected models and incur charges. Use the organizer's enabled model names. GPT-Live sessions also bill by duration. Exit Scout to close the session.

## 2. Rehearse

1. Say “Arrange the tray.” Watch the terminal to check the result.
2. Say “Get me the blue pen.” As soon as you see the blue request, say “Actually, the red one instead.” The replacement must reach the controller to change the goal. The robot worker handles the return and delivery.
3. Ask “What's the status?” Then say “Put it back.”
4. Try “Stop” on the mock arm. Test the local typed stop and confirm the operator recovery procedure.

The default commands are `arrange`, `get <configured color>`, `return`, `status` and `stop`. Arming, teaching and resetting require the local operator. A spoken acknowledgment confirms a request. Check the controller for verified physical state.

### Mixed objects

Run `python -m scout --mixed --voice` for interactive simulation, or `python -m scout --mixed-demo` for the scripted rehearsal. For a calibrated station, configure `vision.mixed` and review image sharing with the operator before adding `--share-images` to the station command. Use a tabletop-only camera view and get consent before transmitting images.

When the controller enables mixed mode, the voice model can also submit `find` with a single English object description. Try “Get me the eraser” or “Get me the one beside the blue pen.” The listener sends the description to the same controller as a typed `find the eraser`. The camera and grasp checks still apply.

After “Get me the blue eraser,” say “The red one instead.” The model should send the complete description “red eraser.” The listener can also expand simple color corrections locally from the last accepted voice request in this session. If the object was identified by a landmark, repeat the full description to avoid changing the landmark’s color. Use one short phrase of up to 96 English letters, digits, spaces and hyphens. The listener rejects command words and extra fields.

## 3. On site

Follow the main README to validate cameras, calibration, mechanical clearance and stops. Only then consider `python -m scout --voice --station station.json` under operator supervision.

**Speaking over Scout interrupts its response. It does not stop hardware.** Use the station emergency procedure for danger. The spoken stop depends on a network round trip and recognition. Keep the local stop and physical cutoff accessible. Existing work may continue if voice disconnects. Use the typed fallback while checking network, key, model access and microphone permissions. If the terminal shows no accepted command, check status first before repeating it.

The listener checks each call against the current voice turn, a 12-second timeout and the controller version. A new utterance or a typed change can invalidate a delayed result. A valid stop takes priority. Realtime uses speech-start events and a turn ID. GPT-Live uses transcript fragments and delegation IDs, so overlapping speech may also discard an uncertain request. Never assume audio alone is a safety interlock.

## 4. Offline checks

```sh
python -m unittest discover -s tests -p test_voice.py
```

The tests exercise protocol handling, interrupted playback, typed overrides and SDK serialization against fake sockets. The SDK check skips without the optional package. No test opens a microphone, calls OpenAI or moves an arm. Test recognition, latency and echo separately on the venue network.
