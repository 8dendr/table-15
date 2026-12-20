# Shared Scout memory on two computers

Scout uses a SQLite log on each machine and a Supabase table for exchanging small memory events. A prediction, a learned nickname or a routine is data. Receiving an event never enables the arm or executes a command. Do not share the hardware station database, camera calibration, raw recordings, robot credentials or physical control state through this log.

## Prepare Supabase once

1. Use a **dedicated demo project**. Choose the intended project in the Supabase dashboard and confirm the project ID with the team. Keep the Data API enabled with the public schema exposed.
2. Open the SQL Editor. If this migration has not already been applied, run [20261220000100_scout_memory.sql](../supabase/migrations/20261220000100_scout_memory.sql) once. It creates only `public.scout_events`. If that name already exists, inspect the existing object before proceeding. The migration deliberately refuses to replace it.
3. From the project settings, obtain the HTTPS project origin and a backend secret key. Prefer a separate revocable secret for each trusted server. Modern `sb_secret_` keys and legacy `service_role` JWTs are supported. Public and signed-in browser clients have no grants or policies on the table. The migration grants the backend role only SELECT and INSERT on this table. [Supabase API keys](https://supabase.com/docs/guides/api/api-keys) · [Private table access](https://supabase.com/docs/guides/api/securing-your-api)
4. **Keep these credentials on trusted machines.** Supabase secret keys bypass row-level security and can access the rest of their project. Workspace names filter events for convenience. They do not isolate untrusted users or machines. Never bundle secrets into the dashboard, URLs, console logs, screenshots, git or chat. Rotate each secret after the event.

## Connect the team

Follow the [dashboard launch instructions](../README.md). Use the same Supabase origin and workspace on both machines. Set a distinct node name for each, such as `desk` and `demo`. Use the bare project origin, e.g. `https://PROJECT_REF.supabase.co`, without `/rest/v1` or the dashboard URL. The Python backend supplies the secret in the HTTP headers over HTTPS. Only the Python process needs the key.

Create a private `.env.brain` in the checkout root on each trusted computer, or set the equivalent environment variables. Use the real project origin and key only in your private local configuration. For the second computer replace `desk` with `demo`. The default workspace is `table-15` and the default node is `scout-mac`.

```dotenv
SUPABASE_URL=https://PROJECT_REF.supabase.co
SUPABASE_SECRET_KEY=REPLACE_WITH_THIS_COMPUTERS_BACKEND_SECRET
SCOUT_WORKSPACE=table-15
SCOUT_NODE=desk
```

Leave the project URL and secret unset for private offline rehearsals. Local-only data and different project origins or workspaces occupy separate caches. An offline rehearsal will **not** be uploaded when credentials are added. If a configured connection temporarily fails, writes in the configured workspace stay queued on that computer and retry when it reconnects. Keep the same local database and project URL to recover the queue.

### Check the handoff before the demo

1. On the first computer teach a preference, for example “Use the blue pen for signing documents.”
2. Wait until its pending count reaches zero. On the second machine wait for the next successful sync. Verify the preference and node appear there. No robot motion is necessary for this test.
3. Edit or forget the preference on the second computer. Verify the first machine converges on the same result. Forgetting creates a new event that hides a memory from the current view. Historical rows remain on Supabase and in the private SQLite caches.
4. If a node stays offline, verify its network, HTTPS certificate, project and credentials privately. HTTP 401 or 403 suggests a key or grant issue. HTTP 404 may indicate the wrong project, a missing table, an unexposed schema or a disabled Data API.

## How delivery works

Every row includes an immutable UUID, workspace, source node, Unix timestamp in seconds, event kind and JSON object. Changes are committed locally before network I/O. The controller can keep writing while sync is in progress. Background polls send up to 100 changes using PostgREST duplicate suppression, then compare the returned records to the local cache. A confirmed ID and matching contents clear the pending flag. A retry after a lost response is safe. Conflicting contents for the same ID produce an error without overwriting the local record.

The small demo log is checked in pages ordered by UUID. A new pass starts from the beginning to pick up late arrivals. The display orders changes by event time and breaks ties with the UUID, so use automatic clock synchronization on both laptops. An event added during a pass may appear on the next one. The synced status describes the last completed local poll. It does not guarantee that a teammate is online or has seen your updates. This implementation targets a short-lived team demo. Do not stream video, images, high-frequency telemetry or secrets into it. A project administrator must handle long-term retention and deletion separately.

## Offline checks

```sh
python -m unittest tests.test_brain_sync -v
```

The tests substitute an in-process Data API for HTTPS and exercise retries, concurrent local writes, paging, conflicts, workspace separation and convergence. The migration was separately exercised against a temporary PostgreSQL 15 instance with Supabase-style default table grants and roles. These tests do not validate your project's credentials or availability.
