# Scout walkthrough and feature guide

**[Watch Scout pick up a red pen and hand it to a person](https://www.youtube.com/watch?v=Srd86HID0Bs)** · [Full feature list](../README.md#scout-features) · [Engineering trials](https://8dendr.github.io/table-15/)

## The 60-second demo

A blind or low-vision person may know exactly which pen they want. If someone else has moved it, finding it becomes a separate task. Team 15 built Scout around a simple request that could help in this situation, “Get me the red pen.”

The hackathon film follows that idea through a **physical pickup and handoff**. The red pen gives us three questions to explore in the repository.

| Question | How to explore it |
| --- | --- |
| How does Scout identify the right object? | The [engineering report](https://8dendr.github.io/table-15/) explains how the team checked the red pen's position and orientation using camera imagery. The separate [mixed-object pipeline](candidates.md) uses OpenCV and GPT vision to match everyday descriptions to visible objects. |
| How do we know the grip held? | Compare the [pickup clip](assets/4.mp4) with the [later camera check](assets/proof-held.jpg). In the [four instrumented trials](assets/trials.csv), three attempts slipped. The fourth sustained a hold and ended with a tabletop release. These measurements describe that trial only. |
| What if I ask for a different pen? | In the simulator, interrupt a blue-pen request with “Get me the red one instead”. Scout verifies blue's return before delivering red. You can also teach it that red is your marking pen. |

The film illustrates the intended user experience. The station software delivers to a **fixed output tray** and has no direct-to-hand mode. The project still needs repeatable tests linking a spoken request to physical delivery. Spoken workspace descriptions, change reports and independent home use remain future work.

## Try the software after watching

Run these commands from the repository root with Python 3.11+ on macOS or Linux. All three run offline with simulated objects.

| Try | Command | What to look for |
| --- | --- | --- |
| Change a request mid-pick | `python3 -m scout --demo` | The tray starts shuffled. Scout opens the simulated box, sorts the pens and receives the correction while holding blue. Watch the verified return before red reaches the output. |
| Ask by description | `python3 -m scout --mixed-demo` | The simulated matcher resolves “the one beside the blue pen” to an eraser, then returns it before retrieving the sponge. |
| Teach a preference | `python3 -m scout.brain --offline --db :memory:` | Open the [dashboard](http://127.0.0.1:8765). Type “I use red for marking homework”, then “What is marking homework?” to check recall. “I am marking homework” requests the red pen. This session forgets its data when closed. |

For persistent learning, omit `--db :memory:`. Try recording a routine, then restart and replay it. [Supabase](sync.md) can share preferences between trusted computers. For a separate live microphone test, follow the [voice dashboard guide](brain-voice.md). Wait for the first transcript before asking for the red pen instead. A moving meter alone only confirms audio input.

## What happens when a request changes

The [planner](../scout/planner.py) compares a fresh observation with the target. The rehearsal starts with red on the operator's left, blue in the middle, the right slot empty and black in the toolbox. The target is **blue, red, black** from the operator's left. Correct pens stay put. A spare slot breaks the swap cycle. The buffer, lid parking spot and output serve different purposes.

The [controller](../scout/controller.py) gives a new request a new version. A single worker finishes the current bounded action and checks the scene again. The next step depends on the observed state.

| When “red instead” arrives | Required behavior |
| --- | --- |
| Blue is still in its slot | Discard the superseded pickup and plan for red. |
| Blue is held | Return blue to its saved place and verify the return before retrieving red. |
| Blue reached the output | Check that blue is still there before trying to return it. |
| The output changed, the return slot is blocked or the observation is uncertain | Pause for the operator. Do not infer a successful return from a completed command. |

A new request changes the goal. Voice interruption cannot halt a motor. The dashboard's **Stop** affects the simulator only. The [physical station](station.md) requires separate commissioning, supervision and access to a physical cutoff.

## Which interface does what?

| Interface | Scope |
| --- | --- |
| [Dashboard](brain.md) | Typed commands and OpenAI Realtime transcripts use the same English parser. Final text appears in **Talk to Scout**. A moving level meter only indicates audio input. **Send phrase** submits up to six seconds of unsubmitted browser audio. Replies are text. Optional RUA camera previews are read-only and leave the simulated inventory unchanged. |
| [Terminal voice](voice.md) | A separate Realtime session supports tool calls and spoken replies. The default arm is simulated. Speech and tool results go to OpenAI. |
| [RUA station](rua.md) | A separate hardware process uses local station calibration. Assumed geometry and replay data are useful for rehearsal only. Measured camera registration, validated poses and on-site checks are required for operation. |
| [SO-101 digital twin](../twin/README.md) | Replay recorded motion or inspect live read-only telemetry. Interpolated motion illustrates a path. It cannot establish contact forces or prove clearance. |
| [XREAL Air 2 Pro](../xreal/README.md) | A separate Mac app captions English and Chinese locally on the computer and glasses. Captions issue no Scout commands. |

## What Scout remembers

The [brain](learning.md) saves aliases, task preferences and routines in SQLite. “Call the blue pen ocean” makes “Get ocean” resolve to blue. Routines contain 1–12 steps drawn from arrange, get a known pen and return. After two matching sequences of two to four verified single requests on the same computer, Scout can suggest a routine. The operator chooses whether to save it.

[Supabase sync](sync.md) shares these rules, forget events and simulated outcomes across trusted computers. A teammate can ask “What is marking homework?” to check a synced preference without starting a task. Forgetting hides a rule while retaining its event history. Offline rehearsals stay local. Sync excludes raw chat, images, physical locations, calibration and motion permissions. Receiving an event never starts a task.

The [station store](../scout/store.py) separately records observations, commands, return information and verified toolbox skills. After a restart the operator must reconcile the scene. Old commands do not resume automatically.

## How Scout sees and handles objects

- **Pens.** The [RGB station pipeline](vision.md) uses calibrated OpenCV measurements of color, position and orientation. Establish operator-left from physical landmarks even if the overhead image is rotated. The [D435 depth check](depth.md) is a standalone setup diagnostic. Its raw depth pixels cannot be substituted for overhead RGB coordinates.
- **Other objects.** Try `python3 -m scout --mixed-demo` for simulated matching. In the [mixed-object pipeline](candidates.md), OpenCV measures separate candidates and assigns IDs. [GPT vision](identify.md) can receive a labeled image and match “the eraser beside the blue pen” to an ID. Coordinates come from calibration. Pickup also requires an approved appearance, grip profile, height, jaw opening and clearance. Ambiguous, overlapping or unsupported objects need operator review.
- **Lift-off toolbox.** The [station procedure](station.md) permits a preapproved handle grasp and vertical lift. Verify separation from a stationary base using the side view or operator confirmation, park and release the lid, then verify access and inspect the contents. Cache the strategy only after verification and check it again for the same box and setup. Unexpected resistance, uncertain separation or poor grip requires a stop. The offline demo simulates these checks.

## Evidence and remaining tests

The [trial report source](index.html) documents side RGB from a D435 and wrist imagery, OpenCV axis fitting and TensorFlow template scoring. The arm followed a precomputed route under supervision. Trial 4 took **11.68 seconds** from staged checks to lift job completion. Preparation and hold checks fall outside that interval. The clip ends before the job completes. Separate stills document the [hold after 6 minutes 33 seconds](assets/release-held.jpg) and [tabletop release](assets/release-open.jpg). Starting conditions and settings varied, so one hold cannot establish a repeatable success rate or isolate which change helped.

Run `python3 -m unittest discover -s tests` in the project environment to exercise [automated checks](../tests/). Simulated actions and synthetic images cannot validate grip force, visibility under occlusion or physical stopping distance. Physical tray sorting, toolbox opening, mixed-object delivery and mid-pick correction each need their own supervised evidence.
