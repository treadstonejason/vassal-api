#!/usr/bin/env python3
"""
Make a copy of the Reds! VASSAL module (.vmod) with the AI Bridge built in.

    python add_ai_bridge.py "Reds_v4.31.vmod"                 -> Reds_v4.31-AI.vmod
    python add_ai_bridge.py in.vmod out.vmod --port 8775

The original module is never modified. The copy keeps the same module name and version, so it
can still play online against people using the original. Needs the folder aibridge/ (compiled
.class files) next to this script - see BUILD.txt.
"""
import argparse
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CLASS_DIR = os.path.join(HERE, "aibridge")
TAG = "aibridge.AiBridge"

# Hidden global properties, saved inside every .vsav so a saved game resumes exactly:
#   RedsAiState      the AI's game: seed, scenario, sides and the record of every decision
#   AiAttackedHexes  the hexes attacked in this activation, "x,y;x,y" - the plugin draws a cross
PROPS = (("RedsAiState", "Reds AI state"),
         ("AiAttackedHexes", "hexes attacked this activation (AI bridge)"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("module", help="the .vmod file to copy")
    ap.add_argument("output", nargs="?", help="where to write the new .vmod (default: <name>-AI.vmod)")
    ap.add_argument("--port", type=int, default=8775, help="local API port (default 8775)")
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

    element = f'<{TAG} allowOmniscient="{str(a.omniscient).lower()}" enabled="true" port="{a.port}"/>'

    with zipfile.ZipFile(src) as zin:
        names = zin.namelist()
        build_name = "buildFile.xml" if "buildFile.xml" in names else "buildFile"
        if build_name not in names:
            sys.exit("This does not look like a VASSAL module (no buildFile.xml inside).")
        build = zin.read(build_name).decode("utf-8")
        if 'name="Reds!"' not in build and "Reds" not in build[:2000]:
            print("warning: this does not look like the Reds! module")

        # Drop any earlier copy of the bridge, then add ours just before the root element closes.
        build = re.sub(r"\s*<aibridge\.AiBridge\b[^>]*/>", "", build)
        close = build.rfind("</VASSAL.build.GameModule>")
        if close < 0:
            sys.exit("Could not find </VASSAL.build.GameModule> in the buildFile.")
        build = build[:close] + "    " + element + "\n" + build[close:]

        for name, _ in PROPS:
            build = re.sub(r'\s*<VASSAL\.build\.module\.properties\.GlobalProperty [^>]*name="%s"[^>]*/>' % name,
                           "", build)
        prop = "\n        ".join(
            f'<VASSAL.build.module.properties.GlobalProperty description="{d}" initialValue="" '
            f'isNumeric="false" max="" min="" name="{n}" wrap="false"/>' for n, d in PROPS)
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

        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        tmp = out + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                if info.filename.startswith("aibridge/"):
                    continue
                if info.filename == build_name:
                    zout.writestr(info, build.encode("utf-8"))
                else:
                    zout.writestr(info, zin.read(info.filename))
            for c in classes:
                zout.write(os.path.join(CLASS_DIR, c), "aibridge/" + c)
    os.replace(tmp, out)
    print(f"Wrote {out}")
    print(f"Open it in VASSAL; the chat will say 'AI Bridge ... listening on http://127.0.0.1:{a.port}/api'.")


if __name__ == "__main__":
    main()
