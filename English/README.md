# Embedded Board Debug

Third-party hardware and software — **AIC Programmer** (USB product name) and **AIC Burn Tool V4 (4.0.9)**.

A Codex skill for testing firmware on physical boards. It ties each test to an observable result, such as a changed setting after a tap, a screenshot of the expected page, or a boot log from the new firmware.

## Install

Download or clone this repository. Copy the `skills/embedded-board-debug` folder into your personal Codex skills directory at `~/.agents/skills/`. The installed file should be `~/.agents/skills/embedded-board-debug/SKILL.md`. Open a new Codex session in your firmware project and invoke `$embedded-board-debug`.

## Try it

> Use $embedded-board-debug to verify the increment button on the settings screen. Record the starting value, inject one tap, and check the displayed value and serial response. Save the evidence and update the test plan.

For a new board, provide its build target and the serial or debug interface you use. The skill discovers the commands available in the running firmware. Flashing requires the board's own image, host tool and supported connection. Automated hardware reset requires a connected reset line or probe.

## Plan a repair and resume a run

> Use $embedded-board-debug to investigate why one tap sometimes increments the setting twice. Submit a Plan first. After I approve it, start a Goal to reproduce, fix and retest on the board. Test 20 taps one second apart. Each tap must increment both the displayed value and the downstream reading by exactly one. Stop if the board identity differs.

Invoking the skill or approving a plan alone does not start a Goal. If native Plan mode cannot be selected, the skill explains the limitation and plans read-only. Without Goal tools, work can proceed only in the current turn. For diagnosis alone, ask to leave firmware unchanged.

To resume, give the issue ID or archive path in the original thread. Ask to check the running version and last flash outcome before continuing from the first unverified row in `debug-plan.md`. Keep failed attempts alongside retest evidence. Verify the feature on the final build.

## Share a Windows COM port

The skill includes the serial service, command-line launcher and PowerShell terminal. Codex and the operator can read the same output and send commands through one connection. MobaXterm users can connect to the same session over local Telnet. Install Python 3.11 or later and follow the [shared serial setup and usage guide](skills/embedded-board-debug/scripts/shared-serial/README.md).

## What a session produces

Each run has a Markdown test plan with issue IDs, pass criteria, status and links to evidence. Logs, screenshots and flash records stay together in a project-specific folder. A failed test keeps its original evidence when a later build passes.

- [Run a board session and copy the test plan](skills/embedded-board-debug/SKILL.md)
- [Add missing diagnostic commands to a firmware project](skills/embedded-board-debug/references/board-porting.md)
- [Flash a supported AIC board from an SD card on Windows](skills/embedded-board-debug/references/aic-flash.md)
