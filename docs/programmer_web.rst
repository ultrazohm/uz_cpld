Packaged programmer web interface
=================================

The user application ships the Tk GUI, browser GUI, web assets, and programmer
worker together. The browser GUI remains experimental. No Qt, pywebview, Node,
or frontend build tool is required by the Python package. VS Code renders the
same assets in its own webview; the extension does not start the browser server.

Usage
-----

The existing ``ultrazohm-cpld-user programmer_gui`` command still opens Tk.
Open the browser interface with::

   ultrazohm-cpld-user programmer_web

Use ``programmer_web --demo`` for simulated operations without USB access or
workspace changes. ``--no-open`` prints the local URL without opening a browser.
``--port`` optionally selects a port; the default is an available loopback port.
Select an explicit workspace with the existing global option::

   ultrazohm-cpld-user --workspace /path/to/workspace programmer_web

Both GUIs default to the same persistent user-data workspace. They share saved
firmware selections, assignments and logs. Unsaved form edits are local to the
view. Closing a browser tab does not stop a running operation; reopening its URL
reconnects while the Python host is alive. There is no cancellation button or
automatic retry for programming. Terminating the host or shutting down the OS can
interrupt work. There is no detached service.

``--desktop`` retains the experimental pywebview wrapper, which requires optional
external dependencies. Those dependencies are not installed by this package.

Integration into the UltraZohm extension
----------------------------------------

All production extension changes belong in ``ultrazohm_sw``. This repository
provides the package interface and a testing extension in
``experiments/programmer_web``. The intended production actions are **Open
Programmer** (Tk) and **Open Programmer in VS Code** (editor tab).

Resolve the application through the extension's existing private Python/uv
infrastructure, then invoke::

   ultrazohm-cpld-user programmer_web --describe

This writes one JSON object to stdout and exits without opening a GUI, creating
a workspace, starting a server, or contacting hardware. Protocol version 1 has
these fields:

* ``host_protocol``: the webview/extension message contract, currently 1.
* ``worker_protocol``: the stdin/stdout worker contract, currently 1.
* ``application_version``: the version of the installed Python application.
* ``asset_root``: absolute directory containing the bundled frontend.
* ``entry``: HTML entry point relative to that directory (``index.html``).
* ``workspace``: absolute default persistent programmer workspace.
* ``command_cwd``: working directory for the returned command arrays.
* ``application_command``: argument array for the same application's CLI.
* ``worker_command``: argument array for one real programmer operation.
* ``demo_worker_command``: argument array for one simulated operation.
* ``session_lock_command`` (optional): argument array that holds the workspace
  session lock; see *Hardware and session locks*.

Treat commands as argument arrays and spawn them without a shell. Do not append
user text to a command string. Use ``command_cwd`` and the same installation for
all commands. Append ``programmer_gui`` to ``application_command`` for Tk.
Never resolve the latest PyPI version separately for each worker request.

The extension must check the two protocol versions before loading the GUI.
Extension and application release numbers need not match. Package updates ship
the frontend and backend together; the protocol defines compatibility with the
extension. Do not update/remove the active package environment while workers or
webviews use it. Close the panel after operations finish, refresh the package,
and rediscover before opening a new session. The testing extension holds its
installation descriptor for its extension-host session; reload the window when
idle after updating the package.

Loading the view
~~~~~~~~~~~~~~~~

Create a ``WebviewPanel`` with scripts enabled and ``localResourceRoots`` limited
to ``asset_root``. Read ``entry`` as UTF-8 and replace these template markers:

* ``__STYLE__``: ``webview.asWebviewUri`` for ``asset_root/style.css``.
* ``__SCRIPT__``: ``webview.asWebviewUri`` for ``asset_root/app.js``.
* ``__NONCE__``: a newly generated random script nonce.
* ``__CSP__``: ``default-src 'none'; style-src <webview.cspSource>;
  script-src 'nonce-<nonce>';`` (HTML-escape attribute values).
* ``__TOKEN__``: empty in VS Code; only browser hosting needs this token.

The frontend consumes VS Code's theme and font CSS variables, including theme
changes. The extension supplies native file/folder dialogs and an Output channel.
No localhost server, Qt or pywebview is involved. The first integration supports
trusted local Windows/Linux windows. Reject remote SSH, WSL and devcontainer
sessions until local USB ownership and file transfer are explicitly supported.

Webview host protocol, version 1
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Each frontend request has ``type`` and a view-local numeric ``id``. Reply to that
same view with ``{type: "response", id, ok: true, result: ...}`` or
``{type: "response", id, ok: false, message: "..."}``.

* ``init`` returns ``workspace``, ``demo``, ``platform`` (``win32``/``linux``),
  ``host: "vscode"``, ``busy``, ``active_job`` and ``latest_job`` (IDs or null).
* ``pick`` has ``kind: "workspace"`` or ``"firmware"``. Return ``{path: ...}``
  with null for cancellation. Reject changes while busy, including rechecking
  after an asynchronous dialog closes. Changing workspace clears old job history.
* ``start`` has ``request``, the JSON programmer API request. The host overrides
  its workspace with the session workspace, starts one worker, and immediately
  returns ``{id: "host-generated-job-id"}``. Reject overlapping operations.
* ``job`` has ``job`` and ``cursor``. Return ``action``, ``cursor``, ``done``,
  ``events`` since that cursor and ``result`` (terminal worker envelope once done).
  The frontend polls every 250 ms while connected. Retain a bounded event history
  and the terminal result. Do not replace ``latest_job`` on background ``load``.
* ``logs`` reveals the extension Output channel and returns an empty object.

Job IDs and worker request IDs must be independent of view-local request IDs.
Own jobs in the extension, not in the panel's disposal handler. Closing a panel
must neither kill the worker nor stop draining stdout/stderr. A new panel gets
``active_job`` or ``latest_job`` and restores status/readback. Send replies to the
originating panel so a late file-dialog response cannot resolve an unrelated
request in a newly opened view. VS Code itself may be closed; survival across
extension-host termination is not guaranteed or implemented.

Worker protocol and hardware coordination
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Start ``worker_command`` (or the demo command), write one JSON object to stdin,
and close stdin::

   {"version": 1, "id": "unique-operation-id", "request": {"action": "scan", "workspace": "/path"}}

Read newline-delimited JSON from stdout. Events have ``type: "event"`` and
``event``; one terminal message has ``type: "result"``, ``ok`` and ``result`` or
``error``/``message``. Every message has the same version and operation ID. Drain
stderr as diagnostics. Validate IDs, versions, message types and exactly one
terminal result. Successful completion also requires exit code zero. Missing or
inconsistent completion is an unknown outcome, never a reason to retry a Flash
write automatically. Continue draining and hold the operation reservation until
the child exits even if a protocol or pipe error is detected.

The API owns selection validation, preparation, execution, probe locking and
verification. The frontend uses ``prepare`` followed by one user confirmation
and ``execute`` with the returned plan ID/checksum.

Hardware and session locks
~~~~~~~~~~~~~~~~~~~~~~~~~~

Locks are OS file locks (``flock`` on Linux, ``LockFileEx`` on Windows). The OS
releases them when the owning process ends, so a crashed host never leaves a
stale lock. Lock files live in the per-user data directory
(``settings.user_directory('data') / 'locks'``; ``$XDG_DATA_HOME`` or
``~/.local/share/uz_cpld/locks`` on Linux, ``%LOCALAPPDATA%\uz_cpld\locks`` on
Windows, overridable with ``UZ_CPLD_DATA_DIR``). They never use ``TMP``/``TEMP``:
the VS Code extension redirects temporary directories for its child processes,
which would otherwise split the locks between processes started inside and
outside VS Code.

* ``uz-hardware.lock`` (exclusive, one byte): held by the package for each complete
  ``scan``, ``identify``, programming (including verification and readback) and
  driver setup, whichever client started it (CLI, Tk, browser, worker). The lock is
  reentrant inside one process. Other UltraZohm tools, such as the extension's
  Flash UZ and Debug, take the same file to exclude CPLD operations. The path is a
  cross-repository contract: change it only together with the extension. Hosts
  must **not** hold this lock around a worker: the worker takes it itself.
* ``<workspace>/.programmer-session.lock``: one interactive programmer per
  workspace. The Tk GUI and the browser server hold it for their lifetime
  (demo sessions excepted). A host that cannot take OS locks starts
  ``session_lock_command`` (from ``--describe``, optional in protocol 1) with
  ``--session WORKSPACE`` appended, reads one JSON line (``{"locked": true}`` or
  ``{"locked": false, "message": ...}`` with exit code 3), keeps the process
  running while its view is open, and closes its stdin to release the lock.

The extension additionally keeps its in-window reservations: tab hardware jobs
are blocked while Debug/Flash is active and vice versa. An idle panel, firmware
selection, loading, downloading or plan preparation does not reserve hardware.

Host request filtering
~~~~~~~~~~~~~~~~~~~~~~

The frontend is installed from PyPI and is untrusted by the host. A production
host forwards only known request types and actions, always sets ``workspace``
itself, rejects ``program`` (it skips the reviewed plan) and ``drivers`` (driver
setup needs an interactive terminal for elevation), and forwards ``execute`` only
with a ``plan_id``/``review_sha256`` returned by ``prepare`` in the same session,
after its own native confirmation.

Versioning
~~~~~~~~~~

The extension accepts ``ultrazohm-cpld-user>=0.6.0.dev0,<1``. Raise the **major**
version for any incompatible change to the CLI commands used by the extension
(``doctor``, ``programmer_gui [--check]``, ``setup_drivers``,
``programmer_web --describe``), the ``--describe`` fields, the host protocol, the
worker protocol or the lock contract above. Compatible additions (new optional
``--describe`` fields, new actions) keep the major version.

Validation
----------

CI exercises discovery from a staged package, demo and real non-hardware worker
requests, browser transport protections, and testing-extension tab lifecycle on
Linux and Windows. Installed-wheel and frozen-executable smoke checks verify
asset inclusion and demo worker startup outside the checkout. Browser tests cover
layout, theme variables and closing/reopening during an operation. These checks
do not replace real USB programming or native VS Code acceptance tests.
