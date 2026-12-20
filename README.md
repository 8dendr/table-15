# Scout · Table 15

**Independence, within reach.**

**[Watch the Scout hackathon demo on YouTube](https://www.youtube.com/watch?v=Srd86HID0Bs)**

Our goal is to help blind and visually impaired people find their belongings and manage their workspace independently. With Scout, we want people to be able to ask where an item is, hear what has moved, and choose whether to have the robot bring it within reach or put it back where they prefer.

## What the prototype does today

In simulation, Scout restores a pen tray, remembers what it delivered, and changes course when you correct a voice request. Built in Python for the Hebbian Robotics × OpenAI hackathon. This is a supervised, nonclinical tabletop demo. Spoken descriptions of the workspace and reports of what has changed are planned features.

[Watch the physical trials](https://8dendr.github.io/table-15/) · [60-second walkthrough and feature guide](docs/capabilities.md) · [Illustrated calibration workbook](docs/calibration.md)

| What we tested | Result |
| --- | --- |
| Supervised SO-101 pickup | Three slips, then one sustained red-pen hold. See [trial data](docs/assets/trials.csv) and [release evidence](docs/assets/release-open.jpg). |
| Voice and memory | Live commands against a simulated table. A correction returns blue to its saved place before red is delivered. |
| Camera and planning | Reproducible synthetic images exercise OpenCV, the lid-state check and a four-transfer sort. Physical sorting and end-to-end voice delivery remain to be tested. |

[Open the SO-101 digital twin](twin/README.md) to replay the pen pickup and gripper check, explore joint limits or watch live read-only RUA telemetry.

[Run XREAL Air 2 Pro live captions](xreal/README.md) for on-device English and Chinese transcription on the Mac and glasses.

## Run the 3-second rehearsal

From the checkout on macOS or Linux, with Python 3.11+ and no keys or hardware:

```sh
python3 -m scout --demo
```

The simulated table starts with red on the operator's left, blue in the middle and black under a lift-off lid. Scout opens the box, uses an empty buffer for the swap, checks blue → red → black from left to right, then changes an order during pickup. Watch for a verified blue return **before** red goes to the output tray. No person receives an object directly.

For interactive simulation run `python3 -m scout`. Try `arrange`, `get me the blue pen`, `get me the red one instead`, `return` and `status`. State persists in data/simulation.db. The scripted rehearsal uses a fresh in-memory database every time. The simulation models discrete actions and injected results, without physics.

## Rehearse calibration without a robot

In the project environment with [OpenCV and NumPy](requirements-vision.txt), run both offline checks.

```sh
python -m scout.setup --example
python twin/vision/rehearse.py
```

The first command scans generated overhead images and verifies every transfer. The second fits a fictional D435 pose and checks three held-out landmarks. Neither uses a device or saves a calibration. The [illustrated workbook](docs/calibration.md) explains the assumed dimensions, camera rotation, lid, grip settings and operator checks.

## Robot brain and dashboard

Launch a separate simulated workspace with Python 3.11+.

```sh
python3 -m scout.brain --offline
```

Open [Scout](http://127.0.0.1:8765). Teach “I use red for marking homework”, then ask “I am marking homework”. Record and replay a routine, correct a pickup mid-task and review the results under **Activity**. **Stop** applies only to the simulator.

For team memory, configure a private `.env.brain` on each trusted computer and start `python3 -m scout.brain`. A synced memory never triggers an action. Run `python3 -m scout.brain.plan "I am marking homework"` on the same computer to preview a plan without dispatching it.

[Dashboard and demo](docs/brain.md) · [Supabase team setup](docs/sync.md) · [Teaching examples](docs/learning.md) · [Optional voice](docs/brain-voice.md)

## Try the mixed-object demo

```sh
python3 -m scout --mixed-demo
python3 -m scout --mixed
```

In the interactive version try `get the one beside the blue pen`, then `get the sponge` and `return`. Both examples simulate the visual match. The physical implementation uses OpenCV to label and measure unfamiliar props, then asks GPT vision to select an image tag. Objects need a calibrated grip profile and an operator-confirmed appearance before pickup. Scout never uses model-generated motion coordinates. [Mixed object setup and approval](docs/candidates.md) · [Image sharing](docs/identify.md)

## Talk to Scout

Use Python 3.14 on Apple Silicon macOS or supported Linux. In the repo folder:

```sh
uv venv --python 3.14
source .venv/bin/activate
uv pip install -r requirements.txt
python -m unittest discover -v
```

On an existing setup just activate the environment. Set OPENAI_API_KEY privately. Use a headset. Check [audio permissions, voice models and streaming details](docs/voice.md).

```sh
OPENAI_VOICE_MODEL=gpt-live-1.2 python -m scout --voice
```

For OpenAI Realtime, use `python -m scout --voice`. Both commands control the simulated table unless you explicitly select a hardware station. Voice sends audio to OpenAI and costs API credits. Typed input works alongside it. Never read credentials aloud or put them in the repository.

## Configure the assigned SO-101

1. With the operator, identify the physical cutoff, clear the full arm sweep and check mount, clearance and calibration. Follow the [Cloud account and read-only checks](docs/rua.md). Match the server to the pinned RUA 0.3.0 SDK. Python 3.13 failed to import it in testing.
2. Run `python -m scout.setup` once to create a private, disabled local/station.json worksheet. Follow the [workbook](docs/calibration.md) to replace device identities, select `survey` for camera setup and replace **all** assumed measurements.
3. Calibrate [overhead, inspection and optional side cameras](docs/vision.md). Use `python -m scout.vision local/station.json` to inspect positions without motion. The [optional D435 depth diagnostic](docs/depth.md) is independent. An overhead RGB camera plus explicit human lid confirmation works without depth.
4. Review with `python -m scout.setup --review local/station.json`. Complete the [station checklist](docs/station.md) and verify routes with staff before declaring the station measured. Validate with `python -m scout.setup --check local/station.json`. Start `python -m scout --station local/station.json` for typed control. Add `--voice` only after rehearsing the exact task. Startup performs a scan and does not enable motors or resume earlier work.
5. Have the operator position and enable the arm in the viewer at the calibrated inspection pose, then give Scout sole control. Type `arm` at the console to authorize the local worker. Check `scan` then start with one supervised request.

**Keep the station stop and physical cutoff accessible.** Type `stop` to latch a software stop. Speech or closing a window cannot guarantee a stop. A disconnected client may leave a running job or powered arm. For danger use the venue emergency procedure. Power removal can drop the arm. Follow the [hardware operating guide](https://github.com/Hebbian-Robotics/rua/blob/main/docs/so101-manual-control.md) for support and shutdown.

For supervised voice and GPT vision after [object setup](docs/candidates.md), enable `vision.mixed`, then opt into both audio and image sharing:

```sh
OPENAI_VOICE_MODEL=gpt-live-1.2 python -m scout --station local/station.json --voice --share-images
```

## Controls and memory

| Input | What happens |
| --- | --- |
| arrange | Compare a fresh scene to the saved tray. Leave correct pens alone. Swap via the spare buffer. |
| get blue / red instead | Retrieve to output. Skip ungrasped work or return the previous item to its saved origin first. |
| return | Put a verified delivery back. If someone removed it, Scout asks for help. |
| status / scan | Report state / request a fresh reading while idle. |
| teach | Operator saves the current confirmed pen layout after a fresh scan. |
| arm / confirm-lift | Operator-only local authorization / conditional verification of a raised lid. |
| stop / reconcile / reset | Latch stop / verify operator-restored scene / clear the local latch after inspection. |
| quit | Exit the client. Have the operator manage power separately. |

SQLite stores requests, observations with times, the layout, pickup origin, pending operation, held and delivered identity and verified box skill. One async worker issues motions. A newer goal replaces queued work. Only a stop interrupts an active physical step. At a correction, Scout checks before closing or releasing, withdraws to inspection, re-observes and verifies a return before the next pickup. An admitted release may finish before the correction takes effect. [Controller](scout/controller.py) · [Planner](scout/planner.py) · [RUA driver](scout/rua.py) · [Tests](tests).

Offline tests exercise simulated motion, synthetic images, SDK contracts and fake voice events. Live Cloud, audio, cameras, tracking, grasp reliability and emergency procedures require supervised on-site checks.
