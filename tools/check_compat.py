"""
Offline API-compatibility check for the VASSAL AI Bridge plugin.

Parses the plugin's compiled .class files, collects every referenced VASSAL class /
method / field, then resolves them against a given Vengine.jar. Reports anything the
running VASSAL would fail to link (NoSuchMethodError / NoClassDefFoundError at load).
"""
import io, os, struct, sys, zipfile

PLUGIN_CLASSES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "bridge", "AVA-AI-Bridge", "bridge", "aibridge")

# ---------------------------------------------------------------- class file parsing
def parse_class(data):
    """Return dict(class_name, super, interfaces, methods(set of (n,d)), fields(set), refs)."""
    assert data[:4] == b"\xca\xfe\xba\xbe", "not a class file"
    pos = 8
    cp_count = struct.unpack_from(">H", data, pos)[0]; pos += 2
    cp = [None] * cp_count
    i = 1
    while i < cp_count:
        tag = data[pos]; pos += 1
        if tag == 1:
            ln = struct.unpack_from(">H", data, pos)[0]; pos += 2
            cp[i] = ("utf8", data[pos:pos + ln].decode("utf-8", "replace")); pos += ln
        elif tag in (7, 8, 16, 19, 20):
            cp[i] = (tag, struct.unpack_from(">H", data, pos)[0]); pos += 2
        elif tag in (9, 10, 11, 12, 17, 18):
            cp[i] = (tag, struct.unpack_from(">HH", data, pos)); pos += 4
        elif tag == 15:
            cp[i] = (15, struct.unpack_from(">BH", data, pos)); pos += 3
        elif tag in (3, 4):
            pos += 4
        elif tag in (5, 6):
            pos += 8
            i += 1            # long/double take two slots
        else:
            raise ValueError(f"bad constant pool tag {tag} at {i}")
        i += 1

    def utf(idx):
        e = cp[idx]
        return e[1] if e and e[0] == "utf8" else None

    def cls(idx):
        e = cp[idx]
        return utf(e[1]) if e and e[0] == 7 else None

    pos += 2                                  # access flags
    this_cls = cls(struct.unpack_from(">H", data, pos)[0]); pos += 2
    sup = struct.unpack_from(">H", data, pos)[0]; pos += 2
    super_cls = cls(sup) if sup else None
    ifc_n = struct.unpack_from(">H", data, pos)[0]; pos += 2
    ifaces = [cls(struct.unpack_from(">H", data, pos + 2 * k)[0]) for k in range(ifc_n)]
    pos += 2 * ifc_n

    def skip_members(pos):
        n = struct.unpack_from(">H", data, pos)[0]; pos += 2
        found = set()
        for _ in range(n):
            _acc, name_i, desc_i, ac = struct.unpack_from(">HHHH", data, pos); pos += 8
            found.add((utf(name_i), utf(desc_i)))
            for _ in range(ac):
                alen = struct.unpack_from(">I", data, pos + 2)[0]; pos += 6 + alen
        return pos, found

    pos, fields = skip_members(pos)
    pos, methods = skip_members(pos)

    refs = {"class": set(), "method": set(), "field": set()}
    for e in cp:
        if not e:
            continue
        if e[0] == 7:
            refs["class"].add(utf(e[1]))
        elif e[0] in (9, 10, 11):
            owner = cls(e[1][0])
            nat = cp[e[1][1]]
            if nat and nat[0] == 12:
                n, d = utf(nat[1][0]), utf(nat[1][1])
                kind = "field" if e[0] == 9 else "method"
                refs[kind].add((owner, n, d))
    return dict(name=this_cls, super=super_cls, interfaces=ifaces,
                methods=methods, fields=fields, refs=refs)


# ---------------------------------------------------------------- jar index
class Jar:
    def __init__(self, path):
        self.z = zipfile.ZipFile(path)
        self.names = {n[:-6]: n for n in self.z.namelist() if n.endswith(".class")}
        self.cache = {}

    def has(self, dotted):
        return dotted.replace(".", "/") in self.names

    def get(self, dotted):
        key = dotted.replace(".", "/")
        if key not in self.cache:
            self.cache[key] = parse_class(self.z.read(self.names[key])) if key in self.names else None
        return self.cache[key]

    def resolve_method(self, owner, name, desc, depth=0):
        if depth > 12 or owner is None:
            return False
        c = self.get(owner)
        if c is None:
            return None                       # not our jar (java.*, javax.*)
        if (name, desc) in c["methods"]:
            return True
        if self.resolve_method(c["super"], name, desc, depth + 1) is True:
            return True
        for i in c["interfaces"]:
            if self.resolve_method(i, name, desc, depth + 1) is True:
                return True
        return False

    def resolve_field(self, owner, name, depth=0):
        if depth > 12 or owner is None:
            return False
        c = self.get(owner)
        if c is None:
            return None
        if any(f[0] == name for f in c["fields"]):
            return True
        if self.resolve_field(c["super"], name, depth + 1) is True:
            return True
        for i in c["interfaces"]:
            if self.resolve_field(i, name, depth + 1) is True:
                return True
        return False


def main():
    jars = {
        "3.7.20": r"C:\Program Files\VASSAL-3.7.20\lib\Vengine.jar",
        "3.8.4":  r"C:\Program Files\VASSAL-3.8.4\lib\Vengine.jar",
    }
    plugins = {}
    for f in sorted(os.listdir(PLUGIN_CLASSES)):
        if f.endswith(".class"):
            with open(os.path.join(PLUGIN_CLASSES, f), "rb") as fh:
                plugins[f] = parse_class(fh.read())

    # aggregate every external reference the plugin makes
    want_cls, want_m, want_f = {}, set(), set()
    for f, c in plugins.items():
        for cl in c["refs"]["class"]:
            want_cls.setdefault(cl, set()).add(f)
        for m in c["refs"]["method"]:
            want_m.add(m)
        for fl in c["refs"]["field"]:
            want_f.add(fl)

    for ver, jarpath in jars.items():
        print("=" * 78)
        print(f"against Vengine.jar {ver}")
        print("=" * 78)
        if not os.path.exists(jarpath):
            print("  (not installed)"); continue
        j = Jar(jarpath)
        missing_cls = sorted(c for c in want_cls if not c.startswith(("java.", "javax.", "["))
                             and not j.has(c))
        missing_m = sorted((o, n, d) for o, n, d in want_m
                           if o and not o.startswith(("java.", "javax."))
                           and j.resolve_method(o, n, d) is False)
        missing_f = sorted((o, n) for o, n, d in want_f
                           if o and not o.startswith(("java.", "javax."))
                           and j.resolve_field(o, n) is False)
        print(f"  referenced VASSAL classes: {sum(1 for c in want_cls if not c.startswith(('java.','javax.')))}")
        print(f"  MISSING CLASSES : {len(missing_cls)}")
        for c in missing_cls:
            print(f"     {c}   <- used by {sorted(want_cls[c])}")
        print(f"  MISSING METHODS : {len(missing_m)}")
        for o, n, d in missing_m:
            print(f"     {o}.{n}{d}")
        print(f"  MISSING FIELDS  : {len(missing_f)}")
        for o, n in missing_f:
            print(f"     {o}.{n}")
        print()

    # does VASSAL load module-supplied classes at all?
    print("=" * 78)
    print("does VASSAL load classes shipped inside a .vmod?")
    print("=" * 78)
    j = Jar(jars["3.8.4"])
    hits = [n for n in j.names if "classloader" in n.lower() or "ClassLoader" in n]
    for h in sorted(hits)[:20]:
        print("   ", h)
    for probe in ("VASSAL/tools/DataArchive", "VASSAL/launch/Launcher"):
        print(f"   {probe}: {'present' if j.has(probe.replace('/', '.')) else 'MISSING'}")


if __name__ == "__main__":
    main()
