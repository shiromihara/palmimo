"""にらめっこ • A round uses no servo bus or microphone."""
import contextlib
import json
import logging
import math
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path

from palmimo_sdk import FaceDisplay, HeadCamera, Speaker, SpeakerConfig
from palmimo_sdk.io.tts.base import TtsEngine

LOG = logging.getLogger("studio")
HERE = Path(__file__).resolve().parent
LINES = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
RATE = 24000


@dataclass(frozen=True)
class Cue:
    name: str
    face: str
    gap: float
    panel: int = -1

    @property
    def duration(self):
        return LINES[self.name]["samples"] / RATE + self.gap


TWISTS = (
    (Cue("sleep", "SLEEP", .48, 1), Cue("wake", "SURPRISED", .96, 2)),
    (Cue("nose", "THINKING", .4, 1), Cue("sneeze", "SURPRISED", .93, 2)),
    (Cue("cheese", "SMILE", .62, 1), Cue("cake", "LOVE", .95, 2)),
)


def script(round_number, photos):
    return (
        Cue("ready", "HAPPY", .35),
        Cue("brave", "ANGRY", .55, 0),
        Cue("go", "SURPRISED", 1.45, 1),
        Cue("wait", "THINKING", .42, 1),
        *TWISTS[round_number % len(TWISTS)],
        Cue("laugh", "LAUGH", .6, 2),
        Cue("victory", "HEART", .22),
    ) + ((Cue("snap", "HAPPY", .34),) if photos else ())


class Clips(TtsEngine):
    """Give the SDK a short prerecorded line instead of a network TTS call."""
    name = "studio-voice"

    def preflight(self, lang, *, fetch=True):
        if not (HERE / "voices.wav").is_file():
            raise RuntimeError("voices.wav missing")

    def load_voice(self, lang):
        return self

    def synthesize(self, text, wav_file):
        wav_file.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        if text == "ok":  # SDK's silent preflight
            wav_file.writeframes(bytes(2400))
            return
        line = LINES[text]
        with wave.open(str(HERE / "voices.wav"), "rb") as src:
            src.setpos(line["offset"])
            wav_file.writeframes(src.readframes(line["samples"]))


class Cancelled(Exception):
    pass


class NoCamera(Exception):
    pass


def encode(frame, small=False):
    import cv2

    if small:
        h, w = frame.shape[:2]
        frame = cv2.resize(frame, (400, round(400 * h / w)), interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72 if small else 94])
    if not ok:
        raise NoCamera
    return jpg.tobytes()


@dataclass(frozen=True)
class Quality:
    faces: int
    smiles: int
    sharp: float
    light: float
    framing: float

    def score(self, panel):
        # A crisp start, a held pose, then a grin. A missed grin is OK.
        smile_bonus = (0, .14, 1.85)[panel] * min(2, self.smiles)
        return (min(self.faces, 3) * 2.0 + self.sharp * 1.35 + self.light
                + self.framing * .5 + smile_bonus)


class Selector:
    """Keep at most one full resolution candidate for each story beat."""
    def __init__(self):
        import cv2
        cv2.setNumThreads(2)
        self.front = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        self.smile = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_smile.xml")
        self.best = [None] * 3
        self.had_face = False

    def quality(self, frame):
        import cv2
        import numpy as np
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (384, round(h * 384 / w)), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        rows, cols = gray.shape
        boxes = [] if self.front.empty() else self.front.detectMultiScale(
            cv2.equalizeHist(gray), scaleFactor=1.14, minNeighbors=5, minSize=(35, 35))
        # No identities or face crops are stored. Score the three largest faces.
        boxes = sorted(boxes, key=lambda box: int(box[2]) * int(box[3]), reverse=True)[:3]
        areas, centers, smiles = [], [], 0
        for x, y, width, height in boxes:
            tile = gray[y:y+height, x:x+width]
            areas.append(tile)
            centers.append(max(0, 1 - 2 * abs((x+width/2) / cols - .5)))
            if not self.smile.empty():
                mouth = cv2.resize(tile[height//2:], (112, 56))
                hits = self.smile.detectMultiScale(mouth, 1.15, 22, minSize=(32, 16))
                smiles += int(len(hits) > 0)
        if not areas:
            areas = [gray[rows//5:4*rows//5, cols//5:4*cols//5]]
        sharp = [min(1., math.log1p(cv2.Laplacian(a, cv2.CV_32F).var()) / 6.6) for a in areas]
        light = [max(0., 1 - abs(float(a.mean()) - 132) / 116) for a in areas]
        return Quality(len(boxes), smiles, float(np.mean(sharp)), float(np.mean(light)),
                       sum(centers) / max(1, len(centers)))

    def consider(self, frame, panel, moment=0):
        q = self.quality(frame)
        self.had_face |= bool(q.faces)
        # Prefer after "あっぷっぷ" and the punchline; don't label smile as fact.
        value = q.score(panel) + moment
        if self.best[panel] is None or value > self.best[panel][0]:
            self.best[panel] = (value, frame.copy(), q)

    def finish(self):
        if any(item is None for item in self.best):
            raise NoCamera("撮影中に映像が止まりました。もう一度お試しください。")
        items, self.best = self.best, [None] * 3
        # The final beat is a good default even if the smile detector is unsure.
        favorite = max(range(3), key=lambda i: items[i][2].score(2) + (0, .1, .55)[i])
        return [encode(item[1]) for item in items], favorite, self.had_face


class CameraFeed:
    """One SDK camera reader. A late frame is never carried into a new panel."""
    def __init__(self):
        self.last = None
        self.guard = threading.Lock()
        self.camera = HeadCamera()
        self.last_sample = 0.

    def frame(self, frame, timestamp):
        with self.guard:
            self.last = (timestamp, frame)

    def open(self, stop):
        try:
            self.camera.open()
            self.camera.add_consumer(self.frame)
            self.camera.start_drain()
            deadline = time.monotonic() + 5
            while self.last is None:
                if stop.wait(.04):
                    raise Cancelled
                if time.monotonic() >= deadline:
                    raise NoCamera("映像が届きません。カメラの接続を確認してください。")
        except (Cancelled, NoCamera):
            raise
        except Exception as exc:
            LOG.warning("Camera unavailable (%s)", type(exc).__name__)
            raise NoCamera("カメラを開けません。他のアプリを停止してから、もう一度お試しください。") from exc

    def sample(self, after):
        with self.guard:
            item = self.last
        if not item:
            return None
        timestamp, frame = item
        if time.monotonic() - timestamp > 2.5:
            raise NoCamera("カメラの映像が止まりました。接続を確認してください。")
        if timestamp < after or timestamp <= self.last_sample:
            return None
        self.last_sample = timestamp
        return frame

    def close(self):
        self.camera.close()
        with self.guard:
            self.last = None


class Performer:
    def __init__(self, demo, quiet):
        self.demo, self.quiet = demo, quiet
        self.display = self.speaker = None
        self.warnings = []

    def open(self):
        if self.demo:
            return
        try:
            self.display = FaceDisplay()
            self.display.connect()
            self.display.wake()
        except Exception as exc:
            self.drop_face(exc)
        if not self.quiet:
            try:
                self.speaker = Speaker(SpeakerConfig(lang="ja", device_name_hint="ReSpeaker",
                                                     say_timeout_s=5), engine=Clips())
                self.speaker.open()
            except Exception as exc:
                self.drop_voice(exc)

    def drop_face(self, exc):
        LOG.warning("Display unavailable (%s)", type(exc).__name__)
        self.warnings.append("お顔はスマホで表示します。")
        if self.display:
            with contextlib.suppress(Exception):
                self.display.disconnect()
        self.display = None

    def drop_voice(self, exc):
        LOG.warning("Playback unavailable (%s)", type(exc).__name__)
        self.warnings.append("音声はスマホで再生します。")
        if self.speaker:
            with contextlib.suppress(Exception):
                self.speaker.close()
        self.speaker = None

    def play(self, cue):
        if self.display:
            try:
                reply = self.display.set_expression(cue.face, hold_ms=int(cue.duration * 1000) + 700)
                if not reply or reply.upper().startswith("ERR"):
                    raise RuntimeError("Face reply")
            except Exception as exc:
                self.drop_face(exc)
        if self.speaker:
            try:
                return self.speaker.say(cue.name)
            except Exception as exc:
                self.drop_voice(exc)
        return None

    def close(self):
        if self.speaker:
            with contextlib.suppress(Exception):
                self.speaker.stop()
                self.speaker.close()
        if self.display:
            with contextlib.suppress(Exception):
                self.display.idle()
            with contextlib.suppress(Exception):
                self.display.disconnect()


def perform(number, photos, demo, quiet, stop, report):
    """Run one bounded performance. Camera closes before the final applause."""
    actor = Performer(demo, quiet)
    feed = None
    selector = None
    result = None
    try:
        actor.open()
        if stop.is_set():
            raise Cancelled
        if photos and not demo:
            selector = Selector()
            feed = CameraFeed()
            feed.open(stop)
        for cue in script(number, photos):
            if stop.is_set():
                raise Cancelled
            if cue.name == "victory" and feed:
                feed.close()
                feed = None
                report(preview=None, camera=False)
                result = selector.finish()
            handle = actor.play(cue)
            t0 = time.monotonic()
            report(cue=cue.name, face=cue.face, panel=cue.panel, warning=" ".join(actor.warnings),
                   phone_audio=not quiet and not actor.speaker, camera=bool(feed))
            next_sample = t0
            while time.monotonic() - t0 < cue.duration:
                if stop.is_set():
                    raise Cancelled
                now = time.monotonic()
                if handle and not handle.is_alive() and handle.error:
                    actor.drop_voice(handle.error)
                    handle = None
                    report(phone_audio=True, warning=" ".join(actor.warnings))
                if feed and now >= next_sample:
                    frame = feed.sample(t0)
                    if frame is not None:
                        if cue.panel >= 0:
                            preferred = .66 if cue.name == "go" and now - t0 > 1.25 else 0.
                            if cue.name in ("wake", "sneeze", "cake") and now - t0 > .7:
                                preferred = .32
                            selector.consider(frame, cue.panel, preferred)
                        report(preview=encode(frame, small=True))
                        next_sample = now + .17
                stop.wait(.03)
            if handle and handle.is_alive():
                handle.stop()
        if photos and demo:
            result = ([], 2, True)  # only the browser renders illustrated demo panels
        return result
    finally:
        try:
            if feed:
                feed.close()
        finally:
            actor.close()
