"""DSEAI · tools · test_get_data.py — data/get_data.py as code. Offline, seconds: `python -m pytest -q tools/test_get_data.py`.

No file of the city's is touched: the tests point get_data.py at a server on 127.0.0.1 that serves a few small
made-up files (bytes of no meaning, standing for monthly files), with their sizes and SHA-256 in its table.
"""
import hashlib
import http.server
import importlib.util
import threading
from pathlib import Path

import pytest

GET_DATA = Path(__file__).resolve().parents[1] / "data" / "get_data.py"
MONTHS = ["2021-06", "2021-07", "2021-08", "2024-07", "2025-07", "2025-12"]
BODY = {m: (f"the file of {m}\n" * 64).encode() for m in MONTHS}
LOOKUP = b"LocationID,Borough\n1,EWR\n"


class Handler(http.server.BaseHTTPRequestHandler):
    """Serves BODY. `cut[name]` = how many times that file's transfer is cut at half its declared length;
    `other` = names served whole, with other bytes of the same length."""
    cut, other, served = {}, set(), []

    def do_GET(self):
        name = self.path.rsplit("/", 1)[-1]
        body = LOOKUP if name.endswith(".csv") else BODY.get(name[16:23])
        if body is None:
            self.send_error(404)
            return
        Handler.served.append(name)
        if name in Handler.other:
            body = bytes(len(body))
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if Handler.cut.get(name, 0) > 0:
            Handler.cut[name] -= 1
            body = body[:len(body) // 2]
        self.wfile.write(body)
        self.close_connection = True

    def log_message(self, *a):
        pass


@pytest.fixture()
def gd(monkeypatch):
    """get_data.py, loaded fresh and pointed at the local server; time.sleep is skipped."""
    spec = importlib.util.spec_from_file_location("get_data_under_test", GET_DATA)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.cut, Handler.other, Handler.served = {}, set(), []
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setattr(mod, "BASE", base)
    monkeypatch.setattr(mod, "FILES", {m: (len(b), hashlib.sha256(b).hexdigest()) for m, b in BODY.items()})
    monkeypatch.setattr(mod, "YEARS", sorted({m[:4] for m in BODY}))
    monkeypatch.setattr(mod, "LOOKUP", (f"{base}/misc/taxi_zone_lookup.csv", "taxi_zone_lookup.csv", len(LOOKUP),
                                        hashlib.sha256(LOOKUP).hexdigest()))
    monkeypatch.setattr(mod, "SAMPLES", {"july": ("sample", ["2025-07"]),
                                         "summer-2021": ("sample-summer-2021", ["2021-06", "2021-07", "2021-08"])})
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    mod.csv_calls = []
    monkeypatch.setattr(mod, "write_csv", lambda src, dst: mod.csv_calls.append((src, dst)))
    yield mod
    server.shutdown()
    server.server_close()


def tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def name(month):
    return f"yellow_tripdata_{month}.parquet"


# --- what lessons 1 to 4 call: unchanged ---------------------------------------------------------------------------
def test_the_plain_run_is_the_year_2025(gd, tmp_path):
    gd.main(["--dest", str(tmp_path)])
    assert tree(tmp_path) == ["taxi_zone_lookup.csv", f"yellow-2025/{name('2025-07')}", f"yellow-2025/{name('2025-12')}"]


def test_plain_sample_is_july_in_sample_and_csv_is_its_export(gd, tmp_path):
    gd.main(["--csv", "--dest", str(tmp_path), "--sample"])
    assert tree(tmp_path) == ["sample/yellow-2025/" + name("2025-07"), "taxi_zone_lookup.csv"]
    assert gd.csv_calls == [(tmp_path / "sample" / "yellow-2025", tmp_path / "sample" / "yellow-2025-csv")]


def test_a_second_run_downloads_nothing(gd, tmp_path):
    gd.main(["--dest", str(tmp_path), "--sample", "summer-2021"])
    first = len(Handler.served)
    gd.main(["--dest", str(tmp_path), "--sample", "summer-2021"])
    assert len(Handler.served) == first == 4


def test_a_file_fetched_for_another_request_is_copied(gd, tmp_path):
    gd.main(["--dest", str(tmp_path), "--years", "2021"])
    before = len(Handler.served)
    gd.main(["--dest", str(tmp_path), "--sample", "summer-2021"])
    assert len(Handler.served) == before
    assert (tmp_path / "sample-summer-2021" / "yellow-2021" / name("2021-07")).read_bytes() == BODY["2021-07"]


# --- a transfer cut short is not a republished month --------------------------------------------------------------
def test_a_transfer_cut_short_is_tried_again(gd, tmp_path):
    Handler.cut = {name("2025-07"): 2}
    gd.main(["--dest", str(tmp_path), "--sample"])
    assert (tmp_path / "sample" / "yellow-2025" / name("2025-07")).read_bytes() == BODY["2025-07"]
    assert Handler.served.count(name("2025-07")) == 3


def test_a_transfer_always_cut_short_is_said_as_such(gd, tmp_path, capsys):
    Handler.cut = {name("2025-07"): 99}
    with pytest.raises(SystemExit) as stop:
        gd.main(["--dest", str(tmp_path), "--sample"])
    said = str(stop.value)
    assert "cut short" in said and "republished" not in said, said
    assert Handler.served.count(name("2025-07")) == 3
    assert tree(tmp_path) == ["taxi_zone_lookup.csv"]            # no .part, no short file under the real name


def test_a_whole_file_with_other_bytes_is_refused_as_republished(gd, tmp_path):
    Handler.other = {name("2025-07")}
    with pytest.raises(SystemExit) as stop:
        gd.main(["--dest", str(tmp_path), "--sample"])
    assert "REFUSED" in str(stop.value) and "republished" in str(stop.value)
    assert Handler.served.count(name("2025-07")) == 1            # not tried again: the bytes arrived whole
    assert tree(tmp_path) == ["taxi_zone_lookup.csv"]


# --- --years says what is wrong ------------------------------------------------------------------------------------
@pytest.mark.parametrize("years", ["abc", "", "2025-2021", "2021-", "2021,,2025", "21", "2019", "2021-2030"])
def test_years_that_cannot_be_read_are_refused_in_words(gd, tmp_path, years):
    with pytest.raises(SystemExit) as stop:
        gd.main(["--dest", str(tmp_path), "--years", years])
    said = str(stop.value)
    assert said.startswith("--years") and "nothing" not in said, said
    assert Handler.served == [] and tree(tmp_path) == []        # refused before anything is fetched


def test_years_ranges_and_lists(gd, tmp_path):
    assert gd.parse_years("2024-2025") == ["2024", "2025"]
    assert gd.parse_years("2025,2021") == ["2021", "2025"]
    assert gd.parse_years(" 2024 ") == ["2024"]


# --- --csv is decided by what was ASKED ----------------------------------------------------------------------------
@pytest.mark.parametrize("args", [["--years", "2021"], ["--years", "2024-2025"], ["--sample", "summer-2021"]])
def test_csv_is_refused_where_it_was_not_asked_of_2025_alone(gd, tmp_path, args):
    (tmp_path / "yellow-2025").mkdir()                           # an earlier download of 2025 changes nothing
    (tmp_path / "sample-summer-2021" / "yellow-2025").mkdir(parents=True)
    with pytest.raises(SystemExit) as stop:
        gd.main(["--dest", str(tmp_path), "--csv"] + args)
    assert "--csv" in str(stop.value)
    assert gd.csv_calls == [] and Handler.served == []


def test_csv_with_the_year_2025_named(gd, tmp_path):
    gd.main(["--dest", str(tmp_path), "--csv", "--years", "2025"])
    assert gd.csv_calls == [(tmp_path / "yellow-2025", tmp_path / "yellow-2025-csv")]


# --- a named sample's folder holds exactly its list ----------------------------------------------------------------
def test_a_file_no_longer_in_a_sample_is_removed(gd, tmp_path, capsys):
    gd.main(["--dest", str(tmp_path), "--sample", "summer-2021"])
    stray = tmp_path / "sample-summer-2021" / "yellow-2024" / name("2024-07")
    stray.parent.mkdir()
    stray.write_bytes(BODY["2024-07"])                           # as an earlier version's list would have left it
    notes = tmp_path / "sample-summer-2021" / "NOTES.txt"
    notes.write_text("mine\n")
    gd.main(["--dest", str(tmp_path), "--sample", "summer-2021"])
    assert not stray.exists() and not stray.parent.exists()
    assert notes.exists()                                        # only monthly files are the sample's to remove
    assert name("2024-07") in capsys.readouterr().out
    assert sorted(p.name for p in (tmp_path / "sample-summer-2021").rglob("*.parquet")) == [
        name(m) for m in ("2021-06", "2021-07", "2021-08")]


def test_the_years_folders_are_never_thinned(gd, tmp_path):
    gd.main(["--dest", str(tmp_path), "--years", "2021"])
    gd.main(["--dest", str(tmp_path), "--sample", "summer-2021"])
    gd.main(["--dest", str(tmp_path), "--sample"])
    assert len(list((tmp_path / "yellow-2021").glob("*.parquet"))) == 3
