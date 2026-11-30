# Programmer web GUI prototype

A testing extension and checkout launchers for the packaged programmer web GUI.
The frontend, demo implementation and browser host now live under
`cpld_toolchain/programmer_web` and ship with `ultrazohm-cpld-user`.
There is no frontend build step or npm dependency.

See [the integration contract](../../docs/programmer_web.rst) for adapting the
UltraZohm extension in `ultrazohm_sw`. This repository does not change that extension.

## Try it without hardware

From the repository root:

```sh
python3 experiments/programmer_web/standalone.py --demo
```

This opens a browser on a loopback URL. Demo mode is explicitly marked in the
UI and simulates **every** operation, including downloads, file saving, driver
setup, and programming. It does not invoke real programmer operations or access hardware.

To print the URL without opening the browser, add `--no-open`.

## VS Code editor tab

Launch an Extension Development Host with the prototype directory:

```sh
code --new-window --extensionDevelopmentPath="$PWD/experiments/programmer_web" "$PWD"
```

In that new window, run **UltraZohm: Open Programmer Demo** from the Command
Palette. For real operations, use **UltraZohm: Open Programmer in VS Code**.
Close the existing programmer tab before switching between demo and real mode.

Set `uzCpldPreview.pythonPath` to the Python executable in your toolchain
environment if the default Python does not have the toolchain dependencies.
For checkout development, also set `uzCpldPreview.sourceDirectory` to this
repository's absolute path. Leave it empty to test an installed package: discovery
runs outside the checkout. Both GUI modes default to the persistent user-data
workspace, which can be changed with **Workspace**. **UltraZohm: Open Programmer**
launches Tk through the same package's CLI. Reload the window when idle after
updating packages; the selected installation is held for the host session.

The UI uses the actual active VS Code theme's CSS variables for backgrounds,
foregrounds, buttons, inputs, dropdowns, borders, links, and focus indicators.
Changing themes updates the existing view without a reload. It also uses VS
Code's font, native file/folder dialogs, editor tab, progress indicator, and
Output channel. It does not override VS Code's theme variables.

This is a local UI extension because the USB probe is local. Remote SSH, WSL and container windows are rejected.

## Standalone desktop window

Use Python with the existing toolchain dependencies and optional `pywebview`:

```sh
python experiments/programmer_web/standalone.py --desktop --demo
```

pywebview also requires a platform webview backend (for example, GTK/WebKit or
Qt on Linux). The browser launcher needs only Python's standard library for
demo mode. Standalone appearance follows the OS light/dark preference; it does
not need a running VS Code instance.

For real use, omit `--demo` and choose a writable workspace:

```sh
python experiments/programmer_web/standalone.py --workspace /path/to/workspace
```

The standalone host listens only on `127.0.0.1`, uses a per-launch API token,
and rejects requests using other Host headers. Browser mode accepts local ZIP
and workspace paths; desktop mode provides native dialogs.

## Implemented workflows

- Load or change workspace; select and validate a ZIP; list/download published
  firmware, with testing releases explicitly selectable.
- Choose a release with S3C and all five D-slot assignments visible together; save assignments.
- Select FOSS/Diamond, serial/cable/probe index; scan and read identities.
- Program S3C or D-slots with one confirmation dialog, matching the Tk layout.
  The API validates the selection internally and executes the confirmed plan
  using its ID and checksum.
- Driver setup on Windows; terminal instructions for Linux USB permissions.
- Live diagnostic output, busy state, readback table, keyboard navigation, and
  responsive layout.

The API owns validation, firmware checks, locks, planning, programming, and
verification. `bridge.py` delegates to the shared `cpld_toolchain.programmer.worker` protocol.
The standalone host uses the shared Python client; VS Code uses a JavaScript
client for the same versioned JSON request, event, and result messages. No web server is needed inside VS Code.

Closing the VS Code panel leaves an active operation running; completion is
reported through VS Code and the Output channel. The standalone server likewise
keeps jobs independent of a browser tab, and waits for an active worker on normal
shutdown. There is deliberately no forced cancellation button for Flash writes.
Surviving editor/process termination is outside this prototype's scope.

## Validation

Transport tests (use the same Python environment as the toolchain):

```sh
python -m unittest discover -s experiments/programmer_web/tests -p 'test_transport.py' -v
```

Browser workflow/theme tests additionally need Playwright and a Chrome/Chromium
executable. Set `CHROME_PATH` if it is not `/usr/bin/google-chrome`:

```sh
python -m pip install playwright
python -m unittest discover -s experiments/programmer_web/tests -p 'test_browser.py' -v
```

These tests use demo mode for all hardware operations. Real USB programming and
platform-specific pywebview dialogs require manual validation on a connected
machine. Existing project test and CI configuration does not include this
experimental directory.

The prototype was also exercised in an actual VS Code Extension Development
Host: demo scan/programming completed, and changing between Default Light
Modern, Default Dark Modern, and Default High Contrast updated the embedded
page without recreating its JavaScript state.

The extension does not bundle a second copy of the UI. It discovers assets and
worker commands with `programmer_web --describe`. Closing and reopening its tab
reconnects to the host-owned operation; it never retries programming.

Run the dependency-free extension lifecycle tests with:

```sh
node --test experiments/programmer_web/tests/test_extension.cjs
```
