"""Uses the running app the way a new visitor would. Needs only Python itself."""

import json
import time
import urllib.request

API = "http://localhost:8000/api"


def call(path: str, method: str = "GET") -> bytes:
    """Fetches one address and fails on any error."""
    request = urllib.request.Request(API + path, method=method, data=b"" if method == "POST" else None)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


assert b"<div id=\"root\">" in urllib.request.urlopen("http://localhost:8000/batches").read(), "website is missing"
batch = json.loads(call("/overview/sample", "POST"))["id"]
for _ in range(60):
    progress = json.loads(call(f"/id-cards/batches/{batch}/progress"))
    if progress["is_finished"]:
        break
    time.sleep(2)
assert (progress["status"], progress["completed_rows"]) == ("completed", 6), progress

pdf = call(f"/id-cards/batches/{batch}/download-pdf")
assert pdf.startswith(b"%PDF"), "not a PDF"
card = json.loads(call(f"/id-cards/batches/{batch}"))["cards"][0]
assert json.loads(call(f"/id-cards/verify/{card['participant_id']}"))["valid"] is True
print(f"Made 6 cards ({len(pdf) // 1024} KB) and verified {card['participant_id']}")
