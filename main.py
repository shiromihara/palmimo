"""shiro-test — Palmimo が目を覚まし、右前脚を振っておじぎします。"""

import argparse
import logging
import os
import time
from dataclasses import dataclass

from palmimo_sdk import DynamixelDriver, FaceDisplay, MotionCancelled, Palmimo, shutdown

log = logging.getLogger("shiro-test")


@dataclass(frozen=True)
class Cue:
    expression: str
    motion: str
    seconds: float
    caption: str


# SDK 標準の一回動作。前脚を地面に戻してからおじぎに移る。
GREETING = (
    Cue("SLEEPY", "idle", 1.90, "まだ、ねむい…"),
    Cue("SURPRISED", "idle", 0.85, "あっ！"),
    Cue("HAPPY", "wave_right", 2.35, "おはよう！"),
    Cue("SMILE", "bow", 2.10, "よろしくね。"),
    Cue("HAPPY", "idle", 0.80, "にっこり。"),
)


def greet(robot: Palmimo, mode: str, stop: shutdown.StopRequest) -> None:
    def check_stop(_positions: dict[str, int]) -> None:
        if stop.is_set():
            robot.cancel()  # SDK がフレームの境界で MotionCancelled を送出

    for cue in GREETING:
        if stop.is_set():
            return
        motion = "idle" if mode == "face" else cue.motion
        log.info("%s  [%s / %s]", cue.caption, cue.expression, motion)
        reply = robot.set_expression(cue.expression, hold_ms=round(cue.seconds * 1000) + 600)
        if mode != "preview" and (not reply or reply.upper().startswith("ERR")):
            raise RuntimeError(f"表情の表示を確認できませんでした: {cue.expression} ({reply!r})")
        if stop.is_set():
            return
        robot.play_realtime([(motion, cue.seconds)], callback=check_stop)


def run(mode: str) -> None:
    # Portal 以外（手元の Mac など）ではシリアルポートに触れない。
    if mode != "preview" and not os.environ.get("PALMIMO_APP_ID"):
        log.info("Portal 外のため preview に切り替えます。")
        mode = "preview"
    log.info("寝起きのごあいさつ / %s", mode)
    robot = Palmimo(
        display=FaceDisplay() if mode != "preview" else None,
        driver=DynamixelDriver() if mode == "greet" else None,
    )
    stop = shutdown.StopRequest()
    with shutdown.stop_flag_on_signals(stop):
        # バス異常などの例外時は、追加の脚動作を送らずに解放する。
        return_legs = False
        try:
            if mode != "preview" and not stop.is_set():
                robot.connect()
            try:
                greet(robot, mode, stop)
            except MotionCancelled:
                if not stop.is_set():
                    raise
            return_legs = True
        finally:
            shutdown.park(robot, legs=return_legs)
    log.info("停止しました。" if stop.is_set() else "done")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preview", "face", "greet"), default="preview")
    # 参加者ガイドにある従来のログテストは、実機の操作と分離する。
    parser.add_argument("--message")
    parser.add_argument("--repeat", type=int, choices=range(1, 11))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.message is not None or args.repeat is not None:
        count = args.repeat or 3
        for i in range(1, count + 1):
            log.info("[%d/%d] %s", i, count, args.message or "こんにちは、Palmimo!")
            time.sleep(1)
        log.info("done")
        return
    run(args.mode)


if __name__ == "__main__":
    main()
