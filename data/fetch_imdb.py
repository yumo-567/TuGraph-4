"""IMDb 官方数据集下载与子集过滤.

数据来源: https://datasets.imdbws.com/ (IMDb 官方开放数据集, 学术/个人研究用途)
"""
import os
import csv
import gzip
import time
import requests
import pandas as pd
from config import Config

IMDB_BASE = "https://datasets.imdbws.com/"
FILES = {
    "basics": "title.basics.tsv.gz",
    "ratings": "title.ratings.tsv.gz",
    "principals": "title.principals.tsv.gz",
    "names": "name.basics.tsv.gz",
    "crew": "title.crew.tsv.gz",
}

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Encoding": "identity"}

# ── 子集筛选参数 ─────────────────────────────────────────────
MIN_YEAR = 2010
MAX_YEAR = 2024
MIN_VOTES = 5000
TOP_N_MOVIES = 1500          # 按投票数取前 N 部电影


def download_file(key: str, force: bool = False, max_retries: int = 8) -> str:
    """下载 IMDb 数据集文件（带断点续传和自动重试）.

    Returns:
        本地文件路径
    """
    fname = FILES[key]
    dest = Config.RAW_DIR / fname
    Config.RAW_DIR.mkdir(parents=True, exist_ok=True)

    url = IMDB_BASE + fname
    head = requests.head(url, timeout=20, headers=HEADERS)
    total = int(head.headers.get("Content-Length", 0))

    if dest.exists() and not force:
        if total and dest.stat().st_size == total:
            print(f"[skip] {fname} already downloaded ({total/1e6:.1f} MB)")
            return str(dest)

    print(f"[download] {fname} ({total/1e6:.1f} MB)...")
    tmp = dest.with_suffix(".part")

    for attempt in range(max_retries):
        # Always download fresh: byte-range resume on gzip streams risks corruption
        try:
            with requests.get(url, headers=dict(HEADERS), stream=True, timeout=(20, 60)) as r:
                r.raise_for_status()
                done = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
                            done += len(chunk)
                            if done % (50 * 1024 * 1024) < 1024 * 1024:
                                print(f"  {fname}: {done/1e6:.0f}/{total/1e6:.0f} MB", flush=True)
            if total and done == total:
                break
            print(f"  [retry {attempt+1}/{max_retries}] {fname}: incomplete {done}/{total}", flush=True)
        except Exception as e:
            print(f"  [retry {attempt+1}/{max_retries}] {fname}: {str(e)[:100]}", flush=True)
            time.sleep(2)

    if total and tmp.exists() and tmp.stat().st_size < total:
        raise RuntimeError(f"{fname} incomplete after retries: {tmp.stat().st_size}/{total}")
    if tmp.exists():
        tmp.rename(dest)
    print(f"[done] {fname}")
    return str(dest)


# ── Step 1: 选择电影子集 ─────────────────────────────────────

def select_movies() -> pd.DataFrame:
    """从 title.basics + title.ratings 选出电影子集."""
    basics_path = download_file("basics")
    ratings_path = download_file("ratings")

    print("Loading ratings...")
    ratings = pd.read_csv(ratings_path, sep="\t", dtype={"tconst": str})

    print("Streaming title.basics (chunked)...")
    chunks = []
    reader = pd.read_csv(
        basics_path, sep="\t", dtype=str, na_values="\\N",
        chunksize=500_000, low_memory=False,
        quoting=csv.QUOTE_NONE, escapechar="\\",
    )
    for i, chunk in enumerate(reader):
        chunk = chunk[chunk["titleType"] == "movie"]
        chunk["startYear"] = pd.to_numeric(chunk["startYear"], errors="coerce")
        chunk = chunk[(chunk["startYear"] >= MIN_YEAR) & (chunk["startYear"] <= MAX_YEAR)]
        chunk = chunk[chunk["isAdult"] != "1"]
        if len(chunk):
            chunks.append(chunk)
        print(f"  chunk {i}: kept {len(chunk)}", end="\r")
    basics = pd.concat(chunks, ignore_index=True)
    print(f"\nTotal movie candidates ({MIN_YEAR}-{MAX_YEAR}): {len(basics)}")

    merged = basics.merge(ratings, on="tconst", how="inner")
    merged = merged[merged["numVotes"] >= MIN_VOTES]
    merged = merged.sort_values("numVotes", ascending=False).head(TOP_N_MOVIES)

    merged = merged[[
        "tconst", "primaryTitle", "startYear", "runtimeMinutes",
        "genres", "averageRating", "numVotes",
    ]].reset_index(drop=True)

    out = Config.RAW_DIR / "movies.csv"
    merged.to_csv(out, index=False)
    print(f"Selected {len(merged)} movies -> {out}")
    print(f"  Years: {merged['startYear'].min():.0f}-{merged['startYear'].max():.0f}")
    print(f"  Avg rating: {merged['averageRating'].mean():.2f}")

    # Save tconst set for filtering
    with open(Config.RAW_DIR / "movie_tconsts.txt", "w") as f:
        f.write("\n".join(merged["tconst"]))
    return merged


# ── Step 2: 过滤 principals (演员) ──────────────────────────

def filter_principals() -> pd.DataFrame:
    """流式过滤 title.principals，只保留选中电影的演员记录."""
    path = download_file("principals")
    tconsts = set((Config.RAW_DIR / "movie_tconsts.txt").read_text().splitlines())

    print("Filtering title.principals...")
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        header = f.readline().strip().split("\t")
        idx = {name: i for i, name in enumerate(header)}
        for line_no, line in enumerate(f):
            parts = line.rstrip("\n").split("\t")
            if len(parts) < len(header):
                continue
            tconst = parts[idx["tconst"]]
            if tconst in tconsts:
                category = parts[idx["category"]]
                if category in ("actor", "actress"):
                    rows.append({
                        "tconst": tconst,
                        "nconst": parts[idx["nconst"]],
                        "category": category,
                        "characters": parts[idx["characters"]],
                        "ordering": parts[idx["ordering"]],
                    })
            if line_no % 2_000_000 == 0:
                print(f"  scanned {line_no} rows, kept {len(rows)}", flush=True)

    df = pd.DataFrame(rows, columns=["tconst", "nconst", "category", "characters", "ordering"])
    out = Config.RAW_DIR / "principals_filtered.csv"
    df.to_csv(out, index=False)
    print(f"Filtered principals: {len(df)} rows, {df['nconst'].nunique()} unique actors -> {out}")

    # Save principals nconst set
    with open(Config.RAW_DIR / "principals_nconsts.txt", "w") as f:
        f.write("\n".join(sorted(df["nconst"].unique())))
    return df


# ── Step 3: 过滤 name.basics ────────────────────────────────

def filter_names() -> pd.DataFrame:
    """流式过滤 name.basics，只保留选中演员."""
    path = download_file("names")
    nconsts = set((Config.RAW_DIR / "principals_nconsts.txt").read_text().splitlines())
    crew_file = Config.RAW_DIR / "crew_nconsts.txt"
    if crew_file.exists():
        nconsts |= set(crew_file.read_text().splitlines())

    print("Filtering name.basics...")
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        header = f.readline().strip().split("\t")
        idx = {name: i for i, name in enumerate(header)}
        for line_no, line in enumerate(f):
            parts = line.rstrip("\n").split("\t")
            if len(parts) < len(header):
                continue
            if parts[idx["nconst"]] in nconsts:
                rows.append({
                    "nconst": parts[idx["nconst"]],
                    "primaryName": parts[idx["primaryName"]],
                    "birthYear": parts[idx["birthYear"]],
                    "deathYear": parts[idx["deathYear"]],
                    "primaryProfession": parts[idx["primaryProfession"]],
                })
            if line_no % 2_000_000 == 0:
                print(f"  scanned {line_no} rows, kept {len(rows)}", flush=True)

    df = pd.DataFrame(rows, columns=["nconst", "primaryName", "birthYear", "deathYear", "primaryProfession"])
    out = Config.RAW_DIR / "names_filtered.csv"
    df.to_csv(out, index=False)
    print(f"Filtered names: {len(df)} -> {out}")
    return df


# ── Step 4: 过滤 crew (导演/编剧) ──────────────────────────

def filter_crew() -> pd.DataFrame:
    """流式过滤 title.crew，只保留选中电影的导演/编剧."""
    path = download_file("crew")
    tconsts = set((Config.RAW_DIR / "movie_tconsts.txt").read_text().splitlines())

    print("Filtering title.crew...")
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        header = f.readline().strip().split("\t")
        idx = {name: i for i, name in enumerate(header)}
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < len(header):
                continue
            if parts[idx["tconst"]] in tconsts:
                rows.append({
                    "tconst": parts[idx["tconst"]],
                    "directors": parts[idx["directors"]],
                    "writers": parts[idx["writers"]],
                })

    df = pd.DataFrame(rows, columns=["tconst", "directors", "writers"])
    out = Config.RAW_DIR / "crew_filtered.csv"
    df.to_csv(out, index=False)
    print(f"Filtered crew: {len(df)} -> {out}")

    # Save crew nconst set (directors + writers)
    crew_nconsts = set()
    for col in ("directors", "writers"):
        for v in df[col].dropna():
            for n in str(v).split(","):
                n = n.strip()
                if n and n != "\\N":
                    crew_nconsts.add(n)
    with open(Config.RAW_DIR / "crew_nconsts.txt", "w") as f:
        f.write("\n".join(sorted(crew_nconsts)))
    return df


def main():
    """全流程：下载 + 过滤."""
    t0 = time.time()
    Config.RAW_DIR.mkdir(parents=True, exist_ok=True)

    movies = select_movies()
    principals = filter_principals()
    crew = filter_crew()
    names = filter_names()

    print("\n=== 子集统计 ===")
    print(f"Movies: {len(movies)}")
    print(f"Actor entries (principals): {len(principals)}")
    print(f"Actors: {len(names)}")
    print(f"Crew rows: {len(crew)}")
    print(f"Elapsed: {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()