"""Quota parsing adapted from Ismael Soilet's switch.py (see LICENSE.upstream)."""

import json
import math
import unicodedata
from datetime import datetime


def label(value):
    if isinstance(value, str) and 0 < len(value.strip()) <= 160:
        if all(not unicodedata.category(c).startswith("C") for c in value):
            return value.strip()
    return None


def number(value):
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        if abs(value) <= 1e15 and math.isfinite(value):
            return value
    return None


def parse_usage_output(output):
    """Keep only explicitly reported units, window labels and aware reset times."""
    data = json.loads(output)
    if not isinstance(data, dict):
        raise ValueError("unrecognized usage report")
    cmd = data.get("command", data)
    data = cmd.get("data", cmd) if isinstance(cmd, dict) else {}
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        raise ValueError("unrecognized usage report")
    rows = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("buckets"), list):
            continue
        for bucket in group["buckets"]:
            if not isinstance(bucket, dict):
                continue
            window = label(bucket.get("name")) or label(bucket.get("window"))
            if not window:
                continue
            fraction = number(bucket.get("remaining_fraction", bucket.get("remainingFraction")))
            percent = number(bucket.get("remaining_percentage", bucket.get("remainingPercentage")))
            amount = number(bucket.get("remaining_amount", bucket.get("remainingAmount")))
            if fraction is not None and 0 <= fraction <= 1:
                percent = round(100 * fraction, 6)
            if percent is None or not 0 <= percent <= 100:
                percent = None
            if amount is None or amount < 0:
                amount = None
            reset = label(bucket.get("reset_time", bucket.get("resetTime")))
            try:
                dt = datetime.fromisoformat((reset or "").replace("Z", "+00:00"))
                if dt.utcoffset() is None or dt.timestamp() <= 0:
                    reset = None
            except (ValueError, OverflowError, OSError):
                reset = None
            rows.append(
                dict(
                    group=label(group.get("name")),
                    window=window,
                    percent=percent,
                    amount=amount,
                    reset=reset,
                )
            )
    if not rows:
        raise ValueError("no recognized quota buckets")
    return rows
