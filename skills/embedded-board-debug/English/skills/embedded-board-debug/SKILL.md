---
name: embedded-board-debug
description: Use for staged planning with Plan, persistent debugging and resumption with Goal, firmware fixes, regression checks and physical embedded-board debugging and acceptance testing with serial logs, screenshots, touch injection, firmware flashing, software restart, hardware reset or power cycling. Also use when adding missing diagnostic commands to a board project.
---

# Embedded board debugging

Identify the target board, running firmware, interfaces and observable result. For multi-board systems, record which board receives the command and which executes it. Discover ports, baud rate, display orientation, reset wiring and supported commands from the current setup, build configuration and firmware help. Keep verified commands and coordinates in the project's handoff notes. [Porting guide](references/board-porting.md)

## Plan the work and manage a Goal

For a single request, run only the authorized steps. For diagnosis alone, report findings without modifying firmware. Follow the applicable AGENTS.md rules for task classification and approval.

### Read-only planning

Use native Plan mode when available. If switching is unavailable, disclose the limitation and plan read-only in the current mode. Wait for a mode change if the user requires native Plan. Use existing records to establish the target, build, symptoms and pass criteria. Resolve uncertainties that would change the plan. During planning, keep the plan in chat and leave files and hardware untouched.

Order tasks by dependency. Give each an issue ID, deliverable, reproduction steps, verification commands, expected board behavior, evidence and stop conditions. Flag risks and any proposed edits, flashing, restarts or input injection. Stop here for planning-only requests. Obtain human approval for high-risk work. Reuse approved plans and seek fresh approval only for material changes in scope or risk. Start execution in a mode that permits it.

### Start or resume a Goal

When asked for persistent work or resumption, check the thread with `get_goal`. Call `create_goal` only after required approvals and an explicit request for a Goal or persistent work. Invoking this skill, approving a plan or saying “continue” alone does not authorize creation. Ask about plan approval and Goal authorization together if needed.

Use one Goal covering scope, task IDs, archive location, pass criteria and stop conditions. Set a budget only on explicit request. Check the returned status. Continue a matching active Goal. Leave unrelated unfinished goals intact and ask how to proceed. Avoid recreating completed goals. Respect tool restrictions on resuming paused, blocked or exhausted goals. If Goal tools are missing, explain the lack of automatic continuation and do authorized work this turn unless the user requires native Goal support.

### Verify and repair each issue

Use the archive procedure below before operating hardware. Link each task to its row in `debug-plan.md`. The lead agent coordinates one operator at a time for the board, serial session and media. Keep delegation one level deep, assign exclusive file ownership and redact sensitive data from commands, logs, evidence and handoffs.

1. Capture a baseline with serial output, screenshots or physical observations. If reproduction fails, check preconditions and gaps in the evidence.
2. Diagnose from the evidence. For high-risk work, the lead plans and reviews. The implementation agent demonstrates a failing test, applies the smallest fix and verifies the test passes. Build, flash when needed and confirm the running version.
3. Repeat the original test under the same conditions. Append the build ID, observed result, evidence and next step after each attempt. Use new evidence to guide retries and honor stop conditions. Advance on success and rerun affected checks after later changes.
4. After automatic continuation or context compaction, reconcile the latest instructions, Goal, approved plan, workspace changes, evidence, running build, serial session and last action's outcome. Resume at the first unverified item. Check for completion before repeating a flash, reset or tap.

## Plan and archive the run

Use the project's existing debug archive. Otherwise create `Desktop/Debug Archive/<project>/<date>-<task>/`. Resume an interrupted run in the same folder. Create `debug-plan.md` at its root before operating the board. Record the target, firmware version and stop conditions. Direct serial logs, screenshots, flash output and reports into the run folder. Include the issue ID and timestamp or attempt number in filenames. When moving historical evidence, preserve related files together and verify the inventory and file contents after the move.

| ID | Action | Pass criterion | Status | Observed result and evidence | Next action |
|---|---|---|---|---|---|
| UI-01 (example) | Tap increment once | Displayed value increases by one | ☐ Pending | — | Record the initial value |

Mark a test **In progress** when it starts. After each check, record the actual result and a relative link to the evidence with its log timestamp or visible screen detail. Mark **☑ Complete** when the pass criterion is met. Use **Failed** for an observed failure and **Awaiting retest** after a fix. Append retest evidence alongside the original observation. For **Paused** or **Blocked**, record what will allow testing to resume.

## Capture the serial session

Prefer the project's shared serial interface so the operator can follow the same session. On Windows, reuse the installed shared serial launcher or set up the bundled copy. Set `$serialTool` to its path, then use the target port and baud rate identified for this board. [Shared serial setup and viewer instructions](scripts/shared-serial/README.md)

```powershell
& $serialTool list
& $serialTool status
& $serialTool open $boardPort --baud $boardBaud
& $serialTool read --cursor $cursor --bytes 65536 --json
& $serialTool send $boardCommand --ending cr --generation $generation
```

Reuse a matching open session. Take the starting cursor and generation from the session before acting, then advance the cursor after each read. With another logger, use its equivalent log offset or timestamp. Mark gaps caused by truncation, disconnection or session changes. If an open port is silent, check boot timing, sleep state and the board's wake procedure. Check the preceding outcome before repeating a start, flash or tap sequence.

## Capture the screen and inject touch

1. Capture a settled frame using the firmware screenshot command or framebuffer export. Decode the original and check dimensions, orientation and visible page content. Double buffering can expose an older frame.
2. For an SD capture, give the file a unique name, wait for writing to finish and unmount before switching the card to the host. Copy the original into the run folder. Compare the SD and host SHA-256 hashes and verify the host image decodes. Once verified, promptly delete that capture from the card. Keep the original on the card if copying or verification fails. Save rotated or cropped versions separately.
3. Determine the input origin, range and rotation. Choose a control center from the current layout or a calibrated screenshot. Inject press, hold and release through the normal input path. Calibrate with one reversible action and check the actual value or page change.
4. Set the tap count, interval and stop conditions before repeating taps. Record click events, values before and after, and any downstream commands, replies and state changes. A queue acknowledgment confirms receipt of the request. Verify its effect separately. Stop injection if the page changes, a real touch intervenes or the operator's stop condition occurs.

## Flash and restart

Match the image hash and build manifest to the chip, board, storage medium, boot configuration and intended partitions. Start logging before flashing. Record the terminal status, then verify the new build's startup, version and target behavior. [Windows AIC flashing procedure](references/aic-flash.md)

| Action | How to verify it |
|---|---|
| Software restart | With the board idle and storage writes finished, invoke its supported restart command. Check the reset cause, boot banner or uptime reset, then application readiness. |
| Hardware reset | Identify the board connected to the reset line. Use its supported probe, controller or physical reset button and check that target's boot log. |
| Power cycle | Identify the affected rails and boards. Use a controlled supply or have the operator remove and restore power. Verify each expected boot and link recovery. |

Check the boot medium and mode before resetting. An inserted upgrade card can start another flash. Maintain power and media connections during writes. After a timeout, restore monitoring and determine the terminal state before retrying. Honor operator stop conditions.

## Close the run

Correlate input, display changes, downstream replies and final state from the same run. Record the clock source and sampling interval for timing checks. Verify physical output through a sensor or direct observation when required. Update the plan with the tested firmware, verified results and pending items. Record whether temporary parameter changes, log levels and media ownership have been restored.

## Acceptance and Goal status

Investigate obstacles and continue independent work. When a stop condition occurs, stop the affected operation immediately and record the state. A blocked test alone does not block the Goal. Use `update_goal` to set `paused` only on explicit user request, report the result and stop. Set `blocked` only when the same obstacle persists for at least three consecutive Goal turns and progress requires outside action. Restart the count after resumption.

Check every criterion against the final build. A successful flash, boot or queued tap alone cannot verify the feature. For high-risk tasks run the full regression suite, then obtain a read-only review by an agent using a different model from the implementer. Fix findings, retest and repeat review. For low-risk documentation changes, inspect the diff.

Set the matching active Goal to `complete` with `update_goal` only after all required work passes. Verify the returned status. A finished stage or spent budget alone never establishes completion. Deliver the plan, commands and actual output, evidence links, review results and residual risks. Include final usage from the tool for budgeted goals.
