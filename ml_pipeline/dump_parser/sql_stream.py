import re
from pathlib import Path
from typing import Iterator

try:
    from isal import igzip as gz_lib
    GZ_BACKEND = "isal.igzip (fast)"
except ImportError:
    import gzip as gz_lib
    GZ_BACKEND = "stdlib gzip (tip: `pip install isal`)"


# C-level regexes matching ONLY namespace 0 tuples
LINKTARGET_NS0_RE = re.compile(r"(?:^|[, ])\((\d+),0,'((?:[^'\\]|\\.)*)'\)")
PAGELINK_NS0_RE = re.compile(r"\((\d+),0,(\d+)\)")


def iter_sql_tuples(gz_path: Path) -> Iterator[list[str | None]]:
    """Streaming parser for MariaDB single-line and multi-line INSERT VALUES."""
    in_insert = False
    with gz_lib.open(gz_path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not in_insert:
                if not line.startswith("INSERT INTO"):
                    continue
                idx = line.find("VALUES")
                if idx == -1:
                    continue
                in_insert = True
                i = idx + 6
            else:
                i = 0

            n = len(line)
            while i < n:
                ch = line[i]
                if ch == "(":
                    i += 1
                    row: list[str | None] = []
                    while i < n:
                        c = line[i]
                        if c == "'":
                            i += 1
                            chars: list[str] = []
                            while i < n:
                                sc = line[i]
                                if sc == "\\":
                                    i += 1
                                    if i < n:
                                        chars.append(line[i])
                                elif sc == "'":
                                    i += 1
                                    break
                                else:
                                    chars.append(sc)
                                i += 1
                            row.append("".join(chars))
                            if i < n and line[i] == ",":
                                i += 1
                            elif i < n and line[i] == ")":
                                i += 1
                                break
                        else:
                            start = i
                            while i < n and line[i] not in ",)":
                                i += 1
                            val = line[start:i]
                            row.append(None if val == "NULL" else val)
                            if i < n and line[i] == ",":
                                i += 1
                            elif i < n and line[i] == ")":
                                i += 1
                                break
                    if row:
                        yield row
                elif ch == ";":
                    in_insert = False
                    break
                else:
                    i += 1