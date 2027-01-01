"""Which files are still the same, without reading them: used by season_store.py, hosting/sync.py and the release scripts.

A file is unchanged when its size, its times and its inode are as they were. The time of the last change (ctime) is set by the system alone, so a change
shows also when a program sets the other time back. A release is built in a clone of the data folder (cp -c), which then takes the place of the site's:
other files with the same content. APFS numbers a file's content (the clone id): a clone has the number of its original until it is written to.
Whoever goes by this reads everything once a day (season_store.py check, hosting/sync.py --dry-run --rehash). Standard library only.
"""
from __future__ import annotations

import ctypes
import os
import struct
import sys
from pathlib import Path


class _Attributes(ctypes.Structure):       # struct attrlist of getattrlist(2)
    _fields_ = [("count", ctypes.c_ushort), ("reserved", ctypes.c_uint16)] + [(n, ctypes.c_uint32) for n in ("common", "volume", "folder", "file", "fork")]


_CLONE, _LIBC = _Attributes(5, 0, 0, 0, 0, 0, 0x100), ctypes.CDLL(None)     # ATTR_CMNEXT_CLONEID


def clone_id(path) -> int:
    """0 where there is none"""
    answer = ctypes.create_string_buffer(16)
    if sys.platform != "darwin" or _LIBC.getattrlist(os.fsencode(path), ctypes.byref(_CLONE), answer, 16, 0x20):     # FSOPT_ATTR_CMN_EXTENDED
        return 0
    return struct.unpack_from("=IQ", answer.raw)[1]


def look(path, clones: bool = True) -> list[int]:
    """[size, time written, clone id, inode, time changed]"""
    s = os.stat(path, follow_symlinks=True)
    return [s.st_size, s.st_mtime_ns, clone_id(path) if clones else 0, s.st_ino, s.st_ctime_ns]


def same(was: list[int] | None, now: list[int] | None) -> bool:
    """the same file, not written to since, or a clone of it that nobody wrote to"""
    if was is None or now is None:
        return was is now
    if was[3] == now[3]:
        return was[:2] == now[:2] and was[4] == now[4]
    return was[:3] == now[:3] and was[2] != 0


def known(seen: list, now: list[int] | None) -> bool:
    """`now` is one of these files with the same content. A file that was seen itself is held to its own times: its clones say nothing about it"""
    own = [was for was in seen if was and now and was[3] == now[3]]
    return same(own[-1], now) if own else any(same(was, now) for was in seen)


def scan(root: Path) -> dict[str, list[int]]:
    """{path below root: look()} of every file. A link, or anything that is no plain file or folder, stops it"""
    out, todo = {}, [""]
    while todo:
        at = todo.pop()
        with os.scandir(os.path.join(root, at)) as entries:
            for e in entries:
                key = f"{at}/{e.name}" if at else e.name
                if e.is_dir(follow_symlinks=False):
                    todo.append(key)
                elif e.is_file(follow_symlinks=False):
                    out[key] = look(e.path)
                else:
                    raise ValueError(f"not a plain file: {e.path}")
    return out
