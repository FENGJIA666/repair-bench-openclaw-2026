"""Repair Bench • a regular-hours planner for a fictional costume repair pop-up."""
import argparse
import itertools
import os
import sys
import json

# Each repair takes one 30-minute appointment. Times below are start slots.
SKILLS = {"A": ("zip", "patch"), "B": ("zip", "hem"),
          "C": ("hem", "patch"), "D": ("patch",)}
SLOTS = tuple(v + t for v in "ABC" for t in ("1000", "1030"))
RESERVE = "D1100"
JOBS = {
    "T1": ("Cape", "zip", ("1000",), True, "A1000"),
    "T2": ("Skirt", "hem", ("1000",), True, "B1000"),
    "T3": ("Satchel", "patch", ("1000", "1030", "1100"), False, "C1000"),
    "T4": ("Coat", "zip", ("1030",), True, "A1030"),
    "T5": ("Apron", "hem", ("1030",), False, "B1030"),
    "T6": ("Banner", "patch", ("1030",), False, "C1030"),
}
WAIT = "WAIT"



def options(job, closed):
    _, skill, times, _, _ = JOBS[job]
    return tuple(s for s in SLOTS if s not in closed and s[1:] in times
                 and skill in SKILLS[s[0]]) + (WAIT,)


def valid(plan, closed):
    if len(plan) != len(JOBS):
        return False
    used = [s for s in plan if s != WAIT]
    return (len(set(used)) == len(used) and
            all(s in options(j, closed) for j, s in zip(JOBS, plan)))


def score(plan):
    missed = sum(slot == WAIT and JOBS[j][3] for j, slot in zip(JOBS, plan))
    moved = sum(slot not in (WAIT, JOBS[j][4]) for j, slot in zip(JOBS, plan))
    return (missed, plan.count(WAIT), moved)


def best(closed):
    candidates = itertools.product(*(options(j, closed) for j in JOBS))
    return min((p for p in candidates if valid(p, closed)), key=lambda p:(score(p), p))


def brief():
    return {"fictional": True, "duration_minutes": 30, "standard": SLOTS,
            "reserve": RESERVE, "skills": SKILLS,
            "tickets": {j: dict(zip(("repair", "skill", "starts", "urgent", "booked"), vals))
                        for j, vals in JOBS.items()}}


def regular(closed):
    plan = best(closed)
    if not valid(plan, closed):
        raise ValueError("Invalid regular plan.")
    return {"closed": closed, "tickets": brief()["tickets"], "slots": list(plan)}


def workflow(action):
    """Read only fixed simulation data. Python never allocates the standby shift."""
    if action == "brief":
        return brief()
    closed = json.loads(os.environ["LOBSTER_ARGS_JSON"])["closed"]
    if not isinstance(closed, list) or sorted(set(closed)) != closed:
        raise ValueError("Use distinct closures.")
    if not all(slot in SLOTS for slot in closed):
        raise ValueError("Choose only regular shifts.")
    data = json.load(sys.stdin)
    if action == "plan":
        if data != json.loads(json.dumps(brief())):
            raise ValueError("Roster changed.")
        return regular(closed)
    expected = json.loads(json.dumps(regular(closed)))
    if data != expected:
        raise ValueError("Different closures or invalid plan.")
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("brief", "plan", "check", "recheck"))
    print(json.dumps(workflow(parser.parse_args().action)))
