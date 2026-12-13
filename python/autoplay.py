"""
autoplay.py - the AI plays BOTH sides of a complete Leningrad game on the live VASSAL module.

It uses the very same game director as human play (ava_control.Controller), so setup, the
surprise attack, selection, random draws, activations, combat, supply, fortresses,
reinforcements, the End Phase, city control and victory are all exactly what a human game
does. Everything appears in VASSAL's chat as it happens.

Start a Leningrad game in VASSAL (the AI module), make sure the AI sidecar is NOT running,
then:

    python autoplay.py                  # a pause of 1 s between chits so you can watch
    python autoplay.py --delay 0        # as fast as it goes
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ava_control import Controller      # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between chits")
    ap.add_argument("--max-steps", type=int, default=2000)
    args = ap.parse_args()
    ctl = Controller(ai_sides={"Axis", "Soviet"})
    ctl.say("=== autoplay: the AI plays both sides; watch the board ===")
    for _ in range(args.max_steps):
        r = ctl.next_step()
        if r.get("over"):
            break
        if not r.get("ok", True):
            ctl.say(f"autoplay stopped: {r.get('error')}")
            break
        time.sleep(args.delay)
    s = ctl.state()
    print("final:", s.get("over"))


if __name__ == "__main__":
    main()
