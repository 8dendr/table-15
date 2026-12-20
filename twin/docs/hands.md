## MacBook hand landmarks

Enable tracking only if needed. In the twin's Python environment install `mediapipe==0.10.35` and NumPy, check that FFmpeg is on PATH, and run `python scripts/install_hands.py` from the twin folder. This fetches the pinned MediaPipe Hand Landmarker model, checks its SHA-256 and stores it locally as `model/hand.task`. The first MediaPipe import can take a few seconds.

The opted-in adapter requests the named MacBook Pro Camera using AVFoundation with audio disabled. It processes frames in memory. Each response has a monotonic millisecond `stamp` and `points`, an array of 21 mirrored normalized [x,y] pairs in MediaPipe order. The origin is the top left. Zero hands, multiple hands, clipped landmarks, camera errors and frames older than 400 ms produce an empty array. Inspect the optional `error` if a stream fails.

Use `python -m unittest discover -s tests -p test_hands.py` for headless tests. These tests mock camera access.

To launch the optional preview run `python server.py --hands`. Add `--live` if you also want RUA telemetry. A local client can fetch `GET /api/hand` when the option is enabled. Without the flag that endpoint returns 404. Stop the server with Ctrl-C to close the camera. Closing a tab alone leaves the server running.

```python
from hands import Hands

tracker = Hands()
try:
    # Inside your local update loop
    sample = tracker.get()
    xy = sample["points"]
finally:
    tracker.close()
```

The first call can occur before the first frame arrives. The stamp is local processing time, independent of D435 and RUA clocks. No gestures are defined. No UI, motion, station or voice action is connected to these landmarks. They belong to the two-dimensional webcam frame and have no depth or calibrated mapping to the robot.

The adapter uses the [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python). The Mac camera produced live frames in a short test. No complete hand was detected during that interval or the subsequent live checks. The input path worked, but live hand recognition on this setup still needs verification. A [one-hand reference image](https://storage.googleapis.com/mediapipe-assets/thumb_up.jpg) produced 21 landmarks, and the two-hand fixture produced no output points.
