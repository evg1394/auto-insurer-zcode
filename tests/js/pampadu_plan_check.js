// Loads the REAL adapter files and prints the plan built from a sample CRM snapshot.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = path.join(__dirname, '../../extension/adapters');
const sandbox = { console, Event: class {}, HTMLInputElement: {}, HTMLTextAreaElement: {} };
sandbox.self = sandbox;
vm.createContext(sandbox);
for (const file of ['registry.js', 'pampadu.js']) vm.runInContext(fs.readFileSync(path.join(root, file), 'utf8'), sandbox);
const person = (id, last, gender) => ({
  client_id: id, client_type: 'individual',
  name: { last_name: last, first_name: 'Иван', middle_name: 'Петрович', birth_date: '1990-05-17', gender },
  identity: { passport_series: '4512', passport_number: '345678', passport_issue_date: '2015-06-01' },
  contacts: [{ type: 'phone', value: '+7 (912) 345-67-89' }, { type: 'email', value: 'a@b.ru' }],
  addresses: [{ full_address: 'г Москва, ул Ленина, д 5', is_current: true }],
  driver_licenses: [{ is_current: true, series: '99 09', number: '123456', issue_date: '2018-01-10',
    categories: [{ category: 'B', experience_start_date: '2012-03-04' }] }],
});
const holder = person('c1', 'Иванов', 'M');
const wife = person('c2', 'Иванова', 'F');
const snapshot = {
  request: { start_date: '2026-12-01', product_data_json: { usage_purpose: 'personal', driver_admission: 'limited' } },
  primary_client: holder,
  participants: [
    { role: 'policyholder', client: holder }, { role: 'owner', client: holder },
    { role: 'driver', client: holder }, { role: 'driver', client: wife },
  ],
  insured_objects: [{ vehicle: { make: 'Toyota', model: 'Camry', year: 2018, vin: 'XTA210930Y2765432',
    vehicle_category: 'B', sts_series: '99 99', sts_number: '123456', sts_issue_date: '2019-02-02' } }],
};
const unlimited = JSON.parse(JSON.stringify(snapshot));
unlimited.request.product_data_json.driver_admission = 'unlimited';
const out = {
  plan: sandbox.pampaduBuildPlan(snapshot),
  unlimited: sandbox.pampaduBuildPlan(unlimited),
  adapter: Object.keys(sandbox.ADAPTERS),
  empty: sandbox.pampaduBuildPlan({}),
};
process.stdout.write(JSON.stringify(out));
