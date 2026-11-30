"use strict";
const {randomUUID} = require('node:crypto');

// Owned by the extension, never by a disposable webview panel.
class Jobs {
  constructor() { this.clear(); }
  clear() {
    if (this.active) throw new Error('Wait for the active operation to finish.');
    this.items = new Map(); this.active = null; this.latest = null;
  }
  start(request) {
    if (!request || typeof request.action !== 'string') throw new Error('Supply an operation request.');
    if (this.active) throw new Error('Another programmer operation is still running.');
    const id = randomUUID();
    while (this.items.size >= 20) this.items.delete([...this.items.keys()].find(key => key !== this.latest));
    this.items.set(id, {action: request.action, events: [], cursor: 0, done: false});
    this.active = id;
    if (request.action !== 'load') this.latest = id;
    return id;
  }
  event(id, event) {
    const job = this.items.get(id);
    job.events.push([++job.cursor, event]);
    if (job.events.length > 2000) job.events.shift();
  }
  finish(id, result) {
    Object.assign(this.items.get(id), {done: true, result});
    this.active = null;
  }
  snapshot(id, cursor = 0) {
    const job = this.items.get(id);
    if (!job) throw new Error('Unknown operation.');
    return {...job, events: job.events.filter(([n]) => n > cursor).map(([, event]) => event)};
  }
}
module.exports = {Jobs};
