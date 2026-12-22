"""Modelled people for the surroundings: the cast, poses and motion of people.py in real bodies and clothes.

people.Figure decides who stands where, how they hold themselves and how each rigid part moves. This module only
replaces the shapes of those parts. A pack made by people_kit_build.py is bent into the figure's rest pose with its own
joint weights, cut into the figure's moving pieces, and handed back with texture coordinates. Nothing here draws from
the scene's random numbers, so places, timing and hand positions stay as they were.

    use(FOLDER)            from now on people.Figure builds modelled people (use(None) turns it off)
    throwers(job)          the outpost players, who were built with the ball physics, get new shapes on their old keys
    finish(job, dst, cfg)  after the scene's colours are settled: the cloth materials and the pictures they need

The packs come from Microsoft's Rocketbox avatars (MIT licence). They are not in the repository.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np

KEEP = ("handheld", "handheld_screen", "tripod")           # things people hold or wear stay as they were modelled
PRINTS = ("print_white", "print_black", "print_yellow")
DIM = 0.30                                                 # venue.FAR: clothes of the dim crowd at the back of the hall
KIT = None


def _turn(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])


def _place(R, t):
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return M


def _inverse(M):
    return _place(M[:3, :3].T, -M[:3, :3].T @ M[:3, 3])


def _apply(M, v):
    return v @ M[:3, :3].T+M[:3, 3]


class Kit:
    def __init__(self, folder):
        self.folder = Path(folder)
        info = json.loads((self.folder/"kit.json").read_text())
        self.people, self.groups = info["people"], info["groups"]
        self.packs, self.crowd = {}, {}                    # crowd: vertices shared by the still figures at the back
        h = hashlib.sha256((self.folder/"kit.json").read_bytes())
        for name in sorted(self.people):
            h.update((self.folder/f"{name}.npz").read_bytes())
        h.update(Path(__file__).read_bytes())
        self.stamp = h.hexdigest()
        self.parts = []
        for g in self.groups:                              # a foot moves with its shin
            self.parts.append(g.replace("foot", "shin"))

    def pack(self, name):
        if name not in self.packs:
            d = np.load(self.folder/f"{name}.npz")
            p = {k: d[k] for k in ("V", "tri", "uv", "part", "W")}
            p["J"] = {k: np.array(v) for k, v in json.loads(str(d["joints"])).items()}
            self.packs[name] = p
        return self.packs[name]

    def choose(self, fig):
        """A body for this figure, from its own place and build. Officials wear the striped shirts."""
        lk = fig.lk
        rng = np.random.default_rng([int(abs(v)*1000) for v in (*fig.F.o, lk["h"], lk["b"])])
        def narrow(pool, keep, least=3):
            some = [n for n in pool if keep(self.people[n])]
            return some if len(some) >= least else pool
        pool = [n for n, p in self.people.items() if p["woman"] == lk["woman"]]
        if lk["stripes"]:
            pool = narrow(pool, lambda p: p["referee"], 1)
        else:
            young = lk["h"] < 1.56
            pool = narrow(pool, lambda p: young or not p["child"])
            if fig.motion is not None and fig.motion.kind == "operate":
                pool = narrow(pool, lambda p: not p["shorts"])
            pool = narrow(pool, lambda p: (p["cuff"] < .75) == (lk["top"] == "tee"))
            pool = narrow(pool, lambda p: p["fair"] == (lk["hair"] not in ("hair_black", "hair_brown")))
        return sorted(pool)[int(rng.integers(len(pool)))]

    def pose(self, fig, name):
        """Every vertex of the pack in the figure's own frame, standing or sitting as the figure rests."""
        from people import _bone
        p, rest, tall = self.pack(name), fig.rest, self.people[name]["height"]
        J, j = p["J"], rest["j"]
        k = fig.lk["h"]/tall
        girth = k*(1+.8*(fig.lk["b"]-1))                   # heavier and lighter builds, a little less than the drawn ones
        hips = (J["H1"]+J["H-1"])/2+[0, 0, .03*tall]       # people.Figure keeps the hip joints this far under its centre
        spine = np.linalg.norm(fig.neck_l)/(J["neck"][2]-hips[2])
        chest = np.linalg.norm(j[1]["S"]-j[-1]["S"])/np.linalg.norm(J["S1"]-J["S-1"])
        origin = _place(np.eye(3), -hips)
        T = dict(pelvis=rest["pelvis"] @ np.diag([girth, girth, k, 1]) @ origin,
                 torso=rest["torso"] @ np.diag([girth, (chest+girth)/2, spine, 1]) @ origin,
                 head=rest["head"] @ np.diag([k, k, k, 1]) @ _place(np.eye(3), -J["neck"]))
        for s in (1, -1):
            for up, low, bind, goal, pole in ((f"uarm{s}", f"farm{s}", ("S", "E", "Wr"), ("S", "E", "Wr"), (-1., 0, 0)),
                                              (f"thigh{s}", f"shin{s}", ("H", "K", "A"), ("Hj", "Kn", "An"), (1., 0, 0))):
                a, b, c = (J[f"{q}{s}"] for q in bind)
                A, B, C = (j[s][q] for q in goal)
                u = (c-a)/np.linalg.norm(c-a)
                hinge = np.cross(u, np.array(pole)-u*(u @ np.array(pole)))
                for bone, p0, p1, q0, q1 in ((up, a, b, A, B), (low, b, c, B, C)):
                    long = np.linalg.norm(q1-q0)/np.linalg.norm(p1-p0)
                    T[bone] = rest[bone] @ np.diag([girth, girth, long, 1]) @ _inverse(_bone(p0, p1, hinge))
            toe = np.asarray(fig.toe[s], float)
            T[f"foot{s}"] = _place(_turn(np.arctan2(toe[1], toe[0])), j[s]["An"]) @ np.diag([k, k, k, 1]) @ _place(np.eye(3), -J[f"A{s}"])
        M = np.einsum("vg,gij->vij", p["W"], np.array([T[g] for g in self.groups]))
        return np.einsum("vij,vj->vi", M, np.column_stack([p["V"], np.ones(len(p["V"]))]))[:, :3]

    def surfaces(self, fig, name, far=False):
        """Names of the surfaces. finish() turns them into materials once the scene's colours are known."""
        out = []
        for part in self.people[name]["parts"]:
            dye = fig.lk["shirt"].removeprefix("far_") if part == "body" else ""
            if part == "body" and fig.lk["stripes"]:
                part, dye = "ref", ""
            out.append(f"kit~{name}~{part}~{dye}~{'far' if far else ''}")
        return out

    def dress(self, fig):
        """The figure's pieces in modelled shapes (fig.coat). Held things, radios and lettering stay in fig.pieces."""
        name = fig.kit = self.choose(fig)
        p, V = self.pack(name), self.pose(fig, name)
        ride = {b: b for b in self.parts}
        if fig.rig == "sway":
            ride = {b: "torso" if "arm" in b else "pelvis" if b.startswith(("thigh", "shin")) else b for b in ride}
        elif fig.rig is None:
            ride = dict.fromkeys(ride, "pelvis")
        rides = np.array([ride[b] for b in self.parts])[p["W"].argmax(1)]
        old, fig.pieces, fig.coat = fig.pieces, {}, {}
        mats = self.surfaces(fig, name)
        for piece in sorted(set(ride.values())):
            # A triangle between two parts goes with both, so a bending joint never opens.
            mine = (rides[p["tri"]] == piece).any(1)
            ids, ix = np.unique(p["tri"][mine], return_inverse=True)
            fig.coat[piece] = dict(verts=_apply(_inverse(fig.rest[piece]), V[ids]), faces=ix.reshape(-1, 3), uv=p["uv"][mine],
                                   mats=mats, fmat=p["part"][mine])
        back = self._back(fig, V, p) if fig.text is not None or any(m in g for g in old.values() for m in PRINTS) else None
        for piece, grp in old.items():
            for mat, (v, f) in grp.items():
                if mat in KEEP:
                    fig.pieces.setdefault(piece, {})[mat] = (v, f)
                elif mat in PRINTS:
                    body = fig.rest[piece]
                    fig.pieces.setdefault(piece, {})[mat] = (_apply(_inverse(body), back(_apply(body, v))), f)
        if fig.text is not None:
            wide = .30*len(fig.text["body"])*fig.text["height"]
            at = fig.text["rest"][:3, 3]
            spots = back(at+np.array([[0, y, z] for y in np.linspace(-wide, wide, 7) for z in (-.04, 0, .04)]))
            fig.text["rest"][0, 3] = spots[:, 0].min()
            fig.text["local"] = _inverse(fig.rest["torso" if fig.rig else "pelvis"]) @ fig.text["rest"]

    def _back(self, fig, V, p):
        """A function that moves points onto the back of the shirt, 4 mm clear of the cloth."""
        up, down = fig.rest["torso"], _inverse(fig.rest["torso"])
        q = _apply(down, V[p["W"][:, self.groups.index("torso")] > .5])
        q = q[q[:, 0] < 0]

        def onto(points):
            w = _apply(down, np.asarray(points, float))
            d = ((w[:, None, 1:]-q[None, :, 1:])**2).sum(2)
            near = np.argsort(d, axis=1)[:, :4]
            w[:, 0] = q[:, 0][near].min(1)-.004
            return _apply(up, w)
        return onto

    def stand_in(self, fig):
        """A still figure at the back: one shared mesh per body and pose, placed and scaled. Returns a scene entry."""
        import people
        global KIT
        lk, name = fig.lk, self.choose(fig)
        cheer = lk.get("cheering")
        pose = lk["sit"] if fig.sit else (f"cheer{cheer}" if cheer else lk["arms"])
        gaze = int(lk["turn"] > 0)
        key = f"{name}~{pose}~{gaze}"
        if key not in self.crowd:
            like = dict(lk, h=self.people[name]["height"], b=1.0, turn=(-.28, .28)[gaze], lean=.02, stripes=False)
            hold, KIT = KIT, None
            try:
                twin = people.Figure(np.random.default_rng(list(key.encode())), 0, 0, 0, "sit" if fig.sit else "stand", like, seat=.42, motion=None)
            finally:
                KIT = hold
            self.crowd[key] = np.round(self.pose(twin, name), 3).tolist()
        # A seated body is not scaled: the seat would no longer meet it.
        return dict(kind="person", mesh=key, loc=fig.F.o.round(4).tolist(), yaw=round(float(fig.F.yaw), 4),
                    scale=1.0 if fig.sit else round(lk["h"]/self.people[name]["height"], 4),
                    mats=self.surfaces(fig, name, lk["shirt"].startswith("far_")))


def use(folder):
    global KIT
    KIT = Kit(folder) if folder else None
    return KIT


def throwers(job):
    """The outpost players keep every key, so the ball stays in the palm. Only the shapes of their parts change."""
    import people
    cast = {}
    for q in job["movers"]:
        if q.get("outpost"):
            cast.setdefault(q["outpost"], {})[q["name"].rsplit("_", 1)[1]] = q
    for who, by in cast.items():
        h = float(np.linalg.norm(np.subtract(by["uarm1"]["loc"][0], by["farm1"]["loc"][0])))/.172
        shirt = next(m for m in by["torso"]["mats"] if m.startswith("shirt_"))
        rng = np.random.default_rng(list(who.encode()))
        lk = people.look(rng, shirt=shirt, arms="down", kind="student")
        lk.update(stride=False, turn=0., lean=.015, h=h, b=min(lk["b"], 1.05), top="tee")
        fig = people.Figure(rng, 0, 0, 0, lk=lk, motion="coach")
        if set(fig.coat) != set(by):
            raise ValueError(f"{who}: parts differ {sorted(set(fig.coat) ^ set(by))}")
        for part, coat in fig.coat.items():
            by[part].update(sewn(coat))
    return len(cast)


def sewn(coat):
    """A coat as the fields of a scene entry."""
    return dict(verts=np.round(coat["verts"], 4).tolist(), faces=coat["faces"].tolist(), fmat=coat["fmat"].tolist(), mats=list(coat["mats"]),
                flat=[], uv=np.round(coat["uv"].reshape(-1), 4).tolist())


def finish(job, dst, cfg):
    """Materials for every surface the cast wears, the pictures beside the job, and the crowd's shared shapes."""
    crowd = [s for s in job["static"] if s["kind"] == "person"]
    used = {m for q in job["movers"] for m in q["mats"] if m.startswith("kit~")} | {m for s in crowd for m in s["mats"]}
    where = Path(dst)/"surfaces"/"people"
    where.mkdir(parents=True, exist_ok=True)
    pictures = set()
    for m in sorted(used):
        _, name, part, dye, far = m.split("~")
        pictures.add(f"{name}_{part}.png")
        look = dict(image=f"people/{name}_{part}.png", gain=round(cfg.get("gain", 1.0)*(cfg.get("dim", DIM) if far else 1.0), 4))
        if dye:
            look["dye"] = [round(float(c), 5) for c in job["materials"][dye]["color"][:3]]
        if part == "hair":
            look["cut"] = True
        job["materials"][m] = dict(color=[.5, .5, .5], rough=.6 if part == "head" else .85, specular=.25, person=look)
    for q in sorted(pictures):
        shutil.copy2(KIT.folder/q, where/q)
    keys = {s["mesh"] for s in crowd}
    bodies = {k.split("~")[0] for k in keys}
    job["people_meshes"] = {k: KIT.crowd[k] for k in sorted(keys)}
    job["people_bodies"] = {n: dict(faces=KIT.pack(n)["tri"].tolist(), uv=np.round(KIT.pack(n)["uv"].reshape(-1), 4).tolist(),
                                    fmat=KIT.pack(n)["part"].tolist()) for n in sorted(bodies)}
    return dict(bodies=len({m.split("~")[1] for m in used}), surfaces=len(used), pictures=len(pictures), crowd=len(crowd), shared=len(keys))
