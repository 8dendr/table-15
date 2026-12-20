# Speak to the Scout dashboard

The dashboard runs **a simulated table**. Its optional microphone sends short utterances to [OpenAI Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription/) using `gpt-live-transcribe`. Scout sends the final transcript through the same parser as typed messages. The transcription session has no tools, speaker output or access to the robot.

## Start listening

1. Activate the project's Python environment and install the voice dependencies with `python -m pip install -r requirements-voice.txt` or `uv pip install -r requirements-voice.txt`.
2. Set `OPENAI_API_KEY` in the **server process environment** using your private secret manager. The browser does not need the key. Check your project's model access and API budget.
3. Tell people nearby about the microphone and get consent. Choose a close headset mic as the computer's default input and grant microphone permission to the terminal if prompted.
4. Run `python -m scout.brain --voice`. Open the local URL printed by the server. Wait for **Listening** and try one sentence at a time.

| Say | Check |
| --- | --- |
| “Call the blue pen ocean.” | Scout saves a nickname. |
| “Get me ocean.” | Scout starts the simulated blue pen request. |
| “Get the red one instead.” | The new request replaces the old goal. |
| “Put it back.” | Scout returns the delivered pen. |

Check the displayed transcript and Scout's reply after each phrase. A correction can be typed too. When demonstrating a mid-pick correction, let the first request appear before starting the second. If Scout detects new speech or receives a dashboard command before a pending transcript arrives, the older result is dropped.

The **Python process** owns the mic. Closing a browser tab leaves it running. Use Ctrl+C in the terminal to stop the server. Restart without `--voice` for typed input, or use `python -m scout.brain --offline` for local memory with all network features disabled. Voice cannot be combined with `--offline`.

## What leaves the computer

Scout listens continuously while enabled. A local volume threshold detects speech, including background voices and other noise. After about 640 ms of quiet, Scout sends the detected audio with a brief lead-in to OpenAI over a WebSocket. API charges apply. There is no wake word or speaker authentication. Avoid private conversations and never say credentials aloud.

Scout keeps raw audio in memory only. Transcripts appear in the local dashboard conversation. Recognized requests can change or forget saved memories and run simulations, just like typed input. Learned names, steps and simulation results can be stored in SQLite and [shared with your team via Supabase](sync.md). Use a local-only memory configuration for a private rehearsal. Voice transcription still requires the OpenAI connection.

## Troubleshooting

- Keep each phrase short. Scout drops incomplete, excessively long or superseded audio. It ignores partial text, failed transcripts and messages longer than 300 characters.
- If the room is loud, try `SCOUT_MIC_RMS=1200 python -m scout.brain --voice`. For a quiet speaker try `250`. The default is `500` on a 16-bit PCM scale. Restart after changing the threshold.
- If the dashboard reports voice offline, use typed input. Check microphone permissions, support for mono 24 kHz input, the Python dependencies, network, key and model access before restarting. Speech is unreliable for urgent stops. Use the dashboard stop button for the simulation.
- Run `python -m unittest tests.test_brain_audio -v` for offline checks using synthetic audio, fake events and an SDK connection to a mock socket. They do not verify live API access, costs, transcription accuracy or the microphone on your computer.
