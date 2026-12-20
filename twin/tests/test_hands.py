"""Headless tests. No camera, model or MediaPipe dependency."""

from io import BytesIO
from threading import Event
import unittest
from unittest.mock import MagicMock, patch

import hands


class HandTests(unittest.TestCase):
    def test_video_only(self):
        args = hands.FFMPEG
        self.assertEqual(args[args.index("-i") + 1], "MacBook Pro Camera:none")
        self.assertIn("-an", args)
        self.assertEqual(args[-1], "pipe:1")

    @patch("hands.subprocess.Popen")
    @patch("hands.detector", side_effect=ValueError("No model"))
    def test_missing_model(self, detector, spawn):
        tracker = hands.Hands()
        self.assertIn("No model", tracker.get()["error"])
        self.assertEqual(tracker.get()["points"], [])
        tracker.close()
        spawn.assert_not_called()

    @patch("hands.subprocess.Popen", side_effect=FileNotFoundError("No ffmpeg"))
    @patch("hands.detector")
    def test_missing_ffmpeg(self, detector, spawn):
        release = MagicMock()
        detector.return_value = (MagicMock(), release)
        tracker = hands.Hands()
        self.assertIn("No ffmpeg", tracker.get()["error"])
        tracker.close()
        release.assert_called_once()

    def test_incomplete_frame(self):
        with self.assertRaises(EOFError):
            hands.read_frame(BytesIO(b"short frame"))

    @patch("hands.timestamp", return_value=100)
    @patch("hands.subprocess.Popen")
    @patch("hands.detector")
    def test_single_worker_and_expiration(self, detector, spawn, clock):
        points = [[0.34, 0.45]] * 21
        predict, release = MagicMock(return_value=points), MagicMock()
        detector.return_value = predict, release
        entered, finish = Event(), Event()
        proc = spawn.return_value
        proc.poll.return_value = None
        proc.terminate.side_effect = finish.set

        def read(n):
            if predict.called:
                entered.set()
                finish.wait(2)
                return b""
            return bytes(min(n, 32768))

        proc.stdout.read.side_effect = read
        tracker = hands.Hands()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(tracker.get(), {"points": points, "stamp": 100})
            clock.return_value = 100 + hands.MAX_AGE_MS + 1
            self.assertEqual(tracker.get()["points"], [])
            self.assertIn("error", tracker.get())
            spawn.assert_called_once()
        finally:
            tracker.close()
        release.assert_called_once()
        self.assertEqual(tracker.get()["points"], [])


if __name__ == "__main__":
    unittest.main()
