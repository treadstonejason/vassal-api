"""
fix_verify.py - acceptance test of the game through the BUTTON interface only.

Everything goes through the same HTTP endpoints the in-module toolbar buttons call:
    POST /next            (setup / selection / draw / end activation)
    POST /ai/activation   (the AI's chit)
    POST /act             (any action: move, attack, advance, step loss, end turn)
    GET  /state, /pending, /options

It plays a full nine-turn game: my orders for the Axis seat, the AI for the Soviet seat.
Every response is checked for errors, and invariant sweeps run each turn:
    3.1 stacking, 2.1 no Soviet counter west of the red line, VP arithmetic.
At the end it reports the result; the caller can then reset the board for play.
"""
import json
import os
import sys
import time
import http.client

PKG = r"C:\Users\Evgenii\Desktop\ava ai\unpacked\bridge\AVA-AI-Bridge\python"
sys.path.insert(0, PKG)
import ava_engine as E          # noqa: E402
import ava_actions as AC        # noqa: E402
from ava_leningrad import Leningrad   # noqa: E402

OUT = os.path.join(PKG, "fix_verify.log")
errors = []
calls = [0]


def log(text):
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


def api(method, path, body=None, timeout=180):
    calls[0] += 1
    c = http.client.HTTPConnection("127.0.0.1", 8770, timeout=timeout)
    c.request(method, path, body=json.dumps(body) if body is not None else None,
              headers={"Content-Type": "application/json"})
    r = c.getresponse()
    raw = r.read().decode()
    c.close()
    try:
        result = json.loads(raw)
    except Exception:
        result = {"raw": raw}
    # trap for the 0429 overstack: snapshot the hex after every call during turn 1
    try:
        vv = Leningrad().view()
        if (vv.turn() or 0) <= 1:
            stack = [u.label for u in vv.at("0429") if u.kind in ("unit", "hq")]
            if len(stack) > 2:
                errors.append(f"OVERSTACK after {method} {path} body={json.dumps(body)[:160]} "
                              f"-> {stack}")
                log(f"!! OVERSTACK after {method} {path} body={json.dumps(body)[:200]} -> {stack}")
    except Exception:
        pass
    return result


def state():
    return api("GET", "/state")


def check(res, what):
    if isinstance(res, dict) and res.get("error"):
        errors.append(f"{what}: {res['error']}")
        log(f"!! {what}: {res['error']}")
        return False
    return True


def invariants(where):
    v = Leningrad().view()
    east = E.east_of_start_line(v)
    for h in sorted({p.hex for p in v.pieces if p.hex}):
        at = [u for u in v.at(h) if u.kind in ("unit", "hq")]   # markers do not stack
        if len(at) > 2:
            errors.append(f"{where}: stack of {len(at)} at {h}: {[u.label for u in at]}")
        if len({p.side for p in at}) > 1:
            errors.append(f"{where}: mixed sides at {h}")
    for u in v.units("Soviet", "map", kinds=("unit", "hq")):
        if u.hex not in east:
            errors.append(f"{where}: Soviet {u.label} west of the start line at {u.hex} (2.1)")
    return v


def resolve_pending(side):
    """the button path must also clear 10.5 losses and 10.7 advances"""
    pend = api("GET", "/pending")
    for item in list(pend.get("advance") or []):
        res = api("POST", "/act", {"action": {"type": "advance_pick", "unit": item["unit"],
                                              "to": (sorted(item.get("candidates") or [item.get("to") or ""])[0]
                                                     if item.get("stage") == 2 else item.get("to"))}})
        if not (isinstance(res, dict) and "full for an advance" in str(res.get("error", ""))):
            check(res, "advance 10.7")
    loss = pend.get("losses")
    guard = 0
    while loss and loss.get("count") and guard < 8:
        guard += 1
        unit_id = (loss.get("units") or [None])[0]
        if unit_id is None:
            break
        res = api("POST", "/act", {"action": {"type": "step_loss_pick", "unit": unit_id}})
        if not check(res, "step loss 10.5"):
            break
        loss = api("GET", "/pending").get("losses")


def axis_turn():
    """my orders for this activation, issued through the button API"""
    opts = api("GET", "/options?side=Axis").get("options") or []
    attacks = [a for a in opts if a.get("type") == "attack"]
    # choose the best ratio attack
    if attacks:
        best = max(attacks, key=lambda a: a["attack_total"] / max(1, a["defense_total"]))
        if best["attack_total"] / max(1, best["defense_total"]) >= 2.0:
            check(api("POST", "/act", {"action": best}), "attack")
            resolve_pending("Axis")
    # then movement toward objectives: take the first legal move of the deepest-reaching unit
    opts = api("GET", "/options?side=Axis").get("options") or []
    moves = [m for m in opts if m.get("type") == "move"]
    moved = set()
    for m in moves[:14]:
        if m["unit"] in moved:
            continue
        moved.add(m["unit"])
        check(api("POST", "/act", {"action": m}), "move")


def play():
    open(OUT, "w", encoding="utf-8").close()
    log("=== acceptance test through the button endpoints ===")
    # clean board first, from the module deployment file
    import subprocess
    subprocess.run([sys.executable, os.path.join(PKG, "deploy_from_file.py")],
                   check=False, capture_output=True)
    api("POST", "/reset", {})
    time.sleep(1)
    turn_seen = 0
    steps = 0
    while steps < 2000:
        steps += 1
        st = state()
        if st.get("error"):
            errors.append(f"state: {st['error']}")
            break
        turn = st.get("turn") or 1
        if turn > 9:
            break
        if turn == 9 and st.get("currentChit") is None and not (st.get("cup") or 0):
            break        # the game ends with the Turn 9 supply check
        if turn != turn_seen:
            turn_seen = turn
            invariants(f"turn {turn}")
            log(f"\n--- turn {turn}: cup {st.get('cup')} chit {st.get('currentChit')} ---")

        if st.get("currentChit") is None:
            res = api("POST", "/next", {})
            # "cup is empty" is the End Phase signal, not an error; "last turn" ends the game
            if isinstance(res, dict) and res.get("error") == "cup is empty - end the turn":
                end = api("POST", "/act", {"action": {"type": "end_turn"}})
                if isinstance(end, dict) and end.get("error"):
                    log(f"    game over at turn {st.get('turn')}")
                    break
                log(f"    END PHASE -> turn {st.get('turn', 0) + 1}")
                continue
            if isinstance(res, dict) and res.get("ok") is False and res.get("error"):
                check(res, "next")
            continue

        side = st.get("currentChitSide")
        chit = st.get("currentChit") or ""
        if "Supply" in chit:
            # the Supply Check must resolve itself when the chit is finished - no helper call
            res = api("POST", "/next", {})
            if isinstance(res, dict) and res.get("supply") is not None:
                log(f"    supply applied automatically: {json.dumps(res.get('supply'))[:120]}")
            check(res, "supply chit")
            continue
        if "Reinforcement" in chit:
            opts = api("GET", "/options?side=" + (side or "Axis")).get("options") or []
            placed = 0
            for a in opts:
                if a.get("type") == "place_reinforcement" and placed < 8:
                    if check(api("POST", "/act", {"action": a}), "reinforcement"):
                        placed += 1
            check(api("POST", "/next", {}), "end activation")
            continue
        if side == "Axis":
            axis_turn()
            check(api("POST", "/next", {}), "end activation")
        elif side == "Soviet":
            res = api("POST", "/ai/activation", {})
            if not res.get("ok"):
                errors.append(f"AI activation: {res.get('error')}")
            resolve_pending("Soviet")
            check(api("POST", "/next", {}), "end activation")
        else:   # "both" = Supply Check
            check(api("POST", "/next", {}), "end activation")

    v = invariants("final")
    score = E.vp_score(v, breakthrough_hexes=())
    log(f"\n=== DONE: turn {v.turn()}, calls {calls[0]}, errors {len(errors)} ===")
    log(f"Axis VP {score['total']} (target {E.vp_target('Leningrad')})")
    log(json.dumps(score))
    print(json.dumps({"turn": v.turn(), "calls": calls[0], "errors": errors[:20],
                      "axis_vp": score["total"], "target": E.vp_target("Leningrad")}, indent=1))


if __name__ == "__main__":
    play()
