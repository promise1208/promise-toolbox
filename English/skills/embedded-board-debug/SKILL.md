---
name: embedded-board-debug
description: Use for physical embedded-board debugging and acceptance testing with serial logs, screenshots, touch injection, firmware flashing, software restart, hardware reset or power cycling. Also use when adding missing diagnostic commands to a board project.
---

# Embedded board debugging

Identify the target board, running firmware, interfaces and observable result. For multi-board systems, record which board receives the command and which executes it. Discover ports, baud rate, display orientation, reset wiring and supported commands from the current setup, build configuration and firmware help. Keep verified commands and coordinates in the project's handoff notes. [Porting guide](references/board-porting.md)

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
