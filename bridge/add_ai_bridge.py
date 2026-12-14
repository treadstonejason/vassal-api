#!/usr/bin/env python3
"""
Make a copy of a VASSAL module (.vmod) with the AI Bridge built in.

    python add_ai_bridge.py "AVA-v1_31_3_.vmod"                  -> AVA-v1_31_3_-AI.vmod
    python add_ai_bridge.py in.vmod out.vmod --port 8765

The original module is never modified. The copy keeps the same module name and
version, so it can still play online against people using the original.
Needs the folder aibridge/ (compiled .class files) next to this script.
"""
import argparse
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CLASS_DIR = os.path.join(HERE, "aibridge")
TAG = "aibridge.AiBridge"
BADGE_IMAGE = "ai_attacked.png"
BADGE_FILE = os.path.join(HERE, "assets", BADGE_IMAGE)

# The "Attacked" badge: a Layer trait (VASSAL type emb2) on every unit and HQ. Its right-click
# menu gets "Mark attacked" (Ctrl+Shift+A, toggles) and "Clear attacked" (Ctrl+Shift+Z); the
# AI sidecar puts it on every unit that attacks and clears it when the next combat segment
# starts (10.1). Field order follows VASSAL.counters.Embellishment.myGetType(): activate
# command/modifiers/key, up x3, down x3, reset command/key/level, draw-underneath, x/y offset,
# images, level names (empty: a level name would rename the unit), loop, layer name (gives the
# properties Attacked_Active / Attacked_Level), random key/text, follow property, property name,
# first level, version, always-active, activate/increase/decrease keystrokes, description,
# scale, only-property name/state.
BADGE_TRAIT = ("emb2;Mark attacked;128;A;;128;;;128;;Clear attacked;90,195;-1;false;-27;-27;"
               + BADGE_IMAGE + ";;true;Attacked;;;false;;1;1;false;65,195;;;"
               "Attacked this combat segment (AI bridge);1.0;;true")
BADGE_PROTOTYPES = re.compile(r"^(Axis|Sov)(Unit|HQ)[A-Z]$")


def _add_badge(definition):
    """Insert the badge layer as the innermost trait of a prototype definition
    ("+/id/type/state"). Innermost, so the states of the traits already there keep their
    positions: pieces in saved games and in the module's own setups load unchanged, and the
    new layer simply starts inactive."""
    if "emb2;Mark attacked;" in definition:
        return definition
    m = re.match(r"^(\+/[^/]*/)(.*)$", definition, re.S)
    if not m:
        return definition
    head, rest = m.groups()
    # split type / state at the first "/" that is not escaped as "\/"
    i = 0
    while True:
        i = rest.find("/", i)
        if i < 0:
            return definition
        if rest[i - 1] != "\\":
            break
        i += 1
    typ, state = rest[:i], rest[i + 1:]

    def insert(chain, token):
        # the last element (the prototype's placeholder basic piece) follows the deepest
        # delimiter: k backslashes and a tab. The new trait takes that slot; the basic piece
        # moves one level deeper.
        t = chain.rfind("\t")
        if t < 0:
            return None
        k = 0
        while t - k - 1 >= 0 and chain[t - k - 1] == "\\":
            k += 1
        return chain[:t + 1] + token + "\\" * (k + 1) + "\t" + chain[t + 1:]

    typ2 = insert(typ, BADGE_TRAIT)
    state2 = insert(state, "-1")
    if typ2 is None or state2 is None or not typ[typ.rfind("\t") + 1:].startswith("piece;"):
        return definition
    return head + typ2 + "/" + state2


def add_badges(build):
    count = 0

    def repl(m):
        nonlocal count
        if not BADGE_PROTOTYPES.match(m.group(2)):
            return m.group(0)
        new = _add_badge(m.group(3))
        if new != m.group(3):
            count += 1
        return m.group(1) + new + m.group(4)

    build = re.sub(r'(<VASSAL\.build\.module\.PrototypeDefinition [^>]*name="([^"]*)"[^>]*>)(.*?)'
                   r'(</VASSAL\.build\.module\.PrototypeDefinition>)', repl, build, flags=re.S)
    return build, count


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("module", help="the .vmod file to copy")
    ap.add_argument("output", nargs="?", help="where to write the new .vmod (default: <name>-AI.vmod)")
    ap.add_argument("--port", type=int, default=8765, help="local API port (default 8765)")
    ap.add_argument("--omniscient", action="store_true",
                    help="allow ?omniscient=1 queries that reveal hidden pieces (for debugging only)")
    a = ap.parse_args()

    src = a.module
    out = a.output or os.path.splitext(src)[0] + "-AI.vmod"
    if os.path.abspath(src) == os.path.abspath(out):
        sys.exit("Output must be a different file from the input.")
    classes = sorted(f for f in os.listdir(CLASS_DIR) if f.endswith(".class")) if os.path.isdir(CLASS_DIR) else []
    if not classes:
        sys.exit(f"No compiled classes found in {CLASS_DIR}")

    element = (f'<{TAG} allowOmniscient="{str(a.omniscient).lower()}" '
               f'enabled="true" port="{a.port}"/>')

    with zipfile.ZipFile(src) as zin:
        names = zin.namelist()
        build_name = "buildFile.xml" if "buildFile.xml" in names else "buildFile"
        if build_name not in names:
            sys.exit("This does not look like a VASSAL module (no buildFile.xml inside).")
        build = zin.read(build_name).decode("utf-8")

        # Drop any earlier copy of the bridge, then add ours just before the root element closes.
        build = re.sub(r"\s*<aibridge\.AiBridge\b[^>]*/>", "", build)
        close = build.rfind("</VASSAL.build.GameModule>")
        if close < 0:
            sys.exit("Could not find </VASSAL.build.GameModule> in the buildFile.")
        build = build[:close] + "    " + element + "\n" + build[close:]

        # A hidden global property where the AI sidecar keeps its game state (setup done,
        # surprise attack done, held interrupt chits, city control ...). Being a module
        # property it is saved inside every .vsav, so a saved game resumes exactly.
        # AiAttackedHexes: the hexes attacked in this combat segment (10.1), as "x,y;x,y" map
        # points - the plugin draws a faint red cross on each.
        for name in ("AiState", "AiAttackedHexes"):
            build = re.sub(r'\s*<VASSAL\.build\.module\.properties\.GlobalProperty [^>]*name="%s"[^>]*/>' % name,
                           "", build)
        prop = ('<VASSAL.build.module.properties.GlobalProperty description="AI sidecar state" '
                'initialValue="" isNumeric="false" max="" min="" name="AiState" wrap="false"/>'
                '\n        <VASSAL.build.module.properties.GlobalProperty description="hexes attacked this '
                'combat segment (AI bridge)" initialValue="" isNumeric="false" max="" min="" '
                'name="AiAttackedHexes" wrap="false"/>')
        empty = "\n    <VASSAL.build.module.properties.GlobalProperties/>"
        opened = "\n    <VASSAL.build.module.properties.GlobalProperties>"
        if empty in build:
            build = build.replace(empty, opened + "\n        " + prop
                                  + "\n    </VASSAL.build.module.properties.GlobalProperties>", 1)
        elif opened in build:
            build = build.replace(opened, opened + "\n        " + prop, 1)
        else:
            close = build.rfind("</VASSAL.build.GameModule>")
            build = (build[:close] + "    <VASSAL.build.module.properties.GlobalProperties>\n        "
                     + prop + "\n    </VASSAL.build.module.properties.GlobalProperties>\n" + build[close:])

        build, badges = add_badges(build)

        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        tmp = out + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                if info.filename.startswith("aibridge/") or info.filename == "images/" + BADGE_IMAGE:
                    continue
                if info.filename == build_name:
                    zout.writestr(info, build.encode("utf-8"))
                else:
                    zout.writestr(info, zin.read(info.filename))
            for c in classes:
                zout.write(os.path.join(CLASS_DIR, c), "aibridge/" + c)
            if os.path.exists(BADGE_FILE):
                zout.write(BADGE_FILE, "images/" + BADGE_IMAGE)
    os.replace(tmp, out)
    print(f"Wrote {out} (Attacked badge on {badges} unit/HQ prototypes)")
    print(f"Open it in VASSAL; the chat log will say 'AI Bridge ... listening on http://127.0.0.1:{a.port}/api'.")


if __name__ == "__main__":
    main()
