"""Webhook service around triage_sync: verifies a signed request, triages one report and files it. Reads PORT like a container platform expects."""
import hashlib, hmac, json, os, time
from flask import Flask, request, jsonify
import triage_sync
app = Flask(__name__)
SECRET = os.environ.get("WEBHOOK_SECRET", "").encode()
TRACKER = triage_sync.Tracker(os.environ.get("TRACKER_URL", ""), os.environ.get("TRACKER_KEY", ""))
SEEN = {}   # replay guard: signature -> time

@app.get("/healthz")
def health(): return jsonify(ok=True, configured=bool(SECRET and TRACKER.url and TRACKER.key))

@app.post("/webhook")
def webhook():
    if not SECRET: return jsonify(error="service not configured"), 503
    ts, sig, raw = request.headers.get("X-Timestamp", ""), request.headers.get("X-Signature", ""), request.get_data()
    if not ts.isdigit() or abs(time.time() - int(ts)) > 300: return jsonify(error="stale or missing timestamp"), 401
    good = hmac.new(SECRET, ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, sig): return jsonify(error="bad signature"), 401
    for k in [k for k, t in SEEN.items() if time.time() - t > 300]: SEEN.pop(k)   # old ones are already rejected by the timestamp check
    if sig in SEEN: return jsonify(error="replayed request"), 409
    SEEN[sig] = time.time()
    try: report = json.loads(raw); assert report.get("title") and "body" in report
    except Exception: return jsonify(error="expected JSON with title and body"), 400
    try: res = triage_sync.sync(TRACKER, [report])[0]
    except Exception as e: return jsonify(error=f"tracker error: {e}"), 502
    return jsonify(res), 200

if __name__ == "__main__": app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
