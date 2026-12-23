# solar radiation from the open-meteo api, stays inside the free limits

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

import numpy as np

_LOG = logging.getLogger(__name__)
API = "https://satellite-api.open-meteo.com/v1/archive"
MODEL = "eumetsat_sarah3"
FIRST_DAY, DAYS = 8, 14
BATCH = 50
# free limits: 600 a minute, 5000 an hour, 10000 a day. each place counts as one
LIMITS = ((60, 500), (3_600, 4_700), (86_400, 9_300))

Node = tuple[float, float]


# free limit is used up, run it again tomorrow
class DailyLimitReached(RuntimeError):
    pass


# saves answers so we can continue later
class RadiationCache:

    def __init__(self, path: Path) -> None:
        self.path = path
        self.values: dict[tuple[int, int, Node], list[float | None]] = {}
        self.times: list[float] = []
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                item = json.loads(line)
                self.values[item["year"], item["month"], (item["lat"], item["lon"])] = item["values"]
                self.times.append(item["at"])

    def add(self, year: int, month: int, answers: dict[Node, list[float | None]]) -> None:
        now = time.time()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            for (lat, lon), values in answers.items():
                item = {"year": year, "month": month, "lat": lat, "lon": lon, "at": now, "values": values}
                handle.write(json.dumps(item, separators=(",", ":")) + "\n")
                self.values[year, month, (lat, lon)] = values
                self.times.append(now)

    # how long to wait before the next request
    def wait_seconds(self, count: int, now: float) -> float:
        wait = 0.0
        for period, limit in LIMITS:
            recent = sorted(t for t in self.times if t > now - period)
            excess = len(recent) + count - limit
            if excess > 0:
                wait = max(wait, recent[min(excess, len(recent)) - 1] + period - now + 1)
        return wait


def _request(nodes: list[Node], year: int, month: int) -> list[dict]:
    query = urllib.parse.urlencode({
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in nodes),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in nodes),
        "start_date": f"{year}-{month:02d}-{FIRST_DAY:02d}",
        "end_date": f"{year}-{month:02d}-{FIRST_DAY + DAYS - 1:02d}",
        "hourly": "shortwave_radiation", "models": MODEL,
        # otherwise the api may pick a different pixel
        "cell_selection": "nearest",
    }, safe=",")
    for attempt in range(6):
        try:
            with urllib.request.urlopen(f"{API}?{query}", timeout=90) as response:
                answer = json.load(response)
            return answer if isinstance(answer, list) else [answer]
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                reason = exc.read().decode(errors="replace")
                if "aily" in reason:
                    raise DailyLimitReached("The daily limit of the radiation service is reached") from None
                delay = 3_600 if "our" in reason else 65
            elif exc.code >= 500:
                delay = 5 * 2**attempt
            else:
                raise RuntimeError(f"Radiation service answered {exc.code}: {exc.read()[:200]!r}") from None
        except OSError:
            delay = 5 * 2**attempt
        _LOG.warning("Radiation service is busy, waiting %d s", delay)
        time.sleep(delay)
    raise RuntimeError("The radiation service did not answer after several tries")


def _checked(nodes: list[Node], answers: list[dict]) -> dict[Node, list[float | None]]:
    if len(answers) != len(nodes):
        raise RuntimeError("The radiation service returned a different number of places")
    result = {}
    for (lat, lon), answer in zip(nodes, answers, strict=True):
        if abs(answer["latitude"] - lat) > 0.01 or abs(answer["longitude"] - lon) > 0.01:
            raise RuntimeError(f"Asked for {lat}, {lon} but got {answer['latitude']}, {answer['longitude']}")
        if answer["hourly_units"]["shortwave_radiation"] != "W/m²" or answer["utc_offset_seconds"] != 0:
            raise RuntimeError("Unexpected unit or time zone from the radiation service")
        values = answer["hourly"]["shortwave_radiation"]
        if len(values) != DAYS * 24:
            raise RuntimeError("Unexpected number of hours from the radiation service")
        result[lat, lon] = values
    return result


# downloads what is not in the cache yet
def fetch_radiation(cache: RadiationCache, nodes: list[Node], year: int, say: Callable[[str], None]) -> None:
    for month in range(1, 13):
        todo = [node for node in nodes if (year, month, node) not in cache.values]
        for start in range(0, len(todo), BATCH):
            batch = todo[start:start + BATCH]
            wait = cache.wait_seconds(len(batch), time.time())
            if wait > 3_700:
                raise DailyLimitReached(f"The daily limit is used up. Try again in {wait / 3600:.1f} hours")
            if wait > 90:
                say(f"Waiting {wait / 60:.0f} minutes for the hourly limit")
            time.sleep(wait)
            cache.add(year, month, _checked(batch, _request(batch, year, month)))
        say(f"Radiation: month {month} of 12 ready")


# average for each hour of the day
def typical_day(values: list[float | None]) -> np.ndarray:
    table = np.asarray(values, dtype=float).reshape(DAYS, 24)
    counts = np.isfinite(table).sum(axis=0)
    sums = np.nansum(table, axis=0)
    means = np.divide(sums, counts, out=np.full(24, np.nan), where=counts > 0)
    return np.roll(means, -1)  # the value stamped 01:00 describes 00:00 to 01:00
