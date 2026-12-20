# What Scout can demonstrate

A blind or low-vision user might know which pen they want and still need help finding it after someone moves it. Scout's goal is to let that person ask for an item, change their mind, and have it returned to a familiar place. The prototype uses a **fixed output tray**. Spoken descriptions of the whole workspace, reports of what changed and independent home use remain future work.

**Two demonstrations support different claims.** A supervised SO-101 lifted and held a pen in one of four recorded trials. Live voice commands and corrections have been exercised against a simulated table. The full voice-to-physical-delivery sequence still needs an end-to-end trial.

## A 60-second walkthrough

Before presenting, open the [trial report](index.html) at trial 4. In the repository root, use Python 3.11+ to launch a disposable [dashboard](http://127.0.0.1:8765) with `python3 -m scout.brain --offline --db :memory:`. Keep a second terminal ready. This rehearsal needs no credentials or hardware.

| Time | Show | Explain |
| --- | --- | --- |
| 0–10 s | Point to the tray and the separate output. | “If someone moves my things, I want to be able to ask for the pen I need and change my mind.” |
| 10–25 s | Play the [physical pickup](assets/4.mp4), then show the [hold check](assets/proof-held.jpg). | “Three attempts slipped. With a revised grip closer to the middle of the barrel, the fourth held.” |
| 25–45 s | Run `python3 -m scout --demo`. Point out the blue return before the red delivery in the terminal. | “Now we're in simulation. Scout restores the tray. I ask for blue, then change to red during pickup. Scout checks that blue is home before fetching red.” |
| 45–55 s | Type “I use red for marking homework” and then “What is marking homework?” in the dashboard. | “I can teach Scout my vocabulary and check which pen it would choose.” |
| 55–60 s | Show the [four results](assets/trials.csv). | “Next we’ll repeat the same start, vary only the grip point and check for a ten-second hold.” |

The script injects the correction at a reproducible moment. For a live microphone demonstration, use the [voice dashboard](brain-voice.md) in a separate session with consent and network access. Wait for the first transcript before saying “Get me the red one instead.”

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

The [trial report](index.html) documents side RGB from a D435 and wrist imagery, OpenCV axis fitting and TensorFlow template scoring. The arm followed a precomputed route under supervision. Trial 4 took **11.68 seconds** from staged checks to lift job completion. Preparation and hold checks fall outside that interval. The clip ends before the job completes. Separate stills document the [hold after 6 minutes 33 seconds](assets/release-held.jpg) and [tabletop release](assets/release-open.jpg). Starting conditions and settings varied, so one hold cannot establish a repeatable success rate or isolate which change helped.

Run `python3 -m unittest discover -s tests` in the project environment to exercise [automated checks](../tests/). Simulated actions and synthetic images cannot validate grip force, visibility under occlusion or physical stopping distance. Physical tray sorting, toolbox opening, mixed-object delivery and mid-pick correction each need their own supervised evidence.
