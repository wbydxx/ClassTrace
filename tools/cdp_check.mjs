// 前端页面自检：无头 Edge + CDP 打开页面、用登录表单登录、造少量页面自检数据、遍历路由并截图。
// 用法：node tools/cdp_check.mjs            （默认检查 http://127.0.0.1:8765）
//       CT_BASE=http://127.0.0.1:8767 node tools/cdp_check.mjs
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const PORT = Number(process.env.CT_CDP_PORT || 9223);
const BASE = process.env.CT_BASE || 'http://127.0.0.1:8765';
const OUT = path.join(process.cwd(), 'data', 'shots');
fs.mkdirSync(OUT, { recursive: true });
const PROF = path.join(process.env.TEMP || '/tmp', 'edge_ct_check');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const FX_JPG = fs.readFileSync(path.join(HERE, '_fx_b64.txt'), 'utf8').trim();

const child = spawn(EDGE, ['--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars',
  `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROF}`, '--window-size=1440,1000', 'about:blank'], { stdio: 'ignore' });

async function getPageWs() {
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(BASE + '/')}`, { method: 'PUT' });
      const t = await r.json();
      if (t.webSocketDebuggerUrl) return t.webSocketDebuggerUrl;
    } catch (e) { /* retry */ }
    await sleep(300);
  }
  throw new Error('无法连接无头浏览器');
}

const wsUrl = await getPageWs();
const ws = new WebSocket(wsUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let seq = 0;
const pending = new Map();
const errors = [];
const logs = [];
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { const { res, rej } = pending.get(m.id); pending.delete(m.id); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); return; }
  if (m.method === 'Runtime.exceptionThrown') errors.push((m.params.exceptionDetails && m.params.exceptionDetails.text) + ' ' + ((m.params.exceptionDetails.exception || {}).description || ''));
  if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') errors.push('LOG: ' + m.params.entry.text);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') logs.push(m.params.args.map((a) => a.value || a.description).join(' '));
};
function send(method, params = {}) {
  return new Promise((res, rej) => { const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });
}
async function ev(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error('eval error: ' + (r.exceptionDetails.exception && r.exceptionDetails.exception.description || r.exceptionDetails.text));
  return r.result.value;
}
async function shot(name) {
  const r = await send('Page.captureScreenshot', { format: 'jpeg', quality: 68 });
  fs.writeFileSync(path.join(OUT, name + '.jpg'), Buffer.from(r.data, 'base64'));
}
async function go(hash, wait = 1100) { await ev(`location.hash = ${JSON.stringify(hash)}`); await sleep(wait); return ev('document.body.innerText'); }

await send('Page.enable'); await send('Runtime.enable'); await send('Log.enable');
await sleep(1800);
// 先退出旧会话，确保每次从登录页开始
await ev(`fetch('/api/logout', { method: 'POST' }).catch(() => {}).then(() => 1)`);
await ev(`setTimeout(() => location.reload(), 30); 1`);
await sleep(1900);
await shot('01-login');
console.log('login form fields:', await ev(`!!document.querySelector('form[data-form="login"] input[name="account"]') && !!document.querySelector('form[data-form="login"] input[name="password"]')`));
console.log('login page shows supervisors:', await ev(`document.body.innerText.includes('李老师') && document.body.innerText.includes('陈明学长')`));

// 用页面登录表单登录（验证前后端联调）
await ev(`(() => { const f = document.querySelector('form[data-form="login"]'); f.querySelector('input[name="account"]').value = '戚文昊'; f.querySelector('input[name="password"]').value = '020219'; f.requestSubmit(); return 1; })()`);
await sleep(2000);
const loggedIn = await ev(`!!document.querySelector('.shell') && !!document.querySelector('.side .who-name')`);
console.log('ui login -> shell:', loggedIn, '| who:', await ev(`(document.querySelector('.side .who-name') || {}).textContent || ''`));
if (!loggedIn) { console.log('LOGIN FAILED'); process.exit(2); }

// 造少量页面自检数据（通知/活动相册/照片/资料）
const fx = JSON.parse(await ev(`(async () => {
  const post = async (p, b) => { const r = await fetch(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) }); return r.json(); };
  const JPG = ${JSON.stringify(FX_JPG)};
  const n = await post('/api/notices', { title: '【页面自检】高数期末复习安排', category: '学习考试', owner_code: 'academic', urgency: '普通', body: '请同学们按时参加复习答疑，具体安排见通知附件。', due_at: '2026-12-31T18:00:00', receipt_config: { read: true, confirm: true }, publish: true });
  const a = await post('/api/activities', { title: '【页面自检】期末互助答疑会', type: '主题班会', participation_mode: 'all', start_at: '2026-12-22T14:00:00', end_at: '2026-12-22T16:00:00', location: '致高楼 A508' });
  await post('/api/activities/' + a.id + '/publish', {});
  const ad = await (await fetch('/api/activities/' + a.id)).json();
  const ph = await post('/api/albums/' + ad.album_id + '/photos', { data: 'data:image/jpeg;base64,' + JPG, caption: '答疑会现场合影', segment: '交流分享', consent: '已同意' });
  await post('/api/photos/' + ph.id + '/review', { approve: true });
  const d = await post('/api/documents', { title: '【页面自检】复习答疑安排表', category: '通知资料', filename: '答疑安排.txt', activity_id: a.id, data: btoa(unescape(encodeURIComponent('12月22日 14:00 致高楼 A508'))) });
  return JSON.stringify({ nid: n.id, actid: a.id, aid: ad.album_id, pid: ph.id, did: d.id, notice_status: n.status || '', doc_ok: !!d.document, doc_act: (d.document || {}).activity_id || null });
})()`));
console.log('fixtures:', JSON.stringify(fx));
const fid = (k) => (fx[k] == null ? '' : fx[k]);

// —— 活动按类别归档 / 策划书挂接 / 对接平台 / 课表模块不显示来源 ——
const arch = JSON.parse(await ev(`(async () => {
  const r = await (await fetch('/api/activities')).json();
  const withDoc = (r.activities || []).filter((a) => a.doc_count > 0 && a.status === 'archived');
  return JSON.stringify({ total: r.total, types: r.types, type_counts: r.type_counts || {}, docAct: withDoc.length ? { id: withDoc[0].id, title: withDoc[0].title, doc_count: withDoc[0].doc_count } : null, fixed: (r.activities || []).filter((a) => a.id === ${JSON.stringify(fid('actid'))}).length });
})()`));
console.log('api activities archive:', JSON.stringify(arch));
const aText = await go('#/activities');
console.log('activities page grouped by 10 types:', arch.types.every((t) => aText.includes(t)) && aText.includes('按类别归档') && aText.includes('已归档活动'));
await shot('07-activities-archive');
const fType = arch.types.find((t) => (arch.type_counts[t] || 0) > 0) || arch.types[0];
await ev(`(() => { const b = document.querySelector('[data-act="actTypeFilter"][data-type="${fType}"]'); if (b) b.click(); return 1; })()`);
await sleep(1100);
const filtTxt = await ev('document.body.innerText');
console.log('activities type filter "' + fType + '":', filtTxt.includes('查看全部类别'), '| filtered api:', await ev(`fetch('/api/activities?type=' + encodeURIComponent(${JSON.stringify(fType)})).then((r) => r.json()).then((r) => r.type === ${JSON.stringify(fType)} && r.activities.every((a) => a.type === ${JSON.stringify(fType)}))`));
await shot('07b-activities-filter');
if (arch.docAct) {
  const dtxt = await go('#/activity/' + arch.docAct.id);
  console.log('activity detail has 策划书 card:', dtxt.includes('活动策划书 / 关联资料'), '| has per-activity documents link:', !!(await ev(`!!document.querySelector('a[href="#/documents?activity_id=${arch.docAct.id}"]')`)));
  console.log('activity detail lists linked doc:', await ev(`document.querySelectorAll('.card a[href*="/api/documents/"][href*="download"]').length`) >= 1);
  await shot('07c-activity-detail-docs');
  await go('#/documents?activity_id=' + arch.docAct.id);
  const dd = await ev('document.body.innerText');
  console.log('documents filtered by activity:', dd.includes('按活动筛选') && dd.includes(arch.docAct.title.slice(0, 10)), '| select shows activity:', await ev(`(document.querySelector('select[data-change="docActFilter"]') || {}).value || ''`) === String(arch.docAct.id));
  await shot('07d-documents-by-activity');
  await go('#/documents');
  console.log('documents page shows 关联活动 column + fixture link:', (await ev('document.body.innerText')).includes('关联活动') && await ev(`!!document.querySelector('a[href="#/activity/${fid('actid')}"]')`));
}
const intTxt = await go('#/integrations', 1500);
console.log('integrations gateway banner:', intTxt.includes('本机 HTTP 中转接口网关'), '| status ok pills:', ['已同步', '已连接', '已导入'].filter((s) => intTxt.includes(s)).length >= 2, '| synced counts:', (intTxt.match(/已同步数据：/g) || []).length === 4);
await shot('07e-integrations');
const ttTxt = await go('#/timetable');
const ttBad = ttTxt.match(/课表来源|课表基线|个人课表|原表|展示口径|教务导出|教务个人|所属学号|云舒然/g);
console.log('timetable page no source words:', !ttBad, ttBad ? ttBad.join(',') : '', '| no student_no input:', !(await ev(`!!document.querySelector('#app input[name="student_no"]')`)));
await shot('07f-timetable-clean');
const schBad = (await go('#/schedule')).match(/课表基线|个人课表|课表来源|原表/g);
console.log('schedule page no source words:', !schBad, schBad ? schBad.join(',') : '');
console.log('admin data note no timetable source:', !/个人课表|云舒然（2688020226）/.test(await go('#/admin', 1300)));
console.log('home timetable card clean:', !/课表基线|课表来源|个人课表/.test(await go('#/home')));
await go('#/timetable');
console.log('timetable import form fields:', await ev(`(() => { const f = document.querySelector('form[data-form="ttImport"]'); return f ? Array.from(f.querySelectorAll('input,select')).map((x) => x.name).join(',') : 'no-form'; })()`));

// 班长视角路由
const routes = ['#/home', '#/notices', '#/notice/' + fid('nid'), '#/notice/new', '#/documents', '#/documents?activity_id=' + fid('actid'), '#/links', '#/albums', '#/album/' + fid('aid'),
  '#/members', '#/timetable', '#/timetable?week=10', '#/schedule', '#/activities', '#/activity/' + fid('actid'), '#/activity/new',
  '#/workbench', '#/workbench?code=secretary', '#/workbench?code=academic', '#/workbench?code=organizer', '#/workbench?code=publicity',
  '#/todos', '#/meetings', '#/meeting/1', '#/appeals', '#/publicity', '#/publicity/1', '#/qq-album', '#/integrations', '#/oa-inbox', '#/admin'];
const shotRoutes = new Set(['#/home', '#/notices', '#/notice/' + fid('nid'), '#/documents', '#/links', '#/albums', '#/album/' + fid('aid'), '#/members',
  '#/timetable', '#/schedule', '#/activities', '#/activity/' + fid('actid'), '#/workbench', '#/workbench?code=academic', '#/workbench?code=publicity',
  '#/meetings', '#/appeals', '#/publicity/1', '#/qq-album', '#/integrations', '#/oa-inbox', '#/admin', '#/notice/new']);
const report = [];
for (const r of routes) {
  const txt = await go(r);
  const bad = /加载失败|页面不存在|undefined|NaN/.test(txt);
  report.push(`${r} len=${txt.length}${bad ? '  <<< CHECK: ' + (txt.match(/.{0,20}(加载失败|页面不存在|undefined|NaN).{0,20}/) || [''])[0] : ''}`);
  if (shotRoutes.has(r)) {
    const name = r.replace(/[#\/?=&]/g, '_').replace(/^_/, '');
    await shot('02-' + name);
  }
}

// 打开灯箱（相册详情页）
await go('#/album/' + fid('aid'));
await ev(`document.querySelector('.photo-cell') && document.querySelector('.photo-cell').click()`);
await sleep(700);
await shot('03-lightbox');
console.log('lightbox open:', await ev('!!document.querySelector(".lightbox-img")'));
await ev(`document.querySelector('[data-act="closeModal"]') && document.querySelector('[data-act="closeModal"]').click()`);

// 页面表单自检：资料上传表单（真实 multipart 提交）
await go('#/documents');
const upOk = await ev(`(async () => {
  const det = document.querySelector('details');
  if (det) det.open = true;
  const f = document.querySelector('form[data-form="docUpload"]');
  if (!f) return 'no-form';
  f.querySelector('input[name="title"]').value = '【界面自检】上传测试资料';
  const sel = f.querySelector('select[name="category"]');
  if (sel) sel.value = '通知资料';
  const dt = new DataTransfer();
  dt.items.add(new File(['界面自检上传内容'], 'ui_check.txt', { type: 'text/plain' }));
  f.querySelector('input[type=file]').files = dt.files;
  f.requestSubmit();
  await new Promise(r => setTimeout(r, 1600));
  return document.body.innerText.includes('【界面自检】上传测试资料') ? 'ok' : 'not-found';
})()`);
console.log('ui doc upload form:', upOk);
await shot('03b-ui-doc-uploaded');

// 页面表单自检：网址添加弹窗
await go('#/links');
const linkOk = await ev(`(async () => {
  document.querySelector('[data-act="linkNew"]').click();
  await new Promise(r => setTimeout(r, 250));
  const f = document.querySelector('#modal-form');
  if (!f) return 'no-modal';
  f.querySelector('input[name="title"]').value = '【界面自检】添加测试网址';
  f.querySelector('input[name="url"]').value = 'https://example.edu.cn/ui-check';
  f.requestSubmit();
  await new Promise(r => setTimeout(r, 1600));
  return document.body.innerText.includes('【界面自检】添加测试网址') ? 'ok' : 'not-found';
})()`);
console.log('ui link add modal:', linkOk);

// 切到普通同学（曹亦然）：只能看到自己有权访问的模块
await ev(`fetch('/api/logout', { method: 'POST' }).then(() => location.reload()).then(() => 1)`);
await sleep(1800);
await ev(`(() => { const f = document.querySelector('form[data-form="login"]'); f.querySelector('input[name="account"]').value = '曹亦然'; f.querySelector('input[name="password"]').value = '020211'; f.requestSubmit(); return 1; })()`);
await sleep(2000);
console.log('member ui login:', await ev(`(document.querySelector('.side .who-name') || {}).textContent || ''`));
const mHome = await go('#/home');
console.log('member home shows 资料/网址入口 and hides admin:', mHome.includes('资料文件') && mHome.includes('网址导航') && !mHome.includes('管理设置'));
const mDocs = await go('#/documents');
console.log('member documents ok:', mDocs.includes('【页面自检】复习答疑安排表') && !mDocs.includes('加载失败'), '| upload form hidden:', !(await ev(`!!document.querySelector('form[data-form="docUpload"]')`)));
await shot('04-member-documents');
const mLinks = await go('#/links');
console.log('member links ok:', mLinks.includes('河海大学') && !mLinks.includes('加载失败'), '| add btn hidden:', !(await ev(`!!document.querySelector('[data-act="linkNew"]')`)));
await shot('05-member-links');
const mAdmin = await go('#/admin');
console.log('member admin blocked (no crash, no 管理设置 data):', mAdmin.includes('加载失败') || mAdmin.includes('不存在'));
const mAct = await go('#/activities');
console.log('member activities archive ok:', mAct.includes('按类别归档') && mAct.includes('已归档活动') && !mAct.includes('加载失败'));
const mTt = await go('#/timetable');
console.log('member timetable no source words:', !/课表来源|课表基线|个人课表|原表|展示口径|云舒然/.test(mTt));
await shot('05b-member-timetable-clean');
console.log('member workbench text:', (await go('#/workbench')).slice(0, 50).replace(/\n/g, ' '));
const mNotice = await go('#/notice/' + fid('nid'));
console.log('member notice page shows 我的回执 and hides 回执明细:', mNotice.includes('我的回执') && !mNotice.includes('回执明细'));

// 回到班长并截图管理设置（含成员表）
await ev(`fetch('/api/logout', { method: 'POST' }).then(() => location.reload()).then(() => 1)`);
await sleep(1600);
await ev(`(() => { const f = document.querySelector('form[data-form="login"]'); f.querySelector('input[name="account"]').value = '戚文昊'; f.querySelector('input[name="password"]').value = '020219'; f.requestSubmit(); return 1; })()`);
await sleep(1800);
await go('#/admin', 1400);
await shot('06-admin');

console.log('\n--- ROUTE REPORT ---');
console.log(report.join('\n'));
console.log('\n--- JS ERRORS (' + errors.length + ') ---');
console.log([...new Set(errors)].slice(0, 20).join('\n') || '(none)');
console.log('--- console.error (' + logs.length + ') ---', logs.slice(0, 10).join('\n'));
ws.close(); child.kill();
process.exit(0);
