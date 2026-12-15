import sqlite3
from pathlib import Path


def save_titles_sqlite(
    db_path: Path,
    dense_to_title: list[str],
    alias_to_dense: dict[str, int],
) -> None:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("PRAGMA synchronous = OFF;")
    cur.execute("PRAGMA journal_mode = MEMORY;")
    cur.execute("CREATE TABLE articles (dense_id INTEGER PRIMARY KEY, title TEXT UNIQUE)")
    cur.execute("CREATE TABLE aliases (alias TEXT PRIMARY KEY, dense_id INTEGER)")
    cur.executemany(
        "INSERT INTO articles (dense_id, title) VALUES (?, ?)",
        enumerate(dense_to_title),
    )
    cur.executemany(
        "INSERT OR IGNORE INTO aliases (alias, dense_id) VALUES (?, ?)",
        alias_to_dense.items(),
    )
    cur.execute("CREATE INDEX idx_articles_title ON articles(title)")
    conn.commit()
    conn.close()
    print(f"      Saved lookup database -> {db_path}")


def load_article_titles(db_path: Path, num_nodes: int) -> list[str]:
    conn = sqlite3.connect(db_path)
    titles = [""] * num_nodes
    for nid, title in conn.execute("SELECT dense_id, title FROM articles"):
        if 0 <= nid < num_nodes:
            titles[nid] = title.replace("_", " ")
    conn.close()
    return titles