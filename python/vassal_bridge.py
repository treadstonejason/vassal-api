"""
vassal_bridge.py - Python client for the VASSAL AI Bridge (works with any module).

    from vassal_bridge import Bridge
    b = Bridge()                         # http://127.0.0.1:8765
    print(b.info())
    for p in b.pieces():
        print(p["name"], p["location"])
    b.move(piece_id, location="0725")    # moves exactly like a mouse drag
    b.command(piece_id, "Flip")          # right-click menu item

Only the Python standard library is used.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

__all__ = ["Bridge", "BridgeError", "find_bridge"]

# Never send localhost traffic through an HTTP proxy configured in the environment.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class BridgeError(Exception):
    """Raised when the bridge refuses a request (e.g. a move your side is not allowed to make)."""

    def __init__(self, status, message):
        super().__init__(f"[{status}] {message}")
        self.status = status
        self.message = message


class Bridge:
    def __init__(self, port=8765, host="127.0.0.1", timeout=60):
        self.base = f"http://{host}:{port}/api"
        self.timeout = timeout

    # ------------------------------------------------------------------ transport
    def _request(self, method, path, params=None, body=None, timeout=None):
        url = self.base + path
        if params:
            clean = {k: ("1" if v is True else "0" if v is False else v)
                     for k, v in params.items() if v is not None}
            url += "?" + urllib.parse.urlencode(clean)
        data = None
        headers = {}
        if method == "POST":
            data = json.dumps(body or {}).encode("utf-8")
            headers = {"Content-Type": "application/json", "X-AIBridge": "1"}
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with _OPENER.open(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode("utf-8")).get("error", str(e))
            except Exception:
                msg = str(e)
            raise BridgeError(e.code, msg) from None
        except urllib.error.URLError as e:
            raise BridgeError(0, f"Cannot reach VASSAL at {self.base} ({e.reason}). "
                                 "Is the AI-enabled module open in VASSAL?") from None

    def _get(self, path, **params):
        return self._request("GET", path, params=params)

    def _post(self, path, timeout=None, **body):
        return self._request("POST", path, body={k: v for k, v in body.items() if v is not None},
                             timeout=timeout)

    # ------------------------------------------------------------------ reading
    def info(self):
        """Module, VASSAL version, whether a game is open, your side, players, revision counter."""
        return self._get("/info")

    def maps(self):
        """Maps with their boards, grids and zones (boxes such as 'Available')."""
        return self._get("/maps")

    def grid(self, map_name, board=None):
        """Every hex (or square) centre on a board: [{name, x, y, board}]."""
        return self._get("/grid", map=map_name, board=board)

    def pieces(self, map_name=None, props=True, commands=False, omniscient=False):
        """All pieces you can see. Each has id, name, map, location, x, y, stack info, properties."""
        return self._get("/pieces", map=map_name, props=props, commands=commands,
                         omniscient=omniscient or None)

    def piece(self, piece_id, omniscient=False):
        """One piece, including its menu commands."""
        return self._get("/piece", id=piece_id, omniscient=omniscient or None)

    def decks(self):
        return self._get("/decks")

    def properties(self):
        """Global properties (counters, flags, turn info a module keeps in properties)."""
        return self._get("/properties")

    def log(self, since=0):
        """Chat / move-report lines from index `since`. Returns {lines:[{index,text}], next, revision}."""
        return self._get("/log", since=since)

    def wait(self, since_revision, timeout=30):
        """Block until something changes in the game (or timeout). Returns {revision, changed, logNext}."""
        return self._request("GET", "/wait", params={"since": since_revision, "timeout": timeout},
                             timeout=timeout + 15)

    def state(self, log_since=0, commands=False):
        """info + pieces + decks + properties + log in one call."""
        return self._get("/state", log_since=log_since, commands=commands)

    # ------------------------------------------------------------------ acting
    def move(self, piece_id, location=None, map=None, board=None, x=None, y=None, stack=False):
        """
        Move a piece like a mouse drag: snaps to the grid, merges into stacks, writes the move
        report, and sends it to the other players / the PBEM log.
          location: a hex name ("0725"), a zone/box name ("LeninSovU"), or a region name
          map:      destination map name (default: the map the piece is on)
          x, y:     map pixel coordinates instead of a location
          stack:    move the piece's whole stack
        """
        return self._post("/move", piece=piece_id, location=location, map=map, board=board,
                          x=x, y=y, stack=stack or None)

    def command(self, piece_id, name=None, key=None, allow_unlisted=False):
        """Run a right-click menu command by its text (e.g. "Flip"), or a key such as "ctrl F"."""
        return self._post("/command", piece=piece_id, command=name, key=key,
                          allowUnlisted=allow_unlisted or None)

    def chat(self, text):
        return self._post("/chat", text=text)

    def set_property(self, name, value, map=None):
        return self._post("/property", name=name, value=str(value), map=map)

    def button(self, name):
        """Click a toolbar button by its label or tooltip (e.g. the dice button "1d6")."""
        return self._post("/button", name=name)

    def key(self, key):
        """Send a module-wide hotkey, e.g. "ctrl shift N" or "named:MyGlobalKey"."""
        return self._post("/key", key=key)

    def ask(self, title, message, options, multi=False, min=None, max=None, default=None):
        """A decision for the human, asked in a modal dialog inside VASSAL. Returns the list of
        chosen option indices, or None when the dialog was closed without an answer."""
        r = self._post("/ask", timeout=3600, title=title, message=message, options=list(options),
                       multi=bool(multi), min=min, max=max, default=list(default or []))
        if not r or r.get("cancelled"):
            return None
        return [int(i) for i in r.get("choice", [])]

    def claim_side(self, side):
        return self._post("/side", side=side)

    def new_game(self, boards=None, side=None, discard_current=False):
        """Start a game without the setup wizard. boards={"Maps": "Leningrad"}."""
        return self._post("/game/new", timeout=90, boards=boards, side=side,
                          discardCurrent=discard_current or None)

    def save_game(self, path):
        return self._post("/game/save", timeout=90, file=path)

    def load_game(self, path, discard_current=False):
        return self._post("/game/load", timeout=150, file=path, discardCurrent=discard_current or None)

    def replay_step(self, all=False):
        """Step through a loaded .vlog (PBEM). all=True plays every remaining step."""
        return self._post("/replay/step", timeout=150, all=all or None)

    # ------------------------------------------------------------------ helpers
    def roll(self, button="1d6", timeout=5.0):
        """Click a dice button and return the text of the roll report from the log."""
        start = self.log()["next"]
        self.button(button)
        deadline = time.time() + timeout
        while time.time() < deadline:
            for line in self.log(start)["lines"]:
                if "=" in line["text"] and button.lower() in line["text"].lower():
                    return line["text"]
            time.sleep(0.2)
        raise BridgeError(0, "No dice report appeared in the log.")

    def events(self, since_log=None, timeout=30):
        """
        Generator of new log lines as they happen:
            for line in bridge.events():
                print(line)
        """
        nxt = self.log()["next"] if since_log is None else since_log
        rev = self.info()["revision"]
        while True:
            w = self.wait(rev, timeout=timeout)
            rev = w["revision"]
            got = self.log(nxt)
            for line in got["lines"]:
                yield line["text"]
            nxt = got["next"]


def find_bridge(side=None, first_port=8765, count=10):
    """Find a running bridge (optionally the one seated as `side`) on ports 8765-8774."""
    for port in range(first_port, first_port + count):
        b = Bridge(port=port, timeout=3)
        try:
            i = b.info()
        except BridgeError:
            continue
        if side is None or i.get("mySide") == side:
            b.timeout = 60
            return b
    raise BridgeError(0, f"No VASSAL AI Bridge found{' for side ' + side if side else ''} "
                         f"on ports {first_port}-{first_port + count - 1}.")
