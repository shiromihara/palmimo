"""Optional build step. Runtime uses only the bundled PCM and timing file.
uv run --no-project --python 3.13 --with pyopenjtalk-plus==0.4.1.post8 python make_voice.py
Voice: HTS Voice Mei, MMDAgent Project Team, CC BY 3.0. See README.
"""
import json
import wave
from pathlib import Path

import numpy as np

# caption, pronunciation, speed, pitch (semitones)
SCRIPT = {
    "ready": ("ぼくと にらめっこしよう！", "ぼくと、にらめっこしよう！", 1.04, 1.8),
    "brave": ("ぜったい、わらわないぞ！", "ぜったい、わらわないぞお！", 0.99, 0.7),
    "go": ("せーの、あっぷっぷ！", "せーのっ、あっぷっぷ！", 0.94, 2.2),
    "wait": ("むむむ… まだまだ！", "むむむ。まだまだっ！", 1.03, -1.4),
    "sleep": ("すぅ… ぐぅ…", "すうう、ぐうう。", 0.72, -3.7),
    "wake": ("あっ！ ごめん、ねてた！", "あっ、ごめん！ ねてた！", 1.08, 2.2),
    "nose": ("なんだか、おはなが…", "なんだか、おはなが、むずむず。", 1.12, 0.2),
    "sneeze": ("へっ、へっ… へっくしょん！", "へっ、へっ、へっくしょーん！", 1.06, 2.3),
    "cheese": ("はい、チーズ…", "はーい、チーズ。", 0.92, 1.6),
    "cake": ("ケーキ！ たべたーい！", "ケーキ！ たべたーい！", 1.03, 2.4),
    "laugh": ("ぷぷっ！ まいりました！", "ぷぷっ！ あははは。まいりました！", 1.12, 1.8),
    "victory": ("きみの かち！", "きみの、かち！", 0.99, 2.6),
    "snap": ("とれたよ！", "とれたよ！", 1.01, 2.0),
}
RATE = 24000
HERE = Path(__file__).resolve().parent


def ding(freq, seconds):
    t = np.arange(int(RATE * seconds)) / RATE
    return np.sin(2 * np.pi * freq * t) * np.exp(-t * 13) * np.minimum(1, 100 * t) * 0.22


def build():
    import pyopenjtalk

    lines = {}
    with wave.open(str(HERE / "voices.wav"), "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for name, (caption, script, speed, pitch) in SCRIPT.items():
            raw, sr = pyopenjtalk.tts(script, speed=speed, half_tone=pitch)
            assert sr == RATE * 2
            active = np.flatnonzero(np.abs(raw) > 90)
            raw = raw[max(0, active[0]-2400):active[-1]+4800]
            # Soft low-pass, then halve sample rate and tame peaks.
            x = np.convolve(raw, np.array([1, 4, 6, 4, 1]) / 16, "same")[::2]
            x = 0.74 * np.tanh(x * (1.2 / max(1, np.max(np.abs(x)))))
            if name == "snap":
                x = np.concatenate([ding(880, 0.14), ding(1318, 0.24), x])
            if name == "ready":
                x = np.concatenate([ding(660, 0.12), ding(988, 0.18), x])
            lines[name] = dict(caption=caption, offset=output.tell(), samples=len(x))
            output.writeframes((x * 32767).astype("<i2").tobytes())
            print(name, round(len(x) / RATE, 2), caption)
    (HERE / "lines.json").write_text(json.dumps(lines, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    build()
