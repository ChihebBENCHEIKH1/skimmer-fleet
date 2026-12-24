#!/usr/bin/env python3
"""Starts the server, attacks it with ZAP as the logged-in operator, and checks what is left of it.

    make -C simulator fleet && (cd backend && ./gradlew bootJar) && python3 security/attack.py

It fails when ZAP finds a hole, but also when the attack itself was no good: a scan that never got past the login
finds nothing either. So the server's own counters must show that the attack reached every call.

ZAP runs in Docker. To use an installed one:  ZAP="/path/to/zap.sh" python3 security/attack.py
"""
import base64
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

HOME = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:18080"
ZAP = ("docker run --rm --network host --user root -v {home}:/zap/wrk -e ZAP_AUTH_HEADER_VALUE -e ZAP_AUTH_HEADER_SITE "
       "ghcr.io/zaproxy/zaproxy:2.17.1@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c zap.sh")
FEWEST = 10             # times the attack must get into each call, past the login
NOT_IN = {"401", "403", "429"}

password = secrets.token_urlsafe(24)
login = "Basic " + base64.b64encode(f"operator:{password}".encode()).decode()


def read(path):
    with urllib.request.urlopen(urllib.request.Request(URL + path, headers={"Authorization": login}), timeout=10) as answer:
        return answer.read().decode()


def wait_for(what, condition, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if condition():
                return
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(0.5)
    sys.exit(f"Waited {seconds} s for: {what}")


def start_server():
    environment = os.environ | {"OPERATOR_PASSWORD": password}
    java = Path(os.environ["JAVA_HOME"], "bin/java") if "JAVA_HOME" in os.environ else "java"
    log = open(HOME / "backend/build/attack-server.log", "w")
    server = subprocess.Popen([java, "-jar", "build/libs/fleet-backend.jar", "--server.port=18080"],
                              cwd=HOME / "backend", env=environment, stdout=log, stderr=log)
    wait_for("the server", lambda: "UP" in read("/actuator/health"))
    return server


def attack():
    where = HOME if "ZAP" in os.environ else Path("/zap/wrk")
    command = shlex.split(os.environ.get("ZAP", ZAP).format(home=HOME))
    environment = os.environ | {"ZAP_AUTH_HEADER_VALUE": login, "ZAP_AUTH_HEADER_SITE": "127.0.0.1"}
    command += ["-cmd", "-port", "18090", "-autorun", str(where / "security/zap.yaml")]
    return subprocess.run(command, env=environment).returncode


def answers():
    """How often each call gave each status: {"POST /api/devices": {"201": 12, "400": 340}}"""
    counts = {}
    for line in read("/actuator/prometheus").splitlines():
        if line.startswith("http_server_requests_seconds_count{"):
            labels = dict(re.findall(r'(\w+)="([^"]*)"', line))
            of_call = counts.setdefault(f"{labels['method']} {labels['uri']}", {})
            of_call[labels["status"]] = of_call.get(labels["status"], 0) + int(float(line.rsplit(" ", 1)[1]))
    return counts


def problems(before):
    found = []
    report = json.loads((HOME / "backend/build/attack.json").read_text())
    for site in report["site"]:
        for alert in site["alerts"]:
            if alert["riskcode"] != "0":
                found.append(f"{alert['riskdesc']}: {alert['alert']}, for example {alert['instances'][0]['uri']}")

    wait_for("a free login", answers, 90)   # after wrong passwords, the server makes this address wait
    counts = answers()
    paths = yaml.safe_load((HOME / "backend/api.yaml").read_text())["paths"]
    print(f"\n{'Call':38} {'answered':>9} {'got in':>7}")
    for call in [f"{method.upper()} {path}" for path, about in paths.items() for method in about if method != "parameters"]:
        statuses = counts.get(call, {})
        got_in = sum(times for status, times in statuses.items() if status not in NOT_IN)
        print(f"{call:38} {sum(statuses.values()):9} {got_in:7}")
        if got_in < FEWEST and call != "GET /api/live":
            found.append(f"The attack got into {call} only {got_in} times")
    for call, statuses in counts.items():
        broken = sum(times - before.get(call, {}).get(status, 0) for status, times in statuses.items() if status.startswith("5"))
        if broken:
            found.append(f"{call} failed {broken} times, by the server's own count (status 5xx)")

    wait_for("the intake", lambda: json.loads(read("/api/numbers"))["listening"], 30)
    wait_for("an empty queue", lambda: json.loads(read("/api/numbers"))["waiting"] < 100, 30)
    numbers = json.loads(read("/api/numbers"))
    print(f"\nAfter the attack: {numbers['devices']} boxes, {numbers['saved']} messages saved, {numbers['missing']} missing")
    if numbers["missing"] or numbers["refused"]:
        found.append(f"Messages lost or refused: {numbers['missing']}, {numbers['refused']}")
    return found


server = start_server()
try:
    before = answers()   # while it starts, the server is right to say "not ready yet" (503)
    status = attack()
    found = problems(before)
finally:
    server.terminate()
    server.wait(20)
if status and not found:
    found.append(f"ZAP stopped with status {status}")
print("\n" + ("\n".join(["Problems:"] + found) if found else "No problem found."))
sys.exit(1 if found else 0)
