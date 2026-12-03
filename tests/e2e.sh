#!/bin/sh
# Build the image, run it next to the local tracker mock, and exercise the webhook like a deployed service.
set -e; cd "$(dirname "$0")/.."; PY=${PY:-python3}; MP=${MP:-5194}; SP=${SP:-8094}
export TRACKER_KEY="local-$(head -c8 /dev/urandom | od -An -tx1 | tr -d ' \n')"; SECRET="wh-$(head -c8 /dev/urandom | od -An -tx1 | tr -d ' \n')"
docker build -q -t triage-service:local . >/dev/null && echo "image built: $(docker image inspect triage-service:local --format '{{.Size}}' | awk '{printf "%.0f MB", $1/1e6}')"
$PY mock_linear.py $MP >/tmp/mock_td.log 2>&1 & M=$!
docker run -d --rm --name triage-svc-test --network host -e PORT=$SP -e WEBHOOK_SECRET=$SECRET -e TRACKER_KEY \
  -e TRACKER_URL=http://127.0.0.1:$MP/graphql triage-service:local >/dev/null
trap 'docker stop triage-svc-test >/dev/null 2>&1; kill $M' EXIT
for i in $(seq 40); do curl -sf http://127.0.0.1:$SP/healthz >/dev/null && break; sleep 0.5; done
echo "healthz: $(curl -s http://127.0.0.1:$SP/healthz)"; echo "user: $(docker exec triage-svc-test id -u)"
SECRET=$SECRET SP=$SP $PY - <<'PY'
import os, sys; sys.path.insert(0, "tests"); from send import send
u, s = f"http://127.0.0.1:{os.environ['SP']}/webhook", os.environ["SECRET"]
rep = {"title": "Checkout API returns 500", "body": "POST /orders endpoint fails with 500."}
c1, b1, sig, ts = send(u, rep, s);             print("signed ->", c1, b1)
c2, b2, _, _ = send(u, rep, s, sig=sig, ts=ts); print("replay ->", c2, b2)
c3, b3, _, _ = send(u, rep, "wrong-secret");    print("wrong secret ->", c3, b3)
c4, b4, _, _ = send(u, rep, s, tamper=True);    print("tampered body ->", c4, b4)
c5, b5, _, _ = send(u, rep, s, ts="1000");      print("old timestamp ->", c5, b5)
import time; time.sleep(1.1)  # a new second gives a new timestamp, so this is a fresh delivery, not a replay
c6, b6, _, _ = send(u, rep, s);                 print("same report again ->", c6, b6)
assert (c1, c2, c3, c4, c5, c6) == (200, 409, 401, 401, 401, 200)
assert b1["result"].startswith("created") and b6["result"].startswith("duplicate")
print("DEPLOY E2E OK")
PY
