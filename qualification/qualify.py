#!/usr/bin/env python3
"""Qualify and rank human-reviewed evidence. Standard library; no network calls."""

import argparse
import csv
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


FIELDS = (
    "domain company hq_country hq_city size_low size_high firmo_url product_fit "
    "product_url soc_url soc_excerpt soc_context verified_on signal_type signal_fact "
    "signal_url incumbent contact_name contact_title contact_url"
).split()
RESULT_FIELDS = ["rank", "status", "score", "reason", "contact_record"]
POINTS = {"policy": 4, "custom": 3, "standard": 2, "review": 1, "enterprise": 0}
US = {"us", "usa", "united states", "united states of america"}
STATUSES = ["qualified", "hold", "review", "excluded"]
SOC_II = re.compile(r"\bSOC\s*[- ]?\s*2\s*[,/:(-]?\s*type\s*[- ]?\s*(?:II|2)\b", re.I)
REPORT = re.compile(r"\breports?\b", re.I)
NONFINAL = re.compile(
    r"\b(?:working toward|working towards|pursuing|planning to|aiming to|"
    r"expect to (?:complete|obtain)|will (?:complete|obtain)|have (?:no|not yet)|"
    r"not yet (?:available|issued|completed)|(?:has|have) not (?:received|obtained)|"
    r"(?:do|does) not (?:have|hold|offer|provide) (?:an? |our )?(?:SOC|report)|"
    r"report (?:is )?(?:forthcoming|pending))\b", re.I
)
HOST = re.compile(r"(?=.{4,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")


def clean_domain(value):
    host = value.lower().rstrip(".").removeprefix("www.")
    return host if HOST.fullmatch(host) else ""


def url_host(value):
    try:
        url = urlsplit(value)
        host = clean_domain(url.hostname or "")
        if (url.scheme not in {"http", "https"} or not host or url.username is not None
                or url.password is not None or any(ch.isspace() for ch in value)):
            return ""
        return host
    except ValueError:
        return ""


def iso_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("use YYYY-MM-DD")
    return date.fromisoformat(value)


def evaluate(row, duplicates, as_of):
    review, excluded = [], []
    domain = clean_domain(row["domain"])
    row["domain"] = domain or row["domain"]
    if not domain or not row["company"]:
        review.append("missing company or valid canonical domain")
    if domain in duplicates:
        review.append("duplicate domain; reconcile all records")

    country = row["hq_country"].lower()
    if not country or country in {"unknown", "n/a", "remote", "distributed"}:
        review.append("HQ country unconfirmed")
    elif country not in US:
        excluded.append("HQ outside US")
    if not row["hq_city"] or not url_host(row["firmo_url"]):
        review.append("missing HQ or firmographic source")
    try:
        low, high = int(row["size_low"]), int(row["size_high"])
        if low <= 0 or high < low:
            raise ValueError()
        if high < 50 or low > 500:
            excluded.append("headcount outside 50-500")
        elif low < 50 or high > 500:
            review.append("employee band straddles eligibility boundary")
    except ValueError:
        review.append("invalid or missing employee band")
    product = row["product_fit"].lower()
    if product == "no":
        excluded.append("outside product segment")
    elif product != "yes":
        review.append("product fit unconfirmed")
    if not url_host(row["product_url"]):
        review.append("missing product evidence URL")

    source_host = url_host(row["soc_url"])
    if not domain or not (source_host == domain or source_host.endswith("." + domain)):
        review.append("SOC source needs first-party domain review")
    excerpt = row["soc_excerpt"]
    evidence = " ".join((excerpt, row["soc_context"]))
    if (not (SOC_II.search(excerpt) or REPORT.search(excerpt))
            or not SOC_II.search(evidence) or not REPORT.search(evidence)):
        review.append("missing explicit SOC 2 Type II report evidence")
    elif NONFINAL.search(evidence):
        review.append("report wording indicates a pending or unconfirmed report")

    try:
        age = (as_of - iso_date(row["verified_on"])).days
        if age < 0 or age > 90:
            review.append("verification in future or older than 90 days")
    except ValueError:
        review.append("invalid verification date")

    kind = row["signal_type"].lower()
    if kind not in POINTS or not row["signal_fact"] or not url_host(row["signal_url"]):
        review.append("incomplete priority signal")
    incumbent = row["incumbent"].lower()
    if incumbent not in {"confirmed", "unknown", "none_found"}:
        review.append("invalid incumbent field")
    if review:
        status, reasons = "review", review + excluded
    elif excluded:
        status, reasons = "excluded", excluded
    elif incumbent == "confirmed":
        status, reasons = "hold", ["known incumbent; validate an unmet use case"]
    else:
        status, reasons = "qualified", ["eligibility checks passed; " + kind + " signal"]

    contact_fields = [row["contact_name"], row["contact_title"], row["contact_url"]]
    contact = "unresearched"
    if any(contact_fields):
        contact = "sourced" if all(contact_fields) and url_host(contact_fields[2]) else "incomplete"
    return {**row, "rank": "", "status": status, "score": POINTS.get(kind, ""),
            "reason": " | ".join(reasons), "contact_record": contact}


def load_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        header = reader.fieldnames or []
        missing = sorted(set(FIELDS) - set(header))
        if missing or len(header) != len(set(header)):
            raise ValueError(f"missing fields {missing} or duplicate column names")
        rows = []
        for line, row in enumerate(reader, 2):
            if None in row or any(row[key] is None for key in FIELDS):
                raise ValueError(f"malformed CSV row near record {line}; check field count")
            rows.append({key: row[key].strip() for key in FIELDS})
        return rows


def qualify(rows, as_of):
    counts = Counter(clean_domain(row["domain"]) for row in rows)
    duplicates = {domain for domain, count in counts.items() if domain and count > 1}
    results = [evaluate(row.copy(), duplicates, as_of) for row in rows]
    results.sort(key=lambda row: (
        STATUSES.index(row["status"]),
        -row["score"] if isinstance(row["score"], int) else 1,
        row["company"].casefold(), row["domain"],
        tuple(row[key] for key in FIELDS)
    ))
    for rank, row in enumerate(results, 1):
        if row["status"] == "qualified":
            row["rank"] = rank
    return results


def write_results(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            writer = csv.DictWriter(output, fieldnames=RESULT_FIELDS + FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="reviewed evidence CSV")
    parser.add_argument("output", type=Path, help="decision CSV")
    parser.add_argument("--as-of", type=iso_date, default=datetime.now(timezone.utc).date(),
                        help="ISO decision date; defaults to today in UTC")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("input and output must be different files")
    try:
        rows = qualify(load_rows(args.input), args.as_of)
        write_results(args.output, rows)
    except (OSError, UnicodeError, csv.Error, ValueError) as err:
        parser.exit(2, f"Qualification failed: {err}\n")
    counts = Counter(row["status"] for row in rows)
    print(f"{args.as_of}: {len(rows)} records; " +
          ", ".join(f"{counts[status]} {status}" for status in STATUSES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
