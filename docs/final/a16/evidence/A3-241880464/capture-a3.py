"""Keep the personal demo running until Grafana exports the three phases."""
import base64
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlencode
from urllib.request import Request, urlopen

def fetch(url, headers=None):
    with urlopen(Request(url, headers=headers or {}), timeout=12) as response:
        return json.load(response)

def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def collect(root, final=False):
    evidence = root / "evidence"
    ports = dict(line.split("=", 1) for line in (evidence / "ports.txt").read_text().splitlines())
    grafana = f"http://127.0.0.1:{ports['grafana']}"
    prometheus = f"http://127.0.0.1:{ports['prometheus']}"
    if not final:
        readiness = {"grafana": fetch(grafana + "/api/health")}
        for role in ("draft", "buildchecker", "echecker", "mdfixer"):
            readiness[role] = fetch(f"http://127.0.0.1:{ports[role]}/health")
            assert readiness[role]["role"] == role
        readiness["prometheus"] = fetch(prometheus + "/api/v1/targets")["data"]["activeTargets"]
        assert any(t["health"] == "up" for t in readiness["prometheus"])
        save(evidence / "a3-monitoring-before.json", readiness)
        return
    credential = (root / ".env").read_text().strip().split("=", 1)[1]
    headers = {"Authorization": "Basic " + base64.b64encode(f"admin:{credential}".encode()).decode()}
    source = json.loads((evidence / "grafana-dashboard.json").read_text())["dashboard"]
    window = json.loads((evidence / "metrics-window.json").read_text())
    phase_times = {}
    for phase in ("normal", "down", "recovered"):
        row = next(json.loads(line) for line in reversed((evidence / f"{phase}.log").read_text().splitlines())
                   if line.startswith("{"))
        phase_times[phase] = {k: row[k] for k in ("job_id", "trace_id", "status", "timestamp", "duration_seconds")}
    panels = {}
    for panel in source["panels"]:
        for target in panel["targets"]:
            uid = panel["datasource"]["uid"]
            query = urlencode(dict(window, query=target["expr"]))
            data = fetch(f"{grafana}/api/datasources/proxy/uid/{uid}/api/v1/query_range?{query}", headers)
            assert data["status"] == "success"
            panels[str(panel["id"])] = {"title": panel["title"], "query": target["expr"], "result": data["data"]}
    values = [v for _, v in next(series for series in panels["1"]["result"]["result"] if
                                 series["metric"]["role"] == "echecker")["values"]]
    assert [v for i, v in enumerate(values) if i == 0 or v != values[i - 1]] == ["1", "0", "1"]
    totals = {series["metric"]["status"]: int(series["values"][-1][1]) for series in panels["2"]["result"]["result"]}
    assert totals == {"SUCCEEDED": 2, "FAILED": 1}
    save(evidence / "grafana-three-phase-export.json",
         {"dashboard_uid": source["uid"], "window_epoch": window, "tasks": phase_times,
          "echecker": [1, 0, 1], "terminal_counts": totals, "panels": panels})
    print("Grafana data export verified", flush=True)

process = subprocess.Popen(["bash", "labs/final-microservice/run-real.sh"],
                           env=dict(os.environ, FINAL_DEMO="1"), stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
root = None
auxiliary_errors = []
try:
    for line in process.stdout:
        print(line, end="", flush=True)
        if line.startswith("RUN_ROOT="):
            root = Path(line.strip().split("=", 1)[1])
        start = line.startswith("服务已就绪。")
        end = line.startswith("恢复任务和图表已核验。")
        if start or end:
            try:
                collect(root, final=end)
            except Exception as exc:
                auxiliary_errors.append(type(exc).__name__ + ": " + str(exc))
                print("Grafana export check:", auxiliary_errors[-1], flush=True)
        if start or end or line.startswith(("正常任务已通过。", "故障任务已经结束。")):
            process.stdin.write("\n")
            process.stdin.flush()
finally:
    process.stdin.close()
code = process.wait()
raise SystemExit(code or bool(auxiliary_errors))
