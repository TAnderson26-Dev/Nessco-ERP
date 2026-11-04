import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const mockupRoot = path.join(root, 'mockups');
const releaseRoot = path.join(root, 'packages', 'releases');
fs.mkdirSync(mockupRoot, { recursive: true });
fs.mkdirSync(releaseRoot, { recursive: true });
const home = fs.readFileSync(path.join(mockupRoot, 'ERP_Command_Center_Mockup_v2.html'), 'utf8');
const approvedStyles = home.match(/<style>([\s\S]*?)<\/style>/)?.[1];
const approvedHeader = home.match(/<div class="sp-bar">[\s\S]*?<\/header>/)?.[0];
if (!approvedStyles || !approvedHeader) throw new Error('Approved mockup shell not found');

const escape = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[character]);
const homeFile = 'ERP_Command_Center_Mockup_v2.html';
const projectsFile = 'ERP_Projects_Mockup.html';
const procurementFile = 'ERP_Procurement_Mockup.html';
const schema = JSON.parse(fs.readFileSync(path.join(root, 'schema/ERP_Portal_Schema.json'), 'utf8'));
const csvRows = filename => JSON.parse(execFileSync('python', ['-c',
  'import csv,json,sys; source=open(sys.argv[1],newline="",encoding="utf-8-sig"); print(json.dumps(list(csv.DictReader(source))))',
  path.join(root, filename)], { encoding: 'utf8', maxBuffer: 8000000 }));
const filenameFor = slug => `ERP_${slug.replaceAll('-', '_')}_Mockup.html`;
const contract = JSON.parse(execFileSync('python', ['-c',
  'import json,sys; sys.path.insert(0,sys.argv[1]); import build_erp_site_facelift as f; import build_erp_facelift_preview as p; contract=f.contract(); contract.update(p.shipped_contract()); print(json.dumps(contract))',
  path.join(root, 'tools')], { encoding: 'utf8', maxBuffer: 8000000 }));
const reviewFilename = `ERP_Mockup_Review_v${contract.version}.zip`;
if (fs.existsSync(path.join(releaseRoot, reviewFilename))) throw new Error('Refusing to overwrite released review bundle: ' + reviewFilename);
const pageByName = new Map(contract.pages.map(page => [page.name, page]));
const mockupFor = name => name === contract.pages[0].name ? homeFile : filenameFor(name.replace(/^ERP-/, '').replace(/\.aspx$/, ''));
const icon = name => {
  if (!contract.icons[name]) throw new Error('No Quick Links icon for ' + name);
  return `<svg class="icon"><use href="#i-${escape(contract.icons[name])}"/></svg>`;
};
for (const name of Object.values(contract.icons)) {
  if (!home.includes(`<symbol id="i-${name}"`)) throw new Error('Landing mockup is missing icon symbol ' + name);
}
// The hand-authored landing page must keep the package navigation and directory.
for (const item of contract.navigation) {
  const link = `<a href="${mockupFor(item.page)}">${escape(item.title)}</a>`;
  if (!home.includes(link)) throw new Error('Landing navigation does not match package: ' + item.title);
}
for (const page of contract.pages.slice(1)) {
  const link = `<a href="${mockupFor(page.name)}">${icon(page.name)}${escape(page.title)}</a>`;
  if (!home.includes(link)) throw new Error('Landing workspace directory does not match package: ' + page.title);
}
const directorySections = ['All ERP workspaces', 'Project document libraries'].map(label => {
  const match = home.match(new RegExp(`<section class="sp-section emphasis-[0-3]" aria-label="${label}">[\\s\\S]*?</section>`));
  if (!match) throw new Error('Landing section not found: ' + label);
  return match[0];
}).join('\n');

const projects = [
  { key: '625003', name: 'Kaskida', status: 'Active', sync: 'October 15, 2026, 8:27 AM',
    source: 'https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/600000%20Projects/625003%20-%20Seatrium%20%28SG%29%20PTE%20Ltd%20-%20%20BP%20Kaskida' },
  { key: '625004', name: 'CCL MIDSCALE Trains 8-9 EPC', status: 'Active', sync: 'October 15, 2026, 1:51 AM' },
  { key: '622004', name: 'CCLNG STAGE 3 Trains 1-7', status: 'Complete', sync: 'October 14, 2026, 12:54 PM' },
  { key: '626006', name: 'Make Ready', status: 'Active', sync: 'October 12, 2026, 3:39 AM' },
  { key: '626003', name: 'Shell Sparta TLQ', status: 'Not recorded', sync: 'October 15, 2026, 8:26 AM' },
];
const lines = [
  { key: '5307124', description: 'VX IT std. RAL 7035 WHD 800x2000x800', unit: 'Ea', price: '1,537.2386', total: '12,297.91' },
  { key: '5051096', description: 'VX SINGLE DOOR 2000H0800W', unit: 'Ea', price: '439.4346', total: '3,515.48' },
  { key: '8618320', description: 'VX HINGE DOOR 130 DEGREES', unit: 'pack of 4', price: '64.3756', total: '515.00' },
  { key: '8618110', description: 'VX LOCKING COMPONENTS', unit: 'pack of 4', price: '44.0081', total: '352.06' },
];
const workspaceSpecs = [
  ['Receiving','Receiving & Logistics','ERP PO Lines','delivery','Compare purchasing evidence with confirmed physical receipts.',['ProjectNumber','PoNumber','PartNumber','QtyOrdered','QtyReceived','DueDate'],['receipt','shipment']],
  ['Requisitions','Requisitions & Material Demand','ERP Requisitions','project','Review requested materials and services, with demand evidence kept separate from purchasing.',['Title','Project','Requester','LastSourceSync'],['requisition','approvals']],
  ['Engineering','Engineering','ERP Engineering','project','Control design revisions, review dates and technical dispositions.',['ProjectNumber','DocumentNumber','Revision','Discipline','ReviewDueAt','ApprovalState'],['engineering','change']],
  ['Commercial','Commercial','ERP Commercial','management','Review commercial references, counterparty evidence and proposed changes.',['ProjectNumber','ReferenceNumber','RecordType','CounterpartyReference','Amount','Currency'],['change','report']],
  ['Documents','Document Control','ERP Source Documents','project','Find source evidence and inspect classification and review state.',['ProjectNumber','DocumentFamily','FunctionalArea','ReviewState','SourceVersion'],['engineering','support']],
  ['Logistics','Logistics','ERP Shipments','delivery','Track the shipment register from planned dispatch through delivery evidence.',['ProjectNumber','ShipmentNumber','Carrier','TrackingNumber','ExpectedAt','DeliveredAt'],['shipment','receipt']],
  ['Delivery','Project Delivery','ERP Project Tasks','delivery','Review build stages and exit evidence without inferring progress from stage names.',['ProjectNumber','TaskNumber','Stage','PlannedStart','PlannedEnd','ExitEvidence'],['fat','risk']],
  ['Calendar','Operations Calendar','ERP Calendar','people','Coordinate project meetings, training, inspections and expected receiving dates.',['ProjectNumber','EventType','StartsAt','EndsAt','TimeZoneId','DateConfidence'],['meeting','fat']],
  ['Service','Service & Support','ERP Service Tickets','people','Follow regional service requests and accountable resolution teams.',['TicketNumber','Region','Priority','AssignedTeam','OpenedAt','Resolution'],['support','meeting']],
  ['Readiness','Integration Readiness','ERP Portal Modules','operations','Distinguish prepared destinations, built processors and accepted live behavior.',['Workspace','ConnectionState','Destination','ReadinessGate'],['support','report']],
  ['Health','Automation Health','ERP PDF Queue','operations','Inspect PDF job outcomes; broader Processing Queue metrics remain separate.',['Title','ProjectNumber','SourceName','JobState','ResultMessage'],['support','report']],
  ['Exceptions','Data Quality','ERP Import Exceptions','operations','Separate information, warnings and genuine processing failures before acting.',['ProjectNumber','Severity','ExceptionCode','Message'],['support','risk']],
  ['Housekeeping','Housekeeping Control','ERP Portal Maintenance','operations','Review eligible retired metrics without touching source documents or business records.',['SnapshotKey','ProposedAction','Decision','ExecutionState','Reason'],['approvals','support']],
  ['Bids','Bids','ERP Bids','management','Review proposal identity, response dates and customer references.',['ProjectNumber','BidNumber','CustomerReference','BidType','DueAt','Currency'],['change','meeting']],
  ['Invoices','Invoices','ERP Invoices','management','Keep document registration, checked extraction and financial authority distinct.',['ProjectNumber','InvoiceNumber','PartyReference','GrossAmount','Currency','ApprovalState'],['approvals','report']],
  ['Work-Orders','Work Orders','ERP Work Orders','delivery','Plan accountable work against equipment and retain completion evidence.',['ProjectNumber','WorkOrderNumber','EquipmentReference','AssignedTeam','PlannedEnd','ExitEvidence'],['fat','change']],
  ['Receipts','Receipts','ERP Receipts','delivery','Inspect receipt references, PO line identity and condition evidence.',['ProjectNumber','ReceiptNumber','PoNumber','PartNumber','Quantity','ReceivedAt'],['receipt','support']],
  ['Document-Register','Document Register','ERP Document Register','project','Track document identity and revision independently from its source-file index.',['ProjectNumber','DocumentNumber','Revision','DocumentFamily','ApprovalState'],['engineering','support']],
  ['Project-Risks','Project Risks','ERP Project Risks','management','Review risks, mitigation owners and the next required review.',['ProjectNumber','RiskNumber','Category','Likelihood','Impact','ReviewAt'],['risk','approvals']],
  ['Financial-Transactions','Financial Transactions','ERP Financial Transactions','restricted','Review finance-authorized transactions only after accounting ownership and access are approved.',['ProjectNumber','TransactionNumber','AccountingDate','Amount','Currency','ApprovalState'],['report','approvals']],
  ['Employee-Directory','Employee Directory','ERP Employee Directory','restricted','Use authorized employee references, departments and manager relationships.',['EmployeeReference','DisplayName','RoleTitle','Department','ManagerReference'],['support','meeting']],
  ['Employee-Expenses','Employee Expenses','ERP Employee Expenses','restricted','Review employee claims with restricted evidence and approval records.',['ExpenseNumber','EmployeeReference','ExpenseDate','Category','Amount','Currency'],['approvals','support']],
  ['Time-Off','Time Off','ERP Time Off','restricted','Provide a private request pathway without exposing employee schedules to the portfolio.',['EmployeeReference','StartsAt','EndsAt','ApprovalState'],['leave','approvals']],
];
const extraData = new Map();
const projectCsv = csvRows('samples/erp-exports/ERP Requisitions (2).csv');
extraData.set('Requisitions', projectCsv.slice(0,5).map(row => ({
  key: row.Title, cells: [row.Title,row.Project,row.Requester || 'Not recorded',row['Last Source Sync']],
  fields: [['Requisition',row.Title],['Project lookup',row.Project],['Description',row['Requisition Description']],['Supplier',row['Supplier No.1']],['Required by',row['Requested Devliery Date'] || 'Not recorded']],
})));
extraData.set('Documents', csvRows('samples/erp-exports/ERP Source Documents (2).csv').slice(0,5).map(row => ({
  key: row.SourceRecordKey, cells: [row.ProjectNumber,row.DocumentFamily,row.FunctionalArea,row.ReviewState,row.SourceVersion],
  fields: [['Source record',row.SourceRecordKey],['Path',row.SourcePath],['Classification',row.ClassificationReason],['Attention',row.AttentionStatus],['Source URL',row.SourceDocumentURL || 'Not recorded']],
})));
const queuePath = 'samples/erp-exports/ERP PDF Queue.csv';
const queueRows = fs.existsSync(path.join(root,queuePath)) ? csvRows(queuePath) : [];
extraData.set('Health', queueRows.slice(0,5).map(row => ({ key: row.Title,
  cells: [row.Title,row.ProjectNumber,row.SourceName,row.JobState,row.ResultMessage],
  fields: [['Queue identity',row.Title],['Job state',row.JobState],['Result message',row.ResultMessage]],
})));
const readable = name => name.replace(/([a-z])([A-Z])/g,'$1 $2').replace(/Id\b/g,' ID');
const specialtyFor = slug => ({
  Receiving: 'Outstanding tracker material lines belong here in production. The sampled PO lines are marked RECEIVED and are deliberately not represented as outstanding deliveries. Expected dates are not physical receipt evidence.',
  Requisitions: 'These historical requisition/project lookup values are retained exactly, including legacy suffixes. They are not proof of a correct project mapping or accepted PR-demand import. Material Demand remains a separate linked register.',
  Documents: 'Historical source URLs can point to properties pages. Source values remain visible in the list view and are not rewritten into guessed file links. Unknown categories stay visible.',
  Invoices: 'Invoice registration and sampled issued-invoice extraction have prepared processing paths. No invoice rows or financial balances are invented here; extraction does not mean approved or paid.',
  Delivery: 'No Gantt, percentage or delivery date is fabricated. Stage entry/exit criteria and reliable schedule sources are prerequisites to a progress display.',
  Exceptions: 'Information and warning findings are not all failures. Do not turn a raw finding count into a project risk score.',
  Housekeeping: 'Only explicitly approved retired portal metrics older than 90 days may be eligible. Active/previous generations, operational records, jobs, source documents and report baselines are protected. This page has no delete path.',
  Readiness: 'The latest documented Setup and empty Dispatch milestones do not establish real-document processing acceptance. Teams, email and Outlook synchronization remain required but unconnected targets.',
  Health: `The retained PDF Queue CSV contains ${queueRows.length} jobs. The table shows at most five historical jobs, not a live query or the separate ERP Processing Queue. The columns match the packaged PDF Jobs view contract.`,
  Service: 'Confirm the authorized IT provider ticketing system before enabling an ERP support intake. Dubai, Houston and UK/Aberdeen routing must be defined independently.',
})[slug] || 'Agree authoritative inputs, ownership, business identity and approval rules before treating this prepared register as an operational module.';
const workspaceStyles = `
.title-band h1 { font-size: 34px; }
.title-band .lede { max-width: 820px; font-size: 16px; }
.records-wrap { width: 100%; overflow-x: auto; }
.records { min-width: 620px; }
.record-status { color: #1d6b3e; font-weight: 600; }
.missing { color: #8a5a00; }
.sp-empty { padding: 26px 14px 28px; border-top: 1px solid var(--neutral-light); }
.sp-empty strong { display: block; color: var(--neutral-primary); font-size: 15px; }
.sp-empty p { max-width: 640px; margin: 6px 0 0; color: var(--neutral-secondary); font-size: 13px; }
.review-notes { max-width: 1204px; margin: 0 auto; padding: 0 32px 30px; color: var(--muted); font-size: 12px; }
.review-notes summary { cursor: pointer; color: var(--deep); font-weight: 600; }
.review-notes p { max-width: 860px; }
@media (max-width: 760px) { .review-notes { padding: 0 16px 24px; } }
`;
const listPart = (listTitle, inner) => `<div class="sp-list"><div class="sp-list-head"><strong>${escape(listTitle)}</strong><a href="#">See all</a></div>${inner}</div>`;
const sampleTable = (label, columns, rows) => `<div class="records-wrap" role="region" aria-label="Static ${escape(label)} sample; scroll horizontally to see all columns" tabindex="0"><table class="records"><thead><tr>${columns.map(column => `<th>${escape(column)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
const skeletonRows = count => Array.from({ length: count }, (_, row) => `<tr>${[70, 85, 45, 60].map(width => `<td><span class="skeleton" style="width:${width - row * 7}%"></span></td>`).join('')}</tr>`).join('');
const viewNote = view => `<div class="sp-list-note">Rows render from the ${escape(view)} view. Sample rows are historical evidence, not a live query.</div>`;
const reviewNotes = (...paragraphs) => `<details class="review-notes"><summary>Review notes (not part of the SharePoint page)</summary>${paragraphs.map(text => `<p>${escape(text)}</p>`).join('')}<p>Production uses native Text, Quick Links and List web parts only; it does not add search boxes, filters, forms, dialogs or other local interactions.</p></details>`;
const privacyMessage = `<div class="rte"><h2>Privacy-sensitive workspace</h2><p>No records are displayed on this page. This page inherits access from the site; it does not enforce separate restrictions. Apply and verify approved page/list permissions before storing employee or financial data. A request form and owner mapping are also not connected.</p></div>`;
const projectRows = projects.map(record => `<tr><td>${record.key}</td><td>${escape(record.name)}</td><td class="${record.status === 'Not recorded' ? 'missing' : 'record-status'}">${escape(record.status)}</td><td>${escape(record.sync)}</td></tr>`).join('');
const lineRows = lines.map(record => `<tr><td>${record.key}<br><span class="panel-kicker">PO 405002047</span></td><td>${escape(record.description)}</td><td>8 <span class="panel-kicker">${escape(record.unit)}</span></td><td class="missing">Not recorded</td><td class="record-status">Received</td><td>USD ${record.total}</td></tr>`).join('');
const bodies = {
  Projects: {
    list: 'ERP Projects',
    body: sampleTable('project', ['Project', 'Name', 'Recorded status', 'Last source sync (export)'], projectRows),
    notes: ['Five selected rows from the supplied October 15 export, not a full portfolio or live inventory. Original statuses and sync text are preserved; the export did not specify a time zone.',
      'Project status is the value recorded in the export, not evidence of overall completion or engineering progress. Missing status remains visible; no completion percentage, budget or risk rating is inferred.'],
  },
  Procurement: {
    list: 'ERP PO Lines',
    body: sampleTable('purchase order', ['Part / PO', 'Description', 'Ordered', 'Received quantity', 'Tracker status', 'Line total'], lineRows),
    notes: ['Four selected rows from PO-Lines-Preview-625003-9-2-26.xlsx, not the entire 654-line tracker. Values are tracker evidence, not paid cost or approved financial balances.',
      'Receiving evidence gap: these lines have a tracker status of RECEIVED but no received quantity. Do not interpret the blanks as zero or calculate receipt percentages.'],
  },
};
for (const [slug, , list, family, , columns] of workspaceSpecs) {
  const restricted = family === 'restricted' || Boolean(schema.lists.find(entry => entry.title === list)?.private);
  const rows = restricted ? [] : extraData.get(slug) || [];
  const evidence = rows.length ? 'Historical local CSV export' : 'No business sample displayed';
  const body = restricted ? privacyMessage
    : slug === 'Calendar' ? `<div class="sp-empty"><strong>Calendar view</strong><p>The List web part uses the configured ERP Calendar view. No local calendar, events, availability or Outlook synchronization are simulated here.</p></div>`
    : rows.length ? sampleTable(slug, columns.map(readable), rows.map(row => `<tr>${row.cells.map(cell => `<td>${escape(cell || 'Not recorded')}</td>`).join('')}</tr>`).join(''))
    : `<div class="sp-empty"><strong>No sample records to display</strong><p>No sample rows are included. This is not a live query and does not establish that the tenant list is empty.</p></div>`;
  bodies[slug] = { list, body, restricted, notes: [evidence + '.', specialtyFor(slug)] };
}

const writePage = (filename, title, content) => fs.writeFileSync(path.join(mockupRoot, filename), `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nessco | ${escape(title)} Mockup</title><style>${approvedStyles}\n${workspaceStyles}</style></head><body>
<div class="prototype-note"><strong>DESIGN MOCKUP: NESSCO TECH THEME - NOT LIVE.</strong> Native SharePoint page layout. Historical samples or explicit empty states; links navigate only.</div>
${approvedHeader}${content}</body></html>`);

const built = [];
for (const page of contract.pages.slice(1)) {
  const slug = page.name.replace(/^ERP-/, '').replace(/\.aspx$/, '');
  const spec = bodies[slug];
  if (!spec) throw new Error('No mockup content for package page ' + page.name);
  if (spec.list !== page.list) throw new Error('Mockup sample list differs from package binding: ' + page.name);
  const related = contract.navigation.filter(item => item.page !== page.name).slice(0, 6)
    .map(item => `<a class="ql-row" href="${mockupFor(item.page)}">${icon(item.page)}<div><strong>${escape(item.title)}</strong></div></a>`).join('');
  const main = spec.restricted ? spec.body : listPart(page.list, spec.body + viewNote(page.view));
  const companions = spec.restricted || !page.companion?.list ? '' : [page.companion].map(({list: listTitle, view}) =>
    `<section class="sp-section emphasis-0" aria-label="${escape(listTitle)}" style="padding-top:0"><div class="zone"><div class="rte"><h2>${escape(listTitle.replace(/^ERP /, ''))}</h2></div>${listPart(listTitle, `<table><tbody>${skeletonRows(2)}</tbody></table>` + viewNote(view))}</div></section>`).join('');
  const filename = mockupFor(page.name);
  writePage(filename, page.title, `<main>
<section class="sp-section emphasis-3" aria-label="Page title"><div class="zone"><div class="rte title-band"><p class="overline">NESSCO | HOUSTON OPERATIONS ERP</p><h1>${escape(page.title)}</h1><p class="lede">${escape(page.description)}</p></div></div></section>
<section class="sp-section emphasis-0" aria-label="${escape(page.title)} workspace"><div class="zone cols-8-4"><div>${main}</div><div><h2 class="ql-title">Related workspaces</h2><div class="ql-list">${related}</div></div></div></section>
${companions}${['Documents', 'Readiness'].includes(slug) ? directorySections : ''}
</main>${reviewNotes(...spec.notes)}`);
  built.push(filename);
  console.log('Built ' + filename);
}
for (const stale of ['ERP_Reports_Mockup.html', 'ERP_Directory_Mockup.html']) fs.rmSync(path.join(mockupRoot, stale), { force: true });
const index = { generatedAt: new Date().toISOString(), packageVersion: contract.version, tenantDeployed: false, theme: 'Nessco Tech (optional custom SharePoint theme; not installed by the package)', visualApproval: 'Base UI review; owner will manage later theme and styling', pages: [homeFile, ...built] };
fs.writeFileSync(path.join(mockupRoot, 'ERP_Mockup_Index.json'), JSON.stringify(index, null, 2) + '\n');
execFileSync('python', ['-c',
  'import json,pathlib,sys,zipfile; root=pathlib.Path(sys.argv[1]); destination=pathlib.Path(sys.argv[2]); index=json.loads((root/"ERP_Mockup_Index.json").read_text()); archive=zipfile.ZipFile(destination,"x",zipfile.ZIP_DEFLATED); native=["ERP_Facelift_Native_Preview.html"]+[str(p.relative_to(root)) for p in sorted((root/"ERP_Facelift_Workspaces_Preview").glob("*.html"))]; [archive.write(root/name,name) for name in index["pages"]+["ERP_Mockup_Index.json"]+native]; archive.writestr("READ_FIRST.txt", "NESSCO ERP BASE UI REVIEW\\nExtract the entire ZIP and open ERP_Facelift_Native_Preview.html for the package-derived preview.\\nOpen ERP_Command_Center_Mockup_v2.html separately for the optional Nessco Tech design direction; the package does not install that theme.\\n" + str(len(index["pages"])) + " linked pages in each set. Native previews validate packaged list/view bindings and do not load records.\\nDesign-mockup sample data is historical; restricted pages contain no private business records.\\nLinks navigate only; forms, submissions and approval decisions are not implemented.\\nThe hero image requires Internet access. An approved ERP-hosted image remains a go-live prerequisite.\\nNo tenant changes, messaging, deletion, permissions or financial posting.\\n"); archive.close()',
  mockupRoot, path.join(releaseRoot, reviewFilename)], { stdio: 'inherit' });
console.log('Packaged ' + reviewFilename + ' (' + index.pages.length + ' pages in each preview set)');
