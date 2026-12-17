"""Recount a double absence, then reproduce 21 independent CLI invocations."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import secrets
import select
import signal
import subprocess as sp
import sys
import time

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def recount():
    """Independent enumeration from the roster. Never requests or grants approval."""
    brief = json.loads(sp.check_output(
        [sys.executable, "-IB", "repairbench/bench.py", "brief"], text=True))
    jobs = brief["tickets"]
    require(list(jobs) == [f"T{i}" for i in range(1, 7)], "Unexpected ticket order")
    closed = {"A1000", "B1000"}
    for standby in (False, True):
        starts = [s for s in brief["standard"] if s not in closed]
        if standby:
            starts.append(brief["reserve"])
        choices = [["WAIT"] + [s for s in starts if s[1:] in job["starts"]
                    and job["skill"] in brief["skills"][s[0]]] for job in jobs.values()]
        require(choices[0] == ["WAIT"], "T1 has an eligible slot")
        raw = legal = joint = 0
        rush_count = [0] * 4
        upper = (-1, -1)
        for card in itertools.product(*choices):
            raw += 1
            used = [s for s in card if s != "WAIT"]
            if len(set(used)) != len(used):
                continue
            legal += 1
            rush = sum(job["urgent"] and slot != "WAIT"
                       for job, slot in zip(jobs.values(), card))
            rush_count[rush] += 1
            rank = (rush, len(used))
            if rank > upper:
                upper, joint = rank, 0
            if rank == upper:
                joint += 1
        result = raw, legal, rush_count, upper, joint
        expected = ((270, 122, [33, 62, 27, 0], (2, 5), 2) if standby
                    else (216, 86, [25, 44, 17, 0], (2, 4), 6))
        require(result == expected, "Unexpected totals: " + str(result))
        print("A1000 + B1000 closed | D1100", "available" if standby else "closed",
              "| combinations", raw, "| feasible", legal, "| rush counts 0–3", rush_count,
              "| max (rush, total)", upper, "| plans at max", joint, flush=True)


def interrupt(command, label, revision):
    # Only the new test process group can receive the signal.
    with sp.Popen(command, text=True, start_new_session=True, stdin=sp.PIPE,
                  stdout=sp.PIPE, stderr=sp.PIPE) as child:
        try:
            require(select.select([child.stdout], [], [], 45)[0], "Approval save timed out")
            line = child.stdout.readline()
            require(line == f"OpenClaw saved approval for {label} / {revision}.\n",
                    "Approval save was not observed")
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
        code = child.wait(timeout=8)
        require(code == -signal.SIGKILL, "Pause did not end with SIGKILL")
    time.sleep(0.5)
    return code, line + "Test interrupted the isolated process group with SIGKILL before resume."


def replay():
    fixture = json.loads(Path("checks.json").read_bytes())
    for file in Path("repairbench").iterdir():
        if file.is_file() and file.name in fixture["sha256"]:
            require(hashlib.sha256(file.read_bytes()).hexdigest() == fixture["sha256"][file.name],
                    "Plugin source differs from checks.json")
    suffix = secrets.token_hex(5)
    labels = {name + "a": name + suffix for name in ["restart", "stale", "decline", "zero", "bad"]}
    revisions = {}

    def invoke(number, verb, case, *args):
        # All commands are fixed below. The fixture is used only for comparison.
        label = labels[case + "a"]
        command = ["/bin/sh", "clinic", verb, label, *args]
        if number in (3, 8):
            code, output = interrupt(command, label, args[0])
        else:
            proc = sp.run(command, text=True, capture_output=True, timeout=60)
            code = proc.returncode
            output = proc.stdout + "\n".join(
                line for line in proc.stderr.splitlines() if line.startswith("Stopped:"))
        expected = fixture["steps"][number - 1]
        actual = re.search(r"\|   ([a-f0-9]{12})   \|", output)
        reference = re.search(r"\|   ([a-f0-9]{12})   \|", expected["output"])
        if reference and actual:
            if reference[1] not in revisions:
                require(actual[1] not in revisions.values(), "Repeated revision")
            revisions.setdefault(reference[1], actual[1])
        wanted, wanted_cmd = expected["output"], expected["command"]
        for key, value in {**labels, **revisions}.items():
            wanted, wanted_cmd = wanted.replace(key, value), wanted_cmd.replace(key, value)
        cmd = "openclaw repairbench " + " ".join(command[2:])
        require((cmd, code, output) == (wanted_cmd, expected["code"], wanted),
                f"Check {number} differs from checks.json (exit {code})")
        print(f"{number:02}  {cmd}  [exit {code}]\n{output.rstrip()}\n", flush=True)
        return actual[1] if actual else None

    first = invoke(1, "compare", "restart", "A1000")
    invoke(2, "resume", "restart", first)
    invoke(3, "approve", "restart", first, "--pause")
    invoke(4, "resume", "restart", first)
    invoke(5, "approve", "restart", first)
    invoke(6, "resume", "restart", first)

    old = invoke(7, "compare", "stale", "A1000")
    invoke(8, "approve", "stale", old, "--pause")
    new = invoke(9, "revise", "stale", "A1000", "B1000")
    invoke(10, "resume", "stale", old)
    invoke(11, "approve", "stale", old)
    invoke(12, "resume", "stale", new)
    invoke(13, "approve", "stale", new)

    prior = invoke(14, "compare", "decline", "A1000")
    invoke(15, "decline", "decline", prior)
    invoke(16, "resume", "decline", prior)
    current = invoke(17, "revise", "decline", "A1000")
    invoke(18, "approve", "decline", prior)
    invoke(19, "approve", "decline", current)
    invoke(20, "compare", "zero", "A1030")
    invoke(21, "compare", "bad", "D1100")
    print("PASS · 21 CLI processes matched checks.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", action="store_true", help="only enumerate, no OpenClaw required")
    options = parser.parse_args()
    recount()
    if not options.counts:
        replay()
