"""
The Reds! counters, as read by eye off the module's pictures (see ../../data/README.md).

Front values come from the 2012 countersheet picture in the module ("Countersheet for
Mod.jpg"); back (disordered) values from the module's own counter pictures, which carry
both sides. Set-up codes: the 4-digit hex or turn letter printed on the countersheet;
units whose code is printed only on the back (which the module does not show) take the
hex and side up from the module's "Scenario Setup", and reinforcement turns from the
module's reinforcement boards.

Row: id, name, side, faction, type, size, front (mp, atk, def, move),
     back (mp, atk, def) or None, flags, setup, start ('' ordered / 'disordered'),
     image (module front picture), note
flags: dot = non-replaceable, Z = ignores ZOC, krug letter K:x, opt = module extra
"""
INF, CAV, PART, GARR = "infantry", "cavalry", "partisan", "garrison"
U = []
def add(id, name, side, faction, typ, size, front, back, flags, setup, start, image, note=""):
    U.append(dict(id=id, name=name, side=side, faction=faction, type=typ, size=size, front=front,
                  back=back, flags=flags, setup=setup, start=start, image=image, note=note))

# ---------------- Red
red_army_setup = {1: ("2913", ""), 2: ("2709", ""), 3: ("3105", "disordered"), 4: ("3115", ""),
                  5: ("2711", "disordered"), 6: ("2210", "disordered"), 7: ("1611", "disordered"),
                  8: ("2617", ""), 9: ("2819", "disordered"), 10: ("3119", ""), 11: ("3224", ""),
                  12: ("3523", ""), 13: ("A", ""), 14: ("A", ""), 15: ("A", ""), 16: ("A", "")}
for n in range(1, 17):
    s, st = red_army_setup[n]
    add(f"R{n}A", f"{n} Army", "Red", "Red", INF, "XXXX", (4, 3, 2, 3), (4, 0, -1), "", s, st, f"Red-Army-{n}.png")
add("RTURK", "Turkestan", "Red", "Red", INF, "XXXX", (3, 2, 1, 3), (3, -1, -2), "", "5412", "disordered", "Red-Turkestan.png")
add("RLAT", "Latvian Rifles", "Red", "Red", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "", "2311", "", "Red-LatRifles.png")
add("R1KON", "1 Konarmiia", "Red", "Red", CAV, "XXXX", (4, 4, 1, 4), (4, 1, -2), "Z", "D", "", "Red-KonArmy-1.png")
add("R2KON", "2 Konarmiia", "Red", "Red", CAV, "XXXX", (4, 4, 1, 4), (4, 1, -2), "", "E", "", "Red-KonArmy-2.png")
red_g = {1: "1708", 2: "2205", 3: "1715", 4: "2313", 5: "2315", 6: "2910", 7: "3105", 8: "2814", 9: "5412", 10: "3620", 11: "box", 12: "box"}
for n in range(1, 13):
    add(f"RG{n}", f"{n}G", "Red", "Red", GARR, "G", (1, None, -2, 0), None, "", red_g[n], "", f"Red-Garr-{n}.png")
for n in (1, 2):
    add(f"RP{n}", f"Partisans {n}", "Red", "Red", PART, "XXXX", (1, -1, 0, 3), (1, -4, -3), "", "box", "", f"Red-Part-{n}.png")
add("MAKHNO", "Makhno", "Neutral", "Makhno", PART, "XXXX", (1, 1, 2, 3), (1, -2, -1), "Z", "B2522", "",
    "Red-Makhno.png", "one unit, two counters (Red and White); joins a side each turn (16.1); Z only inside the Makhno District")
for n in range(1, 6):
    add(f"RAT{n}", f"Armored Train {n}", "Red", "Red", "armored_train", "", (1, 2, 0, "U"), None, "", "box", "", f"Red-Train-{n}.png")
for n in range(1, 4):
    add(f"RRF{n}", f"River Flotilla {n}", "Red", "Red", "river_flotilla", "", (1, 0, 0, "U"), None, "", "box", "", f"Red-River-{n}.png")
for n in (1, 2):
    add(f"RAIR{n}", f"Air {n}", "Red", "Red", "aircraft", "", (0, 0, 1, "*"), None, "", "box", "", f"Red-Air-{n}.png")
for name, n, img in [("Egorov", 1, "Egorov"), ("Frunze", 2, "Frunze"), ("Kamenev", 0, "Kamenev"), ("Tukhachevskii", 2, "Tuck"), ("Vatsetis", 1, "Vatzetis")]:
    add("L" + name[:4].upper(), name, "Red", "Red", "leader", "", (None, None, None, None), None, f"stack:{n}", "pool", "", f"Red-Ldr-{img}.png")

# ---------------- White: AFSR
afsr = [("AFSR", "AFSR", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "A", ""),
        ("ALEK", "Alekseev", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "dot", "B", ""),
        ("CAUC", "Caucasus", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "B", ""),
        ("DROZ", "Drozdovsky", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "dot", "3024", "disordered"),
        ("KORN", "Kornilov", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "dot", "3024", "disordered"),
        ("KUBCR", "Kuban/Crimea", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "B", ""),
        ("MARK", "Markov", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "dot", "3024", "disordered"),
        ("NCAUC", "N. Caucasus", INF, "XXXX", (2, 2, 1, 3), (2, -1, -2), "", "B", ""),
        ("DON1", "1 Don Cossack", CAV, "XXXX", (2, 2, 1, 4), (2, -1, -2), "K:D", "2921", ""),
        ("DON2", "2 Don Cossack", CAV, "XXXX", (2, 2, 1, 4), (2, -1, -2), "K:D", "2921", ""),
        ("KUBAN", "Kuban Cossack", CAV, "XXX", (2, 2, 1, 4), (2, -1, -2), "K:K", "2825", "disordered"),
        ("TEREK", "Terek Cossack", CAV, "XXX", (2, 2, 1, 4), (2, -1, -2), "K:T", "3623", "")]
imgs = {"AFSR": "AFSR-AFSR", "ALEK": "AFSR-Alekseev", "CAUC": "AFSR-Cauc", "DROZ": "AFSR-Drovod", "KORN": "AFSR-Kornilov",
        "KUBCR": "AFSR-KubCrim", "MARK": "AFSR-Markov", "NCAUC": "AFSR-NCauc", "DON1": "AFSR-DonCoss-1", "DON2": "AFSR-DonCoss-2",
        "KUBAN": "AFSR-KubanCoss", "TEREK": "AFSR-TerekCoss"}
for id, name, typ, size, f, b, fl, s, st in afsr:
    add("W" + id, name, "White", "AFSR", typ, size, f, b, fl, s, st, imgs[id] + ".png")
for n in range(1, 5):
    add(f"WAG{n}", f"{n}G (AFSR)", "White", "AFSR", GARR, "G", (1, None, -3, 0), None, "", "box", "", f"AFSR-Garr-{n}.png")
add("WSRP", "South Russia", "White", "AFSR", PART, "XXXX", (1, -1, 0, 3), (1, -4, -3), "", "box", "", "AFSR-SRussia.png")

# ---------------- White: Siberian
sib = [("CZ1", "1 Czech", INF, "XX", (1, 3, 1, 3), (1, 0, -2), "dot", "3305", "", "Sib-Czech-1"),
       ("CZ2", "2 Czech", INF, "XX", (1, 3, 1, 3), (1, 0, -2), "dot", "3211", "", "Sib-Czech-2"),
       ("KAPP", "Kappel", INF, "X", (1, 2, 0, 3), (1, -1, -3), "dot", "3012", "", "Sib-Kappel"),
       ("KOMU", "Komuch People's", INF, "XXXX", (2, 1, 0, 3), (2, -2, -3), "dot", "3012", "", "Sib-Komuch"),
       ("SIB1", "1 Siberian", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "4301", "", "Sib-1"),
       ("SIB2", "2 Siberian", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "B", "", "Sib-2"),
       ("SIB3", "3 Siberian", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "B", "", "Sib-3"),
       ("WEST", "West", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "B", "", "Sib-West"),
       ("OREN", "Orenburg Cossack", CAV, "XXX", (2, 2, 1, 4), (2, -1, -2), "K:O", "3612", "", "Sib-OrenCoss"),
       ("SIBC", "Siberian Cossack", CAV, "XXX", (2, 2, 1, 4), (2, -1, -2), "K:S", "B", "", "Sib-SiberCoss"),
       ("URAL", "Uralsk Cossack", CAV, "XXX", (2, 2, 1, 4), (2, -1, -2), "K:U", "3414", "", "Sib-UralskCoss")]
for id, name, typ, size, f, b, fl, s, st, img in sib:
    add("W" + id, name, "White", "Siberian", typ, size, f, b, fl, s, st, img + ".png")
for n, s in [(5, "3113"), (6, "3504"), (7, "3606"), (8, "box")]:
    add(f"WSG{n}", f"{n}G (Siberian)", "White", "Siberian", GARR, "G", (1, None, -3, 0), None, "", s, "", f"Sib-Garr-{n}.png")
add("WIZH", "Izhevsk", "White", "Siberian", GARR, "G", (2, None, 3, 0), None, "dot", "3108", "", "Sib-Garr-Izhevsk.png")
add("WSIBP", "Siberian partisans", "White", "Siberian", PART, "XXXX", (1, -1, 0, 3), (1, -4, -3), "", "box", "", "Sib-SibPart.png")

# ---------------- White: Islamic and North
add("WTURK", "Turkistan", "White", "Islamic", INF, "XXXX", (2, 1, 2, 3), (2, -2, -1), "dot", "4922", "", "AIM-Turkistan.png")
add("WIG9", "9G (Islamic)", "White", "Islamic", GARR, "G", (1, None, -3, 0), None, "", "4423", "", "AIM-9G.png")
add("WBOKH", "Bokhara", "White", "Islamic", GARR, "G", (2, None, 1, 0), None, "dot", "5217", "", "AIM-Bokhari.png")
add("WBASM", "Basmachi", "White", "Islamic", PART, "XXXX", (1, 0, 1, 3), (1, -3, -2), "", "box", "", "AIM-Basmachi.png")
add("WNORTH", "North", "White", "North", INF, "XXXX", (2, 2, 0, 3), (2, -1, -3), "dot", "B", "", "AIM-North.png",
    "2012 counter +2 +0 (module picture +1 +2); back side from the module picture: check")

# ---------------- White: Northwest
add("WESTO", "Estonia", "White", "Estonia", INF, "XXXX", (1, 1, 3, 3), (1, -2, 0), "dot", "B1312", "", "NW-Estonia.png",
    "2012 counter 1 manpower (module picture 2); back side from the module picture: check")
for n in (1, 2, 3):
    add(f"WNW{n}", f"{n} Northwest", "White", "Northwest", INF, "XX", (1, 2, 0, 3), (1, -1, -3), "dot", "B", "", f"NW-NW-{n}.png",
        "arrival hex not printed on the front; module sets them up with the turn B reinforcements")
add("WVDG", "von der Goltz", "White", "Freikorps", INF, "XXX", (2, 3, 1, 3), (2, 0, -2), "dot", "B1116", "", "NW-VdGoltz.png")

# ---------------- Poles
for n in range(1, 7):
    add(f"PL{n}", f"{n} Polish", "White", "Polish", INF, "XXXX", (2, 3, 1, 3), (2, 0, -2), "", "B", "", f"Polish-{n}.png")
add("PLG", "Polish G", "White", "Polish", GARR, "G", (1, None, -2, 0), None, "", "B", "", "Polish-Garr.png")

# ---------------- AIF
aif = [("ARCH", "Archangel", "Br", (1, 3, 2, 3), (1, 0, -1), "1904", "disordered", "Allies-Archangel"),
       ("MURM", "Murmansk", "US", (1, 3, 2, 3), (1, 0, -1), "1201", "disordered", "Allies-Murmansk"),
       ("ODES", "Odessa", "Fr/G", (4, 1, 4, 3), (4, -2, 1), "B2124", "", "Allies-Odessa"),
       ("ONEG", "Onega", "Br", (1, 1, 0, 3), (1, -2, -3), "1905", "disordered", "Allies-Onega"),
       ("TCASP", "Trans-Caspian", "Br", (1, 0, -1, 3), (1, -3, -4), "4922", "disordered", "Allies-TransCasp")]
for id, name, nat, f, b, s, st, img in aif:
    add("A" + id, name, "White", "AIF", INF, "XXX", f, b, "dot", s, st, img + ".png", f"{nat}; attacks only on White event 6")

# ---------------- Nationalist garrisons (neutral)
for id, name, d, s, img in [("AZER", "Azerbaijan", -1, "B4124", "Azer"), ("GEOR", "Georgia", 1, "B3625", "Georgia-Garr"),
                            ("LITH", "Lithuania", 0, "B1218", "Lithuania"), ("LATV", "Latvia", 0, "B1315", "Latvia"),
                            ("UKR", "Ukrainian", 0, "B1920", "Ukraine-Garr")]:
    add("N" + id, name, "Neutral", "Nationalist", GARR, "G", (1, None, d, 0), None, "" if id == "UKR" else "dot", s, "", img + ".png")

# ---------------- White special units (no faction: they work with the units they are with)
for n in range(1, 6):
    add(f"WAT{n}", f"Armored Train {n}", "White", "", "armored_train", "", (1, 2, 0, "U"), None, "dot", "box", "", f"White-Train-{n}.png")
for n in range(1, 4):
    add(f"WRF{n}", f"River Flotilla {n}", "White", "", "river_flotilla", "", (1, 0, 0, "U"), None, "", "box", "", f"White-River-{n}.png")
for n in range(1, 4):
    add(f"WAIR{n}", f"Air {n}", "White", "", "aircraft", "", (0, 0, 1, "*"), None, "dot", "box", "", f"White-Air-{n}.png")
for n in (1, 2):
    add(f"WTANK{n}", f"Tank {n}", "White", "", "tank", "X", (1, 2, 0, 3), None, "", "box", "", f"White-Tank-{n}.png")
for sea, f, s in [("White", (0, -1, 1, "*"), "start"), ("Baltic", (0, 0, 2, "*"), "B"), ("Black", (0, 0, 2, "*"), "B"), ("Caspian", (0, 0, 2, "*"), "B")]:
    add(f"WNF{sea[:3].upper()}", f"{sea} Sea flotilla", "White", "AIF", "naval_flotilla", "", f, None, "", s, "", f"White-Fleet-{sea}.png",
        "held off map; used in combat on its sea")

# ---------------- module extras (not in the rulebook; optional)
opt = [("RCHEKA", "Cheka", "Red", "Red", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "", "Red-Opt-ChekaDiv"),
       ("RSTEEL", "Steel", "Red", "Red", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "", "Red-Opt-SteelDiv"),
       ("WSHKU", "Shkuro Wolves", "White", "AFSR", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "dot", "AFSR-Shkuro"),
       ("WSHOCK", "Shock", "White", "AFSR", INF, "XX", (1, 2, 1, 3), (1, -1, -2), "dot", "AFSR-Shock"),
       ("ABAKU", "Baku", "White", "AIF", INF, "XXX", (2, 1, 3, 3), (2, 1, 3), "dot", "Allies-Opt-Baku"),
       ("ABATUM", "Batum", "White", "AIF", INF, "XXX", (2, 1, 3, 3), (2, 1, 3), "dot", "Allies-Opt-Batum"),
       ("ABESS", "Bessarabia", "White", "AIF", INF, "XXX", (3, 0, -1, 3), (3, 0, -1), "dot", "Allies-Romanian")]
for n in (1, 2, 3):
    opt.append((f"FIN{n}", f"{n} Finnish", "White", "Finnish", INF, "XXXX", (3, 2, 1, 3), (3, 2, 1), "", f"Fin-{n}"))
    opt.append((f"UKR{n}", f"{n} Ukraine", "Neutral", "Ukraine", INF, "XXXX", (3, -2, -2, 3), (3, -3, -3), "", f"Ukr-Opt-{n}"))
for id, name, side, fac, typ, size, f, b, fl, img in opt:
    add(id, name, side, fac, typ, size, f, b, (fl + " opt").strip(), "optional", "", img + ".png",
        "module extra unit, not in the rulebook (Reds 2.0 Module Help Tips)")
