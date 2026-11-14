// Reads a CRM snapshot (JSON) from stdin and prints the plan the REAL НЭП adapter builds from it.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = path.join(__dirname, '../../extension/adapters');
const sandbox = { console, Event: class {}, HTMLInputElement: {}, HTMLTextAreaElement: {} };
sandbox.self = sandbox;
vm.createContext(sandbox);
for (const file of ['registry.js', 'elpolis.js']) vm.runInContext(fs.readFileSync(path.join(root, file), 'utf8'), sandbox);
const snapshot = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify({ plan: sandbox.elpolisBuildPlan(snapshot), adapters: Object.keys(sandbox.ADAPTERS) }));
