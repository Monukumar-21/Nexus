import time
from pathlib import Path

from .sql_stream import LINKTARGET_NS0_RE, gz_lib, iter_sql_tuples


def parse_pages(page_gz: Path, max_articles: int | None):
    t0 = time.time()
    print(f"[1/5] Streaming {page_gz.name} ...")

    wiki_to_dense: dict[int, int] = {}
    title_to_dense: dict[str, int] = {}
    dense_to_title: list[str] = []
    redirect_id_to_title: dict[int, str] = {}
    max_wiki_id: int | None = None

    for row in iter_sql_tuples(page_gz):
        if len(row) < 4 or row[1] != "0":
            continue

        page_id = int(row[0])
        title = row[2]
        if row[3] == "1":
            redirect_id_to_title[page_id] = title
        else:
            dense_id = len(dense_to_title)
            wiki_to_dense[page_id] = dense_id
            title_to_dense[title] = dense_id
            dense_to_title.append(title)
            max_wiki_id = page_id
            if max_articles is not None and len(dense_to_title) >= max_articles:
                break

    print(
        f"      Canonical articles: {len(dense_to_title):,} | "
        f"Redirects seen: {len(redirect_id_to_title):,} ({time.time() - t0:.1f}s)"
    )
    return (
        wiki_to_dense,
        title_to_dense,
        dense_to_title,
        redirect_id_to_title,
        max_wiki_id if max_articles is not None else None,
    )


def parse_redirects(
    redirect_gz: Path,
    title_to_dense: dict[str, int],
    redirect_id_to_title: dict[int, str],
    max_wiki_id: int | None,
) -> dict[str, int]:
    t0 = time.time()
    print(f"[2/5] Streaming {redirect_gz.name} ...")

    raw_redirect_map: dict[str, str] = {}
    for row in iter_sql_tuples(redirect_gz):
        if len(row) < 4:
            continue
        rd_from = int(row[0])
        if max_wiki_id is not None and rd_from > max_wiki_id:
            break
        if row[1] != "0" or (row[3] not in (None, "")):
            continue
        src_title = redirect_id_to_title.get(rd_from)
        if src_title is not None:
            raw_redirect_map[src_title] = row[2]

    alias_to_dense: dict[str, int] = {}
    for alias, target in raw_redirect_map.items():
        curr = target
        for _ in range(5):
            dense = title_to_dense.get(curr)
            if dense is not None:
                alias_to_dense[alias] = dense
                break
            nxt = raw_redirect_map.get(curr)
            if nxt is None:
                break
            curr = nxt

    print(f"      Resolved redirects: {len(alias_to_dense):,} ({time.time() - t0:.1f}s)")
    return alias_to_dense


def parse_linktargets(
    linktarget_gz: Path,
    title_to_dense: dict[str, int],
    alias_to_dense: dict[str, int],
) -> dict[int, int]:
    """Fast C-regex streaming parser for linktarget.sql.gz."""
    t0 = time.time()
    last_log = t0
    print(f"[3/5] Streaming {linktarget_gz.name} ...")

    # Merge lookups into one dict to halve hash lookups per row
    lookup = dict(alias_to_dense)
    lookup.update(title_to_dense)
    get_dense = lookup.get

    lt_to_dense: dict[int, int] = {}
    in_insert = False
    lines_read = 0

    with gz_lib.open(linktarget_gz, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            lines_read += 1
            if not in_insert:
                if not line.startswith("INSERT INTO"):
                    continue
                in_insert = True

            for lt_id_str, title in LINKTARGET_NS0_RE.findall(line):
                if "\\" in title:
                    title = (
                        title.replace(r"\'", "'")
                        .replace(r'\"', '"')
                        .replace(r"\\", "\\")
                    )
                dense = get_dense(title)
                if dense is not None:
                    lt_to_dense[int(lt_id_str)] = dense

            if line.endswith(";\n") or line.rstrip().endswith(";"):
                in_insert = False

            now = time.time()
            if now - last_log >= 3.0:
                print(
                    f"\r      Lines: {lines_read:,} | Matched linktargets: {len(lt_to_dense):,}",
                    end="",
                    flush=True,
                )
                last_log = now

    print(
        f"\r      Matched linktargets: {len(lt_to_dense):,} ({time.time() - t0:.1f}s)          "
    )
    return lt_to_dense