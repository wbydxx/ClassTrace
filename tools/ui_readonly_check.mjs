// 只读页面一致性自检：不改动任何数据，核对页面展示与接口数据是否一致，并确认课表模块不显示来源字段 / 文字 / 标识。
// 用法：node tools/ui_readonly_check.mjs               （默认检查 http://127.0.0.1:8765）
//       CT_BASE=http://127.0.0.1:8766 node tools/ui_readonly_check.mjs
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const PORT = Number(process.env.CT_CDP_PORT || 9224);
const BASE = process.env.CT_BASE || 'http://127.0.0.1:8765';
const OUT = path.join(process.cwd(), 'data', 'shots');
fs.mkdirSync(OUT, { recursive: true });
const PROF = path.join(process.env.TEMP || '/tmp', 'edge_ct_readonly');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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
const jsErrors = [];
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { const { res, rej } = pending.get(m.id); pending.delete(m.id); m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result); return; }
  if (m.method === 'Runtime.exceptionThrown') jsErrors.push((m.params.exceptionDetails && m.params.exceptionDetails.text) + ' ' + ((m.params.exceptionDetails.exception || {}).description || ''));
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
  const r = await send('Page.captureScreenshot', { format: 'jpeg', quality: 70 });
  fs.writeFileSync(path.join(OUT, name + '.jpg'), Buffer.from(r.data, 'base64'));
}
async function go(hash, wait = 1100) { await ev(`location.hash = ${JSON.stringify(hash)}`); await sleep(wait); return ev('document.body.innerText'); }
async function api(p) { return JSON.parse(await ev(`fetch(${JSON.stringify(p)}, { credentials: 'same-origin' }).then((r) => r.text())`)); }
const results = [];
function check(name, cond, detail = '') { results.push([name, !!cond, detail]); console.log((cond ? '  [OK]   ' : '  [FAIL] ') + name + (cond || detail === '' ? '' : ' -> ' + String(detail).slice(0, 240))); }
async function login(account, password) {
  await ev(`(async () => { await fetch('/api/logout', { method: 'POST' }).catch(() => {}); return 1; })()`);
  await ev(`setTimeout(() => location.reload(), 20); 1`);
  await sleep(1700);
  await ev(`(() => { const f = document.querySelector('form[data-form="login"]'); if (!f) return 0; f.querySelector('input[name="account"]').value = ${JSON.stringify(account)}; f.querySelector('input[name="password"]').value = ${JSON.stringify(password)}; f.requestSubmit(); return 1; })()`);
  await sleep(1900);
  return ev(`!!document.querySelector('.shell')`);
}

await send('Page.enable'); await send('Runtime.enable');
await sleep(1500);
console.log('登录为班长（戚文昊）:', await login('戚文昊', '020219'));

// —— 1) 活动：按 10 类归档 ——
const acts = await api('/api/activities');
const total = (acts.activities || []).length;
const aText = await go('#/activities', 1300);
const cardCount = await ev(`document.querySelectorAll('.act-card').length`);
check('活动页展示全部活动卡片（与接口一致）', cardCount === total, `cards=${cardCount} api=${total}`);
check('活动页按 10 个类别归档分区', (acts.types || []).every((t) => aText.includes(t)) && aText.includes('按类别归档') && aText.includes('已归档活动'), aText.slice(0, 60));
const archCnt = (acts.activities || []).filter((a) => a.status === 'archived').length;
check('页面显示已归档数量与接口一致', aText.includes(`共 ${archCnt} 项`), `expect 共 ${archCnt} 项`);
await shot('ro-01-activities');
const firstType = (acts.types || [])[0];
await ev(`(() => { const b = document.querySelector('[data-act="actTypeFilter"][data-type=${JSON.stringify(firstType)}]'); if (b) b.click(); return 1; })()`);
await sleep(1100);
const fCards = await ev(`document.querySelectorAll('.act-card').length`);
const fApi = await api('/api/activities?type=' + encodeURIComponent(firstType));
check(`类别筛选「${firstType}」卡片数与接口一致`, fCards === (fApi.activities || []).length && fCards === acts.type_counts[firstType], `cards=${fCards} api=${(fApi.activities || []).length} count=${acts.type_counts[firstType]}`);
await shot('ro-02-activities-filter');

// —— 2) 活动详情：策划书 / 关联资料 ——
const withDoc = (acts.activities || []).find((a) => a.doc_count >= 1);
const act = await api('/api/activities/' + withDoc.id);
const dText = await go('#/activity/' + withDoc.id, 1300);
const dlCount = await ev(`document.querySelectorAll('.card a[href*="/api/documents/"][href*="download"]').length`);
check('活动详情展示关联策划书卡片与下载链接', dText.includes('活动策划书 / 关联资料') && dlCount >= (act.documents || []).length && (act.documents || []).length === act.doc_count, `dom=${dlCount} api=${(act.documents || []).length}`);
check('活动详情提供按活动查看资料的跳转', dText.includes('在资料文件中查看本活动资料') && (await ev(`!!document.querySelector('a[href="#/documents?activity_id=${withDoc.id}"]')`)), withDoc.title);
await shot('ro-03-activity-detail');

// —— 3) 资料文件：活动挂接 ——
const docs = await api('/api/documents');
const docsText = await go('#/documents', 1400);
const rowCount = await ev(`document.querySelectorAll('form[data-form="docUpload"]').length ? document.querySelectorAll('.tbl tbody tr').length : 0`);
check('资料页表格行数与接口一致', rowCount === docs.documents.length, `rows=${rowCount} api=${docs.documents.length}`);
check('资料页显示关联活动列与已关联数量', docsText.includes('关联活动') && docsText.includes(`已关联活动 ${docs.stats.linked_activity} 份`), docs.stats);
check('资料页活动筛选下拉含全部活动', (await ev(`document.querySelectorAll('select[data-change="docActFilter"] option').length`)) === total + 1, total);
await shot('ro-04-documents');
const dByAct = await api('/api/documents?activity_id=' + withDoc.id);
const daText = await go('#/documents?activity_id=' + withDoc.id, 1400);
const daRows = await ev(`document.querySelectorAll('.tbl tbody tr').length`);
check('资料页按活动筛选后行数与接口一致', daRows === dByAct.documents.length && daText.includes('按活动筛选'), `rows=${daRows} api=${dByAct.documents.length}`);
await shot('ro-05-documents-by-activity');

// —— 4) 对接平台与四平台数据 ——
const ints = await api('/api/integrations');
const qq = await api('/api/qq-album/items');
const oa = await api('/api/oa-notices');
const lg = await api('/api/league-records');
const pu = await api('/api/pu-records');
const iText = await go('#/integrations', 1600);
check('对接平台：四个平台均已配置本机 HTTP 中转接口', (ints.integrations || []).length === 4 && ints.integrations.every((i) => i.mode === 'http_api' && (i.config.endpoint || '').includes('127.0.0.1') && i.secrets.token === true), (ints.integrations || []).map((i) => [i.code, i.mode, i.config.endpoint]));
check('对接平台：卡片数量与状态标签（已同步 / 已连接 / 已导入）', (await ev(`document.querySelectorAll('.int-card').length`)) === 4 && ['已同步', '已连接', '已导入'].every((s) => iText.includes(s)) && iText.includes('本机 HTTP 中转接口网关'), iText.slice(0, 80));
check('对接平台：每个平台显示已同步数据条数', (iText.match(/已同步数据：/g) || []).length === 4 && iText.includes(`待导入 ${qq.stats.pending}`) && iText.includes(`收件 ${oa.stats.total}`) && iText.includes(`团务记录 ${lg.records.length}`) && iText.includes(`申报记录 ${pu.stats.total}`), [qq.stats.total, oa.stats.total, lg.records.length, pu.stats.total]);
await shot('ro-06-integrations');
const qText = await go('#/qq-album', 1400);
check('QQ 群相册页条目数与接入配置与接口一致', qText.includes('HTTP 中转接口') && (await ev(`document.querySelectorAll('.qq-card').length`)) === qq.stats.total && qq.stats.total === 7, `cards=${await ev(`document.querySelectorAll('.qq-card').length`)} api=${qq.stats.total}`);
await shot('ro-07-qq-album');
const oText = await go('#/oa-inbox', 1400);
check('OA 收件箱页展示收件总数与接入状态', oText.includes('OA 收件箱') && (await ev(`document.querySelectorAll('.oa-card').length`)) === oa.stats.total && oText.includes('已导入'), `cards=${await ev(`document.querySelectorAll('.oa-card').length`)} api=${oa.stats.total}`);
await shot('ro-08-oa-inbox');

// —— 5) 课表模块：不得出现任何来源字段 / 文字 / 标识 ——
const BAD = /课表来源|课表基线|个人课表|原表|展示口径|来源：|教务导出|教务个人|所属学号|云舒然|2688020226/;
const tt = await api('/api/timetable');
const ttText = await go('#/timetable', 1300);
const wk = await api('/api/timetable?week=' + (tt.week || 1));
const ttCells = await ev(`document.querySelectorAll('.tt-course').length`);
check('课表页无任何来源字段 / 文字 / 标识', !BAD.test(ttText) && !(await ev(`!!document.querySelector('#app input[name="student_no"]')`)), (ttText.match(BAD) || [''])[0]);
check('课表页课程卡片数与接口一致', ttCells === (wk.entries || []).length, `cells=${ttCells} api=${(wk.entries || []).length}`);
check('课表接口本身不含来源字段', !['owner', 'owner_name', 'source', 'scope_note', 'term_code'].some((k) => k in tt) && (tt.entries || []).every((e) => !('student_no' in e) && !('term' in e)), Object.keys(tt));
await shot('ro-09-timetable');
const homeText = await go('#/home', 1300);
check('首页课表卡片不含来源文字', homeText.includes('今日课表') && !/课表基线|课表来源|个人课表|云舒然/.test(homeText), '');
const schText = await go('#/schedule', 1300);
check('班级日程页不含来源文字', !/课表基线|个人课表|课表来源|原表/.test(schText), '');
const admText = await go('#/admin', 1400);
check('管理设置数据说明不含课表来源表述', !/个人课表|云舒然（2688020226）|课表基线/.test(admText), '');

// —— 6) 普通同学视角只读核对 ——
console.log('登录为普通同学（曹亦然）:', await login('曹亦然', '020211'));
const sDocs = await api('/api/documents');
const sActs = await api('/api/activities');
const sText = await go('#/activities', 1300);
check('普通同学可查看活动归档（卡片数与接口一致）', (await ev(`document.querySelectorAll('.act-card').length`)) === (sActs.activities || []).length && sText.includes('已归档活动'), '');
const sdText = await go('#/documents', 1400);
const sRows = await ev(`document.querySelectorAll('.tbl tbody tr').length`);
check('普通同学资料页数量与接口可见范围一致', sRows === sDocs.documents.length && sDocs.documents.every((d) => d.activity_title !== undefined), `rows=${sRows} api=${sDocs.documents.length}`);
const sTtText = await go('#/timetable', 1300);
check('普通同学课表页也不显示来源字段 / 文字 / 标识', !BAD.test(sTtText) && !(await ev(`!!document.querySelector('#app input[name="student_no"]')`)), (sTtText.match(BAD) || [''])[0]);
await shot('ro-10-member-timetable');

const fails = results.filter((r) => !r[1]);
console.log(`\n只读页面一致性结果：${results.length - fails.length} 通过，${fails.length} 失败`);
if (jsErrors.length) console.log('JS 异常：' + jsErrors.slice(0, 5).join(' | '));
console.log('JS 异常数量:', jsErrors.length);
ws.close(); child.kill();
process.exit(fails.length || jsErrors.length ? 1 : 0);
