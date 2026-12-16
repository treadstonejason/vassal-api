"""Learn A Victory Awaits (Leningrad) by self-play: the processor plays, the graphics card learns.

    python train.py <run name> [--hours H] [--games N] [--threads T] [--device cpu|gpu] [--lr X] ...

Both sides start out picking at random. After each batch of games, choices that turned out better
than expected become more likely and the others less likely (PPO). No option's chance ever reaches
zero. Part of the games are against older versions of the other side, so that a side cannot forget
how to beat a style it has not met lately. A run can be stopped and started again at any time.
"""
import argparse, ctypes, json, math, os, threading, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
KINDS = ["move", "target", "group", "advance", "second", "piece", "place", "chit", "army", "interrupt", "fortress", "marker"]


def read(path):
    """Everything in a saved file, with the file closed again: Windows will not replace an open one."""
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


class Engine:
    def __init__(self, dll="src/learner.dll"):
        self.lib = lib = ctypes.CDLL(str(ROOT / dll))
        v = (ctypes.c_int * 13)()
        lib.shape(v)
        self.F, self.D, self.K, self.H1, self.H2, self.H3, self.H4, self.TOK, self.tokens, self.M, self.size, self.N, self.goal = v
        lib.play.restype = ctypes.c_void_p
        lib.problem.restype = ctypes.c_char_p
        for f in (lib.sizes, lib.drop, lib.collect):
            f.argtypes = None
        H1, H2, H3, H4, F, D, K = self.H1, self.H2, self.H3, self.H4, self.F, self.D, self.K
        self.layout = [("emb", (self.tokens, H1)), ("wd", (D, H1)), ("b1", (H1,)), ("w2", (H1, H2)), ("b2", (H2,)),
                       ("vw", (H2,)), ("vb", (1,)), ("wo", (F, H3)), ("hex", (self.M, H3)), ("kind", (K, H3)),
                       ("us", (H2, H3)), ("w4", (H3, H4)), ("b4", (H4,)), ("out", (H4,)), ("skip", (K, F))]
        assert sum(int(np.prod(s)) for _, s in self.layout) == self.size

    def fresh(self, seed):
        """Random starting weights; the last layers are zero, so every option starts equally likely."""
        rng = np.random.default_rng(seed)
        out = []
        for name, shape in self.layout:
            if name in ("wd", "w2", "wo", "us", "w4"):
                a = rng.normal(0, math.sqrt(2 / shape[0]) if name != "us" else 0.05, shape)
            elif name in ("emb", "hex"):
                a = rng.normal(0, 0.03, shape)
            else:
                a = np.zeros(shape)
            out.append(a.astype(np.float32).ravel())
        return np.concatenate(out)

    def split(self, flat):
        out, at = {}, 0
        for name, shape in self.layout:
            n = int(np.prod(shape))
            out[name] = flat[at:at + n].reshape(shape)
            at += n
        return out

    def play(self, nets, axis, soviet, record, seed, threads, eps=0.02, lam=0.98, bonus=1.0, keep=0.25, temp=1.0):
        n = len(axis)
        nets = [np.ascontiguousarray(w, np.float32) for w in nets]
        ptrs = (ctypes.c_void_p * max(1, len(nets)))(*[w.ctypes.data for w in nets])
        axis, soviet = np.asarray(axis, np.int32), np.asarray(soviet, np.int32)
        record, vps = np.asarray(record, np.uint8), np.zeros(n, np.int32)
        c, count = np.array([eps, lam, bonus, keep, temp], np.float32), ctypes.c_longlong()
        P = lambda a: ctypes.c_void_p(a.ctypes.data)
        b = self.lib.play(ptrs, len(nets), P(axis), P(soviet), P(record), n, threads, ctypes.c_uint(seed), P(c), P(vps), ctypes.byref(count))
        if not b:
            raise RuntimeError(self.lib.problem().decode())
        b = ctypes.c_void_p(b)
        z = (ctypes.c_longlong * 2)()
        self.lib.sizes(b, z)
        m, o = z
        d = dict(dense=np.empty((m, self.D), np.int8), token=np.empty((m, self.TOK), np.uint16), side=np.empty(m, np.uint8),
                 kind=np.empty(m, np.uint8), count=np.empty(m, np.uint16), chosen=np.empty(m, np.uint16), logp=np.empty(m, np.float32),
                 adv=np.empty(m, np.float32), ret=np.empty(m, np.float32), optF=np.empty((o, self.F), np.int8), optHex=np.empty(o, np.uint16))
        self.lib.collect(b, *[P(a) for a in d.values()])
        self.lib.drop(b)
        d["start"] = np.concatenate([[0], np.cumsum(d["count"], dtype=np.int64)])
        return d, vps, count.value


def gather_lists(cells, rows, width=64):
    """For every table row, where its cells are: in short lists, then the lists of each row. Adding up
    through lists like these is about 20 times faster on this card than its own lookup step."""
    live = np.nonzero(cells < rows)[0]
    order = live[np.argsort(cells[live].astype(np.uint16), kind="stable")]
    count = np.bincount(cells[live], minlength=rows)
    parts = (count + width - 1) // width                             # short lists per row
    first = np.concatenate([[0], np.cumsum(parts)[:-1]])             # the first list of each row
    begin = np.concatenate([[0], np.cumsum(count)[:-1]])
    owner = np.repeat(np.arange(rows), count)
    inside = np.arange(len(order)) - begin[owner]
    a = np.full((int(parts.sum()), width), len(cells), np.int64)
    a[first[owner] + inside // width, inside % width] = order
    deep = max(1, int(parts.max()))
    b = first[:, None] + np.arange(deep)[None]
    return a, np.where(np.arange(deep)[None] < parts[:, None], b, len(a))


def hex_lookup(t):
    class HexLookup(t.autograd.Function):
        @staticmethod
        def forward(ctx, table, hx, mask, a, b):
            ctx.save_for_backward(mask, a, b)
            return t.nn.functional.embedding(hx, table) * mask[..., None]

        @staticmethod
        def backward(ctx, g):
            mask, a, b = ctx.saved_tensors
            w = g.shape[-1]
            none = t.zeros((1, w), device=g.device)
            g = t.cat([(g * mask[..., None]).reshape(-1, w), none])
            g = t.cat([t.index_select(g, 0, a.reshape(-1)).reshape(a.shape[0], a.shape[1], w).sum(1), none])
            return t.index_select(g, 0, b.reshape(-1)).reshape(b.shape[0], b.shape[1], w).sum(1), None, None, None, None
    return HexLookup.apply


class Learner:
    """The same network as in learner.hpp, for one side, with everything training needs."""

    def __init__(self, engine, flat, device, lr):
        import torch
        self.t, self.e, self.dev, self.lr = torch, engine, device, lr
        self.p = {k: torch.nn.Parameter(torch.tensor(v.copy()).to(device)) for k, v in engine.split(flat).items()}
        self.m = {k: torch.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: torch.zeros_like(v) for k, v in self.p.items()}
        self.n = 0
        self.lookup = hex_lookup(torch)

    def flat(self):
        return np.concatenate([self.p[k].detach().cpu().numpy().ravel() for k, _ in self.e.layout]).astype(np.float32)

    def forward(self, dense, where, kind, f, hx, hmask, lists):
        t, p = self.t, self.p
        s0 = dense @ p["wd"] + p["b1"] + where @ p["emb"]      # multiplying is far faster than looking up on this card
        s1 = t.relu(t.relu(s0) @ p["w2"] + p["b2"])
        value = (s1 * p["vw"]).sum(-1) + p["vb"]
        a = f @ p["wo"] + self.lookup(p["hex"], hx, hmask, *lists) + (kind @ p["kind"] + s1 @ p["us"])[:, None, :]
        b = t.relu(t.relu(a) @ p["w4"] + p["b4"])
        z = (b * p["out"]).sum(-1) + (f * (kind @ p["skip"])[:, None, :]).sum(-1)
        return z, value

    def load(self, d):
        """Send a whole batch of games to the card once; pack() then only sends row numbers."""
        t, e, put = self.t, self.e, lambda a: self.t.from_numpy(a).to(self.dev)
        # Pieces that share an entry are counted here: adding to one entry twice loses counts on this card.
        tok = np.sort(d["token"], axis=1)
        n, w = tok.shape
        at = np.arange(w, dtype=np.int16)[None]
        new = np.ones((n, w + 1), bool)
        new[:, 1:w] = tok[:, 1:] != tok[:, :-1]
        start = np.maximum.accumulate(np.where(new[:, :w], at, 0), axis=1)
        many = (at - start + 1).astype(np.float32)
        tok = np.where(new[:, 1:] & (tok != 65535), tok, e.tokens)          # the spare column is cut off again
        return dict(dense=put(d["dense"]), tok=put(tok.astype(np.int32)), many=put(many), f=put(d["optF"]), kind=put(np.eye(e.K, dtype=np.float32)[d["kind"]]),
                    hx=put(np.where(d["optHex"] == 65535, e.M, d["optHex"]).astype(np.int32)), n=n)

    def pack(self, d, pick, g=None):
        """One padded block of choices that have a similar number of options."""
        t, e = self.t, self.e
        g = g or self.load(d)
        counts = d["count"][pick].astype(np.int64)
        K, B = int(counts.max()), len(pick)
        at = d["start"][pick][:, None] + np.arange(K)[None]
        mask = np.arange(K)[None] < counts[:, None]
        put = lambda a: t.from_numpy(a).to(self.dev)
        row, cell, m, fl = put(pick.astype(np.int64)), put(np.where(mask, at, 0).ravel()), put(mask.astype(np.float32)), t.float32
        take = lambda a, i: t.index_select(a, 0, i)
        where = t.zeros((B, e.tokens + 1), device=self.dev).scatter_(1, take(g["tok"], row).to(t.int64), take(g["many"], row))
        hx = take(g["hx"], cell).to(t.int64)
        lists = gather_lists(np.where(mask, d["optHex"][np.where(mask, at, 0)], e.M).ravel().clip(max=e.M), e.M)
        return dict(dense=take(g["dense"], row).to(fl) / 32, where=where[:, :e.tokens], kind=take(g["kind"], row),
                    f=take(g["f"], cell).to(fl).reshape(B, K, e.F) / 32, hx=t.clamp(hx, max=e.M - 1).reshape(B, K),
                    hmask=(hx < e.M).to(fl).reshape(B, K) * m, lists=[put(a) for a in lists]), \
            m, put(d["chosen"][pick].astype(np.int64)), put(d["logp"][pick]), put(d["ret"][pick]), put(counts.astype(np.float32))

    def step(self, blocks, total, clip, entropy, eps, vcoef=0.5, cap=1.0):
        t = self.t
        for p in self.p.values():
            p.grad = None
        stats = t.zeros(5).to(self.dev)
        for (x, mask, chosen, old, ret, counts, adv) in blocks:
            z, v = self.forward(**x)
            z = z - (1 - mask) * 1e9
            soft = t.softmax(z, -1)
            mix = soft * (1 - eps) + eps / counts[:, None] * mask
            logp = t.log(mix + (1 - mask))                       # 0 where there is no option
            # one-hot times log-chance: gather without its slow path on the graphics card
            one = (t.arange(z.shape[1], device=self.dev)[None] == chosen[:, None]).to(t.float32)
            new = (logp * one).sum(-1)
            ratio = t.exp(new - old)
            gain = t.minimum(ratio * adv, t.clamp(ratio, 1 - clip, 1 + clip) * adv)
            ent = -(mix * logp).sum(-1) / t.log(counts)          # 1 = completely random
            miss = v - ret
            loss = (-gain - entropy * ent + vcoef * t.clamp(t.abs(miss), max=4) * t.abs(miss)).sum() / total
            loss.backward()
            with t.no_grad():
                stats = stats + t.stack([gain.sum(), ent.sum(), (miss * miss).sum(), (old - new).sum(), ((ratio - 1).abs() > clip).to(t.float32).sum()])
        self.n += 1
        with t.no_grad():
            norm = t.sqrt(sum((p.grad * p.grad).sum() for p in self.p.values()))
            scale = t.clamp(cap / (norm + 1e-6), max=1.0)
            c1, c2 = 1 - 0.9 ** self.n, 1 - 0.999 ** self.n
            for k, p in self.p.items():
                gr = p.grad * scale
                self.m[k] = self.m[k] * 0.9 + gr * 0.1
                self.v[k] = self.v[k] * 0.999 + gr * gr * 0.001
                p -= self.lr * (self.m[k] / c1) / (t.sqrt(self.v[k] / c2) + 1e-5)
        return stats


def lesson(learner, d, side, a, rng, g=None):
    mine = np.nonzero(d["side"] == side)[0]
    adv = d["adv"][mine]
    norm = np.zeros(len(d["side"]), np.float32)
    norm[mine] = np.clip((adv - adv.mean()) / (adv.std() + 1e-6), -5, 5)
    out, seen, g = [], 0, g or learner.load(d)
    for _ in range(a.epochs):
        rng.shuffle(mine)
        for at in range(0, len(mine), a.batch):
            part = mine[at:at + a.batch]
            if len(part) < a.batch // 2 and at:
                break
            part = part[np.argsort(d["count"][part], kind="stable")]
            cells, blocks, lo = np.maximum.accumulate(d["count"][part].astype(np.int64)), [], 0
            while lo < len(part):                                # blocks of about a.cells options each
                hi = lo + 1
                top = np.searchsorted(cells[lo:] * np.arange(1, len(part) - lo + 1), a.cells, "right")
                hi = max(hi, lo + int(top))
                pick = part[lo:hi]
                x, *rest = learner.pack(d, pick, g)
                blocks.append((x, *rest, learner.t.from_numpy(norm[pick]).to(learner.dev)))
                lo = hi
            out.append(learner.step(blocks, len(part), a.clip, a.entropy, a.eps))
            seen += len(part)
    var = float(d["ret"][mine].var()) if len(mine) else 1
    out = sum(x.cpu().numpy() for x in out) / max(seen, 1)
    return dict(choices=len(mine), entropy=round(float(out[1]), 3), explained=round(1 - float(out[2]) / (var + 1e-9), 3),
                change=round(float(out[3]), 4), clipped=round(float(out[4]), 3))


def main():
    q = argparse.ArgumentParser()
    q.add_argument("name")
    for k, v in dict(hours=1.0, games=1024, threads=8, lr=3e-4, clip=0.2, entropy=0.02, eps=0.02, lam=0.98, bonus=1.0, keep=0.3,
                     epochs=1, batch=4096, cells=262144, old=0.25, save=20, seed=1, change=0.01, rounds=10 ** 9).items():
        q.add_argument("--" + k, type=type(v), default=v)
    q.add_argument("--device", default="gpu")
    q.add_argument("--start", default="", help="begin from another run's weights")
    a = q.parse_args()
    import torch
    torch.set_num_threads(2)
    if a.device == "gpu":
        import torch_directml
        dev = torch_directml.device()
    else:
        dev = torch.device("cpu")
    e = Engine()
    run = ROOT / "runs" / a.name
    run.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    state = run / "state.npz"
    if state.exists():
        z = read(state)
        flat, done, games = [z["axis"], z["soviet"]], int(z["round"]), int(z["games"])
    else:
        flat, done, games = [e.fresh(a.seed), e.fresh(a.seed + 1)], 0, 0
        if a.start:
            z = read(ROOT / "runs" / a.start / "state.npz")
            flat = [z["axis"], z["soviet"]]
        (run / "settings.json").write_text(json.dumps(vars(a), indent=1))
    L = [Learner(e, w, dev, a.lr) for w in flat]
    if state.exists() and "am_emb" in z:
        for x, s in zip(L, "as"):
            x.n = int(z[s + "n"])
            x.lr = float(z[s + "lr"]) if s + "lr" in z else x.lr
            for k in x.p:
                x.m[k], x.v[k] = torch.tensor(z[f"{s}m_{k}"]).to(dev), torch.tensor(z[f"{s}v_{k}"]).to(dev)
    pool = sorted(run.glob("old-*.npz"))
    log = open(run / "log.jsonl", "a", encoding="utf8")
    began, box = time.time(), {}

    def batch(nets, number):
        """Games for one round: mostly the two newest against each other, some against older ones."""
        n, old = a.games, int(a.games * a.old / 2) if pool else 0
        axis, sov, rec = np.zeros(n, int), np.ones(n, int), np.full(n, 3)
        if old:
            pick = np.unique(rng.integers(0, len(pool), 4))
            for j, i in enumerate(pick):
                z = read(pool[i])
                nets = nets + [z["axis"], z["soviet"]]
            who = rng.integers(0, len(pick), 2 * old)
            sov[:old], rec[:old] = 3 + 2 * who[:old], 1
            axis[old:2 * old], rec[old:2 * old] = 2 + 2 * who[old:], 2
        t = time.time()
        box["d"] = e.play(nets, axis, sov, rec, 1_000_000 + number * 100_003 % 2_000_000_000, a.threads, a.eps, a.lam, a.bonus, a.keep)
        box["t"], box["fresh"] = time.time() - t, rec == 3

    def save():
        extra = {}
        for x, s in zip(L, "as"):
            extra[s + "n"], extra[s + "lr"] = x.n, x.lr
            for k in x.p:
                extra[f"{s}m_{k}"], extra[f"{s}v_{k}"] = x.m[k].cpu().numpy(), x.v[k].cpu().numpy()
        tmp = run / "state.tmp.npz"
        np.savez(tmp, axis=L[0].flat(), soviet=L[1].flat(), round=done, games=games, **extra)
        os.replace(tmp, state)

    batch([x.flat() for x in L], done)
    while time.time() - began < a.hours * 3600 and done < a.rounds and not (run / "stop").exists():
        (d, vps, decisions), seconds, fresh = box["d"], box["t"], box["fresh"]
        # the next games are played while the card learns from these
        th = threading.Thread(target=batch, args=([x.flat() for x in L], done + 1))
        th.start()
        t = time.time()
        row = dict(round=done, games=games, vp=round(float(vps[fresh].mean()), 2), axis_wins=round(float((vps[fresh] >= e.goal).mean()), 3),
                   play_s=round(seconds, 2), decisions=round(decisions / len(vps)), options=len(d["optHex"]))
        g = L[0].load(d)
        for x, s, n in zip(L, (1, 2), ("axis", "soviet")):
            row[n] = lesson(x, d, s, a, rng, g)
            # The games are played while the previous lesson is still going on, so each lesson is about
            # a player two lessons old. With big steps the two overshoot each other in turn; so the step
            # size follows how much the choices change, around a.change.
            got = row[n]["change"]
            x.lr = float(np.clip(x.lr * (0.6 if got > 2 * a.change else 0.85 if got > a.change else 1.15 if got < a.change / 2 else 1), 1e-5, 2e-3))
            row[n]["lr"] = round(x.lr, 6)
        row["learn_s"] = round(time.time() - t, 2)
        games += len(vps)
        done += 1
        th.join()
        if "d" not in box:
            raise SystemExit("the games stopped: " + e.lib.problem().decode())
        row["minutes"] = round((time.time() - began) / 60, 2)
        print(json.dumps(row), file=log, flush=True)
        if done % a.save == 0:
            save()
            f = run / f"old-{done:06d}.npz"
            np.savez(f, axis=L[0].flat(), soviet=L[1].flat(), games=games)
            pool.append(f)
            print(f"round {done}: {games} games, {row['minutes']} min, axis VP {row['vp']}, axis wins {row['axis_wins']:.0%}, "
                  f"randomness {row['axis']['entropy']}/{row['soviet']['entropy']}", flush=True)
    th.join()
    save()


if __name__ == "__main__":
    main()
