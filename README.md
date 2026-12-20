# Scout · Table 15

A voice-controlled pen tray assistant for the Hebbian × OpenAI hackathon.

From the checkout, run the isolated demo with Python 3.11+ and no keys or hardware.

```sh
python3 -m scout --demo
```

The simulated arm opens the box, uses a spare slot to swap blue and red, verifies the reference layout, picks blue, accepts a correction mid-lift, puts blue back and delivers red.

For interactive simulation run `python3 -m scout`. Try `arrange`, `get blue`, `get red instead`, `return`, `status`, `stop`, `quit`. State persists under data/. Run `python3 -m unittest tests.test_scout` to check the controller.

Hardware and voice integrations are being added separately. This first demo only simulates the table.

## Try voice on the simulated table

Use Python 3.14 and [voice setup](docs/voice.md). Set OPENAI_API_KEY privately. Use headphones. For OpenAI Realtime run:

```sh
uv venv --python 3.14
source .venv/bin/activate
uv pip install -r requirements-voice.txt
python -m scout --voice
```

For GPT-Live set `OPENAI_VOICE_MODEL=gpt-live-1.2` before starting. Speak or type corrections. Interrupting playback never guarantees a robot stop.
