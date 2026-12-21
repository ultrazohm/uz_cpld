'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../../..');
const {Jobs} = require('../jobs');

test('job ownership and replay do not depend on a panel', () => {
  const jobs = new Jobs();
  const id = jobs.start({action: 'execute'});
  assert.throws(() => jobs.start({action: 'scan'}), /running/);
  assert.throws(() => jobs.clear(), /active/);
  jobs.event(id, {text: 'programming'});
  assert.equal(jobs.snapshot(id, 0).events.length, 1);
  jobs.finish(id, {ok: true, result: {message: 'verified'}});
  assert.equal(jobs.snapshot(id, 1).result.result.message, 'verified');
  const load = jobs.start({action: 'load'});
  jobs.finish(load, {ok: true});
  assert.equal(jobs.latest, id);
});

test('testing extension discovers package and reconnects after disposing panel', async () => {
  const commands = new Map(), panels = [], errors = [];
  const vscode = {
    env: {}, Uri: {file: value => ({fsPath: value, toString: () => value})},
    ViewColumn: {Active: 1}, ProgressLocation: {Window: 1},
    workspace: {isTrusted: true, getConfiguration: () => ({get: key =>
      ({pythonPath: process.env.PYTHON || 'python3', sourceDirectory: root})[key]})},
    commands: {registerCommand: (name, callback) => commands.set(name, callback)},
    window: {
      createOutputChannel: () => ({append() {}, appendLine() {}, show() {}}),
      showErrorMessage: message => errors.push(message), showInformationMessage() {},
      withProgress: (_, callback) => callback(),
      createWebviewPanel: () => {
        const panel = {messages: [], reveal() {}, onDidDispose(callback) {this.dispose = callback;},
          webview: {cspSource: 'test:', asWebviewUri: uri => uri,
            postMessage: message => panel.messages.push(message),
            onDidReceiveMessage: callback => {panel.receive = callback;}}};
        panels.push(panel); return panel;
      }
    }
  };
  const module = {exports: {}};
  vm.runInNewContext(fs.readFileSync(path.join(root, 'experiments/programmer_web/extension.js'), 'utf8'),
    {module, process, require: name => name === 'vscode' ? vscode : name === './jobs' ? {Jobs} : require(name)});
  module.exports.activate({subscriptions: []});
  await commands.get('uzCpldPreview.demo')();
  assert.equal(panels.length, 1, errors.join('\n'));
  const first = panels[0];
  assert.match(first.webview.html, /programmer_web/);
  assert.doesNotMatch(first.webview.html, /__SCRIPT__/);
  await first.receive({type: 'start', id: 1, request: {action: 'execute'}});
  const job = first.messages.at(-1).result.id;
  first.dispose();
  await commands.get('uzCpldPreview.demo')();
  const second = panels[1];
  await second.receive({type: 'init', id: 2});
  assert.equal(second.messages.at(-1).result.active_job, job);
  let snapshot;
  for (let i = 0; i < 100; i++) {
    await second.receive({type: 'job', id: 3, job, cursor: 0});
    snapshot = second.messages.at(-1).result;
    if (snapshot.done) break;
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  assert.equal(snapshot.done, true);
  assert.equal(snapshot.result.ok, true);
  assert.equal(snapshot.action, 'execute');
  assert.deepEqual(errors, []);
  second.dispose();
  await commands.get('uzCpldPreview.demo')();
  await panels[2].receive({type: 'init', id: 4});
  assert.equal(panels[2].messages.at(-1).result.latest_job, job);
});
