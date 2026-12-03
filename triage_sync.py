"""Triage incoming reports and file them in the tracker over GraphQL, without ever filing the same report twice."""
import hashlib, json, os, re, sys, urllib.request
TEAM_RULES = [("t-ops", r"\b(deploy|outage|down|server|cpu|disk|dns)\b"), ("t-api", r"\b(api|endpoint|500|timeout|json|webhook)\b"),
              ("t-web", r"\b(button|page|css|layout|mobile|login screen|ui)\b")]
PRIORITY_RULES = [(1, r"\b(outage|down|data loss|security|breach|all users)\b"), (2, r"\b(error|fails?|broken|500|timeout)\b"), (3, r"\b(slow|sometimes|wrong)\b")]

def triage(report):
    t = f"{report['title']} {report['body']}".lower()
    team = next((tid for tid, rx in TEAM_RULES if re.search(rx, t)), None)
    pri = next((p for p, rx in PRIORITY_RULES if re.search(rx, t)), 4)
    return {"teamId": team, "priority": pri, "needs_human": team is None}

def fingerprint(report):
    return "tri-" + hashlib.sha256(re.sub(r"\s+", " ", (report["title"] + report["body"]).lower()).strip().encode()).hexdigest()[:12]

class Tracker:
    def __init__(self, url, key): self.url, self.key = url, key
    def q(self, query, variables=None):
        req = urllib.request.Request(self.url, json.dumps({"query": query, "variables": variables or {}}).encode(),
                                     {"Content-Type": "application/json", "Authorization": self.key})
        r = json.load(urllib.request.urlopen(req, timeout=10))
        if r.get("errors"): raise RuntimeError(r["errors"][0]["message"])
        return r["data"]

CREATE = "mutation Create($input: IssueCreateInput!) { issueCreate(input: $input) { success issue { id identifier } } }"
FIND = "query Find($filter: IssueFilter) { issues(filter: $filter) { nodes { id identifier } } }"

def sync(tr, reports):
    out = []
    for r in reports:
        d = triage(r); fp = fingerprint(r)
        if d["needs_human"]: out.append({"report": r["title"], "result": "held: no team matched, needs a person"}); continue
        found = tr.q(FIND, {"filter": {"externalRef": fp}})["issues"]["nodes"]
        if found: out.append({"report": r["title"], "result": f"duplicate of {found[0]['identifier']}"}); continue
        body = f"{r['body']}\n\nTriage: priority {d['priority']}, team {d['teamId']} (rule-based)."
        res = tr.q(CREATE, {"input": {"teamId": d["teamId"], "title": r["title"], "description": body, "priority": d["priority"], "externalRef": fp}})
        out.append({"report": r["title"], "result": f"created {res['issueCreate']['issue']['identifier']}", "priority": d["priority"]})
    return out

if __name__ == "__main__":
    tr = Tracker(os.environ.get("TRACKER_URL", "http://127.0.0.1:5193/graphql"), os.environ["TRACKER_KEY"])
    print(json.dumps(sync(tr, json.load(open(sys.argv[1]))), indent=1))
