"""Does the bridge actually play? Moves, chits, flips, dice — in my own VASSAL window."""
import os, sys, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
import ava_leningrad as A
from ava_leningrad import Leningrad

g = Leningrad(side="Soviet")
v = g.view()
log0 = g.b.log()["next"]

def say(msg): print(msg)

# ---------------------------------------------------------------- 1. move a unit
u = next(x for x in v.units("Soviet", "map") if x.label == "8A23T")
dest = next(iter([h for h in v.reachable(u) if h != u.hex]))
say(f"\n1. move {u.label} {u.hex} -> {dest}")
try:
    r = g.move(u, dest)
    say(f"   ok={r.get('ok')}  now at {r['piece'].get('location')}")
except Exception as e:
    say(f"   FAILED: {e}")
v = g.view()
say(f"   view says 8A23T is at {v.by_id[u.id].hex}")

# ---------------------------------------------------------------- 2. flip (step loss)
say(f"\n2. flip {u.label}")
try:
    r = g.flip(v.by_id[u.id])
    say(f"   changed={r.get('changed')} flipped={v.by_id[u.id].flipped} -> now {r['piece'].get('properties',{}).get('_Level')}")
    g.flip(v.by_id[u.id])   # restore
except Exception as e:
    say(f"   FAILED: {e}")

# ---------------------------------------------------------------- 3. dice
say("\n3. roll the module's 1d6")
try:
    say(f"   rolled {g.roll()}")
except Exception as e:
    say(f"   FAILED: {e}")

# ---------------------------------------------------------------- 4. chit into the cup
say("\n4. selection phase: put a Soviet chit in the cup")
chit = next((c for c in g.view().chits("Soviet") if c.name.lower() == "8a chit"), None)
say(f"   chosen chit: {chit.name if chit else None} (id={chit.id if chit else None})")
try:
    g.chit_to_cup(chit)
    v = g.view()
    say(f"   cup now: {v.cup()}")
    say(f"   chit box now: {v.by_id[chit.id].box}")
except Exception as e:
    say(f"   FAILED: {e}")

# ---------------------------------------------------------------- 5. draw it
say("\n5. draw the chit")
try:
    cid = g.draw_chit()
    say(f"   draw_chit -> {cid}")
    v = g.view()
    cur = v.current_chit()
    say(f"   current_chit: {cur.name if cur else None} box={cur.box if cur else None}")
except Exception as e:
    say(f"   FAILED: {e}")

# ---------------------------------------------------------------- 6. run the example bot on it
say("\n6. example_bot.handle_chit on the drawn chit")
try:
    import example_bot
    v = g.view()
    cur = v.current_chit()
    if cur:
        example_bot.handle_chit(g, cur, live=False)
    else:
        say("   no chit to handle")
except Exception as e:
    import traceback; traceback.print_exc()

# ---------------------------------------------------------------- 7. finish the chit
say("\n7. finish the chit into the used box")
try:
    cur = g.view().current_chit()
    if cur:
        g.finish_chit(cur, "Soviet")
        v = g.view()
        say(f"   chit box now: {v.by_id[cur.id].box}")
    else:
        say("   nothing to finish")
except Exception as e:
    say(f"   FAILED: {e}")

# ---------------------------------------------------------------- 8. log the whole thing
say("\n8. move log written by the bridge:")
for line in g.b.log(log0)["lines"]:
    say("   " + line["text"][:150])
