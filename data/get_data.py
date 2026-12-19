"""DSEAI · data · get_data.py — downloads the NYC TLC files the course's lessons use, from the city's own site.

    python data/get_data.py                      # the full year 2025 (12 files, 830 MB) + the zone lookup
    python data/get_data.py --sample             # July 2025 only (67 MB): the sample of the lessons on 2025
    python data/get_data.py --csv                # also write the vendor-style CSV export the lessons use (5.1 GB for 2025;
                                                 # with the plain run or plain --sample only)
    python data/get_data.py --years 2021-2025    # five years (60 files, 3.3 GB): lessons 5, 8, 12, 15 in full mode
    python data/get_data.py --sample five-years  # six of those files (325 MB): lessons 5, 10, 12, 15 (data/DATA.md)
    python data/get_data.py --sample summer-2021 # June, July and August 2021 (131 MB): lessons 8, 14

A lesson that needs more than 2025 says so on its page, and its notebook's CONFIG cell fetches it by itself.

Every file is checked against the size and SHA-256 we recorded when the course was filmed (2025: 2026-11-28; 2021 to
2024: 2026-11-29); a file that differs is refused, by name — the TLC sometimes republishes a month, and then the
lesson's numbers would move. A transfer cut short is tried again (three times), and said as that. A file already
fetched for another request is copied, not downloaded again. A named sample's folder holds exactly its files.
Where the files go: $DSEAI_DATA, else data/tlc beside this script.
  <dest>/yellow-<year>/          a year (--years)                   <dest>/yellow-2025-csv/         2025's CSV export
  <dest>/sample/yellow-2025/     July 2025 (--sample)               <dest>/sample/yellow-2025-csv/  July's CSV export
  <dest>/sample-<name>/yellow-<year>/         a named sample (--sample five-years, --sample summer-2021): its own
                                              folder, so that one sample never changes what another lesson reads
Standard library only for the download; --csv needs duckdb.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://d37ci6vzurychx.cloudfront.net"
PAGE = "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page"

# month -> (bytes, sha256) of yellow_tripdata_<month>.parquet, as downloaded for the films: 2025 on 2026-11-28,
# 2021 to 2024 on 2026-11-29 (lesson 5 measures the five years)
FILES = {
    "2021-01": (21686067, "66af41de61fcd2d86f8b3365576cc44486dba5559812d2a3ed334d76437422dd"),
    "2021-02": (21777258, "3fb10e315a088b47c2321f930faecff92b24eb39e3ee64e69f546ce5dcf82aef"),
    "2021-03": (30007852, "bbdabe927bc19c2fa3bf9ac4567cca5fa1231ac3cd0d9ecb16a98f1ba2a261ac"),
    "2021-04": (34018560, "e09ae9aef913a5a2bab4bf9920e86d3c3ea228a09b264676606875be4ff6b901"),
    "2021-05": (38743682, "c587064467c70699d11b5e29d106908a7cd880fdeaa289b328b27fe40f3b5a29"),
    "2021-06": (44071592, "dfe2d5ea8414234d22858cc8d54fd8a3eb157eef1fb741eafed55a854dce0aec"),
    "2021-07": (43697690, "14354e321ef5ded1c3419104ff9e63c512121c355b978b7f88a542722153b630"),
    "2021-08": (43425907, "0983adfe5ba8729806807c337fb2f44f979d7682e57b5db0ad7dffbdcb6c7978"),
    "2021-09": (46125883, "29bccb63f07d1441a2dd6f64b03ef731874ad79f0ebaeb912e39767850eb43ed"),
    "2021-10": (53286464, "41f0f91ef3749ca467bb89b433fd82259e3527b8ade275a289c4960b39cc1ff6"),
    "2021-11": (53100722, "dd13379e66178db0b872d7bcc418df40f1ca00ac1b3dafb02deb681e9be385b3"),
    "2021-12": (49639052, "692ea4bb4a71bf361c51c6ccdf03c772e4c303400a105d63f2a9300b92f00473"),
    "2022-01": (38139949, "797d6f008e67c3e3371b7f957ab97dbc2b38a9fb0ac083cb5eae4b0297b32372"),
    "2022-02": (45616512, "9905ead83ac16ae4a2915cb44ab1edb9c53eb3ac5a77a71f2a2e3ba18d59efb4"),
    "2022-03": (55682369, "b8b63566178c65da758cc292338ebc308534eb57607085fc67b2c939ae6035e3"),
    "2022-04": (55222692, "8c4162f28244098bd40f150f5f639cc1f41673e0f0df47e6399d7d374c224049"),
    "2022-05": (55558821, "6946b56ee057b72dced2204e0c10f2be2e1b7358c5b2c2943f88d2310089c43c"),
    "2022-06": (55365184, "a08f27ea544a500a6e10637605e5906e246e2836435ba1c05a3a3521faf42389"),
    "2022-07": (49367712, "5aa3c2a9deb55f09527e76e6f94a8185a4a04cd6361c8082ff6d6e64ab817d5b"),
    "2022-08": (49717159, "7c2d8f6ad71d3b0e432a77553224ea69f473d0b8bdff24a5b11d289ac5388536"),
    "2022-09": (49619957, "1ce6af91b4eb1583d3e710fec414c0aedddec96517b309506e7d12c3de72bb02"),
    "2022-10": (57061938, "3f3cab00e7d236735d3ab227e54ffe48fd28b0afbb30ae90d843d7a065a3ae69"),
    "2022-11": (50106631, "bf9fc6cd403320f2d00c2672fe1d4d58594c56ed7f64ab9bc7021d4c12bb543c"),
    "2022-12": (53640739, "4a9a69306bd36547b2eed3ecfa7365b53c2872f45b9647834dbd5166dee93708"),
    "2023-01": (47673370, "32df6f67578fa86c484a6b5ef23a5281992ff085521082340b0f9e5889e9a572"),
    "2023-02": (47748012, "4809e6aaac64f05a62d16a25d55713be1537ad64fc261e895eaf2d2120fe750a"),
    "2023-03": (56127762, "e7d44943111b007bf0e7084863511886e0db29f862f9a96239383a1f86c6c26e"),
    "2023-04": (54222699, "95c01c53c865e06489179bdecce3a59603697a1557c4d5d183c20ae13a144dc6"),
    "2023-05": (58654627, "9bd7d1c557bb9d0413619ba296b4828b884852a70bd07f2230b83f080d9a8591"),
    "2023-06": (54999465, "3e60e29b5df45683948b68acbfb503aa459d14162c610622585c6580fdbfc73a"),
    "2023-07": (48361828, "98504ae351d920e9e0b61241f5707f90ee1588cfb199c378459234b5035805ab"),
    "2023-08": (48152353, "84ce36a2f84fa14c12fd976c79a7d4f30c871f1782b08ca7c27bb76ab946e66b"),
    "2023-09": (47895515, "091bf156bea5bb10bd217f5f12375f966f8789349af45d5ee4153e3e1e077a87"),
    "2023-10": (59009059, "dc5f069476d350df802ed8120f3b39ec321c34cfa905381e87f608c78ca0c645"),
    "2023-11": (56094653, "af203de0e73a92d640121f02a34326f25037d62380fc406237c87c2a4231ae58"),
    "2023-12": (56804275, "ab4f4db11cb31484747f62eb507c13fcfaff290aaf59c13e6465dea0b1166b9c"),
    "2024-01": (49961641, "c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510"),
    "2024-02": (50349284, "c76c43c18c6c6664080dd920baab4928988d5786a6b65980792ca7cd796f9f20"),
    "2024-03": (60078280, "2d4cdc8fb96726cdd3803b13b02d2e61e71d45720aff0ebc693a8bdd1f249823"),
    "2024-04": (59133625, "ce37f736c7cf9e92164c850ef2b502a8f7bb590fc1804b6edbcb80293da01b89"),
    "2024-05": (62553128, "1974230be2b5a3ea92e47b5eb77f32dbf1de896d81ad8df4ab6faba52749ad23"),
    "2024-06": (59859922, "677cf14c8347f745b583f012fbdba072334c6c4efa17bfd6a64369f2ba30329c"),
    "2024-07": (52299432, "af12d6b04daeb78550799ae99933d495b27d715b6dbb0fad9bb750a4537d3070"),
    "2024-08": (51067350, "7315643dd16bafc03e27d9903edbfd35404c2550a695d0da0a3e73852d940cfb"),
    "2024-09": (61170186, "2f42e4a383a6635de803001462848d0aee2b47f6ce899126805d2d05361fb843"),
    "2024-10": (64346071, "d19fe05aa0b259af24eb47051735293287f1e6dc263ba04030ec1ab4c6ec2650"),
    "2024-11": (60658709, "5ef321876de5007a7c147a347389133fc94fd7ac28f82eb1d57d8f2cf05cfd3b"),
    "2024-12": (61524085, "41ebf7db80bebde60c58e5143c14cdf38ad04a0f3e3ff44215b3e240d55f6c78"),
    "2025-01": (59158238, "9af277e4c0d3f9deb30644da822981e1e7df6af58313170fd3aa8a474485488a"),
    "2025-02": (60343086, "037cba555a73663f3a51a2c27816e40e3feb364769942bdf122b9da31e377bd3"),
    "2025-03": (69964745, "20c4b77cce457b7cfdae77c5069ca7dc91c167f876a41467f4502ab69487a186"),
    "2025-04": (67352824, "6f98938de9380a3f85600533816f0dc0e6d9b5b210e485d623952bac599bbe28"),
    "2025-05": (77837865, "7ef46bcd0fceee7f8c0bb38a532be05bceefabb512d4bb0b32a7727dd862b15c"),
    "2025-06": (73542954, "1bea7f5b09c744414451fa7fef09fbc5a393ffb1621c859be6ba0df23a14e1b6"),
    "2025-07": (66943728, "1efa6a0458dc60341f7f81dcbb5015af731f42d1a109f4e0d594dd46970fd4ef"),
    "2025-08": (62293743, "b982ace703e3564d92e94edae5ec93515f4f1fb07a5b95e7404c32464c1a6a89"),
    "2025-09": (72432945, "cd39b9901f01d1fd752d45cbaec91ee5f68c4dddf9e261e938c1dbab404644c7"),
    "2025-10": (75267589, "e1f63caf331bc6230d9c6f757cb88e55fdc2bddde185fb414d2c947abdc773c3"),
    "2025-11": (71134255, "2cf2f3127f96d4d5dea30f8afe05119cf8e4ba57bd9e60b789d3f296fc8459ab"),
    "2025-12": (73701327, "eaba7ff61ebb6453fc6f673fda43d621380307f869b768b124992e8486c785e1"),
}
YEARS = sorted({m[:4] for m in FILES})
# The named samples: a few of the city's own monthly files, whole. name -> (folder under <dest>, its months)
SAMPLES = {
    "july": ("sample", ["2025-07"]),
    # one delivered file of each year 2021-2024, and July and December 2025: every kind of footer lesson 5 meets
    # (2021-09 holds a trip dated 2098; 2023-02 and 2024-07 carry no min/max on the pickup time), 325 MB
    "five-years": ("sample-five-years", ["2021-09", "2022-01", "2023-02", "2024-07", "2025-07", "2025-12"]),
    # the file before July 2021's, July's, and the one after: lesson 8 follows July 2021's trips into them, 131 MB
    "summer-2021": ("sample-summer-2021", ["2021-06", "2021-07", "2021-08"]),
}
LOOKUP = (f"{BASE}/misc/taxi+_zone_lookup.csv", "taxi_zone_lookup.csv", 12331,
          "1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed")


def default_dest():
    return Path(os.environ.get("DSEAI_DATA", Path(__file__).resolve().parent / "tlc"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def good(path, size, digest):
    return path.exists() and path.stat().st_size == size and sha256(path) == digest


def fetch(url, path, size, digest, also=()):
    """Download url to path (via a .part file), unless path or one of `also` already holds the right bytes."""
    if good(path, size, digest):
        print(f"  ok      {path.name}")
        return
    for other in also:
        if good(other, size, digest):
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(other, path)
            print(f"  copied  {path.name} (from {other.parent.name}/)")
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    why = ""
    for attempt in range(1, 4):
        try:
            print(f"  get     {url}", flush=True)
            req = urllib.request.Request(url, headers={"User-Agent": "dseai-course-get-data"})
            with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as out:
                shutil.copyfileobj(r, out, 1 << 20)
            if part.stat().st_size >= size:
                break
            # fewer bytes than the recorded file: the transfer was cut short (not another file) - try again
            why = f"the transfer was cut short ({part.stat().st_size:,} of {size:,} bytes arrived)"
        except OSError as e:
            why = str(e)
        print(f"  retry   ({attempt}/3): {why}", flush=True)
        time.sleep(5 * attempt)
    else:
        part.unlink(missing_ok=True)
        sys.exit(f"could not download {url}: {why}. Nothing was kept; run the command again.")
    got_size, got_sha = part.stat().st_size, sha256(part)
    if (got_size, got_sha) != (size, digest):
        part.unlink()
        sys.exit(f"REFUSED {path.name}: {got_size:,} bytes sha256 {got_sha}, expected {size:,} bytes sha256 "
                 f"{digest}. The TLC may have republished this month; the lessons' numbers were measured on the "
                 f"recorded file. See data/DATA.md.")
    os.replace(part, path)
    print(f"  ok      {path.name} ({size:,} bytes, sha256 checked)")


def write_csv(parquet_dir, csv_dir):
    """The vendor-style export the lessons use: one CSV a month, every column (DuckDB COPY ... HEADER).
    Its files are dated a day back, so that the agents' systems (which wait for a file to settle) take them."""
    import duckdb
    csv_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted(parquet_dir.glob("*.parquet")):
        out = csv_dir / (f.stem + ".csv")
        if not out.exists():
            print(f"  csv     {out.name}", flush=True)
            duckdb.sql(f"COPY (SELECT * FROM read_parquet('{f}')) TO '{out}.part' (FORMAT csv, HEADER)")
            os.replace(f"{out}.part", out)
            past = time.time() - 86400
            os.utime(out, (past, past))
        print(f"  ok      {out.name} ({out.stat().st_size:,} bytes)")


def parse_years(text):
    """'2025' · '2021-2025' · '2021,2023' -> the years, each one known to FILES. Anything else is refused in words."""
    how = f"write a year, a range or a list, e.g. 2025, 2021-2025 or 2023,2025 (recorded: {YEARS[0]} to {YEARS[-1]})"
    years = []
    for part in text.split(","):
        m = re.fullmatch(r"\s*(\d{4})\s*(?:-\s*(\d{4})\s*)?", part)
        if not m:
            sys.exit(f"--years {text!r}: {part!r} is not a year or a range of years - {how}")
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        if last < first:
            sys.exit(f"--years {text!r}: the range {part.strip()} runs backwards - {how}")
        years += [str(y) for y in range(first, last + 1)]
    unknown = sorted({y for y in years if y not in YEARS})
    if unknown:
        sys.exit(f"--years {text!r}: no recorded files for {', '.join(unknown)} - {how}")
    return sorted(set(years))


def keep_only(root, months, sample):
    """A named sample's folder holds exactly its list: a monthly file that is not (or no longer) in the list is
    removed, because a lesson reads the sample by its folder. Only <root>/yellow-<year>/yellow_tripdata_*.parquet
    are looked at - never the years' own folders, never another kind of file."""
    want = {f"yellow_tripdata_{m}.parquet" for m in months}
    for f in sorted(root.glob("yellow-[0-9][0-9][0-9][0-9]/yellow_tripdata_*.parquet")):
        if f.name not in want:
            f.unlink()
            print(f"  removed {f.parent.name}/{f.name} (not in the sample {sample!r})")
            if not any(f.parent.iterdir()):
                f.parent.rmdir()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", nargs="?", const="july", default=None, choices=sorted(SAMPLES), metavar="NAME",
                    help="a named sample instead of whole years: " + " · ".join(
                        f"{k} = {', '.join(v[1])} (into <dest>/{v[0]}/)" for k, v in sorted(SAMPLES.items()))
                    + ". Plain --sample = july")
    ap.add_argument("--years", default=None, metavar="YEARS",
                    help=f"whole years, e.g. 2021-2025 or 2023,2025 (default: 2025; recorded: {YEARS[0]} to {YEARS[-1]})")
    ap.add_argument("--csv", action="store_true",
                    help="also write the CSV export of the 2025 files fetched: with the plain run (the year 2025) or "
                         "with plain --sample (July 2025) only")
    ap.add_argument("--dest", type=Path, default=None, help="default: $DSEAI_DATA or data/tlc")
    a = ap.parse_args(argv)
    if a.sample and a.years is not None:
        sys.exit("--sample NAME and --years are two different requests: give one")
    years = None if a.sample else parse_years("2025" if a.years is None else a.years)
    if a.csv and (years or a.sample) not in (["2025"], "july"):
        # decided by what was ASKED, never by what an earlier run left on disk
        sys.exit("--csv writes the CSV export of the 2025 files, as the lessons on 2025 use it: give it with the "
                 "plain run (the year 2025) or with plain --sample (July 2025), not with other years or a named sample")
    dest = (a.dest or default_dest()).resolve()
    print(f"DSEAI data -> {dest}\n  source: {PAGE}")
    fetch(*[LOOKUP[0], dest / LOOKUP[1], LOOKUP[2], LOOKUP[3]])
    if a.sample:
        folder, months = SAMPLES[a.sample]
        root = dest / folder
        keep_only(root, months, a.sample)
    else:
        root, months = dest, [m for m in sorted(FILES) if m[:4] in years]
    roots = [dest] + [dest / folder for folder, _ in SAMPLES.values()]
    for m in months:
        name = f"yellow_tripdata_{m}.parquet"
        size, digest = FILES[m]
        others = [r / f"yellow-{m[:4]}" / name for r in roots if r != root]     # a copy fetched before, elsewhere
        fetch(f"{BASE}/trip-data/{name}", root / f"yellow-{m[:4]}" / name, size, digest, also=others)
    if a.csv:
        write_csv(root / "yellow-2025", root / "yellow-2025-csv")
    print("done.")


if __name__ == "__main__":
    main()
