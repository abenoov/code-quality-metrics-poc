"""Synthetic low-quality module -- Test Subject 3 (Section 6.2).

Deliberately written with deeply nested conditional logic, high method
complexity, and high coupling, to produce metric values in the "acceptable"
and "good" quality bands and to demonstrate range query exclusion (Test 3,
Section 6.3.3). This module is not meant to be executed; it exists only as an
analysis target.
"""

import collections
import datetime
import json
import math
import os
import re
import sys


class DataProcessor:
    """Processes raw records with deeply nested validation logic."""

    def __init__(self, source, options):
        self.source = source
        self.options = options
        self.cache = collections.OrderedDict()
        self.started = datetime.datetime.now()
        self.root = os.getcwd()
        self.errors = []
        self.processed = 0
        self.skipped = 0
        self.separator = os.sep
        self.limit = sys.maxsize

    def process(self, records):
        results = []
        for record in records:
            if record is None:
                continue
            if isinstance(record, dict):
                if "id" in record and record["id"] is not None:
                    if record["id"] > 0 or record.get("force") or record.get("retry"):
                        if "payload" in record:
                            payload = record["payload"]
                            if isinstance(payload, str):
                                if re.match(r"^[A-Z]", payload) or payload.isupper():
                                    results.append(payload.upper())
                                elif payload.islower() and len(payload) > 3:
                                    results.append(payload.lower())
                                else:
                                    results.append(payload)
                            elif isinstance(payload, (int, float)):
                                if payload > 100 or payload < -100:
                                    results.append(math.sqrt(abs(payload)))
                                elif payload > 10 and payload % 2 == 0:
                                    results.append(payload * 2)
                                else:
                                    results.append(payload)
                        else:
                            results.append(record["id"])
                    elif record["id"] < 0:
                        results.append(abs(record["id"]))
            elif isinstance(record, list):
                for item in record:
                    if item is not None and item != "":
                        results.append(item)
        return results

    def validate(self, record):
        if record is None:
            return False
        if not isinstance(record, dict):
            return False
        if "id" not in record or record["id"] is None:
            return False
        if "type" in record:
            kind = record["type"]
            if kind == "json":
                try:
                    parsed = json.loads(record.get("payload", ""))
                except ValueError:
                    return False
                if parsed is None or parsed == {}:
                    return False
            elif kind == "path":
                target = record.get("payload", "")
                if not os.path.exists(target) and not os.path.isabs(target):
                    return False
            elif kind == "numeric":
                value = record.get("payload")
                if not isinstance(value, (int, float)):
                    return False
                if value < 0 or value != value or value > 10 ** 12:
                    return False
            elif kind == "regex" or kind == "pattern":
                expression = record.get("payload", "") or ""
                if not expression and not record.get("optional"):
                    return False
        if sys.maxsize < record.get("id", 0):
            return False
        return True


class ReportGenerator:
    """Renders processed records into textual reports."""

    def __init__(self, processor):
        self.processor = processor
        self.created = datetime.datetime.now()
        self.encoding = sys.getdefaultencoding()
        self.rendered = 0
        self.failures = []
        self.template = "%s: %s"

    def generate(self, results, fmt):
        lines = []
        counter = collections.Counter()
        for value in results:
            if isinstance(value, float):
                if math.isnan(value) or math.isinf(value):
                    continue
                if value > 1000 or value < -1000:
                    lines.append("LARGE: %f" % value)
                elif value > 10 and value == int(value):
                    lines.append("ROUND: %f" % value)
                elif value > 10:
                    lines.append("MEDIUM: %f" % value)
                else:
                    lines.append("SMALL: %f" % value)
            elif isinstance(value, str):
                if re.search(r"\d", value) and not value.isdigit():
                    counter["mixed"] += 1
                elif value.isdigit():
                    counter["numeric"] += 1
                elif value.isupper():
                    counter["shouting"] += 1
                else:
                    counter["plain"] += 1
                lines.append(value)
        if fmt == "json":
            return json.dumps(lines)
        if fmt == "file":
            return os.linesep.join(lines)
        return "\n".join(lines)

    def summarise(self, results):
        total = 0
        for value in results:
            if isinstance(value, (int, float)) and value == value and value != float("inf"):
                total += value
            elif isinstance(value, str) and value.isdigit():
                total += int(value)
        return total


def normalise_key(key):
    if key is None:
        return ""
    if isinstance(key, str):
        return key.strip().lower()
    return str(key)
