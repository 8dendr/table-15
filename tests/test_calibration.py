"""The public example must never connect to a robot or camera."""

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

from scout.calibration import require_measured, unchanged_groups
from scout.errors import StationError
from scout.planner import Pause
from scout.rua import Rua
from scout.setup import main, template, validate


class CalibrationTests(unittest.IsolatedAsyncioTestCase):
    def test_filled_and_disabled(self):
        def check(value):
            if isinstance(value, (list, dict)):
                self.assertTrue(value)
                for item in value.values() if isinstance(value, dict) else value:
                    check(item)
            else:
                self.assertNotIn(value, ("", None))

        cfg = template()
        check(cfg)
        self.assertIs(cfg["calibrated"], False)
        self.assertIs(cfg["profiles"]["eraser"]["validated"], False)
        self.assertEqual(len(unchanged_groups(cfg)), 6)
        cfg["vision"]["markers"][0][0] += 1
        self.assertNotIn("overhead registration", unchanged_groups(cfg))

    def test_write_once(self):
        from contextlib import chdir

        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            with (
                patch("sys.argv", ["setup"]),
                redirect_stdout(StringIO()),
                redirect_stderr(StringIO()),
            ):
                main()
                dest = Path("local/station.json")
                self.assertEqual(json.loads(dest.read_text()), template())
                dest.write_text("operator's work")
                with self.assertRaises(SystemExit):
                    main()
                self.assertEqual(dest.read_text(), "operator's work")

    async def test_flags_alone_cannot_authorize_station(self):
        cfg = template()
        cfg["calibrated"] = True
        for source in ("synthetic", "survey", "measured", "unknown"):
            cfg["calibration_source"] = source
            with self.assertRaises(Pause):
                validate(cfg)
        with self.assertRaisesRegex(StationError, "Example"):
            await Rua(cfg["rua"]).start()

    def test_changing_identities_leaves_measurements_blocked(self):
        cfg = template()
        cfg.update(calibrated=True, calibration_source="measured", setup="fixture-test")
        cfg["rua"].update(robot_id="00000000-0000-0000-0000-000000000001", required_cameras=["top"])
        cfg["vision"]["camera"] = "top"
        cfg["box"]["id"] = "fixture-box"
        with self.assertRaisesRegex(Pause, "overhead registration"):
            require_measured(cfg)

    @unittest.skipUnless(find_spec("cv2"), "install requirements-vision.txt")
    async def test_no_device_access(self):
        from scout.station import Station
        from scout.vision import main as camera

        cfg = template()
        station = Station(cfg)
        station.validate_geometry()
        with patch.object(Rua, "start", new_callable=AsyncMock) as connect:
            with self.assertRaises(Pause):
                await station.start()
            with self.assertRaises(Pause):
                await station.arm()
            with (
                patch("pathlib.Path.read_text", return_value=json.dumps(cfg)),
                patch("cv2.VideoCapture") as usb,
            ):
                for args in ([], ["--side", "--capture", "side.png"]):
                    with (
                        patch("sys.argv", ["camera", "example.json", *args]),
                        self.assertRaises(StationError),
                    ):
                        await camera()
                usb.assert_not_called()
            connect.assert_not_awaited()

    @unittest.skipUnless(find_spec("cv2"), "install requirements-vision.txt")
    def test_bounds_include_entire_zone(self):
        from scout.station import Station

        cfg = template()
        cfg["rua"]["bounds_mm"][0][1] = 380
        with self.assertRaisesRegex(Pause, "bounds"):
            Station(cfg).validate_geometry()
