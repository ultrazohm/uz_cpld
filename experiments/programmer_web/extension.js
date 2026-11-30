'use strict';
const vscode = require('vscode');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {spawn, execFile} = require('node:child_process');
const execute = require('node:util').promisify(execFile);
const {Jobs} = require('./jobs');

function activate(context) {
  const output = vscode.window.createOutputChannel('UltraZohm programmer preview');
  context.subscriptions.push(output);
  let panel, busy = false, workspace, demo = false, installation;
  const jobs = new Jobs();
  async function discover() {
    const settings = vscode.workspace.getConfiguration('uzCpldPreview');
    const python = settings.get('pythonPath') || (process.platform === 'win32' ? 'python' : 'python3');
    const {stdout} = await execute(python, ['-m', 'cpld_toolchain.user', 'programmer_web', '--describe'],
      {cwd: settings.get('sourceDirectory') || require('node:os').tmpdir(), windowsHide: true});
    const info = JSON.parse(stdout);
    if (info.host_protocol !== 1 || info.worker_protocol !== 1) throw new Error('Unsupported programmer host/worker protocol. Update the application or extension.');
    return info;
  }
  function requireLocal() {
    if (!vscode.workspace.isTrusted || vscode.env.remoteName) throw new Error('Use a trusted local VS Code window.');
  }
  const config = () => ({workspace, demo, busy, platform: process.platform, host: 'vscode', active_job: jobs.active, latest_job: jobs.latest});
  const choose = async folder => {
    const result = await vscode.window.showOpenDialog({canSelectFiles: !folder, canSelectFolders: folder,
      canSelectMany: false, defaultUri: vscode.Uri.file(workspace || require('node:os').homedir()),
      ...(folder ? {} : {filters: {'Firmware ZIP': ['zip']}})});
    if (result?.[0]?.scheme !== 'file') return null;
    return result[0].fsPath;
  };

  async function run(request, job) {
    busy = true;
    request = {...request, workspace};
    output.appendLine(`\n${demo ? '[DEMO] ' : ''}${request.action} · ${workspace}`);
    try {
      await vscode.window.withProgress({location: vscode.ProgressLocation.Window,
        title: `CPLD: ${request.action}`, cancellable: false}, () => new Promise((resolve, reject) => {
        const command = demo ? installation.demo_worker_command : installation.worker_command;
        const child = spawn(command[0], command.slice(1),
          {cwd: installation.command_cwd, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe']});
        const operationId = crypto.randomUUID();
        let buffer = '', result, protocolError;
        child.stdout.setEncoding('utf8');
        child.stderr.setEncoding('utf8');
        child.stdout.on('data', chunk => {
          buffer += chunk;
          if (buffer.length > 1024 * 1024) { protocolError = 'Worker message exceeds size limit'; buffer = ''; }
          let end;
          while ((end = buffer.indexOf('\n')) >= 0) {
            const line = buffer.slice(0, end); buffer = buffer.slice(end + 1);
            try {
              const message = JSON.parse(line);
              if (message.version !== 1 || message.id !== operationId || result) throw new Error('Invalid worker protocol');
              if (message.type === 'result' && typeof message.ok === 'boolean') result = message;
              else if (message.type === 'event') {
                if (message.event.text) output.append(message.event.text);
                jobs.event(job, message.event);
              }
              else throw new Error('Invalid worker message');
            } catch (error) { protocolError = error.message; }
          }
        });
        child.stderr.on('data', text => {
          output.append(text); jobs.event(job, {phase: 'log', text});
        });
        child.on('error', reject);
        child.stdin.on('error', error => { protocolError = error.message; });
        child.on('close', code => {
          if (protocolError || buffer.trim() || (result?.ok && code !== 0)) return reject(new Error('Worker outcome unknown: ' + (protocolError || 'inconsistent termination')));
          if (!result) return reject(new Error(`Worker exited (${code}). See the UltraZohm output channel.`));
          jobs.finish(job, result);
          if (!panel && request.action !== 'load') {
            const notify = result.ok ? vscode.window.showInformationMessage : vscode.window.showErrorMessage;
            notify(`CPLD ${request.action}: ${result.result?.message || result.message || 'complete'}`);
          }
          resolve();
        });
        child.stdin.end(JSON.stringify({version: 1, id: operationId, request}));
      }));
    } catch (error) {
      jobs.finish(job, {ok: false, message: error.message});
      output.appendLine(error.message);
    } finally { busy = false; }
  }

  async function open(useDemo) {
    if (panel) { panel.reveal(); return; }
    requireLocal();
    if (busy && demo !== useDemo) throw new Error('Wait for the active operation before switching demo mode.');
    if (!installation) installation = await discover();
    if (panel) { panel.reveal(); return; }
    if (demo !== useDemo) jobs.clear();
    demo = useDemo;
    workspace ||= installation.workspace;
    panel = vscode.window.createWebviewPanel('uzCpldPreview', 'CPLD Programmer', vscode.ViewColumn.Active,
      {enableScripts: true, retainContextWhenHidden: true,
       localResourceRoots: [vscode.Uri.file(installation.asset_root)]});
    const nonce = crypto.randomBytes(24).toString('hex');
    const attribute = value => value.replaceAll('&', '&amp;').replaceAll('\"', '&quot;').replaceAll('<', '&lt;');
    const asset = name => panel.webview.asWebviewUri(vscode.Uri.file(path.join(installation.asset_root, name))).toString();
    panel.webview.html = fs.readFileSync(path.join(installation.asset_root, installation.entry), 'utf8')
      .replaceAll('__STYLE__', attribute(asset('style.css'))).replaceAll('__SCRIPT__', attribute(asset('app.js')))
      .replaceAll('__NONCE__', nonce)
      .replaceAll('__CSP__', attribute(`default-src 'none'; style-src ${panel.webview.cspSource}; script-src 'nonce-${nonce}';`))
      .replaceAll('__TOKEN__', '');
    const owner = panel;
    let disposed = false;
    const reply = message => { if (!disposed) owner.webview.postMessage(message); };
    owner.onDidDispose(() => { disposed = true; if (panel === owner) panel = undefined; });
    owner.webview.onDidReceiveMessage(async message => {
      const {id, type} = message;
      try {
        requireLocal();
        if (type === 'init') return reply({type: 'response', id, ok: true, result: config()});
        if (type === 'logs') { output.show(); return reply({type: 'response', id, ok: true, result: {}}); }
        if (type === 'pick') {
          if (busy) throw new Error('Wait for the active operation to finish.');
          const selected = await choose(message.kind === 'workspace');
          if (disposed) return;
          if (busy) throw new Error('Wait for the active operation to finish.');
          if (selected && message.kind === 'workspace') { workspace = selected; jobs.clear(); }
          return reply({type: 'response', id, ok: true, result: {path: selected}});
        }
        if (type === 'job') return reply({type: 'response', id, ok: true, result: jobs.snapshot(message.job, message.cursor)});
        if (type === 'start') {
          if (busy) throw new Error('Another programmer operation is still running.');
          const job = jobs.start(message.request);
          void run(message.request, job);
          return reply({type: 'response', id, ok: true, result: {id: job}});
        }
        throw new Error('Unknown host request.');
      } catch (error) { reply({type: 'response', id, ok: false, message: error.message}); }
    });
  }
  context.subscriptions.push(
    vscode.commands.registerCommand('uzCpldPreview.open', () => open(false).catch(error => vscode.window.showErrorMessage(error.message))),
    vscode.commands.registerCommand('uzCpldPreview.demo', () => open(true).catch(error => vscode.window.showErrorMessage(error.message))),
    vscode.commands.registerCommand('uzCpldPreview.standalone', async () => {
      try {
        requireLocal();
        if (busy) throw new Error('Wait for the active operation to finish.');
        const info = await discover();
        const terminal = vscode.window.createTerminal({name: 'CPLD Programmer',
          shellPath: info.application_command[0], shellArgs: [...info.application_command.slice(1), 'programmer_gui'],
          cwd: info.command_cwd});
        terminal.show();
      } catch (error) { vscode.window.showErrorMessage(error.message); }
    }));
}
module.exports = {activate};
