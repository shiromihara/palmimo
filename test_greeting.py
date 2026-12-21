"""Offline regression suite for the photo-studio version of shiro-test."""
import io
import json
import os
import signal
import socket
import tempfile
import threading
import time
import tomllib
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import cv2
import numpy as np
from palmimo_sdk.io.display import EXPRESSIONS
from palmimo_sdk import Speaker, SpeakerConfig

import main
import photo_game as game

HERE = Path(__file__).resolve().parent


class ManifestTests(unittest.TestCase):
    def test_portal_command_and_assets(self):
        data = tomllib.loads((HERE/"palmimo.toml").read_text())
        self.assertEqual(data["name"], "shiro-test")
        self.assertEqual(set(data["devices"]), {"audio", "motor_display", "camera"})
        defaults = {k: v["default"] for k, v in data["params"].items()}
        args = [v.format(**defaults) for v in data["command"]]
        self.assertEqual(args, ["python", "main.py", "--port", "8765"])
        self.assertEqual(data["url"].format(host="test.local", **defaults), "http://test.local:8765/")
        for fname, _ in main.ASSETS.values():
            self.assertTrue((HERE / fname).is_file())
        for f in ["main.py", "photo_game.py"]:
            body = (HERE/f).read_text()
            for item in ("DynamixelDriver", "Microphone(", "MicStream("):
                self.assertNotIn(item, body)

    def test_startup_without_hardware(self):
        for portal in [True, False]:
            env = {"PALMIMO_APP_ID": "test.shiro-test"} if portal else {}
            with patch.dict(os.environ, env, clear=True), patch("sys.platform", "linux"), \
                 patch("sys.argv", ["main.py","--port","8765"]), patch("main.Server") as server, \
                 patch("signal.signal") as trap, patch("photo_game.HeadCamera") as camera, \
                 patch("photo_game.FaceDisplay") as display, patch("photo_game.Speaker") as speaker, \
                 self.assertLogs("studio", level="INFO"):
                def finish():
                    trap.call_args.args[1](signal.SIGTERM, None)
                server.return_value.__enter__.return_value.handle_request.side_effect = finish
                main.main()
                self.assertEqual(server.call_args.args[0], ("0.0.0.0" if portal else "127.0.0.1", 8765))
                camera.assert_not_called()
                display.assert_not_called()
                speaker.assert_not_called()

    def test_all_cues_and_pcm(self):
        with wave.open(str(HERE/"voices.wav"), "rb") as track:
            self.assertEqual((track.getframerate(), track.getnchannels(), track.getsampwidth()),
                             (game.RATE, 1, 2))
            self.assertEqual(track.getnframes(), sum(s["samples"] for s in game.LINES.values()))
        for i in range(3):
            sequence = game.script(i, True)
            self.assertEqual({s.panel for s in sequence}, {-1, 0, 1, 2})
            self.assertTrue(19 < sum(s.duration for s in sequence) < 23)
            for cue in sequence:
                self.assertIn(cue.face, EXPRESSIONS)
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wav:
                    game.Clips().synthesize(cue.name, wav)
                with wave.open(io.BytesIO(buf.getvalue()), "rb") as wav:
                    self.assertEqual(wav.getnframes(), game.LINES[cue.name]["samples"])
                    self.assertTrue(any(wav.readframes(wav.getnframes())))

    def test_sdk_audio_offline(self):
        player = MagicMock()
        player.start.return_value.returncode = 0
        player.start.return_value.communicate.return_value = (b"",b"")
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {"PALMIMO_LOCK_DIR":td}):
            speaker = Speaker(SpeakerConfig(lang="ja"), engine=game.Clips(), player=player)
            try:
                speaker.open()
                h = speaker.say("wake")
                h.join(3)
                self.assertFalse(h.is_alive())
                self.assertIsNone(h.error)
                player.start.assert_called_once()
            finally:
                speaker.close()


def frame(n):
    a = np.full((240, 320, 3), 75 + n * 15, dtype=np.uint8)
    a[50:150, 75:220:6] = 220
    return a


class VisionTests(unittest.TestCase):
    def test_sharpness_matters(self):
        s = game.Selector()
        a = frame(2)
        soft = cv2.GaussianBlur(a, (21,21), 8)
        self.assertGreater(s.quality(a).sharp, s.quality(soft).sharp)
        s.consider(a, 0)
        s.consider(soft, 0)
        np.testing.assert_array_equal(s.best[0][1], a)

    def test_smile_tiebreak(self):
        s = game.Selector()
        neutral = game.Quality(1,0,.8,.9,.7)
        smile = game.Quality(1,1,.75,.9,.7)
        self.assertLess(smile.score(0), neutral.score(0))
        self.assertGreater(smile.score(2), neutral.score(2))
        with patch.object(s, "quality", side_effect=[neutral,neutral,smile,neutral]):
            for n, beat in enumerate([0,1,2,2]):
                s.consider(frame(n),beat)
        imgs,best,face = s.finish()
        self.assertTrue(face)
        self.assertEqual(best,2)
        self.assertEqual(len(set(imgs)),3)
        self.assertTrue(all(b.startswith(b"\xff\xd8") for b in imgs))
        self.assertEqual(imgs[2],game.encode(frame(2)))
        self.assertEqual(s.best,[None]*3)

    def test_no_face_and_missing_frame(self):
        s = game.Selector()
        s.consider(frame(0),0)
        with self.assertRaises(game.NoCamera):
            s.finish()
        for n in (1,2):
            s.consider(frame(n),n)
        payload,_,face = s.finish()
        self.assertFalse(face)
        self.assertEqual(len(payload),3)

    def test_stale_or_repeated_frame_is_not_reused(self):
        with patch("photo_game.HeadCamera"):
            feed = game.CameraFeed()
            now = time.monotonic()
            feed.frame(frame(1), now)
            self.assertIsNone(feed.sample(now+.1))
            self.assertIsNotNone(feed.sample(now-.1))
            self.assertIsNone(feed.sample(now-.1))
            feed.frame(frame(0), now-5)
            with self.assertRaises(game.NoCamera):
                feed.sample(now-.1)
            feed.close()
            self.assertIsNone(feed.last)


class FastClock:
    def __init__(self):
        self.now = 1.
        self.cancel = False

    def is_set(self):
        return self.cancel

    def wait(self, delay):
        self.now += delay
        return self.cancel


class RoundTests(unittest.TestCase):
    def test_demo_and_play_only_no_camera(self):
        for demo, photos in [(True,True),(True,False),(False,False)]:
            clk = FastClock()
            with patch("photo_game.time.monotonic", lambda:clk.now), \
                 patch("photo_game.FaceDisplay") as face, patch("photo_game.HeadCamera") as camera, \
                 patch("photo_game.Speaker") as speaker:
                face.return_value.set_expression.return_value = "OK"
                result = game.perform(0,photos,demo,True,clk,lambda **kw:None)
                camera.assert_not_called()
                speaker.assert_not_called()
                if demo:
                    face.assert_not_called()
                else:
                    face.return_value.disconnect.assert_called_once()
                self.assertEqual(result is not None,photos)

    def test_capture_and_release(self):
        clk = FastClock()
        seen = []
        with patch("photo_game.time.monotonic",lambda:clk.now), \
             patch("photo_game.CameraFeed") as feed, patch("photo_game.FaceDisplay") as face:
            feed.return_value.sample.side_effect = lambda t:frame(int(t)%5)
            face.return_value.set_expression.return_value = "OK"
            images,_,_ = game.perform(0,True,False,True,clk,lambda **kwargs:seen.append(kwargs))
            feed.return_value.close.assert_called_once()
            face.return_value.disconnect.assert_called_once()
            self.assertEqual(len(images),3)
            self.assertTrue(any(k.get("preview") for k in seen))
            self.assertFalse(seen[-1]["camera"])

    def test_midgame_cancel_releases_devices(self):
        clk = FastClock()
        def interrupt(**status):
            if status.get("cue") == "go":
                clk.cancel = True
        with patch("photo_game.time.monotonic",lambda:clk.now), \
             patch("photo_game.CameraFeed") as feed, patch("photo_game.FaceDisplay") as face, \
             patch("photo_game.Speaker") as speaker:
            face.return_value.set_expression.return_value = "OK"
            feed.return_value.sample.return_value = frame(1)
            with self.assertRaises(game.Cancelled):
                game.perform(0,True,False,False,clk,interrupt)
            feed.return_value.close.assert_called_once()
            speaker.return_value.stop.assert_called_once()
            speaker.return_value.close.assert_called_once()
            face.return_value.disconnect.assert_called_once()

    def test_camera_error_is_recoverable(self):
        with patch("photo_game.HeadCamera") as cam, patch("photo_game.FaceDisplay") as face, \
             self.assertLogs("studio",level="WARNING"):
            cam.return_value.open.side_effect=OSError("busy")
            with self.assertRaises(game.NoCamera):
                game.perform(0,True,False,True,threading.Event(),lambda **k: None)
            cam.return_value.close.assert_called_once()
            face.return_value.disconnect.assert_called_once()

    def test_missing_speaker_and_face_continue(self):
        clk = FastClock()
        seen=[]
        with patch("photo_game.time.monotonic",lambda:clk.now), \
             patch("photo_game.FaceDisplay",side_effect=OSError), \
             patch("photo_game.Speaker",side_effect=OSError), self.assertLogs("studio",level="WARNING"):
            game.perform(1,False,False,False,clk,lambda **kw:seen.append(kw))
        self.assertTrue(all(i["phone_audio"] for i in seen))
        self.assertEqual(seen[-1]["cue"],"victory")
        self.assertTrue(any(i["cue"]=="sneeze" for i in seen))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.studio=main.Studio(False)
        self.addCleanup(self.studio.close)

    def req(self,path,body=None,auth=True,origin="http://test.local:8765"):
        # Real request parser/response over a private socket pair; no listening interface.
        client,sock=socket.socketpair()
        method="GET" if body is None else "POST"
        data=json.dumps(body).encode() if body is not None else b""
        headers=[f"{method} {path} HTTP/1.0", "Host: test.local:8765", f"Origin: {origin}",
                 "Content-Type: application/json", f"Content-Length: {len(data)}"]
        if auth:
            headers.append("Authorization: Bearer "+self.studio.token)
        with client,sock:
            client.settimeout(4)
            client.sendall(("\r\n".join(headers)+"\r\n\r\n").encode()+data)
            def answer():
                try:
                    main.Handler(sock, ("127.0.0.1",1234), SimpleNamespace(studio=self.studio))
                finally:
                    sock.shutdown(socket.SHUT_WR)
            thread=threading.Thread(target=answer, daemon=True)
            thread.start()
            response=b"".join(iter(lambda:client.recv(32768),b""))
            thread.join(1)
        header,raw=response.split(b"\r\n\r\n",1)
        self.assertIn(b"no-store",header)
        return int(header.split()[1]),raw

    def test_full_asset_responses(self):
        for url,(file,_) in main.ASSETS.items():
            status, data = self.req(url, auth=False)
            self.assertEqual(status,200)
            self.assertEqual(data,(HERE/file).read_bytes())

    def test_auth_and_origin(self):
        self.assertEqual(self.req("/",auth=False)[0],200)
        for path in ("/api/state","/api/preview","/api/photo/0000000000000000/0"):
            self.assertEqual(self.req(path,auth=False)[0],401)
        for path in ("/api/start","/api/cancel","/api/delete"):
            self.assertEqual(self.req(path,{},False)[0],401)
        self.assertEqual(self.req("/api/start",{},origin="http://other.local")[0],403)
        self.assertEqual(self.req("/api/start",{"photos":"true","quiet":False})[0],400)
        self.assertEqual(self.req("/../main.py")[0],404)
        self.assertIsNone(self.studio.worker)
        status,raw=self.req("/api/login",{"pin":self.studio.code},False)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)["token"],self.studio.token)

    def test_pin_throttling(self):
        for _ in range(6):
            self.assertEqual(self.studio.login("bad")[0],403)
        self.assertEqual(self.studio.login(self.studio.code)[0],429)

    def test_http_results_and_delete(self):
        with patch("main.perform",return_value=([b"one",b"two",b"three"],1,True)):
            self.assertEqual(self.req("/api/start",{"photos":True,"quiet":False})[0],200)
            self.studio.worker.join(1)
        state=json.loads(self.req("/api/state")[1])
        key=state["result"]
        self.assertEqual(state["album"][0]["best"],1)
        self.assertEqual(self.req("/api/photo/"+key+"/1"),(200,b"two"))
        self.assertEqual(self.req("/api/photo/"+key+"/1",auth=False)[0],401)
        self.assertEqual(self.req("/api/delete",{"id":key})[0],200)
        self.assertEqual(self.req("/api/photo/"+key+"/1")[0],404)
        self.assertFalse(self.studio.album)

    def test_cancel_discards_all_candidates_and_blocks_overlap(self):
        def slow(n,photos,demo,quiet,stop,report):
            stop.wait(2)
            return ([b"a"]*3,0,False)
        with patch("main.perform",side_effect=slow):
            self.assertTrue(self.studio.start(True,True))
            self.assertFalse(self.studio.start(True,True))
            self.assertEqual(self.req("/api/cancel",{})[0],200)
            self.studio.worker.join(1)
            self.assertEqual(self.studio.snapshot()["phase"],"idle")
            self.assertFalse(self.studio.album)

    def test_expiry_capacity_and_shutdown(self):
        with patch("main.perform",return_value=([b"ok"]*3,0,True)):
            for _ in range(8):
                self.studio.start(True,True)
                self.studio.worker.join(1)
            self.assertEqual(len(self.studio.album),6)
            later=time.monotonic()+1801
            with patch("main.time.monotonic",return_value=later):
                self.assertFalse(self.studio.snapshot()["album"])
            self.studio.start(True,True)
            self.studio.worker.join(1)
            self.studio.close()
            self.assertFalse(self.studio.album)


if __name__=="__main__":
    unittest.main()
