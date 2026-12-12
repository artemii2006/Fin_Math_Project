"""Download and validate Binance spot BTCUSDT daily candles.

Schema, timestamp units and checksum specification:
https://github.com/binance/binance-public-data#data-information
https://github.com/binance/binance-public-data#checksum
Implementation generated with OpenAI Codex, 2026-12-12.
No credentials or private endpoints are used.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, timedelta, timezone
import hashlib
from io import BytesIO, StringIO
import json
from math import isfinite
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile


BASE_URL = "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1d"
SOURCE_DOC = "https://github.com/binance/binance-public-data"


def parse_archive(payload: bytes) -> list[dict]:
    """Read one monthly archive without extracting files to the filesystem."""
    with ZipFile(BytesIO(payload)) as archive:
        names = [name for name in archive.namelist() if name.endswith(".csv")]
        if len(names) != 1:
            raise ValueError("Expected exactly one CSV per archive")
        reader = csv.reader(StringIO(archive.read(names[0]).decode("utf-8-sig")))
        rows = []
        for values in reader:
            if values and values[0] == "open_time":
                continue
            if len(values) != 12:
                raise ValueError("Unexpected Binance candle schema")
            timestamp = int(values[0])
            # Spot timestamps switch from milliseconds to microseconds in 2025.
            unit = 1_000_000 if timestamp >= 100_000_000_000_000 else 1000
            opened = datetime.fromtimestamp(timestamp / unit, timezone.utc)
            if opened.time().isoformat() != "00:00:00":
                raise ValueError("Daily candle must start at UTC midnight")
            row = dict(date_utc=opened.date().isoformat(), open=float(values[1]),
                       high=float(values[2]), low=float(values[3]), close=float(values[4]),
                       volume_btc=float(values[5]), quote_volume_usdt=float(values[7]),
                       trades=int(values[8]))
            if not all(isfinite(row[k]) and row[k] > 0 for k in ("open", "high", "low", "close")):
                raise ValueError("OHLC prices must be finite and positive")
            if row["high"] < max(row["open"], row["close"]) or row["low"] > min(row["open"], row["close"]):
                raise ValueError("Invalid OHLC ordering")
            if not all(isfinite(row[k]) and row[k] >= 0 for k in ("volume_btc", "quote_volume_usdt")) or row["trades"] < 0:
                raise ValueError("Invalid volume or trade count")
            rows.append(row)
    return rows


def validate_daily_rows(rows: list[dict], start: date, end: date) -> None:
    """Reject gaps, duplicate dates and incomplete ranges; never forward-fill."""
    if start > end:
        raise ValueError("start must not follow end")
    expected = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    if [r["date_utc"] for r in rows] != expected:
        raise ValueError("Daily dates have gaps, duplicates, wrong order or incomplete coverage")


def _download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "FinMath-research/0.1"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def _month_archive(month: str, raw_dir: Path):
    filename = f"BTCUSDT-1d-{month}.zip"
    url = f"{BASE_URL}/{filename}"
    archive_path = raw_dir / filename
    checksum_path = raw_dir / f"{filename}.CHECKSUM"
    checksum = checksum_path.read_bytes() if checksum_path.exists() else _download(url + ".CHECKSUM")
    expected_hash = checksum.decode("ascii").split()[0].lower()
    if len(expected_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_hash):
        raise ValueError(f"Invalid published checksum for {filename}")
    payload = archive_path.read_bytes() if archive_path.exists() else _download(url)
    actual_hash = hashlib.sha256(payload).hexdigest()
    if actual_hash != expected_hash:
        raise ValueError(f"Checksum mismatch: {filename}")
    rows = parse_archive(payload)
    archive_path.write_bytes(payload)
    checksum_path.write_bytes(checksum)
    return rows, dict(url=url, checksum_url=url + ".CHECKSUM", sha256=actual_hash,
                      local_file=str(archive_path), rows=len(rows))


def fetch_daily(start: date, end: date, destination: Path) -> Path:
    if start > end:
        raise ValueError("start must not follow end")
    raw_dir = destination / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    months = []
    cursor = start.replace(day=1)
    while cursor <= end:
        months.append(cursor.strftime("%Y-%m"))
        cursor = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
    # Independent public file downloads; fail rather than substitute synthetic data.
    with ThreadPoolExecutor(max_workers=4) as executor:
        batches = list(executor.map(lambda month: _month_archive(month, raw_dir), months))
    rows = sorted((row for batch, _ in batches for row in batch
                   if start.isoformat() <= row["date_utc"] <= end.isoformat()), key=lambda r: r["date_utc"])
    validate_daily_rows(rows, start, end)
    clean_path = destination / "btcusdt_daily.csv"
    with clean_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(instrument="Binance spot BTCUSDT", quote_currency="USDT (not USD)",
                    frequency="1d", timezone="UTC", date_label="UTC candle opening date; close at end of that day",
                    source_documentation=SOURCE_DOC, start=start.isoformat(), end=end.isoformat(),
                    downloaded_at_utc=datetime.now(timezone.utc).isoformat(), rows=len(rows),
                    clean_sha256=hashlib.sha256(clean_path.read_bytes()).hexdigest(),
                    cleaning="Schema/OHLC checks; sorted dates; no interpolation; gaps/duplicates rejected",
                    archives=[metadata for _, metadata in batches])
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return clean_path


def load_daily(directory: Path) -> tuple[list[dict], dict]:
    """Offline loader checks cleaned-file hash and calendar coverage."""
    manifest = json.loads((directory / "manifest.json").read_text())
    path = directory / "btcusdt_daily.csv"
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["clean_sha256"]:
        raise ValueError("Cleaned data changed since download manifest was created")
    with path.open(newline="", encoding="utf-8") as stream:
        rows = [{**r, **{k: float(r[k]) for k in ("open", "high", "low", "close", "volume_btc", "quote_volume_usdt")},
                 "trades": int(r["trades"])} for r in csv.DictReader(stream)]
    validate_daily_rows(rows, date.fromisoformat(manifest["start"]), date.fromisoformat(manifest["end"]))
    return rows, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2022, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2025, 12, 31))
    parser.add_argument("--output", type=Path, default=Path("data/btcusdt_daily"))
    args = parser.parse_args()
    path = fetch_daily(args.start, args.end, args.output)
    rows, _ = load_daily(args.output)
    print(f"Verified {len(rows)} daily candles: {rows[0]['date_utc']} to {rows[-1]['date_utc']}")
    print(path.resolve())


if __name__ == "__main__":
    main()
