"""Exercise the textbook exchange workflow against a running campus API."""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid


def request_json(base_url, path, *, method="GET", body=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot reach campus API at {base_url}: {exc.reason}") from exc


def run(base_url):
    token = uuid.uuid4().hex[:10]
    title = f"Smoke Test Textbook {token}"
    listing = request_json(
        base_url,
        "/api/textbooks",
        method="POST",
        body={
            "seller_id": "demo-001",
            "title": title,
            "course_code": f"SMOKE-{token.upper()}",
            "condition": "good",
            "price": 8.5,
            "pickup_area": "Campus library entrance",
        },
    )["item"]
    listing_id = listing["id"]
    if listing.get("status") != "available":
        raise RuntimeError("A new listing was not available")

    query = urllib.parse.urlencode({"query": title})
    results = request_json(base_url, f"/api/textbooks?{query}")["items"]
    if not any(item["id"] == listing_id for item in results):
        raise RuntimeError("The new listing was missing from title search")
    if request_json(base_url, f"/api/textbooks/{listing_id}")["item"]["title"] != title:
        raise RuntimeError("Listing detail did not return the created textbook")

    first = request_json(
        base_url,
        f"/api/textbooks/{listing_id}/reservations",
        method="POST",
        body={"buyer_id": "demo-002"},
    )["item"]
    first_reservation_id = first["id"]
    request_json(
        base_url,
        f"/api/textbooks/{listing_id}/reservations/{first_reservation_id}/release",
        method="POST",
        body={"seller_id": "demo-001"},
    )
    if request_json(base_url, f"/api/textbooks/{listing_id}")["item"]["status"] != "available":
        raise RuntimeError("Releasing the reservation did not make the listing available")

    second = request_json(
        base_url,
        f"/api/textbooks/{listing_id}/reservations",
        method="POST",
        body={"buyer_id": "demo-002"},
    )["item"]
    request_json(
        base_url,
        f"/api/textbooks/{listing_id}/reservations/{second['id']}/confirm",
        method="POST",
        body={"seller_id": "demo-001"},
    )
    final_listing = request_json(base_url, f"/api/textbooks/{listing_id}")["item"]
    if final_listing.get("status") != "sold":
        raise RuntimeError("Confirming handover did not mark the listing sold")

    sold = request_json(
        base_url,
        f"/api/textbooks?{urllib.parse.urlencode({'status': 'sold', 'query': title})}",
    )["items"]
    if not any(item["id"] == listing_id for item in sold):
        raise RuntimeError("The sold listing was missing from the sold filter")
    print(f"Textbook exchange smoke passed: listing {listing_id} completed as sold.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="Campus API root, for example http://localhost:8000")
    args = parser.parse_args(argv)
    try:
        run(args.base_url)
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        print(f"Textbook exchange smoke failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
