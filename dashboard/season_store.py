"""The season's results after a release, without opening again the matches that did not change.

    python dashboard/season_store.py types --out DIR         # DIR/team_types.json, as src/frc_vision_scout/robot_sizes.py --out DIR
    python dashboard/season_store.py index [--code COPY]     # season.json, season_matches.json and index.json, as dashboard_export.write_index()
    python dashboard/season_store.py export                  # the page's check that the two files of every match belong together
    python dashboard/season_store.py fill [--code COPY]      # only the store, writing nothing else: every file is read once, where the three above would do it in turn
    python dashboard/season_store.py check [--code COPY]     # once a day: everything in full with the plain code, every file read, and compared

Use the project's Python (`uv run python ...`): new matches need numpy. Options of all: --data (default data/dashboard), --store.

What the results need from one match is small: a robot's numbers, not its path. It is kept in a store (SQLite) under
  - the checksum of the match's meta.json and frames.json. A file that is the same as before (filestate.py: size, times and inode, or a
    clone nobody wrote to) is not read for that. `check` reads them all;
  - the checksum of the code that made it. Other code, and every match is opened again;
  - its own checksum. A damaged entry is made again; a store that SQLite cannot read is put aside, and everything is made again.

The index and the season are not worked out here. The code that does it (--code: a copy of the project, by default this one) runs as it is, over all
matches in their order. Only where it would read a meta.json it is handed what it read from that file the last time. What was read is recorded while
the code runs over the whole file, so it cannot be too little: a part of the file that was not recorded stops the run (Unrecorded) and the matches are
opened again. Every new entry is tried before it is kept: the results of the new matches from the files and from the entries must be equal. The
season's files are replaced together, at the end.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path, PosixPath

sys.path.append(str(Path(__file__).resolve().parent))
import filestate  # noqa: E402  dashboard/filestate.py

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "dashboard"
FILES = ("meta.json", "frames.json")
RESULTS = ("season.json", "season_matches.json", "index.json")     # in the order they are replaced: the index names the versions of the others
RESULT = "SELECT part, match, code, sha, body, own FROM result WHERE part = ?"
GAP = "\0"          # in a stored dict: names that were asked for and not there. Anything else that is missing was not recorded
WHEN = re.compile(rb'"generated_at":"[^"]*"')


class Unrecorded(BaseException):
    """the code asks for a part of a match that it did not read last time. Not an Exception: write_index() goes on after those"""


def sha(*parts: bytes) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(len(p).to_bytes(8, "little") + p)
    return h.hexdigest()


def sha_files(paths, *more: str) -> str:
    return sha(*(x for p in paths for x in (p.name.encode(), p.read_bytes())), *(m.encode() for m in more))


def packed(v) -> str:
    return json.dumps(v, separators=(",", ":"))


# ---------------------------------------------------------------------------------------------- the store
class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.damaged = path, 0
        self.lock = open(path.with_name(path.name + ".lock"), "w")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        try:
            self.open()
            if self.db.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("quick_check")
        except sqlite3.DatabaseError as e:
            self.aside(e)

    def open(self) -> None:
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS file (match TEXT PRIMARY KEY, sig TEXT, sha TEXT, own TEXT) WITHOUT ROWID")
        self.db.execute("CREATE TABLE IF NOT EXISTS result (part TEXT, match TEXT, code TEXT, sha TEXT, body TEXT, own TEXT, PRIMARY KEY (part, match)) WITHOUT ROWID")

    def aside(self, why) -> None:
        print(f"the store cannot be read ({why}): put aside, everything is made again", file=sys.stderr)
        self.db.close()
        for end in ("", "-journal"):
            p = self.path.with_name(self.path.name + end)
            if p.exists():
                p.replace(p.with_name(f"{p.name}.damaged"))
        self.open()

    def rows(self, sql: str, *args) -> list[tuple]:
        """rows whose last column is the checksum of the others; the rest is left out"""
        try:
            got = self.db.execute(sql, args).fetchall()
            good = [r[:-1] for r in got if r[-1] == sha(*(str(x).encode() for x in r[:-1]))[:16]]
        except (sqlite3.DatabaseError, UnicodeError) as e:
            self.aside(e)
            return []
        self.damaged += len(got) - len(good)
        return good

    def write(self, table: str, rows: list[tuple]) -> None:
        if rows:
            self.db.execute("BEGIN")
            self.db.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * (len(rows[0]) + 1))})",
                                [(*r, sha(*(str(x).encode() for x in r))[:16]) for r in rows])
            self.db.execute("COMMIT")


class Matches:
    """the match folders as they are now, and the checksum of each, read only where the folder changed"""

    def __init__(self, data: Path, store: Store):
        self.data, self.store, self.now, self.sha, self.old = data, store, {}, {}, {}
        for d in os.scandir(data):
            if (sig := self.look(d.name)) != "[null,null]":
                self.now[d.name] = sig
        for m, sig, h in store.rows("SELECT match, sig, sha, own FROM file"):
            if self.now.get(m) == sig:
                self.sha[m] = self.old[m] = h
            elif m in self.now and all(map(filestate.same, json.loads(sig), json.loads(self.now[m]))):
                self.sha[m] = h

    def look(self, match: str) -> str:
        out = []
        for name in FILES:
            try:
                out.append(filestate.look(os.path.join(self.data, match, name)))
            except (FileNotFoundError, NotADirectoryError):
                out.append(None)
        return packed(out)

    def read(self, match: str) -> list[bytes]:
        """the content of both files, and their checksum with it"""
        sig = self.look(match)
        body = [(self.data / match / n).read_bytes() if (self.data / match / n).exists() else b"" for n in FILES]
        if sig != self.look(match):
            sys.exit(f"error: {match} changed while it was read; run this again")
        self.now[match], self.sha[match] = sig, sha(*body)
        return body

    def of(self, match: str) -> str:
        if match not in self.sha:
            self.read(match)
        return self.sha[match]

    def save(self) -> None:
        self.store.write("file", [(m, self.now[m], h) for m, h in self.sha.items() if m not in self.old or self.old[m] != h])
        self.old = dict(self.sha)


class Part:
    """one of the results: what is known of it, and what is made again. make(matches) gives {match: result}"""

    def __init__(self, name: str, code: str, store: Store, matches: Matches, make):
        self.name, self.code, self.store, self.matches, self.make = name, code, store, matches, make
        self.rows = {m: (h, body) for _, m, c, h, body in store.rows(RESULT, name) if c == code}

    def lacks(self, wanted) -> list[str]:
        return [m for m in wanted if m not in self.rows or self.matches.of(m) != self.rows[m][0]]

    def fill(self, names: list[str]) -> None:
        for m in names:
            self.matches.of(m)
        new = self.make(names)
        if moved := [m for m in names if self.matches.look(m) != self.matches.now[m]]:
            sys.exit(f"error: {moved[0]} changed while it was read; run this again")
        self.matches.save()
        rows = [(self.name, m, self.code, self.matches.of(m), body) for m, body in new.items()]
        self.store.write("result", rows)
        self.rows |= {m: (h, body) for _, m, _, h, body in rows}

    def of(self, wanted: list[str]) -> dict[str, str]:
        """{match: result} of all of them; one that cannot be made is left out"""
        todo = self.lacks(wanted)
        print(f"{self.name}: {len(todo)} of {len(wanted)} matches opened", file=sys.stderr)
        for some in chunks(todo):
            self.fill(some)
        return {m: self.rows[m][1] for m in wanted if m in self.rows and self.rows[m][0] == self.matches.of(m)}


def chunks(names: list[str], n: int = 500):
    """so many that their files stay in the system's memory until every part has read them"""
    return [names[i:i + n] for i in range(0, len(names), n)]


# ---------------------------------------------------------------------------------------------- robot sizes
class Sizes(Part):
    def __init__(self, data: Path, store: Store, matches: Matches):
        path = ROOT / "src" / "frc_vision_scout" / "robot_sizes.py"
        spec = importlib.util.spec_from_file_location("robot_sizes", path)
        self.plain = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.plain)
        self.data, self.field = data, json.loads((data / "field.json").read_text())
        super().__init__("robot sizes", sha_files([path, data / "field.json"], sys.version), store, matches, lambda names: {m: self.one(*matches.read(m)) for m in names})

    def one(self, meta: bytes, frames: bytes) -> str:
        return packed(self.plain.match_passes(self.field, json.loads(frames), json.loads(meta)))

    def wanted(self) -> list[str]:
        return sorted(m for m in self.matches.now if (self.data / m / "frames.json").exists())

    def whole(self) -> dict:
        return self.plain.classify((m, json.loads(body)) for m, body in self.of(self.wanted()).items())


# ---------------------------------------------------------------------------------------------- index and season
class Read(dict):
    """a dict of a meta.json that remembers what was read from it"""

    def __init__(self, d: dict):
        super().__init__(d)
        self.seen, self.absent = {}, set()

    def one(self, k):
        if k not in self.seen:
            self.seen[k] = watched(dict.__getitem__(self, k))
        return self.seen[k]

    def every(self) -> None:
        self.absent = None      # all names are known: a missing one is really not there
        for k in dict.keys(self):
            self.one(k)

    def here(self, k) -> bool:
        if dict.__contains__(self, k):
            return True
        if self.absent is not None:
            self.absent.add(k)
        return False

    def __getitem__(self, k):
        if not self.here(k):
            raise KeyError(k)
        return self.one(k)

    def get(self, k, default=None):
        return self.one(k) if self.here(k) else default

    def __contains__(self, k):
        if there := self.here(k):
            self.one(k)
        return there

    def __iter__(self):
        self.every()
        return dict.__iter__(self)

    def __len__(self):
        self.every()
        return dict.__len__(self)

    def __bool__(self):
        return True             # an empty one is not watched

    def keys(self):
        self.every()
        return dict.keys(self)

    def values(self):
        self.every()
        return self.seen.values() if list(self.seen) == list(dict.keys(self)) else [self.seen[k] for k in dict.keys(self)]

    def items(self):
        self.every()
        return [(k, self.seen[k]) for k in dict.keys(self)]

    def no(self, *a, **k):
        raise Unrecorded("an operation on a part of meta.json that cannot be recorded")

    copy = pop = popitem = update = setdefault = clear = __or__ = __ror__ = __ior__ = __eq__ = __ne__ = __setitem__ = __delitem__ = __reversed__ = no
    __hash__ = None


def watched(v):
    if isinstance(v, dict):
        return Read(v) if v else v
    return [watched(x) for x in v] if isinstance(v, list) else v


def recorded(v):
    """what was read, as plain JSON"""
    if isinstance(v, Read):
        out = {k: recorded(v.seen[k]) for k in dict.keys(v) if k in v.seen}
        return out if v.absent is None else {**out, GAP: sorted(v.absent)}
    return [recorded(x) for x in v] if isinstance(v, list) else v


class Stored(dict):
    """a dict of which a part was recorded: asking for anything else stops the run"""

    def __missing__(self, k):
        if k in self.absent:
            raise KeyError(k)
        raise Unrecorded(k)

    def get(self, k, default=None):
        try:
            return self[k]
        except KeyError:
            return default

    def __contains__(self, k):
        try:
            self[k]
        except KeyError:
            return False
        return True

    def __bool__(self):
        return True

    def no(self, *a, **k):
        raise Unrecorded("all of a dict of which only a part is recorded")

    __iter__ = __len__ = keys = values = items = copy = pop = popitem = update = setdefault = clear = no
    __or__ = __ror__ = __ior__ = __eq__ = __ne__ = __setitem__ = __delitem__ = __reversed__ = no
    __hash__ = None


def stored(d: dict):
    if GAP not in d:
        return d
    absent = frozenset(d.pop(GAP))
    d = Stored(d)
    d.absent = absent
    return d


class Text(str):
    """stands for the content of a meta.json; its value is the match's name"""


class Folder(PosixPath):
    def __truediv__(self, name):
        return Meta(super().__truediv__(name)) if name == "meta.json" else Path(self) / name


class Meta(PosixPath):
    def exists(self, **_):
        return True

    def read_text(self, *_, **__):
        return Text(self.parent.name)


class Season:
    """write_index() of a code copy, over chosen matches, each from its file or from the store"""

    def __init__(self, code: Path, data: Path, work: Path, matches: Matches):
        self.data, self.work, self.matches = data, work, matches
        os.environ["FRC_DASH_DIR"] = str(data)
        sys.path.insert(0, str(code / "src"))
        self.export = importlib.import_module("frc_vision_scout.dashboard_export")
        self.season = importlib.import_module("frc_vision_scout.dashboard_season")
        here = code.resolve() / "src" / "frc_vision_scout"
        if Path(self.export.__file__).resolve().parent != here:
            sys.exit(f"error: the code of {here} was not loaded")
        names = [p for p in sorted(here.iterdir()) if p.suffix in (".py", ".json")]
        self.code = sha_files([*names, Path(__file__)], sys.version)
        self.sources: dict = {}
        for part, mod in (("index", self.export), ("season", self.season)):
            mod.json = types.SimpleNamespace(**{k: v for k, v in vars(json).items() if not k.startswith("__")})
            mod.json.loads = lambda text, _part=part, **kw: self.sources[_part](str(text)) if type(text) is Text else json.loads(text, **kw)
        self.season.Path = lambda *a: a[0] if isinstance(a[0], Listed) else Path(*a)

    def run(self, names: list[str], sources: dict) -> dict[str, bytes]:
        """the three files, made from these matches"""
        with tempfile.TemporaryDirectory(dir=self.work) as tmp:
            out = Path(tmp)
            for p in self.data.iterdir():
                if p.name not in RESULTS and not p.name.startswith(".") and p.name not in self.matches.now:
                    (out / p.name).symlink_to(p)      # tba, epa, library, replay3d
            listed = Listed(out)
            listed.folders = [Folder(self.data / m) for m in names]
            self.sources, self.export.DASH_DIR = sources, listed
            index = self.export.write_index()
            if not (index.get("season") and index.get("season_matches")):
                sys.exit("error: the season's files were not made (see above); nothing was changed")
            return {n: (out / n).read_bytes() for n in RESULTS}


class Listed(PosixPath):
    def exists(self, **_):
        return True

    def iterdir(self):
        return iter(self.folders)


def undated(body: bytes) -> bytes:
    return WHEN.sub(b'"generated_at":""', body, count=1)


class Index:
    """two parts, made together: what write_index() and what build_season() read from a meta.json"""

    def __init__(self, data: Path, store: Store, matches: Matches, code: Path, work: Path):
        self.data, self.matches, self.job = data, matches, Season(code, data, work, matches)
        drop_old_numbers({m for _, m, _, h, _ in store.rows(RESULT, "season") if m in matches.now and matches.of(m) != h})
        made: dict = {}
        self.index = Part("index", self.job.code, store, matches, lambda names: made.update(self.make(names)) or made["index"])
        self.season = Part("season", self.job.code, store, matches, lambda names: made["season"])

    def wanted(self) -> list[str]:
        return sorted(m for m in self.matches.now if not m.startswith(".") and (self.data / m / "meta.json").exists())

    def lacks(self, wanted) -> list[str]:
        either = set(self.index.lacks(wanted)) | set(self.season.lacks(wanted))
        return [m for m in wanted if m in either]

    def fill(self, names: list[str]) -> None:
        self.index.fill(names)
        self.season.fill(names)

    def make(self, names: list[str]) -> dict[str, dict[str, str]]:
        """the code runs over the files of these matches, then over what was recorded: both must give the same"""
        made: dict = {"index": {}, "season": {}}
        now: dict = {}

        def done(part: str) -> None:
            if part in now:
                m, seen = now.pop(part)
                made[part][m] = packed(recorded(seen))

        def reader(part: str):
            def load(m: str):
                done(part)                      # the match before is finished; only one is held in memory
                now[part] = (m, watched(json.loads((self.data / m / "meta.json").read_bytes())))
                return now[part][1]
            return load
        plain = self.job.run(names, {part: reader(part) for part in made})
        for part in made:
            done(part)
        if made["index"].keys() != made["season"].keys():
            sys.exit("error: the index and the season did not read the same matches")
        for m in set(names) - made["index"].keys():     # the code leaves such a folder out
            print(f"{m}/meta.json cannot be read: left out", file=sys.stderr)
        again = self.job.run([m for m in names if m in made["index"]], {part: self.reader(made[part]) for part in made})
        for n in RESULTS:
            if undated(plain[n]) != undated(again[n]):
                sys.exit(f"error: {n} differs between the files and the new entries of the store; nothing was changed")
        return made

    @staticmethod
    def reader(bodies: dict):
        return lambda m: json.loads(bodies[m], object_hook=stored)

    def whole(self) -> dict[str, bytes]:
        wanted = self.wanted()
        todo = self.lacks(wanted)
        for last in (False, True):
            print(f"index and season: {len(todo)} of {len(wanted)} matches opened", file=sys.stderr)
            for some in chunks(todo):
                self.fill(some)
            have = {p.name: {m: p.rows[m][1] for m in wanted if m in p.rows and p.rows[m][0] == self.matches.of(m)} for p in (self.index, self.season)}
            try:
                return self.job.run([m for m in wanted if m in have["index"]], {name: self.reader(bodies) for name, bodies in have.items()})
            except Unrecorded as e:
                if last:
                    raise SystemExit(f"error: {e} is asked for and was not recorded; nothing was changed") from None
                print(f"{e}: not read the last time. Every match is opened again", file=sys.stderr)
                todo = wanted
        raise AssertionError


def drop_old_numbers(changed: set[str]) -> None:
    """the caches of defence.py and dead_time.py go by the export's time and the size of frames.json: not enough for a file that was corrected by hand"""
    if not changed:
        return
    for mod, name in (("defence", "DefenceCache"), ("dead_time", "DeadTimeCache")):
        cache = getattr(importlib.import_module(f"frc_vision_scout.{mod}"), name)()
        gone = [m for m in changed if cache.d.pop(m, None)]
        if gone:
            cache.new = len(gone)
            cache.save()


def replace(files: dict[str, bytes], folder: Path) -> None:
    for n in RESULTS:
        (folder / f".{n}.tmp-{os.getpid()}").write_bytes(files[n])
    for n in RESULTS:
        (folder / f".{n}.tmp-{os.getpid()}").replace(folder / n)


# ---------------------------------------------------------------------------------------------- the page's check
class Export(Part):
    def __init__(self, data: Path, store: Store, matches: Matches):
        self.data, self.bad = data, {}
        code = subprocess.run(["node", str(SAME), "--code"], stdout=subprocess.PIPE, text=True, check=True).stdout
        super().__init__("the page's check", sha_files([SAME], code), store, matches, self.make_them)

    def make_them(self, names: list[str]) -> dict[str, str]:
        found = same_export(self.data, names)
        self.bad |= found
        return {m: "ok" for m in names if m not in found}       # a bad one is looked at every time

    def wanted(self) -> list[str]:
        ids = [m["id"] for m in json.loads((self.data / "index.json").read_bytes())["matches"]]
        if gone := [m for m in ids if "null" in self.matches.now.get(m, "null")]:
            sys.exit(f"error: index.json lists {gone[0]}, whose files are not all here")
        return ids

    def whole(self) -> str:
        ids = self.wanted()
        good = self.of(ids)
        return "".join(self.bad[m] for m in ids if m not in good) + f"{len(ids)} checked\n"


SAME = Path(__file__).with_name("same_export.mjs")


def same_export(data: Path, names: list[str]) -> dict[str, str]:
    """{match: what same_export.mjs says} of those that fail"""
    out = subprocess.run(["node", str(SAME), str(data)], input=json.dumps(names), stdout=subprocess.PIPE, text=True, check=True).stdout
    return {part.split("\n", 1)[0].strip(): "BAD" + part for part in re.split(r"^BAD", out, flags=re.M)[1:]}


# ---------------------------------------------------------------------------------------------- everything, and once a day
def fill(parts, matches: Matches) -> None:
    """a new store, or new code: every match is read from the disk once, for all parts"""
    todo = sorted({m for p in parts for m in p.lacks(p.wanted())})
    for i, some in enumerate(chunks(todo), 1):
        for p in parts:
            if names := p.lacks([m for m in p.wanted() if m in set(some)]):
                p.fill(names)
        print(f"{min(i * 500, len(todo))} of {len(todo)} matches", file=sys.stderr, flush=True)


def check(data: Path, store: Store, matches: Matches, code: Path, work: Path) -> int:
    """the plain code over all files, against the store"""
    t0, bad = time.time(), []
    say = lambda what: print(f"{time.time() - t0:6.0f} s  {what}", flush=True)  # noqa: E731
    sizes, both, pages = Sizes(data, store, matches), Index(data, store, matches, code, work), Export(data, store, matches)
    sizes.whole()
    fast = both.whole()
    pages.whole()
    say("made from the store")
    opened = 0
    for some in chunks(sorted(matches.now)):
        for m in some:
            was = matches.sha.get(m)
            body = matches.read(m)
            opened += 1
            if was and matches.sha[m] != was:
                bad.append(f"{m}: its files are not those the store knows, although nothing shows it")
            if m in sizes.rows and sizes.one(*body) != sizes.rows[m][1]:
                bad.append(f"{m}: robot sizes")
        here = [m for m in some if m in pages.rows]
        bad += [f"{m}: the page's check" for m in same_export(data, here)]
    say(f"{opened} matches read: checksums, robot sizes and the page's check")
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        full, env = Path(tmp) / "dashboard", dict(os.environ)
        full.mkdir()
        for p in data.iterdir():
            if p.name not in RESULTS:
                (full / p.name).symlink_to(p)
        for name in ("FRC_DEAD_TIME_CACHE", "FRC_DEFENCE_CACHE"):       # a copy: the plain code must not change them
            old = env.get(name)
            if not old:
                sys.exit(f"error: {name} is not set")
            env[name] = shutil.copy(old, tmp)
        env |= {"FRC_DASH_DIR": str(full), "PYTHONPATH": str(code / "src")}
        subprocess.run([sys.executable, "-c", "from frc_vision_scout.dashboard_export import write_index; write_index()"], env=env, check=True, cwd=code)
        for n in RESULTS:
            same = undated((full / n).read_bytes()) == undated(fast[n])
            say(f"{n}: {'identical but for generated_at' if same else 'DIFFERS'} ({len(fast[n])} bytes)")
            if not same:
                bad.append(n)
                shutil.copy(full / n, work / f"full_{n}")
                (work / f"store_{n}").write_bytes(fast[n])
    for b in bad:
        print("WRONG", b)
    print("the store gives what the full rebuild gives" if not bad else f"the store is wrong: delete {store.path} and rebuild")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("types", "index", "export", "check", "fill"))
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--store", type=Path, help="default: season_store/store.sqlite beside the data folder")
    ap.add_argument("--code", type=Path, default=ROOT, help="the project copy whose src/ makes the index and the season (default: this one)")
    ap.add_argument("--out", type=Path, help="types: folder for team_types.json")
    a = ap.parse_args(argv)
    data = a.data.resolve()
    if not (data / "field.json").is_file():
        sys.exit(f"error: no {data / 'field.json'}: is the data disk mounted?")
    store = Store(a.store or data.parent / "season_store" / "store.sqlite")
    work = store.path.parent
    matches = Matches(data, store)
    try:
        if a.what == "types":
            if not a.out:
                ap.error("types needs --out")
            t = Sizes(data, store, matches).whole()
            a.out.mkdir(parents=True, exist_ok=True)
            path = a.out / "team_types.json"
            path.write_text(packed(t))
            print(f"{path}: {t['low']} low, {t['tall']} tall teams; trench passes by low teams {t['low_passes']}, by tall teams {t['tall_passes']}")
        elif a.what == "index":
            files = Index(data, store, matches, a.code, work).whole()
            replace(files, data)
            i = json.loads(files["index.json"])
            print(sys.modules["frc_vision_scout.dashboard_export"].__file__)
            print(len(i["matches"]), i["season"], i["season_matches"], i.get("team_types"))
        elif a.what == "export":
            print(Export(data, store, matches).whole(), end="")
        elif a.what == "fill":
            fill((Sizes(data, store, matches), Index(data, store, matches, a.code, work), Export(data, store, matches)), matches)
        else:
            return check(data, store, matches, a.code, work)
    finally:
        if store.damaged:
            print(f"{store.damaged} damaged entries of the store were made again", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
