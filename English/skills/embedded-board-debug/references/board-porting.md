# Add diagnostic support to a board

List the operations needed for the test. For each, check the running firmware's help, build options and board wiring. Record the command, arguments, success signal and any missing capability. If the SDK contains an example, check that the target enables it and links its command registration.

## Screenshot export

Locate the display refresh completion signal and driver readback interface. With double buffering, read the displayed buffer. For partial updates, consider the UI framework's snapshot API and record which surfaces it captures. Respect pixel format, stride, resolution and rotation. Convert and write one row at a time if RAM is limited. Register the export in the existing diagnostic console and report the actual path, dimensions, byte count and error status. Capture two visibly different pages and decode both on the host to check freshness and orientation.

## Touch injection

Locate the point where the touch driver submits samples to the UI. Reuse its input queue and deliver press and release on the thread or callback required by the framework. Document whether the command accepts logical or panel coordinates and apply the normal coordinate transform exactly once. Accept coordinates, repetition count and interval through the project's console. Check bounds and queue capacity, cap repetitions and report how many gestures actually completed. Release any held contact when cancelled, when the page changes or when physical input takes over. Verify navigation, then a reversible value change and its downstream response, before checking repeated taps and boundary coordinates.

## Flash and reset integration

- On the host, reuse the project's image packager and the vendor flasher or probe. Configure the image path, target identity, partitions, download-mode entry and terminal success signal. Verify the installed version in the boot log.
- For software restart, expose the supported OS or board-support restart API in the diagnostic build. Follow the project's persistence and peripheral shutdown requirements. Capture the reset reason and application-ready signal.
- For hardware reset, identify the target reset pin, polarity, pulse width and affected chips. Use a wired probe, programmer or controlled reset line. Document the manual reset button if needed. A full power-cycle test requires control of the relevant supplies or an operator at the board.

Use the project's command registration, logging, error conventions and build switches. Check that the diagnostic build lists and executes each new command and that the regular configuration still builds. Save the verified syntax, parameter units, supported firmware version and a successful example in the project handoff.
