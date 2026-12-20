# Scout · Table 15

**Independence, within reach.**

**[Watch the 60-second Scout demo on YouTube](https://www.youtube.com/watch?v=Srd86HID0Bs)** · [Demo walkthrough](docs/capabilities.md) · [Physical trial report](https://8dendr.github.io/table-15/) · [Calibration workbook](docs/calibration.md)

Imagine reaching for a pen and finding that someone has moved it. Scout is a Python robotics prototype built by Team 15 at the OpenAI × Hebbian Robotics Hackathon to help blind and low-vision people find and retrieve everyday objects by voice.

## The red pen walkthrough

1. **Ask for an item.** “Get me the red pen” is the interaction Scout is designed around. The one-minute film introduces that goal through a physical red-pen pickup and handoff to a person.
2. **Look at the grasp.** The [four recorded engineering trials](docs/assets/trials.csv) document three slips and a sustained hold on the fourth attempt. That trial ended with a [release onto the table](docs/assets/release-open.jpg). The film's handoff and the measured trial have different endpoints.
3. **Change your mind.** Run `python3 -m scout --demo`. The simulator starts picking up blue, receives “Get me the red one instead”, verifies that blue is back in its original slot and delivers red to the output tray.

The software uses a fixed output tray. Direct handoff is outside the station controller's supported workflow. Live voice corrections were tested in simulation. A repeatable end-to-end voice-controlled physical delivery still needs validation.

## Scout features

The video focuses on a single pickup. The repository also includes [voice commands and corrections](#voice-commands-and-mid-pick-corrections), [persistent memory and routines](#persistent-memory-and-routines) and [preferred tray arrangements](#preferred-tray-arrangements-and-sorting).

| Feature | What you can explore | Where to start |
| --- | --- | --- |
| OpenAI Realtime voice commands | Speak or type requests, correct a pickup in progress and hear replies in the terminal. The dashboard shows transcripts and text replies. | [Voice](docs/voice.md) · [Browser microphone](docs/brain-voice.md) |
| Computer vision and object recognition | OpenCV measures pen colours, poses and object outlines. GPT vision can select a tagged object such as “the eraser beside the blue pen”. Physical grasping requires an approved profile. | [Mixed objects](docs/candidates.md) · [Image sharing](docs/identify.md) |
| Tray sorting and object return | Teach a preferred layout, leave correct pens in place, use a buffer to swap pens and remember each pickup location. The simulator verifies returns before changing targets. | [Planner](scout/planner.py) · [Controller](scout/controller.py) |
| Toolbox skill discovery | Rehearse a lift-off lid, verify separation, park the lid and inspect the contents. Scout remembers a verified, operator-approved method for the same box and checks it again on reuse. | [Toolbox procedure](docs/station.md#lift-off-lid) |
| Persistent memory and learning | SQLite saves local state. Teach nicknames, favourites and task preferences, record routines and review suggested patterns. Optional Supabase sync shares learned rules across computers. | [Teaching](docs/learning.md) · [Team memory](docs/sync.md) |
| Robot brain and dashboard | Inspect the simulated tray, preview plans, replay routines, review activity and view read-only RUA camera feeds. The dashboard controls the simulator. | [Dashboard](docs/brain.md) |
| SO-101 robot arm and RUA Cloud | Review the supervised pickup, camera checks, measured station configuration and motion safeguards. Physical operation requires on-site calibration. | [RUA adapter](docs/rua.md) · [Station](docs/station.md) |
| Camera calibration and depth | Replay synthetic overhead images, verify object transfers and test Intel RealSense D435 registration against held-out landmarks. | [Overhead RGB](docs/vision.md) · [Depth replay](twin/vision/README.md) |
| SO-101 digital twin | Replay a pen pickup, inspect gripper motion and joint limits, or follow read-only RUA telemetry. | [Digital twin](twin/README.md) |
| XREAL Air 2 Pro live captions | A separate Mac app transcribes English and Chinese locally for the computer and glasses. | [Captions](xreal/README.md) |

**Next steps for accessibility** include spoken descriptions of the workspace and reports of what has moved. Scout is a supervised, nonclinical prototype. Physical tray sorting, toolbox opening, mixed-object delivery and mid-pick corrections still need supervised trials.

## Run the 3-second rehearsal

From the checkout on macOS or Linux, with Python 3.11+ and no keys or hardware:

```sh
python3 -m scout --demo
```

The simulated table starts with red on the operator's left, blue in the middle and black under a lift-off lid. Scout opens the box, uses an empty buffer for the swap, checks blue → red → black from left to right, then changes an order during pickup. Watch for a verified blue return **before** red goes to the output tray. This rehearsal uses the simulated tray throughout.

For interactive simulation run `python3 -m scout`. Try `arrange`, `get me the blue pen`, `get me the red one instead`, `return` and `status`. State persists in data/simulation.db. The scripted rehearsal uses a fresh in-memory database every time. The simulation models discrete actions and injected results, without physics.

## Preferred tray arrangements and sorting

What counts as an optimal arrangement depends on the person using the desk. Scout restores a **user-defined reference layout**. Our default is blue, red, black from the operator's left, even if the overhead image is rotated. Each slot has a centre and a long-axis angle. An operator can edit the private station layout or present a complete arrangement, check `scan` and use `teach` to save it locally.

| Example state | Operator left | Middle | Operator right | Buffer | Toolbox |
| --- | --- | --- | --- | --- | --- |
| Before `arrange` | Red | Blue | Empty | Empty | Black under lid |
| After finding black | Red | Blue | Black | Empty | Open |
| Break the swap | Red | Empty | Black | Blue | Open |
| Put red in place | Empty | Red | Black | Blue | Open |
| Verified target | Blue | Red | Black | Empty | Open |

The [planner](scout/planner.py) compares the latest scan with the saved layout, leaves correct items alone and fills clear destinations first. A spare buffer breaks cycles. It checks the result of each transfer and plans again. This strategy avoids unnecessary moves without guaranteeing the shortest possible route.

A missing pen can come from a visible supply area or an approved toolbox. For a closed box, Scout selects a taught handle grasp, lifts vertically, checks separation from the stationary base, parks the lid separately and inspects the contents. It stores the method only after verification and rechecks it on reuse. A blocked slot, missing item or uncertain observation calls for operator help. Try the [camera rehearsal](docs/calibration.md) to see the four transfers verified from synthetic images.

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

## Persistent memory and routines

Scout keeps the user's preferences separate from the robot's physical state.

- **Personal preferences.** Start `python3 -m scout.brain --offline`. Teach “I use red for marking homework”. Restart the dashboard with the same local database and ask “What is marking homework?” to check recall. “I am marking homework” requests red in the simulator. Try “Call the blue pen ocean” followed by “Get ocean”.
- **Learned routines.** Teach “Teach morning routine: arrange, get blue, return” or record the actions in the dashboard. “Run morning routine” replays them. After repeated verified sequences Scout can suggest a routine. The user decides whether to save it.
- **Shared memory.** Optional Supabase sync lets another trusted computer recall a taught preference. A sync event never starts a task. Camera frames, calibration, physical locations and control permissions stay out of the shared log.
- **Station memory.** Local SQLite records observations and timestamps, the preferred layout, an item's pickup origin, pending transfers, held or delivered identity and verified toolbox skills. On restart Scout scans again. It never resumes an interrupted motion automatically. An uncertain physical state requires operator reconciliation.

See [what can be taught or forgotten](docs/learning.md), [how two computers sync](docs/sync.md) and the [local event store](scout/store.py).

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

## Voice commands and mid-pick corrections

Try this sequence in the simulated terminal with `python -m scout --voice`. OpenAI Realtime or GPT-Live turns speech into requests for the same controller used by typed commands. A single worker handles physical actions in sequence while the listener stays available.

| Say | What Scout does |
| --- | --- |
| “Arrange the tray.” | Compare the current scene with the preferred arrangement. |
| “Get me the blue pen.” | Remember the pickup location and start retrieval. |
| “Actually, get me the red one instead.” | Replace the pending goal. If blue is still untouched, skip it. If held, return it and verify its position before fetching red. If already delivered, check that blue is still at the output first. |
| “What's the status?” | Report the controller's current state. |
| “Put it back.” | Return the delivered item to its saved origin if the item and destination can be verified. |

If someone removes blue or blocks its original slot, Scout pauses for help. Interrupting speech changes the conversation. Only an accepted command changes the task. Voice interruption alone cannot stop the arm. See the [correction rules](docs/capabilities.md#what-happens-when-a-request-changes) and [typed fallback](docs/voice.md).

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
