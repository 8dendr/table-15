# Scout brain and dashboard

Learn a team vocabulary, rehearse with the simulator and inspect the plan on a second computer. The dashboard uses the existing Python Scout controller with a disposable simulated table. It has no hardware arming path. Its **Stop** button stops only the simulation.

## Start on your own computer

Use a second checkout to leave the hardware repo and its Python environment alone.

```sh
git clone --branch feature/robot-brain --single-branch https://github.com/8dendr/table-15.git scout-brain
cd scout-brain
python3 -m scout.brain --offline
```

Use Python 3.11+ and open [Scout on this computer](http://127.0.0.1:8765). Typed commands, learning, playbacks and the table view need only the standard library. Use Ctrl+C to quit. If the port is in use, add `--port 8770` and open the printed URL.

**For the shared demo**, use [the team setup](sync.md) to configure `.env.brain` locally, then run `python3 -m scout.brain` without the offline flag. The existing Scout project only needs the migration once. Wait for **Supabase synced**. Click the cloud indicator to check the workspace, node, pending changes and last sync. Choose a unique `SCOUT_NODE` per machine. Only run this on a trusted computer. Anyone who can access its loopback port can use the dashboard. Do not expose or proxy the port publicly.

## A two-minute demo

| What to do | What to look for |
| --- | --- |
| Click **Arrange tray**. | Scout lifts the simulated lid, finds black and uses the buffer to sort blue, red and black from the operator's left. The diagram and inventory follow discrete checkpoints. |
| Type “I use the red pen for marking homework”. | A task preference appears under **Memory**, tagged with the computer that taught it. |
| On the second synced dashboard, ask “What is marking homework?” | The answer references the red pen. The second table has stayed still. |
| Ask “I am marking homework”. | The local simulator delivers red to the output. |
| Ask “Get blue”, then “Get the red one instead” during pickup. | A newer goal supersedes the earlier one. Scout finishes the current safe step, returns blue if needed, then verifies red. Check **Activity** for the interrupted request. |
| Choose **Record routine**, enter “morning setup” and start recording. Click **Arrange tray**, wait for verification, then **Get blue**. When both steps appear, choose **Save**. | Only verified steps become part of the routine. Pauses and interruptions stay in history. |
| Reset the table and ask “Run morning setup”. | The saved steps replay from the fresh table. No manual teaching is needed after a restart. |

A shortcut for presenters is “Teach morning setup: arrange, get blue”. Try **Teach Scout** to add a nickname or favorite pen without remembering the grammar. [Supported phrases and limits](learning.md)

**Pattern suggestions** appear after two consecutive matching sequences of two to four verified single-step requests on this computer. For example, perform `get red`, `return`, `get red`, `return`. Select **Name routine** to save the sequence. Scout never promotes a suggestion on its own.

## What Scout learns

The shared log contains named preferences, pen aliases, bounded routines, forget events and simulated outcomes. It never carries motion permissions. Scout uses a small English parser and revalidates each step against supported colors. It does not fine-tune a model or invent grasps. Mixed-object approvals, physical poses, safety checks and toolbox skills remain with the station. The dashboard vocabulary currently covers blue, red and black pens, arrange and return.

The simulator uses a fresh table on startup and reset. The chat, pending goals, in-progress recordings, images and physical state stay out of Supabase. The last 60 chat entries stay in the Python process. Existing history remains in the local cache and, when configured, in Supabase. **Forget** hides a memory through a new event. It is not permanent data erasure. Activity shows the latest 100 events with all-time simulation totals. A verified simulation means the mock controller checked its result. It does not measure physical success.

The local database defaults to `data/brain.db`. Use `--db :memory: --offline` for a disposable rehearsal. The sync loop checks for team changes every six seconds and after local requests. Temporary network failures leave pending changes in the local database. Offline rehearsals occupy a separate scope and never upload. Restarting does not replay any commands.

## Hardware team handoff

Run the dashboard on the teammate's own laptop with its own server key and the shared workspace. A separate process on that laptop can ask for a preview without having a Supabase key or a RUA connection.

```sh
python3 -m scout.brain.plan "I am marking homework"
```

Or, from Python in the same checkout.

```python
from scout.brain.plan import lookup

proposal = lookup("I am marking homework")
print(proposal["sync"], proposal["steps"])  # synced ['get red'] after teaching
```

This local lookup returns a memory ID, plan, workspace, last successful sync time and sync status. Unknown requests and proposed edits have empty steps. No input to the lookup endpoint can change memory, run a simulation or control the arm. Cached results can be stale. Confirm the intended workspace, freshness and plan with the operator. Keep the station's hardware controller responsible for fresh observations, calibration, reachability, clearance and verification. Never wire an incoming event directly to motion. The existing `python3 -m scout` station entry point is unchanged.

## Optional inputs

- [OpenAI Realtime dictation](brain-voice.md) uses `--voice-button` for timed, 30-second microphone sessions, or `--voice` for continuous listening. Transcription can incur API charges. Typed commands always work.
- For **read-only cameras**, use the [RUA login and station selection steps](rua.md#1-verify-your-station-without-motion). Set `RUA_API_URL`, `RUA_API_TOKEN` and `RUA_ROBOT` in the server environment. For a combined demo with `OPENAI_API_KEY` set privately, run the following in a compatible Python environment.

```sh
python -m pip install -r requirements-rua.txt -r requirements-voice.txt
python -m scout.brain --voice-button --robot "$RUA_ROBOT" --discover-cameras
```

Select **RUA cameras** to view the sources published to the assigned robot. Discovery excludes names containing “wrist”. The panel retries automatically while visible and lets you select one source at a time. Confirm the camera name and view. With known names you can replace `--discover-cameras` with `--camera overhead --camera realsense_rgb`, substituting the actual labels. A USB camera plugged into a teammate's computer must first be published to RUA Cloud to appear here.

The panel refreshes JPEG snapshots approximately every 2.4 seconds. It does not combine camera streams or interpret RealSense depth. The server rejects missing or stale timestamps and limits its image cache to the remaining frame freshness window (at most 1.5 seconds for a synchronized camera). The browser clears an old image if refreshing stalls. **Show table** returns to the simulated diagram. Commands, inventory and Stop always apply to the simulator. No camera image is sent to Supabase or OpenAI.

`--offline` excludes both options. Use a server environment without Supabase credentials if you want voice or preview with local-only memory.

## Verification

```sh
python3 -m unittest discover -s tests -p 'test_brain*.py'
python3 -m unittest tests.test_knowledge
```

These tests use local or mock services. For a live sync check follow the [two-computer verification](sync.md#check-the-handoff-before-the-demo). A microphone, a camera and a powered arm are unnecessary.
