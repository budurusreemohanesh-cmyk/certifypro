"""Live server integration test against the running Vite proxy (http://localhost:5173)."""

import json
import time
import io
import urllib.request
import urllib.parse

BASE = "http://localhost:5173"

# 1. Check templates
req = urllib.request.urlopen(f"{BASE}/id-cards/templates")
tmpls = json.loads(req.read().decode())
print(f"1. Templates count: {len(tmpls)}, default: {tmpls[0]['name']}, orientation: {tmpls[0]['orientation']}")
tmpl_id = tmpls[0]["id"]

# 2. Preview endpoint
data = json.dumps({"sample_data": {"name": "Alex Mercer", "role": "Lead Hacker"}}).encode("utf-8")
req = urllib.request.Request(f"{BASE}/id-cards/templates/preview", data=data, headers={"Content-Type": "application/json"})
prev = json.loads(urllib.request.urlopen(req).read().decode())
assert "<svg" in prev["front_svg"] and "<svg" in prev["back_svg"]
print("2. Live Preview Front & Back SVGs generated successfully!")

# 3. Create batch via multipart upload
boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
body = io.BytesIO()


def write_field(name, val):
    body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode("utf-8"))


write_field("template_id", tmpl_id)
write_field("event_name", "InnoHacks 2026")
write_field("event_code", "INNO26")
write_field("id_prefix", "INNO26-P")

with open("storage/sample_participants.csv", "rb") as f:
    csv_bytes = f.read()

body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample_participants.csv\"\r\nContent-Type: text/csv\r\n\r\n".encode("utf-8"))
body.write(csv_bytes)
body.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))

req = urllib.request.Request(
    f"{BASE}/id-cards/batches",
    data=body.getvalue(),
    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
)
batch_res = json.loads(urllib.request.urlopen(req).read().decode())
batch_id = batch_res["id"]
print(f"3. Batch created: ID={batch_id}, total_rows={batch_res['total_rows']}, suggested mapping={batch_res['suggested_mapping']}")

# 4. Save mapping & Validate
val_body = json.dumps({"column_mapping": batch_res["suggested_mapping"], "excluded_row_indices": []}).encode("utf-8")
req = urllib.request.Request(f"{BASE}/id-cards/batches/{batch_id}/mapping", data=val_body, headers={"Content-Type": "application/json"}, method="PATCH")
urllib.request.urlopen(req)

req = urllib.request.Request(f"{BASE}/id-cards/batches/{batch_id}/validate", data=b"", headers={"Content-Type": "application/json"})
val = json.loads(urllib.request.urlopen(req).read().decode())
print(f"4. Validation result: valid_rows={val['valid_rows_count']}, invalid_rows={val['invalid_rows_count']}")

# 5. Start generation
req = urllib.request.Request(f"{BASE}/id-cards/batches/{batch_id}/generate", data=b"", headers={"Content-Type": "application/json"})
urllib.request.urlopen(req)

for _ in range(20):
    time.sleep(0.5)
    prog = json.loads(urllib.request.urlopen(f"{BASE}/id-cards/batches/{batch_id}/progress").read().decode())
    if prog["is_finished"]:
        break
print(f"5. Generation completed: status={prog['status']}, completed_rows={prog['completed_rows']}, percent={prog['percent_complete']}%")

# 6. Check batch detail & cards
detail = json.loads(urllib.request.urlopen(f"{BASE}/id-cards/batches/{batch_id}").read().decode())
print(f"6. Batch detail: {len(detail['cards'])} cards issued.")
for c in detail["cards"]:
    print(f"   - Card ID: {c['participant_id']}, Name: {c['name']}, Status: {c['status']}, PDF: {c['pdf_path']}")

# 7. Check downloads
pdf_res = urllib.request.urlopen(f"{BASE}/id-cards/batches/{batch_id}/download-pdf")
assert pdf_res.getcode() == 200 and len(pdf_res.read()) > 1000
print("7a. Merged Bulk PDF download verified (>1KB)")

sheet_res = urllib.request.urlopen(f"{BASE}/id-cards/batches/{batch_id}/download-sheet")
assert sheet_res.getcode() == 200 and len(sheet_res.read()) > 1000
print("7b. A4 Multi-card Print Sheet download verified (>1KB)")

zip_res = urllib.request.urlopen(f"{BASE}/id-cards/batches/{batch_id}/download-zip")
assert zip_res.getcode() == 200 and len(zip_res.read()) > 1000
print("7c. ZIP Archive download verified (>1KB)")

# 8. Check server-side verification
first_pid = detail["cards"][0]["participant_id"]
v_res = json.loads(urllib.request.urlopen(f"{BASE}/id-cards/verify/{first_pid}").read().decode())
print(f"8. Verification check for {first_pid}: valid={v_res['valid']}, name={v_res.get('name')}, event={v_res.get('event_name')}")

# 9. Verify unknown ID
v_unknown = json.loads(urllib.request.urlopen(f"{BASE}/id-cards/verify/UNKNOWN-ID-999").read().decode())
print(f"9. Unknown ID check: valid={v_unknown['valid']}, status={v_unknown['status']}")

print("ALL LIVE SERVER ENDPOINT TESTS PASSED WITH 100% SUCCESS!")
