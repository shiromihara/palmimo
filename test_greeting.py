"""Hardware-free checks. Run with uv run python -m unittest -v."""

import os
import signal
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from palmimo_sdk import MotionCancelled, Palmimo, SAFE_MAX_TICK, SAFE_MIN_TICK
from palmimo_sdk.io.display import EXPRESSIONS

import main


class GreetingTests(unittest.TestCase):
    def test_timeline(self):
        robot = Palmimo()  # Computation only. No bus, display or sensors.
        self.assertEqual([c.expression for c in main.GREETING],
                         ["SLEEPY", "SURPRISED", "HAPPY", "SMILE", "HAPPY"])
        self.assertEqual([c.motion for c in main.GREETING],
                         ["idle", "idle", "wave_right", "bow", "idle"])
        total = 0
        neutral = None
        for cue in main.GREETING:
            self.assertIn(cue.expression, EXPRESSIONS)
            frames = list(robot.play([(cue.motion, cue.seconds)]))
            total += len(frames)
            for pose in frames:
                self.assertTrue(all(SAFE_MIN_TICK <= tick <= SAFE_MAX_TICK
                                    for tick in pose.values()))
            if neutral is None:
                neutral = frames[-1]
            if cue.motion == "wave_right":
                self.assertTrue(any(p["leg_6_pitch1"] != neutral["leg_6_pitch1"] for p in frames))
            if cue.motion == "bow":
                self.assertTrue(any(p["neck_pitch1"] != neutral["neck_pitch1"] for p in frames))
            self.assertEqual(frames[-1], neutral)
        self.assertEqual(total, 8 * robot.fps)

    @patch.dict(os.environ, {}, clear=True)
    def test_no_portal_no_hardware(self):
        with patch("main.DynamixelDriver") as motor, patch("main.FaceDisplay") as face, \
             patch.object(Palmimo, "play_realtime") as play:
            main.run("greet")
            motor.assert_not_called()
            face.assert_not_called()
            self.assertEqual(play.call_count, len(main.GREETING))

    @patch.dict(os.environ, PALMIMO_APP_ID="test")
    def test_face_only(self):
        with patch("main.DynamixelDriver") as motor, patch("main.FaceDisplay") as face, \
             patch.object(Palmimo, "play_realtime") as play:
            face.return_value.set_expression.return_value = "OK"
            main.run("face")
            motor.assert_not_called()
            self.assertEqual([c.args[0] for c in face.return_value.set_expression.call_args_list],
                             [c.expression for c in main.GREETING])
            self.assertTrue(all(c.args[0][0][0] == "idle" for c in play.call_args_list))
            face.return_value.disconnect.assert_called_once()

    @patch.dict(os.environ, PALMIMO_APP_ID="test")
    @patch("main.DynamixelDriver")
    @patch("main.FaceDisplay")
    @patch("main.Palmimo")
    def test_portal_stop(self, factory, face, driver):
        robot = factory.return_value
        robot.set_expression.return_value = "OK"

        def interrupt(routine, callback):
            signal.raise_signal(signal.SIGTERM)
            callback({})
            robot.cancel.assert_called_once()
            raise MotionCancelled()

        robot.play_realtime.side_effect = interrupt
        main.run("greet")
        robot.play_realtime.assert_called_once()
        robot.disconnect.assert_called_once_with(park=True)

    @patch.dict(os.environ, PALMIMO_APP_ID="test")
    @patch("main.DynamixelDriver")
    @patch("main.FaceDisplay")
    @patch("main.Palmimo")
    def test_no_gesture_on_missing_face_reply(self, factory, face, driver):
        robot = factory.return_value
        robot.set_expression.return_value = ""
        with self.assertRaises(RuntimeError):
            main.run("greet")
        robot.play_realtime.assert_not_called()
        robot.disconnect.assert_called_once_with(park=False)

    def test_portal_command(self):
        spec = tomllib.loads(Path(__file__).with_name("palmimo.toml").read_text())
        self.assertEqual(spec["name"], "shiro-test")
        self.assertEqual(spec["devices"], ["motor_display"])
        self.assertEqual(spec["params"]["mode"]["default"], "greet")
        for mode in ("greet", "face", "preview"):
            self.assertIn(mode, spec["params"]["mode"]["choices"])
            argv = [word.format(mode=mode) for word in spec["command"]]
            self.assertEqual(argv, ["python", "main.py", "--mode", mode])


if __name__ == "__main__":
    unittest.main()
