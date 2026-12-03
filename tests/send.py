"""Send a signed report to the service (or a tampered/replayed one) and print status and body."""
import hashlib, hmac, json, os, sys, time, urllib.request, urllib.error
def send(url, report, secret, tamper=False, sig=None, ts=None):
    raw = json.dumps(report).encode(); ts = ts or str(int(time.time()))
    sig = sig or hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    if tamper: raw = raw.replace(b"500", b"404")
    req = urllib.request.Request(url, raw, {"Content-Type": "application/json", "X-Timestamp": ts, "X-Signature": sig})
    try: r = urllib.request.urlopen(req, timeout=15); return r.status, json.load(r), sig, ts
    except urllib.error.HTTPError as e: return e.code, json.load(e), sig, ts
