# Repair Bench

[Watch the 37-second demo](https://fengjia666.github.io/repair-bench-openclaw-2026/) · [Read the CLI checks](checks.json)

A fictional costume clinic has six tickets. When A misses the 10:00 shift, the cape moves to B, the skirt moves to C and the satchel waits. Three rush repairs still fit. A coordinator can release an extra patching appointment and bring the total to six.

## Reproduce the demo

Use a fresh, disposable checkout. The following commands were tested on Apple silicon macOS with Node 24.24.0, npm and Python 3.14. Use the project root for every command. The local launcher starts the installed OpenClaw CLI with an empty environment apart from its dedicated home, binary paths and runtime settings. It loads this plugin from the checkout. Each command starts a separate process. No API key, chat channel, external model or paid service is involved.

Review the code before running it. Installation downloads the packages. Use a private test environment with outbound networking disabled after installation. The launcher isolates configuration, but does not itself provide OS-level sandboxing. On the test machine the CLI ran inside an additional macOS sandbox that denied IP networking. Use only fictional data.

Install the tested Apple silicon dependency set and start a case.

```sh
npm install --ignore-scripts --omit=optional --no-audit --no-fund --no-save openclaw@2026.12.14 @clawdbot/lobster@2026.10.1 @openclaw/fs-safe-darwin-arm64@0.28.2 @openclaw/proc-safe-darwin-arm64@0.7.0
sh clinic compare matinee A1000
```

OpenClaw finalizes its own package setup on first launch. Use a fresh case label for each new run. The line beginning with **Case matinee** shows a 12-character revision label. Copy it from your own output in place of REVISION.

```sh
sh clinic approve matinee REVISION
sh clinic status matinee
sh clinic approve matinee REVISION
```

Expect a five-ticket plan first, then six tickets after approval, then a refused duplicate with a nonzero exit. The six positions in the card correspond to T1 through T6. A1000 means bench A at 10:00. Each job takes 30 minutes. D1100 is the only standby appointment and can handle a patch. It cannot replace a zipper specialist or do a hem.

## Change a decision

- Replace approve with decline to keep the original five-ticket plan. A decline consumes the decision.
- Use `sh clinic revise matinee A1000 B1000` to replace the complete set of absences. Use `clear` when every volunteer returns. A new revision invalidates prior approvals even when the absences are identical.
- To test the crash boundary, start a fresh case and append `--pause` to its approval command. When the saved-approval line appears, stop only that test process before pressing Enter. Start `sh clinic resume CASE REVISION`. If the case is unchanged and less than 30 minutes old, the pending approval can finish. A later revision will reject the stale request.
- Try `sh clinic compare later A1030`. Standby cannot replace this appointment. The workflow ends without asking for approval.

## Why the second absence costs a rush repair

Close both A1000 and B1000. Here are the six tickets in card order from commands 9 and 13 of [the run record](checks.json). Each appointment lasts 30 minutes. Waiting is allowed. Every occupied slot has one ticket at most.

| Ticket | Required skill | Allowed start | Rush | Regular | After approval |
| --- | --- | --- | --- | --- | --- |
| T1 Cape | zipper | 10:00 | yes | WAIT | WAIT |
| T2 Skirt | hem | 10:00 | yes | C1000 | C1000 |
| T3 Satchel | patch | 10:00, 10:30, 11:00 | no | WAIT | D1100 |
| T4 Coat | zipper | 10:30 | yes | A1030 | A1030 |
| T5 Apron | hem | 10:30 | no | B1030 | B1030 |
| T6 Banner | patch | 10:30 | no | C1030 | C1030 |

T1 can start only at 10:00 and needs a zipper specialist. A and B are both absent then. C can hem and patch. D can only patch and starts an hour too late. That leaves **no eligible slot for T1**. T2 and T4 both fit, proving that two rush jobs is the maximum. Approval saves T3, a regular ticket. It takes the schedule from four repairs to five with the same two rush jobs.

The independent [counter](replay.py) reads only the published roster. It lists every skill- and time-compatible choice per ticket, including WAIT, then rejects cards that double-book a slot. With standby available, the count includes plans that leave D idle. No card in either search completes three rush jobs.

| D1100 | Combinations | Feasible | 0 rush | 1 rush | 2 rush | 3 rush | Best (rush, total) | Cards attaining both maxima |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Closed | 216 | 86 | 25 | 44 | 17 | 0 | (2, 4) | 6 |
| Available | 270 | 122 | 33 | 62 | 27 | 0 | (2, 5) | 2 |

The first count is 1 × 2 × 4 × 3 × 3 × 3. Only T3 gains a fifth option when D becomes available. To reproduce the table with Python alone, run `python3 -IB replay.py --counts`.

## Replay all 21 commands

After installation, run this from the disposable checkout on macOS.

```sh
python3 -IB replay.py
```

The script first prints both counts. It then invokes the installed OpenClaw command 21 times through `sh clinic`, using fresh fictional case names. It compares every command, exit code, displayed card and refusal message to [checks.json](checks.json), allowing for new case names and revision labels. Each rejection prints its reason. Steps 3 and 8 deliberately send SIGKILL **only to the test process group created by that step**, immediately after OpenClaw saves approval and before recovery starts. Step 4 resumes the unchanged case. Step 9 changes the absences. Steps 10 and 11 reject the previous revision and step 12 rejects a resume without fresh approval. Step 13 accepts the new decision.

Verify the main plugin with `shasum -a 256 repairbench/index.mjs`. The plugin should match the following SHA-256 hash.

```text
57b7afe2ac6ff12636087c831cc191cfb98147af67b86351011a2d3bcfd1d0b8
```

## Where the work happens

The [OpenClaw CLI plugin](repairbench/index.mjs) records each case in the plugin's V2 keyed store. A full SHA-256 binds the public case name, run UUID, creation time, version, absences, ticket data and assignment. The first 12 hexadecimal characters identify the revision on screen. Updates use observe and compareAndApply. Only the claimed, rechecked revision can acquire D1100.

The [Lobster workflow](repairbench/shift.lobster) runs the regular-hours planner, checks the card, holds the approval checkpoint and checks the card again when resumed. Lobster receives the output of each preceding step through standard input. A versioned copy in the profile keeps the workflow available after OpenClaw removes its temporary plugin directory.

The [Python solver](repairbench/bench.py) ranks regular plans by rush jobs missed, repairs waiting, then moves. It can never assign D1100. For this roster only the satchel qualifies for the extra slot. Check every closure set against an exhaustive search over either six or seven slots.

```sh
(cd repairbench && python3 -B -m unittest -v)
```

The video shows a different run, with the same code and a fresh revision. Its live board displays ticket changes from CLI output, with captions. It omits runtime diagnostics. On the test Mac, OpenClaw logged a nonfatal startup warning about plugin capture cleanup during SQLite maintenance. Cross-process reads and updates still passed.

## Limits and credits

One trusted local operator supplies absences and decisions. The revision is a public label. It does not authenticate a person. The workflow has no live roster feed. When absences change, the operator must use `revise` to record the new schedule and invalidate the previous approval. No real booking is affected. The tested crash point is after saving approval and before claiming the release. A crash after the claim can leave the case locked. Use a new case and obtain a fresh decision. Keep the private session directory out of all releases. It contains local checkpoint data.

This entry was built for the December 2026 challenge. It uses [OpenClaw](https://github.com/openclaw/openclaw) 2026.12.14 and the embedded [Lobster](https://github.com/openclaw/lobster) core package 2026.10.1. OpenAI Codex assisted with design, implementation, testing, demo and writing. Anthropic Claude reviewed failure cases. No earlier contest submission was reused.
