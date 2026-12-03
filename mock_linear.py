"""A local stand-in for an issue tracker's GraphQL endpoint: just enough of issueCreate / issues / teams to test against.
It checks a bearer key, rejects malformed input, and stores issues in memory."""
import json, os, re, sys, itertools
from flask import Flask, request, jsonify
app = Flask(__name__); ISSUES, SEQ = [], itertools.count(1)
TEAMS = {"t-web": "WEB", "t-api": "API", "t-ops": "OPS"}
KEY = os.environ.get("TRACKER_KEY", "")

@app.post("/graphql")
def gql():
    if not KEY or request.headers.get("Authorization") != KEY: return jsonify(errors=[{"message": "authentication required"}]), 401
    q, v = request.json.get("query", ""), request.json.get("variables", {})
    if q.lstrip().startswith("mutation") and "issueCreate" in q:
        i = v.get("input", {})
        if i.get("teamId") not in TEAMS or not i.get("title"): return jsonify(errors=[{"message": "invalid teamId or title"}])
        if not (0 <= i.get("priority", 0) <= 4): return jsonify(errors=[{"message": "priority must be 0-4"}])
        n = next(SEQ); issue = dict(i, id=f"iss-{n}", identifier=f"{TEAMS[i['teamId']]}-{n}")
        ISSUES.append(issue); return jsonify(data={"issueCreate": {"success": True, "issue": {"id": issue["id"], "identifier": issue["identifier"]}}})
    if "issues" in q:
        f = v.get("filter", {}); out = [x for x in ISSUES if all(x.get(k) == val for k, val in f.items())]
        return jsonify(data={"issues": {"nodes": out}})
    if "teams" in q: return jsonify(data={"teams": {"nodes": [{"id": k, "key": val} for k, val in TEAMS.items()]}})
    return jsonify(errors=[{"message": "unsupported query"}])

if __name__ == "__main__": app.run(port=int(sys.argv[1]) if len(sys.argv) > 1 else 5193)
