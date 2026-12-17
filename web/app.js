/* 班迹 ClassTrace · 本地可运行版 前端（原生 JS，无构建步骤） */
'use strict';

const S = { me: null, term: null, route: null, noticeTab: 'all', appealTab: 'mine', loginInfo: null, anonAppeal: null, qqSel: {}, docsCat: '', docsOwner: '', docsQ: '', docsAct: '', actType: '', linksCat: '', linksQ: '', calMonth: '', calSel: '', homePending: 0, publicMode: false, gateRequired: false, gateOk: true, loginScope: 'all' };
let MODAL_SUBMIT = null;

const POS = { president: '班长', secretary: '团支书', academic: '学习委员', organizer: '组织委员', publicity: '宣传委员',
  life: '生活委员', psych: '心理委员', arts: '文艺委员', sports: '体育委员', counselor: '辅导员', head_teacher: '班导师', mentor: '助学导师' };
const SOURCE = { hhu_portal: '网上办事服务大厅', aolan: '奥蓝学工系统', counselor_group: '辅导员通知群', college: '学院/团委通知', academic: '教务通知', other: '其他来源' };
const ACT_STATUS = { draft: '策划中', published: '已发布', ongoing: '进行中', wrapup: '收尾中', archived: '已归档', cancelled: '已取消' };
const NOTICE_STATUS = { draft: '草稿', pending_review: '待审核', published: '已发布', closed: '已截止', reported: '已反馈', archived: '已归档', withdrawn: '已撤回' };
const CONSENT = ['未采集', '已同意', '未同意', '匿名不适用'];

const ROLE = {
  president: { duty: '统筹班委、通知落实、诉求闭环、特色建设、异常上报；班级管理员（名单、岗位、审核链、导出审批）。', boundary: '不代填回执内容；不公开敏感台账；不做班内排名；不替代辅导员处理危机。' },
  secretary: { duty: '团员管理、思想引领、青年大学习、主题团日、推优入党、智慧团建、团务归档。', boundary: '不认定学时/志愿时长；不代填团员信息；推优不做线上投票。' },
  academic: { duty: '学风建设、学业帮扶、课程考试竞赛通知、学情统计、学业预警。', boundary: '不排名、不公开个人成绩；不代办学籍/成绩复核；不担保结果。' },
  organizer: { duty: 'PU 第二课堂申报记录、志愿服务/社会实践、活动签到、材料报送；可任会议记录人。', boundary: '不认定 PU 学时/志愿时长；不代填材料；票决材料不上传公开区。' },
  publicity: { duty: '活动影像、事迹挖掘、简讯与通讯稿、班级文化宣传；相册管理与外发申请。', boundary: '不擅自外发；不拍寝室内部、不拍未同意正脸；不编造图注与事实。' },
  life: { duty: '宿舍走访、夜不归宿日/零报告、后勤诉求、宿舍文化、风险联动；班费（会计/出纳）。', boundary: '不公开个人宿舍矛盾/卫生排名；不拍查寝照；班费不接支付；大额须先报备。' },
  psych: { duty: '心理班会、科普宣传、情绪观察、隐私保护、危机上报。', boundary: '不诊断、不评估、不承担后续责任；不打听不议论；不与生活委员职责混岗。' },
  arts: { duty: '文艺骨干（才艺摸底）、节日活动、赛事动员、素材移交（给宣传）。', boundary: '不临时征召（须提前摸底排期）；不强制参加。' },
  sports: { duty: '校园跑（提醒+自报）、体育赛事、运动团建、安全提醒。', boundary: '不认定体测/体育成绩；不存体测成绩明细；无安全预案不组织高风险活动。' },
  counselor: { duty: '督导：查看汇总、审批学院新媒体外发；仅被上报事项可见明细。', boundary: '不直接发布、不代填、不导出 S4 原始明细。' },
  head_teacher: { duty: '督导：班规过目、学业预警、被上报的心理事件。', boundary: '不直接发布、不代填。' },
  mentor: { duty: '督导：学院团委新媒体外发审核、活动指导。', boundary: '不直接发布、不代填。' },
};

/* ---------------- helpers ---------------- */
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => Array.from(root.querySelectorAll(s));
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pad = (n) => String(n).padStart(2, '0');

function fmt(iso, withYear) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d)) return esc(iso);
  return `${withYear ? d.getFullYear() + '-' : ''}${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function fmtDate(iso) { const d = new Date(iso); return isNaN(d) ? '—' : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
function toInput(iso) { if (!iso) return ''; const d = new Date(iso); return isNaN(d) ? '' : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; }
function left(due) {
  if (!due) return '截止待定';
  const ms = new Date(due) - new Date();
  if (ms <= 0) return '已截止';
  const h = ms / 3600000;
  if (h < 1) return `剩 ${Math.max(1, Math.round(ms / 60000))} 分钟`;
  if (h < 24) return `剩 ${Math.round(h)} 小时`;
  return `剩 ${Math.round(h / 24)} 天`;
}
function pill(text, cls) { return `<span class="pill ${cls || ''}">${esc(text)}</span>`; }
function avatar(name, cls) { return `<div class="avatar ${cls || ''}">${esc((name || '?').trim().slice(0, 1))}</div>`; }
function has(code) { return !!(S.me && (S.me.codes || []).includes(code)); }
function isCommittee() { return !!(S.me && S.me.is_committee); }
function isPresident() { return !!(S.me && S.me.is_president); }
function isGuest() { return !!(S.me && S.me.kind === 'guest'); }
function humanSize(b) { return b > 1048576 ? (b / 1048576).toFixed(1) + 'MB' : Math.round(b / 1024) + 'KB'; }

/* ---------------- icons & home helpers ---------------- */
const ICONS = {
  home: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  notice: '<path d="M3 10v4a1 1 0 0 0 1 1h2l5 4V5L6 9H4a1 1 0 0 0-1 1z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18 6a8.5 8.5 0 0 1 0 12"/>',
  docs: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  links: '<path d="M10 13a5 5 0 0 0 7.07 0l2-2A5 5 0 0 0 12 4l-1.5 1.5"/><path d="M14 11a5 5 0 0 0-7.07 0l-2 2A5 5 0 0 0 12 20l1.5-1.5"/>',
  albums: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 15l-5-5L5 20"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 15l-5-5L5 20"/>',
  timetable: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4"/><path d="M8 13h2M14 13h2M8 17h2"/>',
  schedule: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4"/><path d="M12 12v3l2 1"/>',
  calendar: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4"/><path d="M8 13h2M14 13h2M8 17h2"/>',
  members: '<circle cx="9" cy="8" r="3.2"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 5.2a3.2 3.2 0 0 1 0 5.6M17.5 14.2a6.5 6.5 0 0 1 4 5.8"/>',
  users: '<circle cx="9" cy="8" r="3.2"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 5.2a3.2 3.2 0 0 1 0 5.6M17.5 14.2a6.5 6.5 0 0 1 4 5.8"/>',
  activities: '<path d="M8 21h8M12 17v4"/><path d="M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3"/>',
  trophy: '<path d="M8 21h8M12 17v4"/><path d="M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3"/>',
  todos: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7.5 12.5l3 3 6-6.5"/>',
  workbench: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
  meetings: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M12 16v4M8 20h8"/><path d="M8 11l3-3 2 2 3-4"/>',
  appeals: '<path d="M21 12a8 8 0 0 1-11.5 7.2L4 21l1.8-5.3A8 8 0 1 1 21 12z"/>',
  publicity: '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h6M9 16h6"/>',
  qq: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 15l-5-5L5 20"/>',
  oa: '<path d="M3 13l3-8h12l3 8v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/><path d="M3 13h5a2 2 0 0 0 4 0h5"/>',
  integrations: '<path d="M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0z"/><path d="M12 16v5"/>',
  admin: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.2a1.7 1.7 0 0 0-1.5 1z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  bell: '<path d="M6 9a6 6 0 1 1 12 0c0 5 2 6.5 2 6.5H4S6 14 6 9z"/><path d="M10 19.5a2.2 2.2 0 0 0 4 0"/>',
  chevronRight: '<path d="M9 6l6 6-6 6"/>',
  chevronLeft: '<path d="M15 6l-6 6 6 6"/>',
  chevronDown: '<path d="M6 9l6 6 6-6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  pin: '<path d="M12 21s7-5.7 7-11a7 7 0 1 0-14 0c0 5.3 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>',
  heart: '<path d="M12 20s-7-4.6-9.2-9A5.3 5.3 0 0 1 12 6.5 5.3 5.3 0 0 1 21.2 11C19 15.4 12 20 12 20z"/>',
  cap: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11.5V16c3 2.5 9 2.5 12 0v-4.5M22 9v6"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19a2 2 0 0 1 2-2h13"/>',
  flag: '<path d="M5 21V4M5 4h12l-2 4 2 4H5"/>',
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  star: '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  checkCircle: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16.5 9"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 2-2s-1-1.5-1-2.5S14 15 15.5 15H18a3 3 0 0 0 3-3c0-5-4-9-9-9z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10.5" cy="7.5" r="1"/><circle cx="15" cy="8" r="1"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
  megaphone: '<path d="M4 10v4l3 .8L18 19V5L7 9.2z"/><path d="M7 15v5h3l1-4"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
};
function icon(name, cls) {
  return `<svg class="ico ${cls || ''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.home}</svg>`;
}
const NAV_ICON = { home: 'home', notices: 'notice', documents: 'docs', links: 'links', albums: 'albums', timetable: 'timetable', schedule: 'schedule', members: 'members', activities: 'activities', todos: 'todos', workbench: 'workbench', meetings: 'meetings', appeals: 'appeals', publicity: 'publicity', 'qq-album': 'qq', 'oa-inbox': 'oa', integrations: 'integrations', admin: 'admin' };
const CAT_TONE = { '班级通知': 'violet', '学习考试': 'blue', '团支部': 'orange', '学院通知': 'green', '奖助评优': 'amber', '实习就业': 'indigo', '生活后勤': 'teal', '心理': 'pink', '体育': 'blue', '文艺': 'pink', '组织（PU·志愿）': 'green', '活动通知': 'green', '团务': 'orange' };
function catTone(cat) {
  if (CAT_TONE[cat]) return CAT_TONE[cat];
  const tones = ['violet', 'blue', 'orange', 'green', 'amber', 'pink', 'teal', 'indigo'];
  let h = 0;
  for (const ch of String(cat || '')) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return tones[h % tones.length];
}
const KIND_TONE = { '通知': 'amber', '回执': 'violet', '材料': 'orange', '报名': 'green', '个人': 'pink', '待办': 'pink', '活动': 'green', '会议': 'blue', '公示': 'violet' };
function fmtWhen(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d)) return '';
  const nowD = new Date();
  const d0 = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const t0 = new Date(nowD.getFullYear(), nowD.getMonth(), nowD.getDate());
  const diff = Math.round((t0 - d0) / 86400000);
  if (diff === 0) return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  if (diff === 1) return '昨天';
  if (diff > 1 && diff < 7) return diff + ' 天前';
  if (d.getFullYear() === nowD.getFullYear()) return `${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
function monthAdd(ym, delta) {
  const base = /^\d{4}-\d{2}$/.test(ym || '') ? ym : `${new Date().getFullYear()}-${pad(new Date().getMonth() + 1)}`;
  let y = Number(base.slice(0, 4)), m = Number(base.slice(5, 7)) + delta;
  if (m < 1) { m += 12; y -= 1; } else if (m > 12) { m -= 12; y += 1; }
  return `${y}-${pad(m)}`;
}
const HERO_ART = `<svg class="hero-art" viewBox="0 0 600 260" preserveAspectRatio="xMidYMax slice" aria-hidden="true"><defs><linearGradient id="hroSky" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#6a4cf3" stop-opacity="0"/><stop offset=".28" stop-color="#8e6cf8" stop-opacity=".55"/><stop offset=".62" stop-color="#e18ad4" stop-opacity=".85"/><stop offset=".86" stop-color="#ffb877"/><stop offset="1" stop-color="#ffd49a"/></linearGradient><linearGradient id="hroHill1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7b58e8"/><stop offset="1" stop-color="#5a3bc9"/></linearGradient><linearGradient id="hroHill2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a2fae"/><stop offset="1" stop-color="#38218c"/></linearGradient><radialGradient id="hroSun" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff3c4"/><stop offset=".55" stop-color="#ffd07a" stop-opacity=".9"/><stop offset="1" stop-color="#ffb05a" stop-opacity="0"/></radialGradient></defs><rect x="0" y="0" width="600" height="260" fill="url(#hroSky)"/><circle cx="450" cy="150" r="95" fill="url(#hroSun)" opacity=".85"/><circle cx="450" cy="150" r="26" fill="#ffefb8" opacity=".95"/><g fill="#fff" opacity=".28"><ellipse cx="360" cy="72" rx="52" ry="13"/><ellipse cx="395" cy="62" rx="34" ry="12"/><ellipse cx="330" cy="80" rx="30" ry="9"/><ellipse cx="520" cy="96" rx="44" ry="11" opacity=".7"/><ellipse cx="548" cy="86" rx="26" ry="9" opacity=".7"/></g><g stroke="#3a2a86" stroke-width="1.6" fill="none" stroke-linecap="round" opacity=".55"><path d="M300 88 q6 -7 12 0 q6 -7 12 0"/><path d="M350 100 q4 -5 8 0 q4 -5 8 0"/><path d="M540 112 q4 -5 8 0 q4 -5 8 0"/></g><path d="M0 190 L70 140 L140 178 L210 128 L290 182 L360 148 L430 186 L520 142 L600 184 L600 260 L0 260Z" fill="#7a55e8" opacity=".55"/><path d="M0 216 Q120 176 240 206 T480 196 T600 206 L600 260 L0 260Z" fill="url(#hroHill1)" opacity=".9"/><rect x="330" y="176" width="96" height="52" rx="3" fill="#3b2894"/><path d="M322 178 L378 148 L434 178 Z" fill="#33227f"/><path d="M378 148 V156" stroke="#ffd98a" stroke-width="2"/><g fill="#ffd98a" opacity=".9"><rect x="342" y="188" width="8" height="11" rx="1.5"/><rect x="358" y="188" width="8" height="11" rx="1.5"/><rect x="374" y="188" width="8" height="11" rx="1.5"/><rect x="390" y="188" width="8" height="11" rx="1.5"/><rect x="406" y="188" width="8" height="11" rx="1.5"/><rect x="342" y="206" width="8" height="11" rx="1.5"/><rect x="358" y="206" width="8" height="11" rx="1.5"/><rect x="374" y="206" width="8" height="11" rx="1.5"/><rect x="390" y="206" width="8" height="11" rx="1.5"/><rect x="406" y="206" width="8" height="11" rx="1.5"/></g><rect x="466" y="120" width="34" height="108" rx="3" fill="#33227f"/><path d="M461 122 L483 92 L505 122 Z" fill="#2c1c6e"/><rect x="478" y="78" width="10" height="18" rx="2" fill="#2c1c6e"/><circle cx="483" cy="146" r="12" fill="#fff7e0"/><circle cx="483" cy="146" r="12" fill="none" stroke="#ffcf7a" stroke-width="2.5"/><path d="M483 146 V138 M483 146 L489 149" stroke="#3b2894" stroke-width="2.2" stroke-linecap="round"/><rect x="478" y="168" width="10" height="16" rx="4" fill="#ffd98a" opacity=".85"/><rect x="478" y="196" width="10" height="16" rx="4" fill="#ffd98a" opacity=".55"/><rect x="500" y="188" width="56" height="40" rx="3" fill="#3b2894"/><path d="M496 190 L528 172 L560 190 Z" fill="#33227f"/><g fill="#ffd98a" opacity=".75"><rect x="510" y="198" width="8" height="10" rx="1.5"/><rect x="526" y="198" width="8" height="10" rx="1.5"/><rect x="542" y="198" width="8" height="10" rx="1.5"/><rect x="510" y="212" width="8" height="10" rx="1.5"/><rect x="526" y="212" width="8" height="10" rx="1.5"/><rect x="542" y="212" width="8" height="10" rx="1.5"/></g><g fill="#2b1b6e"><circle cx="318" cy="212" r="16"/><rect x="315" y="220" width="6" height="16" rx="3"/><circle cx="300" cy="222" r="11"/><rect x="297" y="228" width="5" height="12" rx="2.5"/><circle cx="574" cy="214" r="14"/><rect x="571" y="222" width="6" height="14" rx="3"/></g><path d="M0 236 Q160 206 340 230 T600 228 L600 260 L0 260Z" fill="url(#hroHill2)"/><g fill="#24165e"><circle cx="150" cy="214" r="8"/><path d="M136 244 q0 -20 14 -20 q14 0 14 20 z"/><circle cx="186" cy="208" r="8.5"/><path d="M171 244 q0 -22 15 -22 q15 0 15 22 z"/><circle cx="224" cy="213" r="8"/><path d="M210 244 q0 -21 14 -21 q14 0 14 21 z"/><rect x="217" y="224" width="14" height="15" rx="4" fill="#3b2894"/><circle cx="260" cy="216" r="7.5"/><path d="M247 244 q0 -19 13 -19 q13 0 13 19 z"/></g></svg>`;
const ACT_TYPE_ART = { '主题团日': ['flag', 'g-red'], '主题班会': ['megaphone', 'g-cyan'], '志愿服务': ['heart', 'g-green'], '班级团建': ['spark', 'g-orange'], '学科竞赛与学业互助': ['book', 'g-violet'], '参观实践': ['compass', 'g-teal'], '文体赛事': ['trophy', 'g-blue'], '联合活动': ['users', 'g-indigo'], '心理健康活动': ['palette', 'g-pink'], '其他': ['star', 'g-gray'] };
function actBadge(a) {
  if (a.status === 'published') return ['报名中', 'ok'];
  if (a.status === 'ongoing') return ['进行中', 'live'];
  if (a.status === 'wrapup') return ['收尾中', 'warn'];
  if (a.status === 'draft') return ['策划中', 'warn'];
  if (a.status === 'archived') return ['活动回顾', 'muted'];
  return [ACT_STATUS[a.status] || a.status, 'muted'];
}

async function api(path, opts = {}) {
  const method = String(opts.method || 'GET').toUpperCase();
  if (isGuest() && method !== 'GET' && !['/api/login', '/api/logout'].includes(path)) {
    const err = new Error('当前为访客只读浏览：可查看、查询与下载；上传、发布或修改需数据管理员登录');
    err.status = 403; err.code = 'READ_ONLY'; err.readOnly = true;
    throw err;
  }
  const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: {} };
  if (opts.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
  const res = await fetch(path, init);
  let data = null;
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) { try { data = await res.json(); } catch (e) { data = null; } }
  if (!res.ok) {
    const err = new Error((data && data.message) || ('请求失败（' + res.status + '）'));
    err.status = res.status; err.code = data && data.code;
    if (res.status === 401 && err.code === 'GATE_REQUIRED') {
      S.gateOk = false; S.gateRequired = true; S.me = null;
      await loadLoginInfo(); render();
    } else if (res.status === 401 && !opts.silent) { S.me = null; await loadLoginInfo(); render(); }
    throw err;
  }
  return data;
}

async function uploadFD(path, fd, method = 'POST') {
  if (isGuest()) {
    const err = new Error('当前为访客只读浏览：可查看、查询与下载；上传、发布或修改需数据管理员登录');
    err.status = 403; err.code = 'READ_ONLY'; err.readOnly = true;
    throw err;
  }
  const init = { method, credentials: 'same-origin', body: fd };
  const res = await fetch(path, init);
  let data = null;
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) { try { data = await res.json(); } catch (e) { data = null; } }
  if (!res.ok) {
    const err = new Error((data && data.message) || ('上传失败（' + res.status + '）'));
    err.status = res.status; err.code = data && data.code;
    if (res.status === 401 && err.code === 'GATE_REQUIRED') {
      S.gateOk = false; S.gateRequired = true; S.me = null; await loadLoginInfo(); render();
    } else if (res.status === 401) { S.me = null; await loadLoginInfo(); render(); }
    throw err;
  }
  return data;
}

function toast(msg, ok = true) {
  const root = $('#toast-root');
  const el = document.createElement('div');
  el.className = 'toast' + (ok ? '' : ' err');
  el.textContent = msg;
  root.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .3s'; setTimeout(() => el.remove(), 320); }, ok ? 2600 : 4200);
}

function openModal(title, bodyHtml, onSubmit, opts = {}) {
  const root = $('#modal-root');
  root.innerHTML = `<div class="modal-mask" data-act="closeModal"><div class="modal ${opts.wide ? 'wide' : ''}" onclick="event.stopPropagation()">
    <div class="modal-head"><span>${esc(title)}</span><button type="button" class="icon-btn" data-act="closeModal">×</button></div>
    <form id="modal-form" class="modal-body">${bodyHtml}
      <div class="modal-foot"><button type="button" class="btn ghost" data-act="closeModal">取消</button>${onSubmit ? `<button type="submit" class="btn">${esc(opts.submitText || '确定')}</button>` : ''}</div>
    </form></div></div>`;
  MODAL_SUBMIT = onSubmit || null;
  const first = root.querySelector('input:not([type=checkbox]):not([type=file]),textarea,select');
  if (first) setTimeout(() => first.focus(), 30);
}
function closeModal() { $('#modal-root').innerHTML = ''; MODAL_SUBMIT = null; }
function showInfoModal(title, html) { openModal(title, html, null); }

async function refresh() { closeModal(); await render(); }
async function mutate(fn, okMsg) {
  try { await fn(); if (okMsg) toast(okMsg); await refresh(); }
  catch (e) { toast(e.message || '操作失败', false); }
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); toast('已复制到剪贴板'); }
  catch (e) {
    const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); toast('已复制到剪贴板'); } catch (e2) { toast('复制失败，请手动选择复制', false); }
    ta.remove();
  }
}

/* ---------------- login ---------------- */
async function loadLoginInfo() {
  try {
    const info = await api('/api/login-info', { silent: true });
    S.loginInfo = info;
    S.gateRequired = !!info.gate_required;
    S.gateOk = info.gate_ok !== false;
    S.loginScope = info.login_scope || 'all';
  } catch (e) { S.loginInfo = null; }
}
function gateHTML() {
  return `<div class="gate-wrap">
    <div class="gate-card">
      <div class="gate-brand"><div class="brand-mark" style="width:44px;height:44px;font-size:20px">迹</div><div><div class="bold" style="font-size:16px">班迹 ClassTrace</div><div class="tiny muted">班级工作台 · 内部访问</div></div></div>
      <h2>访问验证</h2>
      <p class="tiny muted" style="line-height:1.75">本站仅对班级班委与老师开放，且需要访问口令与本人账号双重验证。请输入班长分享的访问口令后继续。</p>
      <form data-form="gate" class="login-form" style="margin-top:16px">
        <label class="fld">访问口令<input class="input" type="password" name="code" placeholder="请输入访问口令" autocomplete="off" required></label>
        <button class="btn" type="submit" style="width:100%">验证并进入</button>
      </form>
      <div class="tiny muted" style="margin-top:14px">访问口令仅发给班委与老师，请勿转发给无关人员；如遗失请向班长索取。</div>
    </div>
  </div>`;
}
function loginHTML(ownerOnly) {
  const info = S.loginInfo || {};
  if (info.public_mode || info.owner_login_only) {
    return `<div class="login-wrap">
    <div class="login-left">
      <div class="login-logo"><div class="brand-mark" style="width:40px;height:40px;font-size:19px">迹</div><div><div class="bold" style="font-size:15px">班迹 ClassTrace</div><div class="tiny muted">班级工作台系统 · 数据管理员入口</div></div></div>
      <h1 class="login-title">访客免登录，<br><span>只读查看与查询。</span></h1>
      <p class="login-desc">${esc(info.class_name || '2026级软件工程2班')} 的公开站点已直接加载班级数据：打开分享网址即可浏览首页、通知、活动、资料、课表、相册与公示，并支持搜索、筛选与下载。</p>
      <div class="login-facts">
        <div><b>访客只读</b><span>无需账号或额外配置；查看、查询与下载不受影响。</span></div>
        <div><b>数据保护</b><span>上传、发布、审核、编辑、删除与设置仅对数据管理员开放，其他访问者无法修改或覆盖数据。</span></div>
        <div><b>管理员</b><span>使用部署时配置的数据管理员账号与密码登录，保留全部班级管理权限。</span></div>
      </div>
      <div class="row wrap" style="margin-top:6px"><a class="btn ghost" href="#/home">← 返回访客浏览</a></div>
    </div>
    <div class="login-right">
      <div class="login-panel"><div class="card pad">
        <h3>数据管理员登录</h3>
        <div class="tiny muted">仅数据管理员可登录；其他访问者请直接返回公开页面只读浏览。</div>
        <form data-form="login" class="login-form" style="margin-top:12px">
          <label class="fld">管理员账号<input class="input" name="account" placeholder="请输入数据管理员账号" autocomplete="username" required></label>
          <label class="fld">管理员密码<input class="input" type="password" name="password" placeholder="请输入数据管理员密码" autocomplete="current-password" required></label>
          <button class="btn" type="submit" style="width:100%">登录管理</button>
        </form>
        ${info.owner_configured === false ? '<div class="banner warn" style="margin-top:12px"><span>站点尚未配置数据管理员密码，请在部署环境设置 CLASSTRACE_OWNER_PASSWORD 后重启。</span></div>' : ''}
        <div class="banner info" style="margin-top:12px"><span>公开只读模式下，访客的所有写操作都会在服务端被拒绝；登录状态仅保存在当前浏览器的会话 Cookie 中。</span></div>
        <div class="tiny muted" style="margin-top:8px">${esc(info.class_name || '')} · ${esc(info.college || '')}</div>
      </div></div>
    </div>
  </div>`;
  }
  const sups = (info.supervisors || []).map((s) => `<span class="pill accent row-pill">${esc(s.role)} · ${esc(s.name)}</span>`).join(' ');
  return `<div class="login-wrap">
    <div class="login-left">
      <div class="login-logo"><div class="brand-mark" style="width:40px;height:40px;font-size:19px">迹</div><div><div class="bold" style="font-size:15px">班迹 ClassTrace</div><div class="tiny muted">班级工作台系统</div></div></div>
      <h1 class="login-title">把班级的事，<br><span>做完、留痕、找得到。</span></h1>
      <p class="login-desc">面向 ${esc(info.class_name || '2026级软件工程2班')}：成员与岗位、按职责上传资料文件、通知公告、群相册与常用网址统一管理。</p>
      <div class="login-facts">
        <div><b>班级规模</b><span>${esc(info.student_count || '—')} 名同学 · 班委分工明确 · 班团事务留痕</span></div>
        <div><b>老师与助学导师</b><span class="row wrap" style="margin-top:4px">${sups || '辅导员、班导师与助学导师'}</span></div>
        <div><b>真实数据持久化</b><span>成员、岗位、资料文件、相册、网址等保存至服务器 SQLite 与上传目录，重启不丢失。</span></div>
      </div>
    </div>
    <div class="login-right">
      <div class="login-panel">
        <div class="card pad">
          <h3>账号登录</h3>
          <div class="tiny muted">${info.login_scope === 'committee' ? '仅班委与老师可登录：请使用本人姓名或学号登录，登录后可修改密码。' : '学生可用姓名或学号登录；老师 / 助学导师用姓名登录。登录后可修改密码。'}</div>
          <form data-form="login" class="login-form" style="margin-top:12px">
            <label class="fld">账号（姓名或学号）<input class="input" name="account" placeholder="请输入姓名或学号" autocomplete="username" required></label>
            <label class="fld">密码<input class="input" type="password" name="password" placeholder="请输入密码" autocomplete="current-password" required></label>
            <button class="btn" type="submit" style="width:100%">登录</button>
          </form>
          <div class="banner info" style="margin-top:12px"><span>${esc(info.password_hint || '班委请使用本人姓名或学号登录，初始密码为学号后 6 位；老师 / 助学导师初始密码为 hhu@2026')}。首次登录后可在左下角「修改密码」中更改。</span></div>
          <div class="tiny muted" style="margin-top:8px">数据保存在服务器本机：${esc(info.class_name || '')} · ${esc(info.college || '河海大学计算机与软件学院')}</div>
        </div>
      </div>
    </div>
  </div>`;
}

/* ---------------- shell ---------------- */
function shell(active, title, content) {
  const me = S.me, t = S.term || {}, guest = isGuest();
  let items = [['home', '首页'], ['notices', '通知公告'], ['documents', '资料文件'], ['links', '网址导航'], ['albums', '群相册'], ['timetable', '班级课表'], ['schedule', '班级日程'], ['members', '成员与角色'], ['activities', '活动'], ['todos', '待办'], ['workbench', '班委工作台'], ['meetings', '会议与纪要'], ['appeals', '诉求与建议'], ['publicity', '公示']];
  if (guest) items = items.filter(([k]) => !['todos', 'workbench', 'appeals'].includes(k));
  if (me.is_committee || me.is_supervisor) items.push(['qq-album', 'QQ群相册导入'], ['oa-inbox', 'OA收件箱'], ['integrations', '对接平台']);
  if (me.is_president || me.is_supervisor) items.push(['admin', '管理设置']);
  const nav = items.map(([k, l]) => `<a href="#/${k}" class="${k === active ? 'on' : ''}">${icon(NAV_ICON[k] || 'home')}<span>${l}</span></a>`).join('');
  const qv = (S.route && S.route.name === 'search') ? (S.route.q.q || '') : '';
  const pend = S.homePending || 0;
  const publishMenu = (!guest && me.is_committee) ? `<details class="pub-menu"><summary class="btn top-pub">${icon('plus')} 发布 ${icon('chevronDown', 'xs')}</summary>
        <div class="pub-pop">
          <a href="#/notice/new">${icon('notice')} 转载通知</a>
          <a href="#/activity/new">${icon('activities')} 发起活动</a>
          <a href="#/documents">${icon('docs')} 上传资料</a>
          <a href="#/appeals">${icon('appeals')} 提交诉求</a>
        </div></details>` : '';
  const sideFoot = guest
    ? `<div class="side-foot"><div class="who">${avatar('访')}<div class="grow"><div class="who-name">访客浏览</div><div class="who-post">公开只读 · 数据受保护</div></div></div>
        <a class="btn ghost sm" href="#/login" style="width:100%;margin-top:8px">管理员登录</a></div>`
    : `<div class="side-foot"><div class="who">${avatar(me.name)}
        <div class="grow"><div class="who-name">${esc(me.name)}</div><div class="who-post">${esc(S.publicMode ? '数据管理员 · ' + (me.post_label || '') : (me.post_label || ''))}</div></div>
        <button class="btn ghost sm" data-act="logout">退出</button></div>
        ${S.publicMode ? '' : `<div class="row" style="margin-top:8px;gap:6px"><button class="btn ghost sm" data-act="changePwd" style="flex:1">修改密码</button></div>`}</div>`;
  return `<div class="shell">
    <aside class="side">
      <div class="brand"><div class="brand-mark">迹</div><div><div class="brand-name">班迹 ClassTrace</div><div class="brand-sub">${esc(t.class_name || '')}</div></div></div>
      <nav class="nav">${nav}</nav>
      ${sideFoot}</aside>
    <div class="main">
      <div class="topbar"><div class="top-title">${esc(title)}</div>
        <div class="top-right">
          <form data-form="search" class="top-search" role="search">${icon('search', 'sm')}<input name="q" value="${esc(qv)}" placeholder="搜索通知、活动、成果" autocomplete="off" aria-label="搜索"></form>
          ${publishMenu}
          ${guest ? '' : `<a class="top-bell" href="#/todos" title="待办与提醒" aria-label="待办与提醒">${icon('bell')}${pend ? `<b>${pend > 99 ? '99+' : pend}</b>` : ''}</a>`}
          <div class="top-user">${avatar(guest ? '访' : me.name)}<div class="top-user-txt"><b>${guest ? '访客浏览' : esc(me.name)}</b><span>${guest ? '公开只读 · 可直接查看' : esc(S.publicMode ? '数据管理员 · ' + (me.post_label || '') : (me.post_label || '班级成员'))}</span></div></div>
          ${guest ? '<a class="btn ghost sm top-login" href="#/login">管理员登录</a>' : ''}
          <span class="term-chip">${esc(t.name || t.term_name || '')} · ${esc(t.label || '教学周 未设置')}</span>
        </div></div>
      <div class="content">${guest ? `<div class="guest-banner"><span class="gb-tag">访客只读</span><span class="gb-txt">无需登录即可查看、搜索、筛选与下载已公开的班级数据；上传、发布、审核、编辑与设置仅数据管理员登录后可用。</span><a class="gb-link" href="#/login">管理员登录 →</a></div>` : ''}${content}</div>
    </div></div>`;
}

/* ---------------- shared fragments ---------------- */
function noticeCard(n) {
  const st = n.stats || {}, my = n.receipt;
  const urg = n.urgency === '紧急' ? pill('紧急', 'danger') : (n.urgency === '重要' ? pill('重要', 'warn') : '');
  const stat = n.status !== 'published' && n.status !== 'closed' ? pill(NOTICE_STATUS[n.status] || n.status, n.status === 'pending_review' ? 'warn' : '') : '';
  const badges = [];
  if (my) {
    if (st.enabled && st.enabled.confirm) badges.push(my.confirm_state === '未确认' ? pill('待确认', 'warn') : pill(my.confirm_state, 'ok'));
    if (st.enabled && st.enabled.submit) badges.push(pill('材料·' + my.submit_state, my.submit_state === '需补正' ? 'warn' : (['已通过', '已豁免'].includes(my.submit_state) ? 'ok' : (my.submit_state === '已提交' ? 'info' : 'muted'))));
    if (st.enabled && st.enabled.signup) badges.push(pill('报名·' + my.signup_state, my.signup_state === '已报名' ? 'ok' : (my.signup_state === '候补' ? 'warn' : 'muted')));
  }
  const duePill = st.overdue ? pill('已截止', 'danger') : pill(left(n.due_at), (new Date(n.due_at) - new Date()) < 86400000 ? 'warn' : '');
  return `<a class="card notice-card" href="#/notice/${n.id}">
    <div class="row wrap"><span class="pill accent row-pill">${esc(n.category)}</span>${urg}${stat}<span class="grow"></span>${duePill}</div>
    <div class="notice-title">${esc(n.title)}</div>
    <div class="notice-meta"><span>归口：${esc(POS[n.owner_code] || n.owner_code)} ${esc(n.owner_name || '')}</span><span>来源：${esc(SOURCE[n.source_system] || n.source_system || '—')}</span><span>截止 ${fmt(n.due_at, true)}</span></div>
    <div class="stat-row">
      ${st.enabled && st.enabled.confirm ? `<span>确认 <b>${st.confirmed}</b>/${st.total}<span class="bar mini-bar" style="margin-left:8px;display:inline-block;vertical-align:middle"><i style="width:${st.confirm_rate || 0}%"></i></span></span>` : ''}
      ${st.enabled && st.enabled.submit ? `<span>已通过 <b>${st.approved}</b> · 待审 <b>${st.submitted}</b> · 未交 <b>${st.not_submitted + st.needs_fix}</b></span>` : ''}
      ${st.enabled && st.enabled.signup ? `<span>报名 <b>${st.signed}</b>${st.waitlist ? ` · 候补 <b>${st.waitlist}</b>` : ''}</span>` : ''}
      ${!my && S.me && S.me.kind === 'student' && st.visible_to_me !== false ? '' : ''}
      <span class="grow"></span>${badges.join(' ')}
    </div></a>`;
}

function isPendingNotice(n) {
  if (['draft', 'pending_review', 'archived', 'withdrawn'].includes(n.status) || !n.receipt) return false;
  const r = n.receipt, en = (n.stats && n.stats.enabled) || {};
  if (en.read && !r.read_at) return true;
  if (en.confirm && r.confirm_state === '未确认') return true;
  if (en.submit && ['未提交', '需补正'].includes(r.submit_state)) return true;
  if (en.signup && r.signup_state === '未报名' && n.status === 'published') return true;
  return false;
}

function actCard(a) {
  const st = a.stats || {};
  return `<a class="card act-card" href="#/activity/${a.id}">
    <div class="row wrap"><span class="pill accent row-pill">${esc(a.type)}</span>${pill(ACT_STATUS[a.status] || a.status, a.status === 'published' ? 'ok' : (a.status === 'draft' ? '' : (a.status === 'wrapup' ? 'warn' : 'muted')))}${a.doc_count ? pill('策划书 ' + a.doc_count + ' 份', 'info') : ''}<span class="grow"></span>${a.start_at ? `<span class="tiny muted">${fmt(a.start_at, true)}</span>` : '<span class="tiny muted">时间待补</span>'}</div>
    <h4>${esc(a.title)}</h4>
    <div class="act-meta"><span>${a.participation_mode === 'all' ? '全员参与' : '限额报名' + (a.capacity ? '（' + a.capacity + ' 人）' : '')}</span>${a.location ? `<span>${esc(a.location)}</span>` : ''}<span>负责人：${esc(a.lead_name || '—')}</span></div>
    <div class="stat-row">${st.recorded ? `<span>应到 <b>${st.expected}</b> · 实到 <b>${st.present}</b>${st.leave ? ` · 请假 <b>${st.leave}</b>` : ''} · 出勤率 <b>${st.rate}%</b></span>` : (st.total ? `<span>参与登记 <b>${st.total}</b> 人 · 签到未登记</span>` : '<span>尚未发布 / 未生成参与名单</span>')}</div>
  </a>`;
}

/* ---------------- views: home ---------------- */
function homeActCard(a) {
  const [art, g] = ACT_TYPE_ART[a.type] || ACT_TYPE_ART['其他'];
  const [bl, bc] = actBadge(a);
  const when = a.start_at ? fmt(a.start_at, true) : '时间待补';
  const place = a.location || (a.participation_mode === 'all' ? '全员参与' : '限额报名' + (a.capacity ? '（' + a.capacity + ' 人）' : ''));
  const foot = [a.lead_name ? '负责人 ' + a.lead_name : '', a.doc_count != null ? '策划书 ' + a.doc_count + ' 份' : ''].filter(Boolean).join(' · ');
  return `<a class="ha-card" href="#/activity/${a.id}">
    <div class="ha-cover ${g}"><span class="ha-badge ${bc}">${esc(bl)}</span>${icon(art, 'ha-ico')}<span class="ha-type">${esc(a.type)}</span></div>
    <div class="ha-body">
      <div class="ha-title" title="${esc(a.title)}">${esc(a.title)}</div>
      <div class="ha-meta">${icon('clock')}<span>${esc(when)}</span></div>
      <div class="ha-meta">${icon('pin')}<span>${esc(place)}</span></div>
      ${foot ? `<div class="ha-foot"><span>${esc(foot)}</span></div>` : ''}
    </div></a>`;
}

function homeCalendarHtml(cal, sel) {
  const y = cal.year, m = cal.month_num;
  const today = cal.today || '';
  const firstDow = (new Date(y, m - 1, 1).getDay() + 6) % 7;
  const dim = new Date(y, m, 0).getDate();
  const cellsN = Math.ceil((firstDow + dim) / 7) * 7;
  const prevY = m === 1 ? y - 1 : y, prevM = m === 1 ? 12 : m - 1;
  const nextY = m === 12 ? y + 1 : y, nextM = m === 12 ? 1 : m + 1;
  const prevDim = new Date(prevY, prevM, 0).getDate();
  const wd = ['一', '二', '三', '四', '五', '六', '日'];
  let cells = '';
  for (let i = 0; i < cellsN; i++) {
    const n = i - firstDow + 1;
    let dateStr = '', out = false, num = n;
    if (n < 1) { out = true; num = prevDim + n; dateStr = `${prevY}-${pad(prevM)}-${pad(num)}`; }
    else if (n > dim) { out = true; num = n - dim; dateStr = `${nextY}-${pad(nextM)}-${pad(num)}`; }
    else { dateStr = `${y}-${pad(m)}-${pad(num)}`; }
    const kinds = (cal.days || {})[dateStr] || [];
    const cls = ['hcal-day', out ? 'out' : '', dateStr === today ? 'today' : '', dateStr === sel ? 'sel' : '', kinds.length ? 'has' : ''].filter(Boolean).join(' ');
    const dots = kinds.slice(0, 3).map((k) => `<i class="hcal-dot k-${esc(k)}"></i>`).join('');
    cells += `<button type="button" class="${cls}" data-act="calPick" data-date="${dateStr}" aria-label="${dateStr}"><span class="hcal-num">${num}</span><span class="hcal-dots">${dots}</span></button>`;
  }
  const wdHtml = wd.map((w) => `<div class="hcal-wd">${w}</div>`).join('');
  const evs = (cal.events || []).filter((e) => e.date === sel);
  const selD = new Date(sel + 'T00:00:00');
  const selLabel = isNaN(selD) ? sel : `${selD.getMonth() + 1}月${selD.getDate()}日 · 周${'日一二三四五六'[selD.getDay()]}`;
  const evHtml = evs.length ? evs.map((e) => `<a class="hcal-ev" href="${esc(e.link || '#/home')}"><span class="ev-kind tone-${KIND_TONE[e.kind] || 'violet'}">${esc(e.kind)}</span><span class="ev-title">${esc(e.title)}</span></a>`).join('')
    : '<div class="hcal-none">当天暂无通知、活动、会议或公示安排</div>';
  const legend = [['通知', 'k-通知'], ['活动', 'k-活动'], ['会议', 'k-会议'], ['公示', 'k-公示']].map(([l, k]) => `<span><i class="hcal-dot ${k}"></i>${l}</span>`).join('');
  return `<div class="hcard hcard-cal">
    <div class="hcard-head">
      <div class="hcard-title">${icon('calendar')}<span>班级日历</span></div>
      <div class="hcal-nav"><button type="button" data-act="calPrev" aria-label="上个月">${icon('chevronLeft', 'sm')}</button><b>${y}年${m}月</b><button type="button" data-act="calNext" aria-label="下个月">${icon('chevronRight', 'sm')}</button></div>
    </div>
    <div class="hcal-grid">${wdHtml}${cells}</div>
    <div class="hcal-legend">${legend}</div>
    <div class="hcal-dayevents"><div class="hcal-selhead">${icon('spark', 'xs')}<span>${esc(selLabel)}</span><b>${evs.length}</b></div>${evHtml}</div>
  </div>`;
}

async function viewHome() {
  const nowD = new Date();
  if (!/^\d{4}-\d{2}$/.test(S.calMonth || '')) S.calMonth = `${nowD.getFullYear()}-${pad(nowD.getMonth() + 1)}`;
  const [d, mem, todos, cal, actsRes, linksRes] = await Promise.all([
    api('/api/dashboard'), api('/api/members'), api('/api/todos'),
    api('/api/calendar?month=' + encodeURIComponent(S.calMonth)),
    api('/api/activities').catch(() => ({ activities: [], total: 0 })),
    api('/api/links').catch(() => ({ links: [] })),
  ]);
  const c = d.counts || {}, term = d.term || {}, cls = d.class || {};
  const today = cal.today || `${nowD.getFullYear()}-${pad(nowD.getMonth() + 1)}-${pad(nowD.getDate())}`;
  if (!S.calSel || S.calSel.slice(0, 7) !== cal.month) S.calSel = today.slice(0, 7) === cal.month ? today : `${cal.month}-01`;
  S.homePending = (todos.items || []).length;
  const allActs = actsRes.activities || [];
  const rank = { ongoing: 0, published: 0, wrapup: 1, draft: 2, archived: 3 };
  const sortedActs = [...allActs].sort((a, b) => {
    const r = (rank[a.status] == null ? 9 : rank[a.status]) - (rank[b.status] == null ? 9 : rank[b.status]);
    if (r) return r;
    return String(b.start_at || b.created_at || '').localeCompare(String(a.start_at || a.created_at || ''));
  });
  const homeActs = sortedActs.slice(0, 6);
  const noticeRows = (d.notices || []).map((n) => {
    const dot = S.me && S.me.kind === 'student' && isPendingNotice(n);
    return `<a class="hn-row" href="#/notice/${n.id}">
      <span class="hn-tag tone-${catTone(n.category)}">${esc(n.category)}</span>
      <span class="hn-title">${esc(n.title)}${dot ? '<i class="unread-dot"></i>' : ''}</span>
      <span class="hn-time">${fmtWhen(n.published_at || n.created_at)}</span></a>`;
  }).join('');
  const noticeHtml = noticeRows || `<div class="ht-empty ht-empty-sm">${icon('notice')}<b>暂无通知</b><span>新通知发布后会在这里第一时间展示</span>${isCommittee() ? `<a class="btn soft sm" href="#/notice/new">${icon('plus', 'xs')} 转载通知</a>` : ''}</div>`;
  const tItems = todos.items || [], personal = todos.personal || [];
  const doneCount = personal.filter((t) => t.state === '已完成').length;
  const totalCount = tItems.length + doneCount;
  const pct = totalCount ? Math.round(doneCount * 100 / totalCount) : 0;
  const todoRows = tItems.slice(0, 4).map((it) => `<a class="ht-row" href="${esc(it.link || '#/todos')}">
      <span class="ht-kind tone-${KIND_TONE[it.kind] || 'violet'}">${esc(it.kind === '个人' ? '待办' : it.kind)}</span>
      <div class="grow"><div class="ht-txt">${esc(it.text)}</div><div class="ht-sub">${icon('clock')}<span>${it.due ? '截止 ' + fmt(it.due, true) + ' · ' + left(it.due) : '未设截止时间'}</span></div></div>
      ${it.urgent ? '<span class="ht-urgent">急</span>' : ''}</a>`).join('');
  const todoHtml = todoRows || `<div class="ht-empty">${icon('checkCircle')}<b>暂无待办</b><span>各项回执都已处理完毕，保持节奏</span></div>`;
  const moreTodo = tItems.length > 4 ? `<a class="ht-more" href="#/todos">还有 ${tItems.length - 4} 项待办，查看全部 ${icon('chevronRight', 'xs')}</a>` : '';
  const albumHtml = (d.albums || []).length ? `<div class="home-album-grid">${d.albums.slice(0, 4).map((a) => `<a class="h-alb" href="#/album/${a.id}">
      ${a.cover ? `<img src="${a.cover}" alt="">` : `<div class="h-alb-empty">${icon('image')}</div>`}
      <div class="h-alb-cap"><b>${esc(a.title)}</b><span>${a.count} 张照片</span></div></a>`).join('')}</div>`
    : `<div class="ht-empty ht-empty-sm">${icon('image')}<b>相册暂无照片</b><span>活动结束后，宣传委员可上传活动照片并审核展示</span><a class="btn soft sm" href="#/albums">前往相册</a></div>`;
  const tl = (d.timeline || []).map((x) => `<div class="tl-item"><div class="tl-date">${esc(x.date || '')} · ${esc(x.type)}</div><a class="li-title" href="${esc(x.link || '#/home')}">${esc(x.title)}</a></div>`).join('');
  const quickLinks = (linksRes.links || []).slice(0, 4).map((l) => `<a class="quick-link" href="${esc(l.url)}" target="_blank" rel="noopener" title="${esc(l.title)}">${icon('globe')}<span class="grow ql-t">${esc(l.title)}</span><small>${esc(l.category)}</small></a>`).join('');
  const supTags = (mem.supervisors || []).map((x) => `<span class="hero-tag">${esc(x.role)} · ${esc(x.name)}</span>`).join('');
  const todoCard = isGuest()
    ? `<div class="hcard hcard-todo">
          <div class="hcard-head">
            <div class="hcard-title">${icon('search')}<span>访客只读浏览</span></div>
            <a class="hcard-more" href="#/login">管理员登录 ${icon('chevronRight', 'xs')}</a>
          </div>
          <div class="ht-empty">${icon('docs')}<b>公开数据可直接查看与查询</b><span>通知、活动、资料、课表与公示均可浏览、搜索和下载；上传、发布、审核与设置仅数据管理员登录后可用。</span></div>
        </div>`
    : `<div class="hcard hcard-todo">
          <div class="hcard-head">
            <div class="hcard-title">${icon('todos')}<span>我的待办</span><em>${tItems.length}</em></div>
            <a class="hcard-more" href="#/todos">全部 ${icon('chevronRight', 'xs')}</a>
          </div>
          ${todoHtml}
          ${moreTodo}
          <div class="ht-progress"><div class="row between"><span>完成进度</span><b>${doneCount} / ${totalCount}</b></div><div class="bar"><i style="width:${pct}%"></i></div></div>
        </div>`;
  return `<div class="stack home-stack">
    <section class="hero-banner">
      ${HERO_ART}
      <div class="hero-body">
        <div class="hero-eyebrow">${icon('cap')}<span>${esc(cls.college || '河海大学计算机与软件学院')} · ${esc(cls.campus || '')}</span></div>
        <h1>${esc(cls.name || '')}</h1>
        <div class="hero-slogan"><span>以代码书写青春，以热爱奔赴未来</span><span class="hero-dot">·</span><span class="hero-term">${esc(term.name || '')}</span></div>
        <div class="hero-stats">
          <span>${icon('users')}<b>${c.students}</b> 位同学</span><i class="hs-sep"></i>
          <span>${icon('heart')}相伴 <b>${d.together_days || 0}</b> 天</span><i class="hs-sep"></i>
          <span>${icon('calendar')}第 <b>${term.week || '—'}</b> 教学周</span><i class="hs-sep"></i>
          <span>${icon('flag')}<b>${actsRes.total != null ? actsRes.total : allActs.length}</b> 项班级活动</span>
        </div>
        ${supTags ? `<div class="hero-tags">${supTags}</div>` : ''}
        <div class="hero-actions">
          <a class="hero-btn" href="#/timetable">${icon('calendar')} 查看本周课表</a>
          <a class="hero-btn ghost" href="#/activities">${icon('trophy')} 浏览班级活动</a>
          <a class="hero-btn ghost" href="#/documents">${icon('docs')} 资料文件</a>
        </div>
      </div>
    </section>

    <div class="home-grid">
      <div class="stack home-col">
        <div class="hcard">
          <div class="hcard-head">
            <div class="hcard-title">${icon('notice')}<span>最新通知</span>${(d.notices || []).length ? `<em>${d.notices.length}</em>` : ''}</div>
            <a class="hcard-more" href="#/notices">查看全部 ${icon('chevronRight', 'xs')}</a>
          </div>
          <div class="hn-list">${noticeHtml}</div>
        </div>

        <div class="hcard">
          <div class="hcard-head">
            <div class="hcard-title">${icon('trophy')}<span>近期活动</span><em>${allActs.length} 项</em></div>
            <a class="hcard-more" href="#/activities">查看全部 ${icon('chevronRight', 'xs')}</a>
          </div>
          <div class="home-act-grid">${homeActs.map(homeActCard).join('') || '<div class="empty">暂无活动</div>'}</div>
          <div class="ha-note">${icon('spark', 'xs')} 活动策划书已按 10 个类别归档，可在「活动」页按类别筛选查看</div>
        </div>

        <div class="hcard">
          <div class="hcard-head">
            <div class="hcard-title">${icon('albums')}<span>班级相册</span></div>
            <a class="hcard-more" href="#/albums">进入相册 ${icon('chevronRight', 'xs')}</a>
          </div>
          ${albumHtml}
        </div>

        <div class="hcard">
          <div class="hcard-head">
            <div class="hcard-title">${icon('spark')}<span>班迹时间轴</span></div>
            <span class="tiny muted">活动 · 会议 · 公示</span>
          </div>
          <div class="tl">${tl || '<div class="empty">暂无记录</div>'}</div>
        </div>
      </div>

      <div class="stack home-col">
        ${todoCard}

        ${homeCalendarHtml(cal, S.calSel)}

        ${homeTimetableCard(d.timetable)}

        ${d.publicity_now ? `<div class="hcard hcard-pub"><div class="hcard-head"><div class="hcard-title">${icon('publicity')}<span>当前公示</span></div><a class="hcard-more" href="#/publicity">全部 ${icon('chevronRight', 'xs')}</a></div>
          <a class="li-title" href="#/publicity/${d.publicity_now.id}">${esc(d.publicity_now.title)}</a>
          <div class="tiny muted" style="margin-top:4px">${esc(d.publicity_now.publish_start || '')} 至 ${esc(d.publicity_now.publish_end || '')} · ${d.publicity_now.state === 'publicizing' ? '公示中' : '已结束'}</div></div>` : ''}

        <div class="hcard">
          <div class="hcard-head">
            <div class="hcard-title">${icon('globe')}<span>常用网址</span></div>
            <a class="hcard-more" href="#/links">全部 ${icon('chevronRight', 'xs')}</a>
          </div>
          <div class="quick-grid">${quickLinks || '<div class="empty">暂无常用网址</div>'}</div>
        </div>
      </div>
    </div>
  </div>`;
}

async function viewSearch(q) {
  const kw = (q || '').trim();
  if (!kw) return `<div class="page-head"><div><h2>搜索</h2><p>输入关键词，搜索通知、活动、资料文档、常用网址与相册。</p></div></div><div class="empty">在上方搜索框输入关键词后回车</div>`;
  const low = kw.toLowerCase();
  const hit = (s) => String(s || '').toLowerCase().includes(low);
  const [ns, acts, docs, links, albs] = await Promise.all([
    api('/api/notices').catch(() => ({ notices: [] })),
    api('/api/activities').catch(() => ({ activities: [] })),
    api('/api/documents').catch(() => ({ documents: [] })),
    api('/api/links').catch(() => ({ links: [] })),
    api('/api/albums').catch(() => ({ albums: [] })),
  ]);
  const rn = (ns.notices || []).filter((n) => hit(n.title) || hit(n.category));
  const ra = (acts.activities || []).filter((a) => hit(a.title) || hit(a.type) || hit(a.location));
  const rd = (docs.documents || []).filter((x) => hit(x.title) || hit(x.description) || hit(x.file_name) || hit(x.category));
  const rl = (links.links || []).filter((x) => hit(x.title) || hit(x.description) || hit(x.category));
  const rb = (albs.albums || []).filter((x) => hit(x.title));
  const total = rn.length + ra.length + rd.length + rl.length + rb.length;
  const group = (title, ic, arr, row) => arr.length ? `<div class="hcard"><div class="hcard-head"><div class="hcard-title">${icon(ic)}<span>${title}</span><em>${arr.length}</em></div></div><div class="sr-list">${arr.slice(0, 20).map(row).join('')}</div></div>` : '';
  return `<div class="page-head"><div><h2>搜索「${esc(kw)}」</h2><p>共找到 ${total} 条相关结果</p></div><a class="btn ghost sm" href="#/home">返回首页</a></div>
    <div class="stack">
      ${total ? '' : '<div class="empty">没有找到相关内容，换个关键词试试。</div>'}
      ${group('通知', 'notice', rn, (n) => `<a class="sr-row" href="#/notice/${n.id}"><span class="hn-tag tone-${catTone(n.category)}">${esc(n.category)}</span><span class="grow sr-t">${esc(n.title)}</span><span class="tiny muted">${fmtDate(n.published_at || n.created_at)}</span></a>`)}
      ${group('活动', 'trophy', ra, (a) => `<a class="sr-row" href="#/activity/${a.id}"><span class="hn-tag tone-violet">${esc(a.type)}</span><span class="grow sr-t">${esc(a.title)}</span><span class="tiny muted">${ACT_STATUS[a.status] || a.status}</span></a>`)}
      ${group('资料文件', 'docs', rd, (x) => `<a class="sr-row" href="#/documents"><span class="hn-tag tone-blue">${esc(x.category)}</span><span class="grow sr-t">${esc(x.title)}</span><span class="tiny muted">${esc(x.file_name || '')}</span></a>`)}
      ${group('常用网址', 'globe', rl, (x) => `<a class="sr-row" href="${esc(x.url)}" target="_blank" rel="noopener"><span class="hn-tag tone-teal">${esc(x.category)}</span><span class="grow sr-t">${esc(x.title)}</span><span class="tiny muted">${esc(x.description || '')}</span></a>`)}
      ${group('相册', 'albums', rb, (x) => `<a class="sr-row" href="#/album/${x.id}"><span class="hn-tag tone-pink">相册</span><span class="grow sr-t">${esc(x.title)}</span><span class="tiny muted">${x.count} 张</span></a>`)}
    </div>`;
}

/* ---------------- views: notices ---------------- */
async function viewNotices() {
  const d = await api('/api/notices');
  const all = d.notices;
  const minePending = all.filter(isPendingNotice);
  const owned = all.filter((n) => n.can_manage);
  const archived = all.filter((n) => n.status === 'archived');
  const active = all.filter((n) => n.status !== 'archived');
  const tab = S.noticeTab;
  const tabs = isGuest()
    ? [['all', '全部', active.length], ['archived', '已归档', archived.length]]
    : [['all', '全部', active.length], ['pending', '待我处理', minePending.length], ['owned', '我归口的', owned.length], ['archived', '已归档', archived.length]];
  const list = tab === 'pending' ? minePending : tab === 'owned' ? owned : tab === 'archived' ? archived : active;
  return `<div class="page-head">
      <div><h2>通知</h2><p>转载入账 → 归口 → 回执（阅读 / 确认 / 材料 / 报名）→ 催办 → 汇总 → 归档。点击卡片查看详情与回执矩阵。</p></div>
      ${isCommittee() ? `<a class="btn" href="#/notice/new">＋ 转载通知</a>` : ''}
    </div>
    <div class="stack">
      <div class="tabs">${tabs.map(([k, l, n]) => `<button class="${tab === k ? 'on' : ''}" data-act="noticeTab" data-tab="${k}">${l}<span class="cnt">${n}</span></button>`).join('')}</div>
      ${list.map(noticeCard).join('') || '<div class="empty">该分组暂无通知</div>'}
    </div>`;
}

function receiptPanel(n) {
  const r = n.receipt, cfg = n.receipt_config || {}, en = (n.stats && n.stats.enabled) || {};
  if (!r) return `<div class="empty">${S.me.kind === 'supervisor' ? '督导不参与回执，仅查看统计。' : '这条通知没有你的回执记录（可能面向班委或尚未发布）。'}</div>`;
  const active = ['published', 'closed'].includes(n.status) && S.me.kind === 'student';
  const pub = n.status === 'published' && S.me.kind === 'student';
  const rows = [];
  if (en.read) {
    rows.push(`<div class="row between"><div><b>阅读</b> <span class="tiny muted">先读一遍再操作</span></div>
      <div>${r.read_at ? pill('已读 ' + fmt(r.read_at), 'ok') : (active ? `<button class="btn soft sm" data-act="receipt" data-id="${n.id}" data-action="read">我已阅读</button>` : pill('未读', 'warn'))}</div></div>`);
  }
  if (en.confirm) {
    let label = pill(r.confirm_state + (r.confirm_mode === '代标记' ? '（班委代标记）' : ''), r.confirm_state === '未确认' ? 'warn' : 'ok');
    rows.push(`<div class="row between"><div><b>确认收到</b></div><div class="row">${label}
      ${(r.confirm_state === '未确认' && active) ? `<button class="btn sm" data-act="receipt" data-id="${n.id}" data-action="confirm">确认收到</button>` : ''}</div></div>`);
  }
  if (en.submit) {
    const req = cfg.submit || {};
    const canSubmit = active && ['未提交', '需补正', '已提交'].includes(r.submit_state);
    let box = `<div class="row between"><div><b>提交材料</b> <span class="tiny muted">要求：${esc(req.what || '材料')}</span></div>${pill(r.submit_state, r.submit_state === '需补正' ? 'warn' : (['已通过', '已豁免'].includes(r.submit_state) ? 'ok' : (r.submit_state === '已提交' ? 'info' : 'muted')))}</div>`;
    if (r.review_note) box += `<div class="quote" style="margin-top:6px">审核意见：${esc(r.review_note)}</div>`;
    if (r.content_text || r.file_name) box += `<div class="quote" style="margin-top:6px">${r.file_name ? `附件：${esc(r.file_name)} ` : ''}${r.content_text ? esc(r.content_text) : ''}</div>`;
    if (canSubmit) {
      box += `<div class="stack" style="margin-top:8px;gap:6px">
        <textarea class="input" id="subText" placeholder="填写提交内容（如：已完成核对，信息无误）" style="min-height:64px"></textarea>
        <div class="row wrap"><input type="file" id="subFile" class="small" style="max-width:230px">
          <button class="btn sm" data-act="receiptSubmit" data-id="${n.id}">${r.submit_state === '需补正' ? '重新提交' : '提交材料'}</button>
          ${r.submit_state === '已提交' ? '<span class="tiny muted">修改后会覆盖上次提交，重新进入待审核</span>' : ''}</div></div>`;
    }
    rows.push(box);
  }
  if (en.signup) {
    const sc = cfg.signup || {};
    let box = `<div class="row between"><div><b>报名接龙</b> <span class="tiny muted">${sc.capacity ? '名额 ' + sc.capacity : '不限名额'}</span></div>${pill(r.signup_state, r.signup_state === '已报名' ? 'ok' : (r.signup_state === '候补' ? 'warn' : 'muted'))}</div>`;
    if (pub) {
      box += `<div class="row wrap" style="margin-top:6px">
        ${r.signup_state === '未报名' ? `<button class="btn sm" data-act="receipt" data-id="${n.id}" data-action="signup">报名</button>` : ''}
        ${r.signup_state === '候补' ? `<span class="tiny muted">已进入候补，有人取消时按顺序递补</span><button class="btn ghost sm" data-act="receiptCancel" data-id="${n.id}">取消候补</button>` : ''}
        ${r.signup_state === '已报名' ? `<button class="btn ghost sm" data-act="receiptCancel" data-id="${n.id}">取消报名</button>` : ''}
        ${['未报名', '已报名'].includes(r.signup_state) ? `<button class="btn ghost sm" data-act="receiptLeave" data-id="${n.id}">请假</button>` : ''}
      </div>`;
    }
    rows.push(box);
  }
  if (!rows.length) rows.push('<div class="empty">本通知仅需知悉，无需操作。</div>');
  return `<div class="stack" style="gap:12px">${rows.join('<hr class="sep" style="margin:2px 0">')}</div>`;
}

function statsCard(n) {
  const st = n.stats || {};
  const bar = st.confirm_rate == null ? '' : `<div class="bar" style="margin-top:8px"><i style="width:${st.confirm_rate}%"></i></div>`;
  return `<div class="stat-row" style="margin-top:0">
      <span>应读/应确认 <b>${st.total}</b></span><span>已读 <b>${st.read}</b></span>
      <span>已确认 <b>${st.confirmed}</b>${st.confirmed_proxy ? '（含代标记 ' + st.confirmed_proxy + '）' : ''}</span>
      ${st.exempt ? `<span>已豁免 <b>${st.exempt}</b></span>` : ''}
      ${st.enabled && st.enabled.submit ? `<span>已通过 <b>${st.approved}</b></span><span>待审 <b>${st.submitted}</b></span><span>需补正 <b>${st.needs_fix}</b></span><span>未交 <b>${st.not_submitted}</b></span>` : ''}
      ${st.enabled && st.enabled.signup ? `<span>已报名 <b>${st.signed}</b></span>${st.waitlist ? `<span>候补 <b>${st.waitlist}</b></span>` : ''}<span>请假 <b>${st.leave}</b></span>` : ''}
    </div>${bar}`;
}

function receiptsTable(n) {
  if (!n.receipts || !n.receipts.length) return '';
  const en = n.stats.enabled || {};
  const active = n.status === 'published';
  const rows = n.receipts.map((r) => {
    const ops = [];
    if (en.confirm && r.confirm_state === '未确认') ops.push(`<button class="btn ghost sm" data-act="proxyConfirm" data-nid="${n.id}" data-mid="${r.member_id}" data-name="${esc(r.name)}">代确认</button>`);
    if (en.submit && r.submit_state === '未提交') ops.push(`<button class="btn ghost sm" data-act="proxySubmit" data-nid="${n.id}" data-mid="${r.member_id}" data-name="${esc(r.name)}">代交</button>`);
    if (en.submit && r.submit_state === '已提交') {
      ops.push(`<button class="btn sm" data-act="subApprove" data-nid="${n.id}" data-rid="${r.id}" data-name="${esc(r.name)}">通过</button>`);
      ops.push(`<button class="btn danger sm" data-act="subReturn" data-nid="${n.id}" data-rid="${r.id}" data-name="${esc(r.name)}">退回</button>`);
    }
    return `<tr>
      <td><b>${esc(r.name)}</b></td>
      <td>${r.read_at ? pill('已读', 'ok') : '<span class="muted tiny">未读</span>'}</td>
      <td>${r.confirm_state === '未确认' ? '<span class="muted tiny">未确认</span>' : pill(r.confirm_state + (r.confirm_mode === '代标记' ? '·代' : ''), 'ok')}</td>
      <td>${en.submit ? `${pill(r.submit_state, r.submit_state === '需补正' ? 'warn' : (['已通过', '已豁免'].includes(r.submit_state) ? 'ok' : (r.submit_state === '已提交' ? 'info' : 'muted')))}${r.content_text ? `<div class="tiny muted" style="max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(r.content_text)}">${esc(r.content_text)}</div>` : ''}${r.file_name ? `<div class="tiny muted">附件：${esc(r.file_name)}</div>` : ''}` : '—'}</td>
      <td>${en.signup ? esc(r.signup_state) : '—'}</td>
      <td>${ops.join('') || '<span class="tiny muted">—</span>'}</td></tr>`;
  }).join('');
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>姓名</th><th>阅读</th><th>确认</th><th>提交材料</th><th>报名</th><th>操作（代操作留痕）</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

async function viewNoticeDetail(id) {
  const n = await api('/api/notices/' + id);
  const p = n.perms, cfg = n.receipt_config || {};
  const updates = n.updates.length ? `<div class="card pad"><div class="section-title">变更与催办记录</div>${n.updates.map((u) => `<div class="list-item"><span class="pill ${u.type === '催办' ? 'info' : 'warn'} row-pill">${esc(u.type)}</span><div class="grow"><div class="li-sub" style="white-space:pre-wrap">${esc(u.content)}</div><div class="tiny muted">${esc(u.by_name || '')} · ${fmt(u.created_at)}</div></div></div>`).join('')}</div>` : '';
  const manage = [];
  if (p.can_review) manage.push(`<button class="btn" data-act="reviewNotice" data-id="${n.id}" data-approve="1">通过并发布</button><button class="btn ghost" data-act="reviewNotice" data-id="${n.id}" data-approve="0">退回修改</button>`);
  if (p.can_publish && n.status === 'draft') manage.push(`<button class="btn" data-act="publishNotice" data-id="${n.id}">${n.urgency !== '普通' ? '提交审核' : '发布'}</button>`);
  if (p.can_manage && ['published', 'closed'].includes(n.status)) {
    if (n.stats.enabled && n.stats.enabled.confirm) manage.push(`<button class="btn ghost sm" data-act="remind" data-id="${n.id}" data-scope="unconfirmed">催未确认（${n.stats.total - n.stats.confirmed - n.stats.exempt}）</button>`);
    if (n.stats.enabled && n.stats.enabled.submit) manage.push(`<button class="btn ghost sm" data-act="remind" data-id="${n.id}" data-scope="unsubmitted">催未交（${n.stats.not_submitted + n.stats.needs_fix}）</button>`);
    manage.push(`<button class="btn ghost sm" data-act="remind" data-id="${n.id}" data-scope="unread">催未读（${n.stats.total - n.stats.read}）</button>`);
  }
  if (p.can_manage && n.status === 'published') manage.push(`<button class="btn ghost sm" data-act="closeNotice" data-id="${n.id}">关闭（截止）</button>`);
  if (p.can_manage) manage.push(`<button class="btn ghost sm" data-act="noticeUpdate" data-id="${n.id}">补充 / 变更 / 撤回</button>`);
  if (p.can_export) manage.push(`<a class="btn ghost sm" href="/api/notices/${n.id}/export.csv">导出回执 CSV</a>`);
  if (p.can_escalate && n.stats.overdue) manage.push(`<button class="btn danger sm" data-act="escalate" data-id="${n.id}">逾期紧急：通报辅导员</button>`);
  if (isPresident() && ['closed', 'reported', 'withdrawn'].includes(n.status)) manage.push(`<button class="btn sm" data-act="archiveNotice" data-id="${n.id}">归档</button>`);

  return `<div class="crumb"><a href="#/notices">通知</a> / ${esc(n.no || '')}</div>
  <div class="chips-line"><span class="pill accent row-pill">${esc(n.category)}</span>
    ${n.urgency !== '普通' ? pill(n.urgency, n.urgency === '紧急' ? 'danger' : 'warn') : ''}
    ${pill(NOTICE_STATUS[n.status] || n.status, n.status === 'pending_review' ? 'warn' : (n.status === 'published' ? 'ok' : ''))}
    ${pill(n.visibility === '全班' ? '全班可见' : '班委可见')}
    ${n.stats.overdue ? pill('已过截止', 'danger') : pill(left(n.due_at), 'warn')}</div>
  <h1 class="detail-title">${esc(n.title)}</h1>
  <div class="notice-meta mb"><span>归口：${esc(POS[n.owner_code] || n.owner_code)} ${esc(n.owner_name || '')}</span><span>发布：${fmt(n.published_at, true)}</span><span>截止：${fmt(n.due_at, true)}</span></div>

  <div class="split">
    <div class="stack">
      <div class="card pad">
        <div class="section-title">来源与原文</div>
        <dl class="kv">
          <dt>来源系统</dt><dd>${esc(SOURCE[n.source_system] || n.source_system || '—')}${n.received_channel ? `（${esc(n.received_channel)}）` : ''}</dd>
          <dt>原文标题</dt><dd>${esc(n.source_title || '—')}</dd>
          ${n.source_doc_no ? `<dt>文号</dt><dd>${esc(n.source_doc_no)}</dd>` : ''}
          ${n.source_url ? `<dt>原文链接</dt><dd><a class="link" href="${esc(n.source_url)}" target="_blank" rel="noopener">${esc(n.source_url)}</a></dd>` : ''}
          <dt>来源发布时间</dt><dd>${fmt(n.source_published_at, true)}</dd>
        </dl>
        <hr class="sep">
        <div class="section-title">通知正文</div>
        <div class="pre">${esc(n.body || '（无正文）')}</div>
      </div>

      ${n.receipts.length ? `<div class="card pad"><div class="section-title">回执明细 <span class="sub">仅归口、班长、督导可见；代操作会留痕</span></div>${receiptsTable(n)}</div>` : ''}
      ${updates}
    </div>

    <div class="stack">
      ${n.receipt || S.me.kind === 'supervisor' ? `<div class="card pad"><div class="section-title">我的回执 <span class="sub">${esc(S.me.name)}</span></div>${receiptPanel(n)}</div>` : ''}

      <div class="card pad"><div class="section-title">回执统计 <span class="sub">全班聚合</span></div>${statsCard(n)}
        ${n.receipts.length && n.stats.enabled && n.stats.enabled.confirm ? `<div class="tiny muted" style="margin-top:8px">未确认名单见左侧「回执明细」。</div>` : ''}</div>

      ${manage.length ? `<div class="card pad"><div class="section-title">班委操作</div><div class="row wrap">${manage.join('')}</div></div>` : ''}

      ${p.can_manage ? `<div class="card pad"><div class="section-title">班级群文案</div>
        ${n.publish_text ? `<textarea class="input" id="pubText" rows="6" readonly>${esc(n.publish_text)}</textarea>
          <div class="row" style="margin-top:8px"><button class="btn soft sm" data-act="copyEl" data-target="pubText">复制到剪贴板</button><span class="tiny muted">复制后发到班级群（系统不自动发群）</span></div>`
          : '<div class="empty">发布后自动生成群文案（重要/紧急通知需班长先审核）。</div>'}</div>` : ''}
    </div>
  </div>`;
}

function viewNoticeNew() {
  const cats = (S.term && S.term.categories) || [];
  const myCodes = (S.me.codes || []).filter((c) => POS[c] && c !== 'counselor' && c !== 'head_teacher' && c !== 'mentor');
  const ownerOptions = (isPresident() ? Object.keys(POS).filter((c) => ROLE[c] && c !== 'counselor' && c !== 'head_teacher' && c !== 'mentor') : myCodes);
  return `<div class="crumb"><a href="#/notices">通知</a> / 转载入账</div>
  <div class="page-head"><div><h2>转载通知入账</h2><p>三条原则：保留来源（不篡改原文）、归口到人、只开必要的回执。重要/紧急或仅班委可见的通知提交班长审核后发布。</p></div></div>
  <form class="stack" data-form="noticeNew">
    <div class="card pad stack">
      <div class="section-title">① 来源与原文</div>
      <div class="form-grid">
        <label class="fld full">通知标题（班内展示）<input class="input" name="title" required placeholder="如：关于……的通知"></label>
        <label class="fld">来源系统
          <select class="input" name="source_system">${Object.keys(SOURCE).map((k) => `<option value="${k}">${esc(SOURCE[k])}</option>`).join('')}</select></label>
        <label class="fld">收到渠道 <input class="input" name="received_channel" placeholder="如：辅导员群 / 学院群 / 官网"></label>
        <label class="fld full">原文标题 <small>与班内标题不同时填写；不篡改原文</small><input class="input" name="source_title" placeholder="原文标题（可留空）"></label>
        <label class="fld">文号<input class="input" name="source_doc_no" placeholder="如有，如 河海学工〔2026〕xx 号"></label>
        <label class="fld">原文链接<input class="input" name="source_url" placeholder="https://..."></label>
        <label class="fld full">正文或说明 <small>建议注明「以原文为准」</small><textarea class="input" name="body" rows="5" placeholder="粘贴原文或写清要点…"></textarea></label>
      </div>
    </div>
    <div class="card pad stack">
      <div class="section-title">② 分类与归口</div>
      <div class="form-grid">
        <label class="fld">分类 <small>改变分类会自动切换默认归口</small>
          <select class="input" name="category" data-change="noticeCategory">${cats.map((c) => `<option value="${esc(c.name)}" data-owner="${c.owner}">${esc(c.name)}</option>`).join('')}</select></label>
        <label class="fld">归口岗位 <small>${isPresident() ? '班长可代任何岗位发布' : '只能选择本人岗位'}</small>
          <select class="input" name="owner_code" id="ownerSelect">${ownerOptions.map((c) => `<option value="${c}">${esc(POS[c] || c)}</option>`).join('')}</select></label>
        <label class="fld">紧急程度<select class="input" name="urgency"><option>普通</option><option>重要</option><option>紧急</option></select></label>
        <label class="fld">发布范围<select class="input" name="visibility"><option value="全班">全班（27 人）</option><option value="班委">仅班委</option></select></label>
      </div>
    </div>
    <div class="card pad stack">
      <div class="section-title">③ 回执与时限 <span class="sub">只开必要的回执类型</span></div>
      <div class="form-grid">
        <div class="stack" style="gap:8px">
          <label class="check"><input type="checkbox" name="r_read" checked> 需阅读</label>
          <label class="check"><input type="checkbox" name="r_confirm" checked> 需「确认收到」</label>
          <label class="check"><input type="checkbox" name="r_submit" id="chkSubmit" data-change="toggleSubmit"> 需提交材料
            <input class="input sm" name="submit_what" placeholder="要交什么，如：报名截图" style="margin-left:6px;padding:4px 8px;max-width:200px"></label>
          <label class="check" style="margin-left:22px"><input type="checkbox" name="r_review" checked> 提交后需要审核（通过 / 退回补正）</label>
          <label class="check"><input type="checkbox" name="r_signup" id="chkSignup" data-change="toggleSignup"> 报名接龙</label>
          <div class="row" style="margin-left:22px"><input class="input" name="signup_cap" placeholder="名额（留空=不限）" style="max-width:170px;padding:4px 8px"></div>
        </div>
        <div class="stack">
          <label class="fld">截止时间 <small>默认截止前 24 小时提醒一次</small><input class="input" type="datetime-local" name="due_at" required></label>
          <label class="fld">发布方式<select class="input" name="publish"><option value="now">立即发布（重要/紧急通知会自动转班长审核）</option><option value="draft">存为草稿</option></select></label>
          <div class="tiny muted">发布后会为每位应回执同学生成一条回执，并生成班级群文案。</div>
        </div>
      </div>
    </div>
    <div class="row"><button class="btn" type="submit">保存并继续</button><a class="btn ghost" href="#/notices">取消</a></div>
  </form>`;
}

/* ---------------- views: activities ---------------- */
function activityTypeChips(types, tc, total) {
  return [`<button type="button" class="chip ${!S.actType ? 'on' : ''}" data-act="actTypeFilter" data-type="">全部 ${total}</button>`]
    .concat(types.map((t) => `<button type="button" class="chip ${S.actType === t ? 'on' : ''}" data-act="actTypeFilter" data-type="${esc(t)}">${esc(t)} ${tc[t] || 0}</button>`)).join('');
}

async function viewActivities() {
  const params = new URLSearchParams();
  if (S.actType) params.set('type', S.actType);
  const d = await api('/api/activities' + (params.toString() ? '?' + params.toString() : ''));
  const types = d.types || [];
  const tc = d.type_counts || {};
  const totalAll = Object.values(tc).reduce((a, b) => a + b, 0);
  const live = d.activities.filter((a) => ['published', 'ongoing', 'wrapup'].includes(a.status));
  const draft = d.activities.filter((a) => a.status === 'draft');
  const arch = d.activities.filter((a) => a.status === 'archived');
  const grid = (arr) => `<div class="grid g3">${arr.map(actCard).join('')}</div>`;
  const sec = (title, arr, sub) => arr.length ? `<div class="card pad"><div class="row between wrap" style="margin-bottom:10px"><h2 style="font-size:15px;margin:0">${title} <span class="muted small" style="font-weight:400">${arr.length} 项${sub ? ' · ' + sub : ''}</span></h2></div>${grid(arr)}</div>` : '';
  const chips = `<div class="card pad"><div class="row wrap" style="gap:8px;align-items:center"><span class="small muted">按类别归档：</span><div class="chips">${activityTypeChips(types, tc, totalAll)}</div>${S.actType ? '<span class="grow"></span><button class="btn ghost sm" type="button" data-act="actTypeFilter" data-type="">查看全部类别</button>' : ''}</div></div>`;
  let body;
  if (S.actType) {
    const ark = arch.length ? `<details class="card pad" ${live.length || draft.length ? '' : 'open'}><summary style="cursor:pointer;font-weight:700">已归档 ${arch.length} 项 <span class="muted small" style="font-weight:400">（点击展开）</span></summary><div style="margin-top:10px">${grid(arch)}</div></details>` : '';
    body = `${chips}
      ${sec('进行中 / 可报名', live, '全员默认参加或限额报名')}
      ${sec('策划中', draft, '待发布草稿')}
      ${ark}
      ${(!live.length && !draft.length && !arch.length) ? '<div class="empty">该类别暂无活动</div>' : ''}`;
  } else {
    const typeSections = types.map((t) => {
      const arr = d.activities.filter((a) => a.type === t && a.status === 'archived');
      return arr.length ? `<div class="card pad">
        <div class="row between wrap" style="margin-bottom:10px"><h2 style="font-size:15px;margin:0">${esc(t)} <span class="muted small" style="font-weight:400">已归档 ${arr.length} 项</span></h2><button class="btn ghost sm" type="button" data-act="actTypeFilter" data-type="${esc(t)}">只看「${esc(t)}」→</button></div>
        ${grid(arr)}</div>` : '';
    }).join('');
    const draftsCard = draft.length ? `<details class="card pad"><summary style="cursor:pointer;font-weight:700">策划中 ${draft.length} 项 <span class="muted small" style="font-weight:400">（点击展开）</span></summary><div style="margin-top:10px">${grid(draft)}</div></details>` : '';
    body = `${chips}
      ${sec('进行中 / 可报名', live, '全员默认参加或限额报名')}
      ${draftsCard}
      <div class="page-head" style="margin:6px 0 0"><div><h2 style="font-size:17px">已归档活动 <span class="muted small" style="font-weight:400">共 ${arch.length} 项 · 按 ${types.length} 个类别归档</span></h2><p class="small muted">按活动类别分区展示；策划书与资料文件可在活动详情页查看，也可在「资料文件」中按活动筛选。</p></div></div>
      ${typeSections || '<div class="empty">暂无已归档活动</div>'}`;
  }
  return `<div class="page-head">
      <div><h2>活动</h2><p>活动按 10 个类别归档展示，分为进行中 / 策划中 / 已归档；点击活动查看流程、参与名单与关联的策划书、资料。</p></div>
      ${isCommittee() ? `<a class="btn" href="#/activity/new">＋ 发起活动</a>` : ''}
    </div>
    <div class="stack">${body}</div>`;
}

function viewActivityNew() {
  const types = ['主题团日', '主题班会', '志愿服务', '班级团建', '学科竞赛与学业互助', '参观实践', '文体赛事', '联合活动', '心理健康活动', '其他'];
  return `<div class="crumb"><a href="#/activities">活动</a> / 发起活动</div>
  <div class="page-head"><div><h2>发起活动</h2><p>先存为草稿（策划中），发布后才生成参与名单。全员模式 = 27 人默认参加；限额模式 = 开放报名 + 候补。</p></div></div>
  <form class="card pad stack" data-form="activityNew">
    <div class="form-grid">
      <label class="fld full">活动名称<input class="input" name="title" required placeholder="如：“暖冬话成长”立冬茶话会"></label>
      <label class="fld">活动类型<select class="input" name="type">${types.map((t) => `<option>${t}</option>`).join('')}</select></label>
      <label class="fld">参与模式<select class="input" name="participation_mode"><option value="all">全员参与（默认参加，可请假）</option><option value="limited">限额报名（可设名额与候补）</option></select></label>
      <label class="fld">开始时间<input class="input" type="datetime-local" name="start_at"></label>
      <label class="fld">结束时间<input class="input" type="datetime-local" name="end_at"></label>
      <label class="fld">地点<input class="input" name="location" placeholder="如：致高楼 A508 / 待定（群内通知）"></label>
      <label class="fld">报名截止<input class="input" type="datetime-local" name="signup_deadline"></label>
      <label class="fld">名额（仅限额模式）<input class="input" name="capacity" type="number" min="1" placeholder="留空 = 不限"></label>
      <label class="fld full">说明 / 注意事项<textarea class="input" name="note" rows="3" placeholder="给参与同学的说明；安全提醒等"></textarea></label>
    </div>
    <div class="row"><button class="btn" type="submit">保存草稿</button><a class="btn ghost" href="#/activities">取消</a></div>
  </form>`;
}

async function viewActivityDetail(id) {
  const a = await api('/api/activities/' + id);
  const p = a.perms;
  const steps = a.milestone_meta.map((m) => `<span class="step ${m.done ? 'done' : ''}">${m.done ? '✓ ' : ''}${esc(m.label)}</span>`).join('');
  const m = a.mine;
  let mineCard = '';
  if (m) {
    const btns = [];
    if (['published', 'ongoing'].includes(a.status)) {
      if (a.participation_mode === 'limited') {
        if (['未报名', '已取消'].includes(m.signup_state)) btns.push(`<button class="btn sm" data-act="actSignup" data-id="${a.id}">报名</button>`);
        if (m.signup_state === '已报名') btns.push(`<button class="btn ghost sm" data-act="actCancel" data-id="${a.id}">取消报名</button>`);
        if (m.signup_state === '候补') btns.push(`<button class="btn ghost sm" data-act="actCancel" data-id="${a.id}">放弃候补</button>`);
        if (['未报名', '已报名', '候补'].includes(m.signup_state)) btns.push(`<button class="btn ghost sm" data-act="actLeave" data-id="${a.id}">请假</button>`);
      } else if (['已请假', '已取消'].includes(m.signup_state)) btns.push(`<button class="btn sm" data-act="actSignup" data-id="${a.id}">恢复参加</button>`);
      else btns.push(`<button class="btn ghost sm" data-act="actLeave" data-id="${a.id}">请假</button>`);
    }
    mineCard = `<div class="card pad"><div class="section-title">我的参与 <span class="sub">${esc(S.me.name)}</span></div>
      <div class="row wrap" style="gap:8px">${pill('参与：' + m.signup_state, m.signup_state === '已报名' ? 'ok' : (['已请假', '候补'].includes(m.signup_state) ? 'warn' : 'muted'))}
        ${m.signin_state ? pill('签到：' + m.signin_state, ['已签到', '补签'].includes(m.signin_state) ? 'ok' : 'warn') : ''}
        ${m.remark ? `<span class="tiny muted">${esc(m.remark)}</span>` : ''}</div>
      ${btns.length ? `<div class="row wrap" style="margin-top:10px">${btns.join('')}</div>` : ''}
      ${m.leave_reason ? `<div class="tiny muted" style="margin-top:8px">请假原因（仅负责人/班长/督导可见）：${esc(m.leave_reason)}</div>` : ''}</div>`;
  }
  let partCard;
  if (a.participants && a.participants.length) {
    const rows = a.participants.map((r) => {
      const opts = ['', '已签到', '迟到', '早退', '补签', '缺席'];
      const sel = `<select class="input" style="width:auto;padding:3px 8px;font-size:12px" data-change="checkin" data-aid="${a.id}" data-mid="${r.member_id}" ${p.can_checkin ? '' : 'disabled'}>
        ${opts.map((o) => `<option value="${o}" ${(r.signin_state || '') === o ? 'selected' : ''}>${o || '未登记'}</option>`).join('')}</select>`;
      return `<tr><td><b>${esc(r.name)}</b></td>
        <td>${pill(r.signup_state, r.signup_state === '已报名' ? 'ok' : (['已请假', '候补'].includes(r.signup_state) ? 'warn' : 'muted'))}${r.leave_reason ? `<div class="tiny muted">${esc(r.leave_reason)}</div>` : ''}${r.signup_state === '已请假' && r.leave_approved ? '' : ''}</td>
        <td>${sel}${r.remark && r.signin_state === '补签' ? `<div class="tiny muted">${esc(r.remark)}</div>` : ''}</td></tr>`;
    }).join('');
    partCard = `<div class="card pad"><div class="section-title">参与与签到 <span class="sub">${p.can_checkin ? '组织委员 / 活动负责人 / 班长可登记；补签须填原因并留痕' : '仅班委可操作，你可查看（班委视角）'}</span></div>
      ${p.can_checkin ? '<div class="tiny muted mb">变更签到状态后立即保存；活动归档前需先登记签到并填写总结。</div>' : ''}
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>姓名</th><th>参与状态</th><th>签到（勾选 / 补签）</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
  } else {
    const st = a.stats || {};
    partCard = `<div class="card pad"><div class="section-title">参与与签到</div>
      ${S.me.kind === 'supervisor' || isCommittee() ? `<div class="stat-row" style="margin-top:0"><span>参与登记 <b>${st.total}</b></span><span>已报名 <b>${st.signed_up}</b></span><span>候补 <b>${st.waitlist}</b></span><span>已请假 <b>${st.leave}</b></span><span>${st.recorded ? `实到 <b>${st.present}</b> · 出勤率 <b>${st.rate}%</b>` : '签到：未登记'}</span></div>
        ${a.status === 'draft' ? '<div class="tiny muted" style="margin-top:8px">草稿状态：发布后才会生成 27 人的参与名单。</div>' : '<div class="empty" style="margin-top:10px">本活动尚未生成参与名单或没有签到记录。</div>'}` : '<div class="empty">参与名单仅班委可见。</div>'}</div>`;
  }
  const outputs = a.outputs.length ? a.outputs.map((o) => `<div class="list-item"><span class="pill accent row-pill">${esc(o.type)}</span><div class="grow"><div class="li-title">${esc(o.title || '（无标题）')}</div><div class="li-sub pre" style="max-height:80px;overflow:hidden">${esc((o.content || '').slice(0, 160))}</div><div class="tiny muted">${esc(o.author_name || '')} · ${fmt(o.created_at)}</div></div></div>`).join('') : '<div class="empty">还没有总结 / 通讯稿。归档前至少需要一份「总结」。</div>';
  const actions = [];
  if (p.can_publish) actions.push(`<button class="btn" data-act="actPublish" data-id="${a.id}">发布活动（生成 27 人参与名单）</button>`);
  if (p.can_output) actions.push(`<button class="btn ghost sm" data-act="actOutput" data-id="${a.id}">＋ 添加总结 / 通讯稿</button>`);
  if (p.can_archive) actions.push(`<button class="btn sm" data-act="actArchive" data-id="${a.id}">归档</button>`);
  const summary = (a.summary_text && a.summary_text.trim()) ? `<div class="card pad"><div class="section-title">活动总结 <span class="sub">归档前必填（可由「总结」产出自动带入）</span></div>
      ${p.can_edit ? `<textarea class="input" id="sumText" rows="4" placeholder="约 400 字：活动概况、参与情况、亮点与不足…">${esc(a.summary_text)}</textarea><div class="row" style="margin-top:8px"><button class="btn soft sm" data-act="saveSummary" data-id="${a.id}">保存总结</button></div>` : `<div class="pre">${esc(a.summary_text)}</div>`}</div>` : (p.can_edit ? `<div class="card pad"><div class="section-title">活动总结 <span class="sub">归档前必填</span></div><textarea class="input" id="sumText" rows="4" placeholder="约 400 字：活动概况、参与情况、亮点与不足…"></textarea><div class="row" style="margin-top:8px"><button class="btn soft sm" data-act="saveSummary" data-id="${a.id}">保存总结</button></div></div>` : '');

  const docs = a.documents || [];
  const docsCard = `<div class="card pad"><div class="section-title">活动策划书 / 关联资料 <span class="sub">${docs.length} 份</span></div>
      ${docs.length ? docs.map((x) => `<div class="list-item"><span class="pill accent row-pill">${esc(x.category)}</span><div class="grow"><div class="li-title">${esc(x.title)}</div><div class="li-sub">${esc(x.file_name)} · ${humanSize(x.size)} · ${esc(x.uploader_name || '')} · ${fmt(x.created_at, true)}</div></div><div class="row wrap"><a class="btn soft sm" href="${x.download_url}" target="_blank" rel="noopener">下载</a>${(x.is_image || x.is_pdf) ? `<a class="btn ghost sm" href="${x.preview_url}" target="_blank" rel="noopener">预览</a>` : ''}</div></div>`).join('')
        : `<div class="empty">暂无关联的策划书或资料。归口班委可在「资料文件」上传时选择关联本活动。</div>`}
      <div class="row wrap" style="margin-top:8px"><a class="link small" href="#/documents?activity_id=${a.id}">在资料文件中查看本活动资料 →</a>${isCommittee() ? '<a class="link small" href="#/documents">上传 / 管理资料 →</a>' : ''}</div></div>`;

  return `<div class="crumb"><a href="#/activities">活动</a> / ${esc(a.no || '')}</div>
  <div class="chips-line"><span class="pill accent row-pill">${esc(a.type)}</span>${pill(ACT_STATUS[a.status] || a.status, a.status === 'published' ? 'ok' : (a.status === 'wrapup' ? 'warn' : 'muted'))}${pill(a.participation_mode === 'all' ? '全员参与' : '限额报名' + (a.capacity ? ' · ' + a.capacity + ' 人' : ''))}${pill(a.status === 'draft' ? '未发布' : left(a.signup_deadline || a.start_at))}</div>
  <h1 class="detail-title">${esc(a.title)}</h1>
  <div class="notice-meta mb"><span>时间：${a.start_at ? fmt(a.start_at, true) + (a.end_at ? ' – ' + fmt(a.end_at).slice(11) : '') : '待补'}</span><span>地点：${esc(a.location || '待补')}</span><span>负责人：${esc(a.lead_name || '—')}</span></div>

  <div class="stack">
    <div class="card pad"><div class="section-title">流程里程碑 <span class="sub">归档硬条件：已登记签到 + 已填写总结</span></div><div class="stepper">${steps}</div></div>

    <div class="split">
      <div class="stack">
        ${mineCard}
        ${partCard}
        <div class="card pad"><div class="section-title">产出：总结 / 通讯稿</div>${outputs}</div>
        ${summary}
      </div>
      <div class="stack">
        ${actions.length ? `<div class="card pad"><div class="section-title">操作</div><div class="row wrap">${actions.join('')}</div></div>` : ''}
        ${docsCard}
        ${a.album_id ? `<div class="card pad"><div class="section-title">活动相册</div><a class="btn soft sm" href="#/album/${a.album_id}">进入相册（上传 / 浏览 / 审核）</a></div>` : ''}
        <div class="card pad"><div class="section-title">说明</div>
          <div class="tiny muted">活动发布后自动创建相册；签到以组织委员/负责人勾选 + 补签留痕为主；PU 只登记申报记录，不算学时；归档后相册转为只读。活动与会议、通知的区别：活动有参与名单与签到。</div></div>
      </div>
    </div>
  </div>`;
}

/* ---------------- views: albums (群相册) ---------------- */
async function viewAlbums() {
  const d = await api('/api/albums');
  S._albums = d;
  const canCreate = has('publicity') || isPresident();
  const cards = d.albums.map((a) => `<div class="card album-card" style="cursor:default">
      <a href="#/album/${a.id}" style="display:block;text-decoration:none">
        <div class="album-cover">${a.cover ? `<img src="${a.cover}" alt="" loading="lazy">` : '<span>暂无封面</span>'}</div>
        <div class="album-info"><h4>${esc(a.title)}</h4>
          <div class="row wrap" style="margin-top:6px">${pill(a.type === 'activity' ? '活动相册' : '主题相册', 'accent')}${a.status === 'readonly' ? pill('只读') : ''}<span class="tiny muted">${a.count} 张${a.total > a.count ? '（另有 ' + (a.total - a.count) + ' 张仅班委可见）' : ''}</span></div></div>
      </a>
      ${a.can_manage ? `<div class="row wrap" style="padding:0 12px 10px"><button class="btn ghost sm" data-act="albumEdit" data-id="${a.id}">编辑</button>${a.type === 'theme' ? `<button class="btn danger sm" data-act="albumDelete" data-id="${a.id}">删除</button>` : ''}</div>` : ''}
    </div>`).join('');
  return `<div class="page-head">
      <div><h2>群相册</h2><p>班级群相册按相册分类管理照片：活动相册随活动自动创建，主题相册由宣传委员 / 班长创建；成员仅查看已通过审核的班内照片，受限照片仅班委与老师可见。</p></div>
      <div class="row wrap">${(isCommittee() || S.me.is_supervisor) ? '<a class="btn ghost" href="#/qq-album">从 QQ 群相册导入 →</a>' : ''}${canCreate ? `<button class="btn" data-act="newAlbum">＋ 新建主题相册</button>` : ''}</div>
    </div>
    ${cards ? `<div class="album-grid">${cards}</div>` : '<div class="empty">还没有相册。宣传委员或班长可新建主题相册，或发布活动自动创建活动相册。</div>'}`;
}

async function viewAlbumDetail(id) {
  const alb = await api('/api/albums/' + id);
  S._album = alb;
  const p = alb.perms;
  const photoCell = (ph) => {
    const flag = (p.is_committee && ph.review_state !== 'in_class') ? `<span class="flag">${pill(ph.review_state === 'pending_review' ? '待审核' : (ph.review_state === 'returned' ? '已退回' : ph.review_state), ph.review_state === 'pending_review' ? 'warn' : 'danger')}</span>` : (ph.sensitivity === 'restricted' ? '<span class="flag">' + pill('受限', 'danger') + '</span>' : (p.is_committee && ph.review_state === 'in_class' ? '<span class="flag">' + pill('班内可见', 'ok') + '</span>' : ''));
    return `<div class="photo-cell" data-act="lightbox" data-id="${ph.id}">
      <img src="${ph.url_display}" loading="lazy" alt="${esc(ph.caption || '')}">${flag}
      ${ph.caption ? `<div class="cap">${esc(ph.caption)}</div>` : ''}</div>`;
  };
  const upload = p.can_upload ? `<form class="card pad stack" data-form="photoUpload" data-album="${alb.id}">
      <div class="section-title">上传照片 <span class="sub">宣传委员、班长或该活动负责人可上传；上传后为「待审核」</span></div>
      <div class="form-grid">
        <label class="fld full">选择照片（可多选，jpg/png/webp）<input class="input" type="file" name="files" accept="image/jpeg,image/png,image/webp" multiple required></label>
        <label class="fld">统一图注（可留空后补）<input class="input" name="caption" maxlength="60" placeholder="如：班会现场"></label>
        <label class="fld">环节<input class="input" name="segment" placeholder="如：活动开始 / 交流分享 / 合影"></label>
        <label class="fld">场景标签<input class="input" name="tags" placeholder="如：合影、室内"></label>
        <label class="fld">入镜许可<select class="input" name="consent">${CONSENT.map((c) => `<option ${c === '未采集' ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      </div>
      <label class="check"><input type="checkbox" name="sensitivity" value="restricted"> 标记为受限（心理中心内部 / 私密场景，不可外发）</label>
      <div class="row wrap"><button class="btn" type="submit">上传</button><span class="tiny muted">自动生成 1600px 展示图、清除 EXIF/定位；外发需先「已同意」或「匿名不适用」。</span></div>
    </form>` : '';
  const manageBar = p.can_manage ? `<div class="card pad"><div class="row wrap" style="align-items:center">
      <span class="small muted">相册管理：</span>
      <button class="btn ghost sm" data-act="albumEdit" data-id="${alb.id}">编辑相册名</button>
      <button class="btn ghost sm" data-act="albumToggle" data-id="${alb.id}" data-status="${alb.status === 'readonly' ? 'normal' : 'readonly'}">${alb.status === 'readonly' ? '设为可上传' : '设为只读'}</button>
      ${alb.type === 'theme' ? `<button class="btn danger sm" data-act="albumDelete" data-id="${alb.id}">删除相册</button>` : '<span class="tiny muted">活动相册由活动统一管理</span>'}
    </div></div>` : '';
  const reqs = alb.export_requests && alb.export_requests.length ? `<div class="card pad"><div class="section-title">外发单 <span class="sub">按渠道审核：公众号→班长；学院新媒体→辅导员；学院团委新媒体→助学导师</span></div>
      ${alb.export_requests.map((r) => `<div class="list-item"><span class="pill ${r.state === 'approved' ? 'ok' : (r.state === 'rejected' ? 'danger' : 'warn')} row-pill">${r.state === 'pending' ? '待审核' : (r.state === 'approved' ? '已通过' : (r.state === 'rejected' ? '已驳回' : r.state))}</span>
        <div class="grow"><div class="li-title">${esc(r.no)} · ${esc(r.channel_name)} · ${esc(r.caption || '（无图注）')}</div>
        <div class="li-sub">用途：${esc(r.purpose)} ｜ 申请人：${esc(r.requester_name || '')} ｜ ${fmt(r.created_at)}${r.review_note ? ' ｜ 审核意见：' + esc(r.review_note) : ''}</div></div>
        <div class="row wrap">${r.can_decide ? `<button class="btn sm" data-act="decideExport" data-id="${r.id}" data-approve="1">通过</button><button class="btn danger sm" data-act="decideExport" data-id="${r.id}" data-approve="0">驳回</button>` : ''}
          ${r.can_download ? `<a class="btn soft sm" href="/api/photo-export-requests/${r.id}/download">下载水印版</a>` : ''}</div></div>`).join('')}</div>` : '';
  const pendingHint = p.is_committee && alb.counts.pending ? `<div class="banner info">有 ${alb.counts.pending} 张照片「待审核」，成员暂不可见。${p.can_review ? '点击照片即可通过 / 退回。' : '请等待宣传委员或班长审核。'}</div>` : '';
  return `<div class="crumb"><a href="#/albums">群相册</a> / ${esc(alb.no || '')}</div>
  <div class="page-head"><div><h2>${esc(alb.title)}</h2>
    <p>${alb.type === 'activity' ? '活动相册' : '主题相册'} · 班内可见 ${alb.counts.in_class} 张${p.is_committee ? ` · 待审核 ${alb.counts.pending} 张${alb.counts.returned ? ' · 已退回 ' + alb.counts.returned + ' 张' : ''}` : ''}${alb.status === 'readonly' ? ' · 只读' : ''}${alb.activity_id ? ` · <a class="link" href="#/activity/${alb.activity_id}">查看活动</a>` : ''}</p></div>
    ${p.can_review ? '<span class="pill accent">你是审核人：可审核班内可见 / 退回</span>' : ''}</div>
  <div class="stack">
    ${pendingHint}
    ${manageBar}
    ${upload}
    ${alb.photos.length ? `<div class="photo-grid">${alb.photos.map(photoCell).join('')}</div>` : `<div class="empty">${p.can_upload ? '还没有照片，上传第一张吧。' : '暂无照片。'}</div>`}
    ${reqs}
    <div class="card pad"><div class="section-title">权限说明</div>
      <div class="tiny muted">· 班内浏览：全班同学（仅已通过审核且非受限的照片）。　· 原图下载：宣传委员 / 班长（督导经审批），每次留痕。　· 外发：宣传委员或活动负责人提交申请 → 渠道审核人通过 → 生成带「2026级软件工程2班 · 班内留存」水印的版本；受限照片与许可未确认的照片会被拦截。　· 图注由人填写，系统不编造。</div></div>
  </div>`;
}

/* ---------------- views: members ---------------- */
async function viewMembers() {
  const d = await api('/api/members');
  const committee = d.members.filter((m) => m.codes.some((c) => c in ROLE));
  const cards = committee.map((m) => {
    const code = m.codes.find((c) => c in ROLE);
    const r = ROLE[code] || { duty: '', boundary: '' };
    const seat = code === 'life' ? (m.seats.life === 'male' ? '（男）' : '（女）') : '';
    return `<div class="card role-card"><div class="rc-head">${avatar(m.name)}<div><h4>${esc(POS[code] || code)}${seat} · ${esc(m.name)}</h4><div class="tiny muted">${esc(m.political_status || '')}</div></div></div>
      <div class="duty-list">${esc(r.duty)}</div>
      <div class="boundary"><b>不做什么：</b>${esc(r.boundary.replace(/^不做什么：/, ''))}</div></div>`;
  }).join('');
  const roster = d.members.map((m) => `<tr><td><b>${esc(m.name)}</b></td><td>${esc(m.post)}</td><td>${esc(m.political_status || '—')}</td><td>${esc(m.student_no || '—')}</td><td>${esc(m.gender || '—')}</td></tr>`).join('');
  const sups = d.supervisors.map((s) => `<span class="pill accent row-pill">${esc(s.role)} · ${esc(s.name)}</span>`).join(' ');
  return `<div class="page-head"><div><h2>成员与班委</h2><p>${d.members.length} 名同学（全部为团员）、10 个班委岗位；辅导员、班导师与助学导师共同指导班级。职责与边界写入页面，作为履职依据。</p></div>
      ${isPresident() ? '<a class="btn ghost" href="#/admin">成员与岗位管理 →</a>' : ''}</div>
  <div class="stack">
    <div class="row wrap"><span class="muted small">老师 / 助学导师：</span>${sups || '—'}</div>
    <div class="grid g2">${cards}</div>
    <div class="card pad"><div class="section-title">全班名册 <span class="sub">${d.members.length} 人 · 均为团员 · 学号、性别与名单来源见下方说明</span></div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>姓名</th><th>岗位 / 身份</th><th>政治面貌</th><th>学号</th><th>性别</th></tr></thead><tbody>${roster}</tbody></table></div>
      <div class="tiny muted" style="margin-top:8px">名单来源：${esc(d.roster_source || '名单来源于教务系统学生信息导出。')}</div></div>
  </div>`;
}

/* ---------------- views: documents (资料文件) ---------------- */
async function viewDocuments() {
  const params = new URLSearchParams();
  if (S.docsCat) params.set('category', S.docsCat);
  if (S.docsOwner) params.set('owner_code', S.docsOwner);
  if (S.docsQ) params.set('q', S.docsQ);
  if (S.docsAct) params.set('activity_id', S.docsAct);
  const [d, acts] = await Promise.all([api('/api/documents' + (params.toString() ? '?' + params.toString() : '')), api('/api/activities')]);
  S._docs = d;
  S._docsActs = acts.activities || [];
  const p = d.perms;
  const allowedCats = p.is_president ? d.categories : Array.from(new Set((d.my_codes || []).flatMap((c) => Object.keys(d.category_owners).filter((k) => d.category_owners[k].code === c)).concat(['其他'])));
  const catOpts = (allowedCats.length ? allowedCats : d.categories).map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
  const ownerOpts = p.is_president ? d.owners.map((o) => `<option value="${o.code}" ${o.code === 'president' ? 'selected' : ''}>${esc(o.label)}</option>`).join('') : (d.my_codes || []).map((c) => `<option value="${c}">${esc(POS[c] || c)}</option>`).join('');
  const actOpts = (sel) => `<option value="">不关联活动</option>${S._docsActs.map((a) => `<option value="${a.id}" ${String(sel || '') === String(a.id) ? 'selected' : ''}>${esc(a.type)} · ${esc(a.title)}</option>`).join('')}`;
  const uploadForm = p.can_upload ? `<details class="card pad" ${d.activity_id ? 'open' : ''}><summary style="cursor:pointer;font-weight:700">＋ 上传资料文件 <span class="muted small" style="font-weight:400">按班委岗位职责归档，单文件不超过 20MB</span></summary>
      <form data-form="docUpload" class="stack" style="margin-top:12px;gap:10px">
        <div class="form-grid">
          <label class="fld">资料标题（留空则用文件名）<input class="input" name="title" maxlength="120" placeholder="如：2026-2027-1 班级课表"></label>
          <label class="fld">资料分类<select class="input" name="category" id="docCatSel" data-change="docCatPick">${catOpts}</select></label>
          ${p.is_president ? `<label class="fld">归口岗位<select class="input" name="owner_code" id="docOwnerSel">${ownerOpts}</select></label>` : `<input type="hidden" name="owner_code" value="${esc((d.my_codes || [])[0] || '')}">`}
          <label class="fld">可见范围<select class="input" name="visibility"><option value="全班">全班可见</option><option value="班委">仅班委与老师</option></select></label>
          <label class="fld full">关联活动（选填，如活动策划书）<select class="input" name="activity_id">${actOpts(d.activity_id || '')}</select></label>
          <label class="fld full">资料说明（选填）<input class="input" name="description" maxlength="600" placeholder="来源、用途、注意事项等"></label>
          <label class="fld full">选择文件 <input class="input" type="file" name="file" required></label>
        </div>
        <div class="row wrap"><button class="btn" type="submit">上传并保存</button><span class="tiny muted">支持 doc/pdf/xls/ppt/txt/图片/压缩包等；禁止可执行脚本。${p.is_president ? '' : '分类需与本岗位职责一致。'}</span></div>
      </form></details>` : '';
  const catChips = [`<button type="button" class="chip ${!S.docsCat ? 'on' : ''}" data-act="docCatFilter" data-cat="">全部 ${d.stats.total}</button>`].concat(d.categories.map((c) => d.cat_counts[c] ? `<button type="button" class="chip ${S.docsCat === c ? 'on' : ''}" data-act="docCatFilter" data-cat="${esc(c)}">${esc(c)} ${d.cat_counts[c]}</button>` : '')).join('');
  const actName = (id) => { const a = S._docsActs.find((x) => x.id === Number(id)); return a ? a.title : ''; };
  const actChip = d.activity_id ? `<button type="button" class="chip on" data-act="docActFilter" data-id="">按活动筛选：${esc(actName(d.activity_id) || ('#' + d.activity_id))} ✕</button>` : '';
  const rows = d.documents.map((x) => `<tr>
      <td><b>${esc(x.title)}</b><div class="tiny muted">${esc(x.description || '—')}</div></td>
      <td>${pill(x.category, 'accent')}</td>
      <td>${x.activity_id ? `<a class="link small" href="#/activity/${x.activity_id}">${esc(x.activity_title || ('活动 #' + x.activity_id))}</a>` : '<span class="muted small">—</span>'}</td>
      <td>${esc(x.owner_name || '—')}</td>
      <td><span class="tiny">${esc(x.file_name)}</span><div class="tiny muted">${humanSize(x.size)} · ${esc(x.uploader_name)} · ${fmt(x.created_at, true)}</div></td>
      <td>${pill(x.visibility === '全班' ? '全班可见' : '仅班委/老师', x.visibility === '全班' ? 'ok' : 'warn')}</td>
      <td><div class="row wrap">
        <a class="btn soft sm" href="${x.download_url}" target="_blank" rel="noopener">下载</a>
        ${(x.is_image || x.is_pdf) ? `<a class="btn ghost sm" href="${x.preview_url}" target="_blank" rel="noopener">预览</a>` : ''}
        ${x.can_manage ? `<button class="btn ghost sm" data-act="docEdit" data-id="${x.id}">编辑</button><button class="btn danger sm" data-act="docDelete" data-id="${x.id}">删除</button>` : ''}
      </div></td></tr>`).join('');
  return `<div class="page-head"><div><h2>资料文件</h2><p>班委按岗位职责上传与管理资料（学习资料、团务材料、活动材料、宣传素材、生活/心理/文艺/体育资料、班级制度等），全班按权限查看和下载；活动策划书可按类别归档并关联对应活动。</p></div>
      <div class="tiny muted">共 ${d.stats.total} 份 · ${humanSize(d.stats.bytes)}${d.stats.linked_activity ? ' · 已关联活动 ' + d.stats.linked_activity + ' 份' : ''}</div></div>
  <div class="stack">
    ${uploadForm}
    <div class="card pad">
      <div class="row between wrap" style="gap:8px">
        <div class="chips">${catChips}${actChip}</div>
        <div class="row wrap">
          <select class="input" style="width:auto;max-width:240px" data-change="docActFilter"><option value="">全部活动</option>${S._docsActs.map((a) => `<option value="${a.id}" ${String(S.docsAct) === String(a.id) ? 'selected' : ''}>${esc(a.type)} · ${esc(a.title)}</option>`).join('')}</select>
          <select class="input" style="width:auto" data-change="docOwnerFilter"><option value="">全部归口岗位</option>${d.owners.map((o) => `<option value="${o.code}" ${S.docsOwner === o.code ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>
          <input class="input" style="width:180px" placeholder="搜索资料…" value="${esc(S.docsQ || '')}" data-change="docSearch">
        </div>
      </div>
      <div class="tbl-wrap" style="margin-top:10px"><table class="tbl" style="min-width:1060px"><thead><tr><th>资料</th><th>分类</th><th>关联活动</th><th>归口</th><th>文件 / 上传</th><th>可见范围</th><th>操作</th></tr></thead><tbody>${rows || '<tr><td colspan="7"><div class="empty">暂无资料文件</div></td></tr>'}</tbody></table></div>
    </div>
    ${d.notice_id ? `<div class="tiny muted">当前仅显示关联通知 #${esc(d.notice_id)} 的附件；<a class="link" href="#/documents" data-act="docCatFilter" data-cat="">查看全部资料 →</a></div>` : ''}
  </div>`;
}

/* ---------------- views: links (网址导航) ---------------- */
async function viewLinks() {
  const params = new URLSearchParams();
  if (S.linksCat) params.set('category', S.linksCat);
  if (S.linksQ) params.set('q', S.linksQ);
  const d = await api('/api/links' + (params.toString() ? '?' + params.toString() : ''));
  S._links = d;
  const chips = [`<button type="button" class="chip ${!S.linksCat ? 'on' : ''}" data-act="linkCatFilter" data-cat="">全部 ${d.stats.total}</button>`].concat(d.categories.map((c) => d.cat_counts[c] ? `<button type="button" class="chip ${S.linksCat === c ? 'on' : ''}" data-act="linkCatFilter" data-cat="${esc(c)}">${esc(c)} ${d.cat_counts[c]}</button>` : '')).join('');
  const cards = d.links.map((l) => `<div class="card pad link-card">
      <div class="row between wrap" style="align-items:flex-start;gap:8px">
        <div class="grow"><div class="row wrap"><span class="pill accent row-pill">${esc(l.category)}</span>${l.pinned ? pill('置顶', 'warn') : ''}${l.owner_name ? `<span class="tiny muted">归口：${esc(l.owner_name)}</span>` : ''}</div>
          <h3 style="margin-top:6px"><a class="link" href="${esc(l.url)}" target="_blank" rel="noopener" data-act="linkOpen" data-id="${l.id}" data-url="${esc(l.url)}">${esc(l.title)} ↗</a></h3>
          <div class="tiny muted" style="word-break:break-all;margin-top:2px">${esc(l.url)}</div>
          ${l.description ? `<div class="small" style="margin-top:6px">${esc(l.description)}</div>` : ''}
        </div>
        <div class="row wrap">
          <button class="btn ghost sm" data-act="linkCopy" data-url="${esc(l.url)}">复制</button>
          ${l.can_manage ? `<button class="btn ghost sm" data-act="linkEdit" data-id="${l.id}">编辑</button><button class="btn danger sm" data-act="linkDelete" data-id="${l.id}">删除</button>` : ''}
        </div>
      </div>
      <div class="tiny muted" style="margin-top:8px">${l.creator_name ? '添加：' + esc(l.creator_name) + ' · ' : ''}${fmt(l.created_at, true)} · 点击 ${l.click_count} 次</div>
    </div>`).join('');
  return `<div class="page-head"><div><h2>网址导航</h2><p>学校学院、教务教学、团学工作、第二课堂与学习资源入口统一管理，班委可维护，全班可直接访问。</p></div>
      ${d.perms.can_add ? `<button class="btn" data-act="linkNew">＋ 添加网址</button>` : ''}</div>
  <div class="stack">
    <div class="card pad"><div class="row between wrap" style="gap:8px"><div class="chips">${chips}</div>
      <input class="input" style="width:200px" placeholder="搜索名称 / 说明 / 网址…" value="${esc(S.linksQ || '')}" data-change="linkSearch"></div></div>
    ${cards ? `<div class="grid g2">${cards}</div>` : '<div class="empty">暂无网址，班委可点击「添加网址」录入常用链接。</div>'}
    <div class="tiny muted">已收录 ${d.stats.total} 个网址 · 置顶 ${d.stats.pinned} 个 · 累计点击 ${d.stats.clicks} 次。网址有效性由维护班委核对。</div>
  </div>`;
}

/* ---------------- views: timetable / schedule ---------------- */
const TT_WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
const TT_KIND_CLS = { '课程': 'accent', '通知': 'warn', '活动': 'ok', '会议': 'info', '公示': '' };

function homeTimetableCard(tt) {
  if (!tt) return '';
  const list = (tt.today || []).map((e) => `<a class="list-item" href="#/timetable?week=${tt.week || ''}" style="text-decoration:none">
      <span class="pill accent row-pill">${esc(e.periods || e.slot_label || '')}</span>
      <div class="grow"><div class="li-title">${esc(e.course)}</div><div class="li-sub">${esc(e.start_time)}–${esc(e.end_time)} · ${esc(e.teacher || '')} · ${esc(e.location || '')}</div></div></a>`).join('');
  const empty = tt.configured ? `<div class="ht-empty ht-empty-sm">${icon('checkCircle')}<b>今天没有课</b><span>可以安排自习或休息一下</span></div>` : '<div class="empty">课表尚未导入</div>';
  return `<div class="hcard hcard-tt">
    <div class="hcard-head">
      <div class="hcard-title">${icon('timetable')}<span>今日课表</span><em>${esc(tt.today_label || '')}${tt.week ? ` · 第 ${tt.week} 周` : ''}</em></div>
      <span class="tiny muted">本周 ${tt.week_count == null ? '—' : tt.week_count} 门次</span>
    </div>
    ${tt.configured ? (list || empty) : empty}
    <div class="row wrap" style="margin-top:8px"><a class="btn ghost sm" href="#/timetable">查看课表</a><a class="btn ghost sm" href="#/schedule">本周日程</a></div></div>`;
}

async function viewTimetable(weekParam) {
  const q = weekParam ? ('?week=' + encodeURIComponent(weekParam)) : '';
  const d = await api('/api/timetable' + q);
  const week = d.week, total = d.total_weeks, cw = d.current_week;
  const grid = {}; d.entries.forEach((e) => { const k = e.day + '-' + e.slot; (grid[k] = grid[k] || []).push(e); });
  const today = d.today || {};
  const headCells = d.days.map((day, i) => `<div class="tt-dayhead ${week === cw && today.weekday === i + 1 ? 'today' : ''}">${esc(day)}${week === cw && today.weekday === i + 1 ? '<small>今天</small>' : ''}</div>`).join('');
  const rows = d.slots.map((s) => {
    const cells = d.days.map((_, i) => {
      const list = grid[(i + 1) + '-' + s.slot] || [];
      const isToday = week === cw && today.weekday === i + 1;
      const inner = list.map((e) => `<div class="tt-course"><b>${esc(e.course)}</b><span>${esc(e.teacher || '')}</span><span>${esc(e.location || '')}</span><span class="tt-weeks">${esc(e.periods || '')} · ${esc(e.weeks_raw || '')}周</span></div>`).join('');
      return `<div class="tt-cell ${isToday ? 'today' : ''} ${list.length ? 'has' : ''}">${inner || '<span class="tt-none">—</span>'}</div>`;
    }).join('');
    return `<div class="tt-row"><div class="tt-slot"><b>${esc(s.label)}</b><span>${esc(s.periods)}</span><span class="tiny muted">${esc(s.start)}–${esc(s.end)}</span></div>${cells}</div>`;
  }).join('');
  const notes = d.notes && d.notes.length ? `<div class="card pad"><div class="section-title">课表备注 <span class="sub">共 ${d.notes.length} 条</span></div>${d.notes.map((n) => `<div class="list-item"><span class="pill row-pill">${esc(n.weeks_text || '')}</span><div class="grow"><div class="li-title">${esc(n.course)}</div><div class="li-sub">教师：${esc(n.teacher || '—')}</div></div></div>`).join('')}</div>` : '';
  const weekOpts = Array.from({ length: total }, (_, i) => i + 1).map((w) => `<option value="${w}" ${w === week ? 'selected' : ''}>第 ${w} 周${w === cw ? '（本周）' : ''}</option>`).join('');
  const todayList = (week === cw && (today.entries || []).length) ? `<div class="card pad"><div class="section-title">今日课程 <span class="sub">${esc(today.label || '')} · 第 ${week} 教学周</span></div>${today.entries.map((e) => `<div class="list-item"><span class="pill accent row-pill">${esc(e.periods || e.slot_label)}</span><div class="grow"><div class="li-title">${esc(e.course)}</div><div class="li-sub">${esc(e.start_time)}–${esc(e.end_time)} · ${esc(e.teacher || '')} · ${esc(e.location || '')}</div></div></div>`).join('')}</div>` : '';
  const importer = d.perms.can_import ? `<details class="card pad"><summary style="cursor:pointer;font-weight:700">导入 / 更新课表（.xls） <span class="muted small" style="font-weight:400">学委 / 班长可用</span></summary>
      <form data-form="ttImport" class="stack" style="margin-top:10px;gap:8px">
        <div class="form-grid">
          <label class="fld">课表文件（.xls 旧版二进制）<input class="input" type="file" name="file" accept=".xls" required></label>
        </div>
        <div class="tiny muted">将替换现有全部课表条目与备注；仅接受 .xls 课表文件，不接受 .xlsx / 图片。</div>
        <div class="row"><button class="btn sm" type="submit">导入并覆盖课表</button></div>
      </form></details>` : '';
  return `<div class="page-head"><div><h2>班级课表</h2><p>${esc(d.term)} · ${esc(d.week_label)} · 共 ${d.stats.week_courses} 门次课程（全学期 ${d.stats.total_entries} 条）</p></div>
      <div class="row wrap">
        <a class="btn ghost sm" href="#/timetable?week=${Math.max(1, week - 1)}" ${week <= 1 ? 'style="pointer-events:none;opacity:.45"' : ''}>← 上一周</a>
        <select class="input" style="width:auto" data-change="ttGo" aria-label="选择教学周">${weekOpts}</select>
        <a class="btn ghost sm" href="#/timetable?week=${Math.min(total, week + 1)}" ${week >= total ? 'style="pointer-events:none;opacity:.45"' : ''}>下一周 →</a>
        ${cw && week !== cw ? `<a class="btn soft sm" href="#/timetable?week=${cw}">回到本周（第 ${cw} 周）</a>` : ''}
      </div></div>
  <div class="stack">
    ${todayList}
    <div class="card pad tt-wrap"><div class="tt-grid">
      <div class="tt-row tt-head"><div class="tt-slot">节次</div>${headCells}</div>${rows}
    </div>
    ${d.entries.length ? '' : '<div class="empty" style="margin-top:10px">该教学周暂无课程安排</div>'}
    <div class="tiny muted" style="margin-top:8px">查看其它周用顶部周次选择或「上一周 / 下一周」。距今天：${esc(today.label || '')}。</div></div>
    ${notes}
    ${importer}
  </div>`;
}

async function viewSchedule(weekParam) {
  const q = weekParam ? ('?week=' + encodeURIComponent(weekParam)) : '';
  const d = await api('/api/schedule' + q);
  const week = d.week, total = d.total_weeks, cw = d.current_week;
  if (!d.configured) {
    return `<div class="page-head"><div><h2>班级日程</h2><p>按教学周汇总：课程 ＋ 截止通知 / 活动 / 会议 / 公示。</p></div></div>
      <div class="empty">尚未设置教学周起始日（第一教学周周一）。请班长在「管理设置」填写学期与校历后，这里会自动按周展示课程与班级事务。${isPresident() ? ' <a class="link" href="#/admin">前往管理设置 →</a>' : ''}</div>`;
  }
  const cnt = d.counts || {};
  const chips = Object.keys(cnt).map((k) => `<span class="pill ${TT_KIND_CLS[k] || ''} row-pill">${esc(k)} ${cnt[k]}</span>`).join('');
  const days = d.days.map((day) => {
    const items = day.items.length ? day.items.map((it) => `<a class="sched-item k-${esc(it.kind)}" href="${esc(it.link || '#/home')}">
        <span class="sched-time">${esc(it.time || '')}</span>
        <span class="dot"></span>
        <div class="grow"><div class="li-title">${esc(it.title)}</div><div class="li-sub">${esc(it.kind)}${it.sub ? ' · ' + esc(it.sub) : ''}</div></div>
        ${it.pill ? pill(it.pill, it.pill_cls || '') : ''}</a>`).join('') : '<div class="sched-empty">无安排</div>';
    return `<div class="card pad sched-day ${day.is_today ? 'today' : ''}">
      <div class="sched-dayhead"><div><b>${esc(day.weekday)}</b> <span class="muted small">${esc(day.date)}</span></div>${day.is_today ? pill('今天', 'accent') : `<span class="tiny muted">${day.items.length} 项</span>`}</div>
      <div class="stack" style="gap:6px;margin-top:8px">${items}</div></div>`;
  }).join('');
  const weekOpts = Array.from({ length: total }, (_, i) => i + 1).map((w) => `<option value="${w}" ${w === week ? 'selected' : ''}>第 ${w} 周${w === cw ? '（本周）' : ''}</option>`).join('');
  return `<div class="page-head"><div><h2>班级日程</h2><p>${esc(d.label)} · 课程按本周课表，事务按截止 / 开始日期汇总到对应教学周。</p></div>
      <div class="row wrap">
        <a class="btn ghost sm" href="#/schedule?week=${Math.max(1, week - 1)}" ${week <= 1 ? 'style="pointer-events:none;opacity:.45"' : ''}>← 上一周</a>
        <select class="input" style="width:auto" data-change="schGo" aria-label="选择教学周">${weekOpts}</select>
        <a class="btn ghost sm" href="#/schedule?week=${Math.min(total, week + 1)}" ${week >= total ? 'style="pointer-events:none;opacity:.45"' : ''}>下一周 →</a>
        ${cw && week !== cw ? `<a class="btn soft sm" href="#/schedule?week=${cw}">回到本周</a>` : ''}
      </div></div>
  <div class="stack">
    <div class="row wrap"><span class="muted small">本周合计：</span>${chips}<span class="grow"></span><a class="link small" href="#/timetable?week=${week}">查看课表 →</a></div>
    <div class="sched-grid">${days}</div>
    <div class="tiny muted">口径：课程 = 本周课表内当天的课程；通知 = 截止日期在当天（已发布/已关闭且你可查看）；活动 = 开始日期在当天（已发布/进行中/收尾中）；会议 = 已公布会议的开始日期；公示 = 公示期的最后一天。</div>
  </div>`;
}

/* ---------------- views: workbench ---------------- */
const WB_ROLES = ['president', 'secretary', 'academic', 'organizer', 'publicity', 'life', 'psych', 'arts', 'sports'];

function wbLinkItem(it) {
  return `<a class="list-item" href="${esc(it.link || '#/home')}" style="text-decoration:none"><span class="pill ${it.pill_cls || ''} row-pill">${esc(it.pill || '')}</span><div class="grow"><div class="li-title">${esc(it.title)}</div><div class="li-sub">${esc(it.sub || '')}</div></div><span class="muted">→</span></a>`;
}

function wbSection(sec, code, canAct) {
  const its = sec.items || [];
  const head = `<div class="section-title">${esc(sec.title)} ${sec.sub ? `<span class="sub">${esc(sec.sub)}</span>` : ''}</div>`;
  if (sec.kind === 'note') {
    return `<div class="card pad">${head}<div class="banner info"><span>${esc(sec.note || '')}</span></div></div>`;
  }
  const empty = `<div class="empty">${esc(sec.empty || '暂无内容')}</div>`;
  if (sec.kind === 'link' || sec.kind === 'notice' || sec.kind === 'activity' || sec.kind === 'appeal') {
    return `<div class="card pad">${head}${its.length ? its.map(wbLinkItem).join('') : empty}</div>`;
  }
  if (sec.kind === 'review_notice') {
    const body = its.length ? its.map((it) => `<div class="list-item"><span class="pill ${it.pill_cls || ''} row-pill">${esc(it.pill || '')}</span><div class="grow"><a class="li-title" href="${esc(it.link)}">${esc(it.title)}</a><div class="li-sub">${esc(it.sub || '')}</div></div>${canAct ? `<div class="row"><button class="btn sm" data-act="reviewNotice" data-id="${it.id}" data-approve="1">通过</button><button class="btn danger sm" data-act="reviewNotice" data-id="${it.id}" data-approve="0">退回</button></div>` : ''}</div>`).join('') : empty;
    return `<div class="card pad">${head}${body}</div>`;
  }
  if (sec.kind === 'desk_appeal') {
    const body = its.length ? its.map((it) => `<div class="list-item"><span class="pill ${it.pill_cls || ''} row-pill">${esc(it.pill || '')}</span><div class="grow"><a class="li-title" href="${esc(it.link)}">${esc(it.title)}</a><div class="li-sub">${esc(it.sub || '')}</div></div>${(canAct && it.can_accept) ? `<button class="btn sm" data-act="acceptAppeal" data-id="${it.id}">受理</button>` : ''}</div>`).join('') : empty;
    return `<div class="card pad">${head}${body}</div>`;
  }
  if (sec.kind === 'export_review') {
    const body = its.length ? its.map((it) => `<div class="list-item"><div class="grow"><a class="li-title" href="${esc(it.link || '#/albums')}">${esc(it.title)}</a><div class="li-sub">${esc(it.sub || '')}</div></div>${canAct ? `<div class="row"><button class="btn sm" data-act="decideExport" data-id="${it.id}" data-approve="1">通过</button><button class="btn danger sm" data-act="decideExport" data-id="${it.id}" data-approve="0">驳回</button></div>` : ''}</div>`).join('') : empty;
    return `<div class="card pad">${head}${body}</div>`;
  }
  if (sec.kind === 'league') {
    const rows = its.length ? its.map((it) => `<tr><td><b>${esc(it.title)}</b><div class="tiny muted">${esc((it.sub || '').split(' · ').slice(1).join(' · '))}</div></td><td>${esc((it.sub || '').split(' · ')[0] || '—')}</td><td>${canAct ? `<select class="input" style="width:auto;padding:3px 8px;font-size:12px" data-change="leagueState" data-id="${it.id}">${(sec.states || []).map((s) => `<option ${s === it.state ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>` : pill(it.state, it.state === '已完成' ? 'ok' : 'warn')}</td></tr>`).join('') : `<tr><td colspan="3"><div class="empty">${esc(sec.empty || '暂无团务记录')}</div></td></tr>`;
    const form = (canAct && sec.can_add) ? `<form data-form="leagueAdd" class="form-grid" style="margin-top:12px;align-items:end">
        <label class="fld">类型<select class="input" name="type">${['主题团日', '青年大学习', '推优入党', '组织生活会', '团费收缴', '团员教育评议', '其他'].map((t) => `<option>${t}</option>`).join('')}</select></label>
        <label class="fld">标题<input class="input" name="title" placeholder="如：12 月主题团日活动" required></label>
        <label class="fld">开展时间<input class="input" type="datetime-local" name="held_at"></label>
        <label class="fld">地点<input class="input" name="place" placeholder="如：致高楼 A508"></label>
        <label class="fld full">说明<input class="input" name="note" placeholder="应到/实到、主要内容等（仅登记，不认定学时）"></label>
        <div><button class="btn sm" type="submit">登记团务记录</button></div></form>` : '';
    return `<div class="card pad">${head}<div class="tbl-wrap"><table class="tbl"><thead><tr><th>团务事项</th><th>时间 · 地点</th><th>状态</th></tr></thead><tbody>${rows}</tbody></table></div>${form}</div>`;
  }
  if (sec.kind === 'pu') {
    const rows = its.length ? its.map((it) => `<tr><td><b>${esc(it.title)}</b>${it.activity_id ? `<div class="tiny muted">关联活动 #${it.activity_id}</div>` : ''}</td><td class="tiny muted">${esc(it.note || (it.sub || '').split(' · ').slice(1).join(' · ') || '—')}</td><td>${canAct ? `<select class="input" style="width:auto;padding:3px 8px;font-size:12px" data-change="puState" data-id="${it.id}">${(sec.states || []).map((s) => `<option ${s === it.state ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>` : pill(it.state, it.state === '已登记' ? 'ok' : (it.state === '未通过' ? 'danger' : 'warn'))}</td></tr>`).join('') : `<tr><td colspan="3"><div class="empty">${esc(sec.empty || '暂无 PU 申报记录')}</div></td></tr>`;
    const form = (canAct && sec.can_add) ? `<form data-form="puAdd" class="form-grid" style="margin-top:12px;align-items:end">
        <label class="fld">PU 项目名称<input class="input" name="item_name" placeholder="如：暖冬志愿服务活动" required></label>
        <label class="fld">分类<select class="input" name="category">${(sec.categories || ['其他']).map((c) => `<option>${esc(c)}</option>`).join('')}</select></label>
        <label class="fld">关联班级活动<select class="input" name="activity_id"><option value="">不关联</option>${(S._puActs || []).map((a) => `<option value="${a.id}">${esc(a.title)}</option>`).join('')}</select></label>
        <label class="fld">备注<input class="input" name="note" placeholder="仅登记申报状态，不认定学时 / 志愿时长"></label>
        <div><button class="btn sm" type="submit">登记 PU 申报</button></div></form>` : '';
    return `<div class="card pad">${head}<div class="tbl-wrap"><table class="tbl"><thead><tr><th>申报项目</th><th>备注</th><th>状态</th></tr></thead><tbody>${rows}</tbody></table></div>${form}</div>`;
  }
  if (sec.kind === 'task') {
    const body = its.length ? its.map((it) => `<div class="list-item"><span class="pill ${it.pill_cls || ''} row-pill">${esc(it.pill || it.state || '')}</span><div class="grow"><div class="li-title">${esc(it.title)}</div><div class="li-sub">${esc(it.sub || '')}${it.due_at ? ' · 截止 ' + fmt(it.due_at, true) : ''}</div></div>${canAct ? `<button class="btn ghost sm" data-act="roleTaskToggle" data-id="${it.id}" data-state="${it.state === '已完成' ? '待办' : '已完成'}">${it.state === '已完成' ? '恢复' : '完成'}</button>` : ''}</div>`).join('') : empty;
    const form = (canAct && sec.can_add) ? `<hr class="sep"><form data-form="roleTaskAdd" data-code="${code}" class="row wrap"><input class="input" name="title" placeholder="登记一条本岗位待办 / 记录…" style="flex:1;min-width:180px" required><input class="input" type="datetime-local" name="due_at" style="width:auto"><button class="btn sm" type="submit">添加</button></form>` : '';
    return `<div class="card pad">${head}${body}${form}</div>`;
  }
  return `<div class="card pad">${head}${empty}</div>`;
}

async function viewWorkbench(codeParam) {
  const d = await api('/api/workbench');
  if (!d.codes.length) return `<div class="empty">班委工作台仅班委与督导可见。当前身份：${esc(S.me.post_label || '成员')}。</div>`;
  const all = (isPresident() || S.me.is_supervisor) ? WB_ROLES : WB_ROLES.filter((c) => (d.committee_codes || []).includes(c));
  if (!all.length) return `<div class="empty">你的岗位暂无独立班委工作台入口。</div>`;
  let code = codeParam && all.includes(codeParam) ? codeParam : all[0];
  let w;
  try { w = await api('/api/workbench/' + code); }
  catch (e) { if (codeParam) { code = all[0]; w = await api('/api/workbench/' + code); } else throw e; }
  if (code === 'organizer' && w.perms.can_act) {
    try { S._puActs = (await api('/api/pu-records')).activities || []; } catch (e) { S._puActs = []; }
  }
  const tabs = all.length > 1 ? `<div class="tabs" style="max-width:100%;overflow:auto">${all.map((c) => `<button class="${c === code ? 'on' : ''}" data-act="wbTab" data-code="${c}">${esc(POS[c] || c)}</button>`).join('')}</div>` : '';
  const metrics = (w.metrics || []).map((m) => `<div class="card stat-card"><div class="lbl">${esc(m.label)}</div><div class="num">${esc(m.value)}</div>${m.sub ? `<div class="tiny muted">${esc(m.sub)}</div>` : ''}</div>`).join('');
  const integ = w.integration;
  let integCard = '';
  if (integ) {
    const syncBtn = integ.code === 'pu_pocket' ? `<button class="btn soft sm" data-act="syncPu">同步 PU 申报</button>` : (integ.code === 'zhihui_tuandjian' ? `<button class="btn soft sm" data-act="syncZhihui">同步智慧团建</button>` : `<a class="btn soft sm" href="#/qq-album">进入 QQ 群相册</a>`);
    integCard = `<div class="card pad"><div class="section-title">对接平台：${esc(integ.name)} <span class="sub">${esc(integ.mode_label)} · ${esc(integ.status)}</span></div>
      <div class="tiny muted" style="margin-bottom:8px">${esc(integ.last_message || '')}</div>
      <div class="row wrap">${integ.can_sync ? syncBtn : ''}<a class="btn ghost sm" href="#/integrations">平台配置与接入方式 →</a><span class="tiny muted">最近同步：${integ.last_sync_at ? fmt(integ.last_sync_at) : '尚未同步'}</span></div></div>`;
  }
  const sections = (w.sections || []).map((sec) => wbSection(sec, code, w.perms.can_act)).join('');
  return `<div class="page-head"><div><h2>班委工作台</h2><p>${esc(w.post)}视角${w.perms.readonly ? '（只读查看：你不是该岗位班委，仅班长 / 督导可查看）' : ''}。只列本岗位职责、对接接口与待办，不做排名与积分。</p></div></div>
  <div class="stack">
    ${tabs}
    <div class="card pad"><div class="row between wrap" style="align-items:flex-start;gap:12px">
        <div class="grow"><div class="row" style="gap:8px">${avatar(S.me.name)}<div><b>${esc(w.post)}工作台</b>${w.perms.holds ? ' ' + pill('我的岗位', 'ok') : ' ' + pill(w.perms.readonly ? '只读' : '班长代入', w.perms.readonly ? 'muted' : 'accent')}<div class="tiny muted">${esc(S.me.name)} · ${esc(S.me.post_label || '')}</div></div></div>
          <div class="duty-list" style="margin-top:8px">${esc(w.duty || '')}</div></div>
        <div class="boundary" style="max-width:420px"><b>不做什么：</b>${esc((w.boundary || '').replace(/^不做什么：/, ''))}</div></div></div>
    ${metrics ? `<div class="stat-cards">${metrics}</div>` : ''}
    ${integCard}
    <div class="grid g2" style="align-items:start">${sections}</div>
    <div class="card pad"><div class="section-title">数据范围说明</div><div class="tiny muted">本页仅显示该岗位可操作 / 可查看的内容与对接接口。二期受限台账（宿舍日/零报告、心理事件、学情统计、班费、推优票决）未在本期实现；按方案以独立库、独立授权、最小必要与限期删除处理。</div></div>
  </div>`;
}

/* ---------------- views: todos ---------------- */
async function viewTodos() {
  if (isGuest()) return `<div class="page-head"><div><h2>我的待办</h2><p>访客只读模式不提供个人待办；登录数据管理员后可使用待办与提醒。</p></div></div><div class="empty">当前为访客只读浏览，无个人待办。</div>`;
  const d = await api('/api/todos');
  const auto = d.items.filter((i) => i.kind !== '个人');
  const group = (k) => auto.filter((i) => i.kind === k);
  const sec = (title, items) => items.length ? `<div><div class="section-title">${title}</div>${items.map((i) => `<a class="list-item" href="${i.link}" style="text-decoration:none"><span class="pill ${i.urgent ? 'danger' : 'accent'} row-pill">${esc(i.kind)}</span><div class="grow"><div class="li-title">${esc(i.text)}</div><div class="li-sub">截止 ${fmt(i.due, true)} · ${left(i.due)}</div></div></a>`).join('')}</div>` : '';
  const personal = d.personal.map((t) => `<div class="list-item"><span class="pill ${t.state === '已完成' ? 'ok' : 'accent'} row-pill">${esc(t.state)}</span>
      <div class="grow"><div class="li-title" style="${t.state === '已完成' ? 'text-decoration:line-through;color:#8d89a3' : ''}">${esc(t.title)}</div>${t.due_at ? `<div class="li-sub">截止 ${fmt(t.due_at, true)}</div>` : ''}</div>
      <button class="btn ghost sm" data-act="todoToggle" data-id="${t.id}" data-state="${t.state === '已完成' ? '待办' : '已完成'}">${t.state === '已完成' ? '恢复' : '完成'}</button></div>`).join('');
  return `<div class="page-head"><div><h2>我的待办</h2><p>自动汇总：待阅读 / 待确认 / 待提交材料 / 待报名；另可添加个人待办。已归档与已撤回的通知不再出现。</p></div></div>
  <div class="split">
    <div class="stack">
      <div class="card pad stack">
        ${sec('待阅读', group('通知'))}${sec('待回执', group('回执'))}${sec('待提交材料', group('材料'))}${sec('待报名', group('报名'))}
        ${auto.length ? '' : '<div class="empty">没有来自通知的待办，做得不错。</div>'}
      </div>
    </div>
    <div class="stack">
      <div class="card pad"><div class="section-title">个人待办</div>
        ${personal || '<div class="empty">暂无个人待办</div>'}
        <hr class="sep">
        <form data-form="todoAdd" class="row"><input class="input" name="title" placeholder="添加一条个人待办…" required><button class="btn sm" type="submit">添加</button></form>
      </div>
    </div>
  </div>`;
}

/* ---------------- views: meetings ---------------- */
async function viewMeetings() {
  const d = await api('/api/meetings');
  return `<div class="page-head"><div><h2>会议与纪要</h2><p>已公布的两份纪要为真实资料（2026-10-17 第一次班委会议、2026-10-28 推优大会）的浓缩版；纪要要求结束 2 日内公布。</p></div></div>
  <div class="stack">${d.meetings.map((m) => `<a class="card pad" href="#/meeting/${m.id}" style="display:block">
      <div class="row wrap"><span class="pill accent row-pill">${esc(m.type)}</span>${pill(m.status === 'published' ? '已公布' : '草稿', m.status === 'published' ? 'ok' : 'muted')}<span class="grow"></span><span class="tiny muted">${fmt(m.start_at, true)}</span></div>
      <div class="notice-title">${esc(m.title)}</div>
      <div class="notice-meta"><span>主持：${esc(m.host_name || '—')}</span><span>记录：${esc(m.recorder_name || '—')}</span><span>审核：${esc(m.reviewer_name || '—')}</span><span>议定事项 ${m.decision_count} 项</span><span>${esc(m.location || '')}</span></div></a>`).join('') || '<div class="empty">暂无会议纪要</div>'}</div>`;
}
async function viewMeetingDetail(id) {
  const m = await api('/api/meetings/' + id);
  const dec = m.decisions.map((t, i) => `<div class="list-item"><span class="pill accent row-pill">${i + 1}</span><div class="grow li-title" style="font-weight:500">${esc(t)}</div></div>`).join('');
  return `<div class="crumb"><a href="#/meetings">会议与纪要</a> / ${esc(m.no || '')}</div>
  <div class="chips-line"><span class="pill accent row-pill">${esc(m.type)}</span>${pill(m.status === 'published' ? '已公布' : '草稿', m.status === 'published' ? 'ok' : 'muted')}</div>
  <h1 class="detail-title">${esc(m.title)}</h1>
  <div class="split">
    <div class="stack">
      <div class="card pad"><div class="section-title">纪要正文</div><div class="pre">${esc(m.minutes_text || '')}</div></div>
      <div class="card pad"><div class="section-title">议定事项 <span class="sub">${m.decisions.length} 项（可转待办——本期未实现自动转待办）</span></div>${dec || '<div class="empty">无</div>'}</div>
    </div>
    <div class="stack">
      <div class="card pad"><div class="section-title">会议信息</div>
        <dl class="kv"><dt>时间</dt><dd>${fmt(m.start_at, true)} – ${fmt(m.end_at).slice(11)}</dd><dt>地点</dt><dd>${esc(m.location || '—')}</dd>
          <dt>主持</dt><dd>${esc(m.host_name || '—')}</dd><dt>记录</dt><dd>${esc(m.recorder_name || '—')}</dd><dt>审核</dt><dd>${esc(m.reviewer_name || '—')}</dd>
          <dt>参会</dt><dd>${esc(m.attendees || '—')}</dd><dt>公布时间</dt><dd>${fmt(m.published_at, true)}</dd></dl></div>
    </div>
  </div>`;
}

/* ---------------- views: appeals ---------------- */
function appealRow(a) {
  return `<a class="card pad" href="#/appeal/${a.id}" style="display:block">
    <div class="row wrap"><span class="pill accent row-pill">${esc(a.category)}</span>${pill(a.state, a.state === '已归档' ? 'ok' : (a.state === '待受理' ? 'warn' : 'info'))}${a.anonymous ? pill('匿名') : ''}<span class="grow"></span><span class="tiny muted">${fmt(a.created_at, true)}</span></div>
    <div class="notice-title">${esc(a.title)}</div>
    <div class="notice-meta">${a.no ? `<span>${esc(a.no)}</span>` : ''}<span>${a.anonymous ? '匿名提交（不记录身份）' : '实名：' + esc(a.submitter_name || '')}</span>${a.due_at ? `<span>办理期限 ${fmt(a.due_at, true)}</span>` : ''}${a.closed_at ? `<span>关闭 ${fmt(a.closed_at)}</span>` : ''}</div></a>`;
}
async function viewAppeals() {
  const tab = S.appealTab;
  let list = [];
  if (isGuest()) {
    list = [];
  } else if (tab === 'mine') { const d = await api('/api/appeals?view=mine'); list = d.appeals; }
  else if (tab === 'desk' && isPresident()) { const d = await api('/api/appeals?view=desk'); list = d.appeals; }
  else if (tab === 'handled') { const d = await api('/api/appeals?view=handled'); list = d.appeals; }
  else { const d = await api('/api/appeals?view=mine'); list = d.appeals; }
  const tabs = [['mine', '我的诉求'], ['handled', '我办理的']];
  if (isPresident()) tabs.splice(1, 0, ['desk', '受理台']);
  const anon = S.anonAppeal;
  const anonHtml = anon ? `<div class="card pad"><div class="section-title">匿名查询结果 <span class="sub">${esc(anon.no)} · ${esc(anon.state)}</span></div>
      <div class="bold">${esc(anon.title)}</div><div class="pre small" style="margin:6px 0">${esc(anon.content)}</div>
      ${(anon.messages || []).map((m) => `<div class="msg ${m.sender_type === '提交人' ? 'mine' : ''}"><div class="m-meta">${esc(m.sender_name || m.sender_type)} · ${fmt(m.created_at)}</div>${esc(m.content)}</div>`).join('') || '<div class="tiny muted">暂无答复。</div>'}
      ${anon.state === '已归档' ? '<div class="tiny muted" style="margin-top:8px">该诉求已归档，如仍有问题可重新提交。</div>' : `<div class="tiny muted" style="margin-top:8px">你可凭回执码继续补充说明或关闭评价；系统不会记录你的身份。</div>
      <form data-form="appealAnonMsg" data-code="${esc(anon.code)}" class="stack" style="gap:6px;margin-top:6px"><textarea class="input" name="content" rows="2" placeholder="补充说明…（以匿名同学身份发送）" required></textarea>
        <div class="row"><button class="btn sm" type="submit">发送补充</button>${['已反馈', '已受理', '待受理'].includes(anon.state) ? `<button class="btn ghost sm" type="button" data-act="anonClose" data-code="${esc(anon.code)}">关闭并评价</button>` : ''}</div></form>`}</div>` : '';
  return `<div class="page-head"><div><h2>诉求与建议</h2><p>实名或匿名提交；班长 24 小时内受理并分派，受理后 7 天未反馈自动提醒（超期提醒在本期以页面「办理期限」标注体现）。心理困扰、宿舍矛盾、违纪举报请走线下渠道，不进本系统。</p></div>
      ${isGuest() ? '<span class="pill">访客只读 · 可凭回执码查询</span>' : '<button class="btn" data-act="newAppeal">＋ 提交诉求</button>'}</div>
  <div class="stack">
    ${isGuest() ? '<div class="tiny muted">当前为访客只读浏览：不展示个人诉求与办理台，也不能提交新诉求；如持有匿名回执码可在下方查询。</div>' : `<div class="tabs">${tabs.map(([k, l]) => `<button class="${tab === k ? 'on' : ''}" data-act="appealTab" data-tab="${k}">${l}</button>`).join('')}</div>`}
    ${isGuest() ? '' : (list.map(appealRow).join('') || '<div class="empty">暂无诉求</div>')}
    <div class="card pad"><div class="section-title">匿名诉求查询 <span class="sub">匿名提交后生成的 6 位回执码</span></div>
      <form data-form="appealLookup" class="row wrap"><input class="input" name="code" placeholder="输入回执码，如 A1B2C3" style="max-width:220px;text-transform:uppercase">
        <button class="btn ghost" type="submit">查询</button><span class="tiny muted">匿名诉求不记录身份、IP、UA，只凭回执码查看。</span></form>
      ${anonHtml}
    </div>
    <div class="card pad"><div class="section-title">不在系统内流转的事项</div><div class="tiny muted">心理困扰 → 心理委员 / 辅导员（心理事件台账，S4 机密，二期）；宿舍内部矛盾、违纪举报 → 辅导员 / 班主任线下处理；紧急情况请直接电话联系。本系统不为这些事项做公开台账。</div></div>
  </div>`;
}
async function viewAppealDetail(id) {
  const a = await api('/api/appeals/' + id);
  const p = a.perms;
  const msgs = a.messages.map((m) => `<div class="msg ${['提交人', '班长'].includes(m.sender_type) && S.me.id === a.submitter_id && m.sender_type === '提交人' ? 'mine' : ''}">
      <div class="m-meta">${esc(m.sender_name || m.sender_type)}（${esc(m.sender_type)}） · ${fmt(m.created_at)}</div><div class="pre">${esc(m.content)}</div></div>`).join('') || '<div class="empty">还没有沟通记录。班长受理后，办理人会在这里答复。</div>';
  const actions = [];
  if (p.can_accept) actions.push(`<button class="btn" data-act="acceptAppeal" data-id="${a.id}">受理（按分类默认归口）</button>`);
  if (p.can_assign && !p.can_accept) actions.push(`<button class="btn ghost sm" data-act="acceptAppeal" data-id="${a.id}">重新分派（按分类默认）</button>`);
  if (p.can_close) actions.push(`<button class="btn ghost" data-act="closeAppeal" data-id="${a.id}">关闭并评价</button>`);
  return `<div class="crumb"><a href="#/appeals">诉求与建议</a> / ${esc(a.no || '')}</div>
  <div class="chips-line"><span class="pill accent row-pill">${esc(a.category)}</span>${pill(a.state, a.state === '已归档' ? 'ok' : (a.state === '待受理' ? 'warn' : 'info'))}${a.anonymous ? pill('匿名') : ''}</div>
  <h1 class="detail-title">${esc(a.title)}</h1>
  <div class="notice-meta mb"><span>编号 ${esc(a.no)}</span><span>提交人：${esc(a.submitter_name || '')}</span><span>提交 ${fmt(a.created_at, true)}</span>${a.handler_name ? `<span>办理：${esc(POS[a.handler_code] || '')} ${esc(a.handler_name)}</span>` : ''}${a.due_at ? `<span>办理期限 ${fmt(a.due_at, true)}</span>` : ''}${a.satisfaction ? `<span>评价：${esc(a.satisfaction)}</span>` : ''}</div>
  <div class="split">
    <div class="stack">
      <div class="card pad"><div class="section-title">诉求内容</div><div class="pre">${esc(a.content)}</div>${a.contact ? `<div class="tiny muted" style="margin-top:8px">联系方式（仅办理人与班长可见）：${esc(a.contact)}</div>` : ''}
        ${a.anonymous && S.me.id === a.submitter_id ? `<div class="tiny muted" style="margin-top:6px">回执码：<span class="code-box">${esc(a.code)}</span>（仅你可见，请妥善保存）</div>` : ''}</div>
      <div class="card pad"><div class="section-title">沟通记录</div>${msgs}
        ${p.can_msg || p.can_reply ? `<hr class="sep"><form data-form="appealMsg" data-id="${a.id}" class="stack" style="gap:6px"><textarea class="input" name="content" rows="3" placeholder="${p.can_reply && !p.can_msg ? '填写答复内容，发送后状态变为「已反馈」' : '补充说明…'}" required></textarea><div class="row"><button class="btn sm" type="submit">发送</button></div></form>` : ''}
      </div>
    </div>
    <div class="stack">
      <div class="card pad"><div class="section-title">处理</div>${actions.length ? `<div class="row wrap">${actions.join('')}</div>` : '<div class="tiny muted">当前无需你操作。</div>'}
        <div class="tiny muted" style="margin-top:8px">办理人可见本条诉求；其他班委不可见；匿名诉求对班长也不显示提交人。</div></div>
      <div class="card pad"><div class="section-title">时间线</div>
        <div class="tl"><div class="tl-item"><div class="tl-date">${fmt(a.created_at)}</div>提交</div>${a.accepted_at ? `<div class="tl-item"><div class="tl-date">${fmt(a.accepted_at)}</div>受理</div>` : ''}${a.first_reply_at ? `<div class="tl-item"><div class="tl-date">${fmt(a.first_reply_at)}</div>首次反馈</div>` : ''}${a.closed_at ? `<div class="tl-item"><div class="tl-date">${fmt(a.closed_at)}</div>关闭（${esc(a.satisfaction || '未评价')}）</div>` : ''}</div></div>
    </div>
  </div>`;
}

/* ---------------- views: publicity ---------------- */
async function viewPublicity() {
  const d = await api('/api/publicity');
  return `<div class="page-head"><div><h2>公示</h2><p>推优结果公示 5 个工作日、班规修订 3 天、班费 3 天（二期）；公示期内可提异议，有异议转「有异议（处理中）」。推优不做在线投票，只做公示与归档。</p></div></div>
  <div class="stack">${d.publicity.map((p) => `<a class="card pad" href="#/publicity/${p.id}" style="display:block">
      <div class="row wrap"><span class="pill accent row-pill">${esc(p.type)}</span>${pill(p.state === 'publicizing' ? '公示中' : (p.state === 'archived' ? '已归档' : p.state), p.state === 'publicizing' ? 'warn' : 'ok')}<span class="grow"></span><span class="tiny muted">${esc(p.publish_start)} 至 ${esc(p.publish_end)}</span></div>
      <div class="notice-title">${esc(p.title)}</div>
      <div class="notice-meta"><span>${esc(p.no)}</span><span>异议 ${p.objection_count} 条</span></div></a>`).join('') || '<div class="empty">暂无公示</div>'}</div>`;
}
async function viewPublicityDetail(id) {
  const p = await api('/api/publicity/' + id);
  const objs = p.objections.length ? p.objections.map((o) => `<div class="list-item"><span class="pill ${o.state === 'pending' ? 'warn' : 'ok'} row-pill">${o.state === 'pending' ? '待处理' : '已答复'}</span><div class="grow"><div class="li-sub pre">${esc(o.content)}</div><div class="tiny muted">${esc(o.submitter_name || (o.submitter_id ? '' : '匿名'))} · ${fmt(o.created_at)}${o.reply ? ' · 答复：' + esc(o.reply) : ''}</div></div></div>`).join('') : '<div class="empty">暂无异议</div>';
  return `<div class="crumb"><a href="#/publicity">公示</a> / ${esc(p.no || '')}</div>
  <div class="chips-line"><span class="pill accent row-pill">${esc(p.type)}</span>${pill(p.state === 'publicizing' ? '公示中' : (p.state === 'archived' ? '已归档（生效）' : p.state), p.state === 'publicizing' ? 'warn' : 'ok')}${pill(p.publish_start + ' 至 ' + p.publish_end)}</div>
  <h1 class="detail-title">${esc(p.title)}</h1>
  <div class="split">
    <div class="stack"><div class="card pad"><div class="pre">${esc(p.content)}</div></div>
      <div class="card pad"><div class="section-title">异议 <span class="sub">${p.objections.length} 条</span></div>${objs}
        ${isGuest() ? '<div class="tiny muted" style="margin-top:8px">访客只读模式：公示内容可查看；异议提交仅对班级成员开放。</div>' : (p.state === 'publicizing' ? `<hr class="sep"><form data-form="objection" data-id="${p.id}" class="stack" style="gap:6px"><textarea class="input" name="content" rows="3" placeholder="在公示期内提交异议（实名；仅班长、归口与你自己可见）" required></textarea><div class="row"><button class="btn sm" type="submit">提交异议</button></div></form>` : '<div class="tiny muted" style="margin-top:8px">公示期已结束，不再接收异议。</div>')}</div>
    </div>
    <div class="stack"><div class="card pad"><div class="section-title">说明</div><div class="tiny muted">推优结果以 2026-10-28 推优大会纪要为准（16 名候选人、名额 4、有效票 24 张；策划书中的「22 名候选人、每人 6 票」仅作计划口径，不作为结果）。公示期满无异议后报学院团委备案。票决材料（选票、计票单）封存，不上传系统。</div></div></div>
  </div>`;
}

/* ---------------- views: admin ---------------- */
async function viewAdmin() {
  const d = await api('/api/admin');
  S._admin = d;
  const t = d.term, can = d.can_edit;
  const memberRows = d.members.map((m) => `<tr>
      <td><b>${esc(m.name)}</b>${m.note ? `<div class="tiny muted">${esc(m.note)}</div>` : ''}</td>
      <td>${esc(m.student_no || '—')}</td><td>${esc(m.gender || '—')}</td><td>${pill(m.political_status || '—', 'accent')}</td>
      <td>${esc(m.post_label)}</td>
      <td><div class="row wrap">${can ? `<button class="btn ghost sm" data-act="memberEdit" data-kind="student" data-id="${m.id}">编辑</button><button class="btn ghost sm" data-act="memberReset" data-id="${m.id}" data-name="${esc(m.name)}">重置密码</button><button class="btn danger sm" data-act="memberDelete" data-id="${m.id}" data-name="${esc(m.name)}">删除</button>` : '—'}</div></td></tr>`).join('');
  const supRows = d.supervisors.map((m) => `<tr><td><b>${esc(m.name)}</b></td><td>${pill(m.post_label, 'accent')}</td><td>${esc(m.note || '—')}</td>
      <td><div class="row wrap">${can ? `<button class="btn ghost sm" data-act="memberEdit" data-kind="supervisor" data-id="${m.id}">编辑</button><button class="btn ghost sm" data-act="memberReset" data-id="${m.id}" data-name="${esc(m.name)}">重置密码</button><button class="btn danger sm" data-act="assignDelete" data-id="${(m.assignments[0] || {}).id || ''}" data-name="${esc(m.name)}" data-label="岗位">免去角色</button><button class="btn danger sm" data-act="memberDelete" data-id="${m.id}" data-name="${esc(m.name)}">删除</button>` : '—'}</div></td></tr>`).join('');
  const roleCards = d.positions.map((pos) => {
    const holders = [];
    d.members.forEach((m) => m.assignments.filter((a) => a.code === pos.code).forEach((a) => holders.push({ ...a, name: m.name })));
    const holderHtml = holders.length ? holders.map((h) => `<div class="list-item"><div class="grow"><b>${esc(h.name)}</b>${pos.code === 'life' ? ` <span class="tiny muted">${h.seat === 'male' ? '男席' : '女席'}</span>` : ''}</div>${can ? `<button class="btn danger sm" data-act="assignDelete" data-id="${h.id}" data-name="${esc(h.name)}" data-label="${esc(pos.label)}">免去</button>` : ''}</div>`).join('') : '<div class="empty">暂无在岗</div>';
    return `<div class="card pad"><div class="row between wrap"><b>${esc(pos.label)}</b>${can ? `<button class="btn ghost sm" data-act="assignNew" data-code="${pos.code}">＋ 任命</button>` : ''}</div>
      <div style="margin-top:6px">${holderHtml}</div>
      <div class="tiny muted" style="margin-top:6px">${esc(pos.duty)}</div>
      <div class="tiny muted" style="margin-top:4px"><b>边界：</b>${esc(pos.boundary)}</div></div>`;
  }).join('');
  const rosterNote = d.roster_source || `名单共 ${d.members.length} 人，均为团员。`;
  const ttStat = d.tt_stats || { entries: '—', notes: '—' };
  const supLine = d.supervisors.map((x) => x.name).join('、') || '—';
  const logs = d.audit.map((l) => `<tr><td class="tiny">${fmt(l.at, true)}</td><td class="tiny">${esc(l.actor_name || '系统')}</td><td class="tiny">${esc(l.action)}</td><td class="tiny">${esc(l.object_type)} ${esc(l.object_id || '')}</td><td class="tiny muted">${esc(l.detail || '')}</td></tr>`).join('');
  const profileForm = can ? `<form data-form="profileForm" class="form-grid" style="align-items:end">
      <label class="fld">班级名称<input class="input" name="class_name" value="${esc(t.class_name || '')}" required></label>
      <label class="fld">学院<input class="input" name="college" value="${esc(t.college || '')}"></label>
      <label class="fld">校区<input class="input" name="campus" value="${esc(t.campus || '')}"></label>
      <label class="fld">学期<input class="input" name="term_name" value="${esc(t.name || '')}"></label>
      <div><button class="btn" type="submit">保存班级信息</button></div></form>`
    : `<div class="tiny muted">班级信息：${esc(t.class_name || '')} · ${esc(t.college || '')} · ${esc(t.campus || '')} · ${esc(t.name || '')}（仅班长可编辑）</div>`;
  return `<div class="page-head"><div><h2>管理设置</h2><p>班长管理成员名册、班委岗位、班级信息与教学周；督导可只读查看。所有修改留痕到审计日志。</p></div></div>
  <div class="stack">
    <div class="stat-cards">
      <div class="card stat-card"><div class="lbl">学生人数</div><div class="num">${d.counts.students}</div></div>
      <div class="card stat-card"><div class="lbl">在岗班委</div><div class="num">${d.counts.committee}</div></div>
      <div class="card stat-card"><div class="lbl">老师 / 助学导师</div><div class="num">${d.counts.supervisors}</div></div>
      <div class="card stat-card"><div class="lbl">当前教学周</div><div class="num" style="font-size:18px">${esc(t.label)}</div></div>
    </div>
    <div class="card pad"><div class="section-title">班级信息</div>${profileForm}</div>
    <div class="card pad"><div class="section-title">学期与校历 <span class="sub">${esc(t.name)}</span></div>
      ${can ? `<form data-form="termForm" class="form-grid" style="align-items:end">
        <label class="fld">第一教学周周一 <small>留空 = 未设置</small><input class="input" type="date" name="first_monday" value="${esc(t.first_monday || '')}"></label>
        <label class="fld">总周数<input class="input" type="number" min="1" max="30" name="total_weeks" value="${esc(t.total_weeks || '')}"></label>
        <div><button class="btn" type="submit">保存校历</button></div></form>`
        : `<div class="tiny muted">仅班长可修改。当前：第一教学周周一 = ${esc(t.first_monday || '未设置')}，总周数 = ${esc(t.total_weeks || '未设置')}</div>`}</div>

    <div class="card pad"><div class="section-title">成员管理 <span class="sub">${d.members.length} 名学生</span></div>
      ${can ? `<div class="row wrap" style="margin-bottom:8px"><button class="btn sm" data-act="studentNew">＋ 添加学生</button><button class="btn ghost sm" data-act="supervisorNew">＋ 添加老师 / 助学导师</button></div>` : ''}
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>姓名</th><th>学号</th><th>性别</th><th>政治面貌</th><th>岗位 / 身份</th><th>操作</th></tr></thead><tbody>${memberRows || '<tr><td colspan="6"><div class="empty">暂无学生</div></td></tr>'}</tbody></table></div>
      <div class="section-title" style="margin-top:16px">老师与助学导师</div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>姓名</th><th>角色</th><th>备注</th><th>操作</th></tr></thead><tbody>${supRows || '<tr><td colspan="4"><div class="empty">暂无老师 / 助学导师</div></td></tr>'}</tbody></table></div>
      <div class="tiny muted" style="margin-top:8px">${esc(d.password_hint)}。班长可重置成员密码；删除成员前需先免去其岗位。</div></div>

    <div><div class="section-title">班委岗位与角色 <span class="sub">${d.positions.length} 个岗位；同一岗位同时仅一名在岗（生活委员男 / 女席各一）</span></div>
      <div class="grid g2">${roleCards}</div></div>

    <div class="card pad"><div class="section-title">审核链与分类归口 <span class="sub">按方案默认配置</span></div>
      <div class="grid g2"><div><div class="tiny muted mb">外发渠道 → 审核人</div>${(t.channels || []).map((c) => `<div class="list-item"><div class="grow"><b class="small">${esc(c.name)}</b></div><span class="pill accent row-pill">${esc(POS[c.reviewer] || SUP[c.reviewer] || c.reviewer)}</span></div>`).join('')}</div>
      <div><div class="tiny muted mb">通知分类 → 默认归口</div>${(t.categories || []).map((c) => `<div class="list-item"><div class="grow"><span class="small">${esc(c.name)}</span></div><span class="pill row-pill">${esc(POS[c.owner] || c.owner)}</span></div>`).join('')}</div></div></div>
    <div class="card pad"><div class="section-title">审计日志 <span class="sub">最近 60 条（登录、发布、审核、上传、删除等）</span></div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>对象</th><th>说明</th></tr></thead><tbody>${logs}</tbody></table></div></div>
    <div class="card pad"><div class="section-title">数据来源说明</div><div class="tiny muted">· 班级名单（${d.members.length} 人，学号 / 性别 / 姓名）：${esc(rosterNote)}<br>· 老师与助学导师：${esc(supLine)}。<br>· 班级课表：${esc(d.term.name || '')}，共 ${esc(ttStat.entries)} 条课程条目 + ${esc(ttStat.notes)} 条备注；课表可在「班级课表」由学委 / 班长导入更新。<br>· 第一教学周周一默认 ${esc(d.term.first_monday || '—')}、总周数 ${esc(d.term.total_weeks || '—')}，由班长设置。</div></div>
  </div>`;
}

/* ---------------- views: QQ 群相册 ---------------- */
const QQ_STATUS = ['待导入', '已导入', '已忽略'];
function qqItemCard(it, d) {
  const manage = d.perms.can_manage;
  const pending = it.status === '待导入';
  const cats = d.categories || [];
  const acts = d.activities || [];
  const sel = !!(S.qqSel && S.qqSel[it.id]);
  return `<div class="qq-card ${sel ? 'sel' : ''}">
    <div class="qq-thumb" data-act="qqPreview" data-id="${it.id}">
      ${it.has_file ? `<img src="${it.thumb_url}" loading="lazy" alt="${esc(it.caption || '')}">` : '<span class="muted small">预览文件缺失，请重新扫描</span>'}
      ${pending && manage ? `<label class="qq-check" onclick="event.stopPropagation()"><input type="checkbox" data-change="qqPick" data-id="${it.id}" ${sel ? 'checked' : ''}></label>` : ''}
      <span class="qq-flag">${pill(it.status, it.status === '已导入' ? 'ok' : (it.status === '已忽略' ? 'muted' : 'warn'))}</span>
    </div>
    <div class="qq-body">
      <div class="li-title">${esc(it.caption || '（无说明）')}</div>
      <div class="tiny muted">${esc(it.album_name || '未分相册')} · ${esc(it.uploader_nick || '未知上传者')} · ${fmtDate(it.taken_at)} · ${humanSize(it.byte_size || 0)}</div>
      <div class="qq-fields">
        <label class="fld">分类
          <select class="input" data-change="qqCatSet" data-id="${it.id}" ${(!manage || it.status === '已导入') ? 'disabled' : ''}>${cats.map((c) => `<option ${c === it.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>
        <label class="fld">匹配活动
          <select class="input" data-change="qqActSet" data-id="${it.id}" ${(!manage || it.status === '已导入') ? 'disabled' : ''}><option value="">不关联活动</option>${acts.map((a) => `<option value="${a.id}" ${a.id === it.matched_activity_id ? 'selected' : ''}>${esc(a.title)}</option>`).join('')}</select></label>
      </div>
      ${it.error ? `<div class="quote" style="color:var(--danger)">上次导入失败：${esc(it.error)}</div>` : ''}
      ${it.status === '已导入' && it.target_album_id ? `<div class="tiny muted">已导入相册：<a class="link" href="#/album/${it.target_album_id}">${esc(it.target_album_title || ('相册 #' + it.target_album_id))} →</a>（待宣传委员审核后班内可见）</div>` : ''}
      ${manage && it.status !== '已导入' ? `<div class="row wrap">
          <button class="btn ghost sm" data-act="qqEdit" data-id="${it.id}">编辑说明 / 上传者</button>
          ${it.status === '待导入' ? `<button class="btn ghost sm" data-act="qqIgnore" data-id="${it.id}">忽略</button>` : `<button class="btn ghost sm" data-act="qqRestore" data-id="${it.id}">恢复待导入</button>`}
        </div>` : ''}
    </div></div>`;
}

async function viewQqAlbum() {
  const d = await api('/api/qq-album/items');
  S._qq = d;
  S.qqSel = S.qqSel || {};
  const st = d.stats, cfg = d.config || {};
  const status = S.qqStatus || '';
  const cat = S.qqCat || '';
  const list = d.items.filter((it) => (!status || it.status === status) && (!cat || it.category === cat));
  const selIds = Object.keys(S.qqSel).filter((k) => S.qqSel[k]).map(Number);
  const pendingIds = d.items.filter((it) => it.status === '待导入').map((it) => it.id);
  const uploadForm = d.perms.can_manage ? `<details class="card pad"><summary style="cursor:pointer;font-weight:700">＋ 上传照片到群相册待导入区 <span class="muted small" style="font-weight:400">支持多选；上传后可逐张分类、关联活动并导入班级相册</span></summary>
      <form data-form="qqUpload" class="stack" style="margin-top:12px;gap:10px">
        <div class="form-grid">
          <label class="fld full">选择照片（jpg / png / webp，单张 ≤ 15MB）<input class="input" type="file" name="files" accept="image/jpeg,image/png,image/webp" multiple required></label>
          <label class="fld">群相册名称<input class="input" name="album_name" value="${esc(cfg.group_name || '26级软工2班通知群')}" maxlength="80"></label>
          <label class="fld">统一照片说明（留空用文件名）<input class="input" name="caption" maxlength="120" placeholder="如：主题班会现场"></label>
          <label class="fld">上传者昵称<input class="input" name="uploader_nick" value="${esc(S.me.name)}" maxlength="60"></label>
          <label class="fld">默认分类<select class="input" name="category"><option value="">按说明自动识别</option>${(d.categories || []).map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}</select></label>
        </div>
        <div class="row wrap"><button class="btn" type="submit">上传到待导入区</button><span class="tiny muted">上传后不会直接公开，需在下方确认分类 / 关联活动并点击「导入所选」；导入后进入班级相册「待审核」。</span></div>
      </form></details>` : '';
  return `<div class="page-head"><div><h2>QQ 群相册 · ${esc(cfg.group_name || '26级软工2班通知群')}</h2><p>把 QQ 群相册照片导入班级相册：先上传 / 扫描到待导入区 → 分类、关联活动 → 批量导入（宣传委员审核后班内可见）。</p></div>
      <div class="row wrap">${d.perms.can_manage ? `<button class="btn ghost" data-act="qqScan">扫描本地导入目录</button>` : ''}<a class="btn ghost" href="#/integrations">接入方式与配置 →</a></div></div>
  <div class="stack">
    <div class="banner info"><b>当前接入：${esc(cfg.mode_label || '—')}</b><span>${esc(cfg.last_message || '')}${cfg.last_sync_at ? '（最近同步 ' + fmt(cfg.last_sync_at) + '）' : ''}${cfg.source_dir ? ' · 目录：' + esc(cfg.source_dir) : ''}${!d.perms.can_manage ? ' · 你当前为只读查看（仅宣传委员 / 班长可上传、扫描、分类与导入）' : ''}</span></div>
    ${uploadForm}
    <div class="stat-cards">
      <div class="card stat-card"><div class="lbl">相册条目</div><div class="num">${st.total}</div></div>
      <div class="card stat-card"><div class="lbl">待导入</div><div class="num">${st.pending}</div></div>
      <div class="card stat-card"><div class="lbl">已导入</div><div class="num">${st.imported}</div></div>
      <div class="card stat-card"><div class="lbl">已忽略 / 失败</div><div class="num">${st.ignored}${st.failed ? ' / ' + st.failed : ''}</div></div>
    </div>
    <div class="row wrap">
      <div class="chips">
        <button type="button" class="chip ${cat === '' ? 'on' : ''}" data-act="qqCatFilter" data-cat="">全部 ${st.total}</button>
        ${(d.categories || []).map((c) => `<button type="button" class="chip ${cat === c ? 'on' : ''}" data-act="qqCatFilter" data-cat="${esc(c)}">${esc(c)} ${(d.cat_counts || {})[c] || 0}</button>`).join('')}
      </div>
    </div>
    <div class="row between wrap">
      <div class="tabs"><button class="${status === '' ? 'on' : ''}" data-act="qqStatusFilter" data-status="">全部</button>${QQ_STATUS.map((s) => `<button class="${status === s ? 'on' : ''}" data-act="qqStatusFilter" data-status="${s}">${s}</button>`).join('')}</div>
      ${d.perms.can_manage ? `<div class="row wrap">
        <select class="input" id="qqTarget" data-change="qqTarget" style="width:auto;max-width:280px" title="目标相册"><option value="">目标：按匹配活动相册 / 默认主题相册</option>${(d.albums || []).map((a) => `<option value="${a.id}" ${String(a.id) === String(S.qqTarget || '') ? 'selected' : ''}>${esc(a.title)}（${a.type === 'activity' ? '活动相册' : '主题相册'}）</option>`).join('')}</select>
        <button class="btn soft sm" data-act="qqImportSel" ${selIds.length ? '' : 'disabled'}>导入所选（${selIds.length}）</button>
        <button class="btn ghost sm" data-act="qqImportAll" ${pendingIds.length ? '' : 'disabled'}>导入全部待导入（${pendingIds.length}）</button>
      </div>` : ''}
    </div>
    ${list.length ? `<div class="qq-grid">${list.map((it) => qqItemCard(it, d)).join('')}</div>` : '<div class="empty">暂无群相册条目。宣传委员 / 班长可在上方上传照片到待导入区，或把图片 / manifest.json 放入本地导入目录后点击「扫描本地导入目录」。</div>'}
    <div class="card pad"><div class="section-title">导入规则</div><div class="tiny muted">· 上传 / 扫描后先进入待导入区，可修改分类、说明、上传者与关联活动，忽略后仍可恢复；· 导入后生成班级相册照片，默认「待审核」（先审后展示），入镜许可为「未采集」，外发前需补充确认；· 目标相册优先级：页面指定的目标相册 → 条目匹配活动的活动相册 → 自动创建 / 复用主题相册「QQ群相册 · 26级软工2班通知群」；· 已导入条目不能再改分类，请到对应相册内编辑；删除相册中的照片后该条目会回到待导入。</div></div>
  </div>`;
}

/* ---------------- views: integrations / OA ---------------- */
const INT_FIELD_LABEL = {
  group_name: ['QQ 群名称', '如：26级软工2班通知群'], group_id: ['QQ 群号（选填）', '群号'],
  source_dir: ['本地导入目录（相对项目 data/）', '如 data/imports/qq_album'],
  endpoint: ['中转接口地址（http/https）', '如 https://your-relay.example.com/qq-album'],
  token: ['接口令牌 Token（不回显，留空=不修改）', ''], cookie: ['Cookie（选填，部分中转需要）', ''],
  org: ['所属团组织', '如 河海大学计算机与软件学院'], branch: ['团支部', '如 2026级软件工程2班团支部'],
  school: ['学校', '如 河海大学'], class_name: ['班级', '如 2026级软件工程2班'], note: ['备注 / 入口说明', ''],
};

const INT_FIELD_ORDER = {
  qq_group_album: ['group_name', 'group_id', 'source_dir', 'endpoint', 'token'],
  zhihui_tuandjian: ['endpoint', 'token', 'org', 'branch', 'source_dir'],
  pu_pocket: ['endpoint', 'token', 'school', 'class_name', 'source_dir'],
  hhu_oa: ['endpoint', 'token', 'cookie', 'source_dir', 'note'],
};
async function viewIntegrations() {
  const d = await api('/api/integrations');
  S._ints = d;
  const counts = {};
  await Promise.all([
    api('/api/qq-album/items', { silent: true }).then((r) => { counts.qq_group_album = `${r.stats.total} 条（待导入 ${r.stats.pending} · 已导入 ${r.stats.imported}）`; }).catch(() => {}),
    api('/api/oa-notices', { silent: true }).then((r) => { counts.hhu_oa = `收件 ${r.stats.total} 条（待处理 ${r.stats.pending} · 已转通知 ${r.stats.converted}）`; }).catch(() => {}),
    api('/api/league-records', { silent: true }).then((r) => { counts.zhihui_tuandjian = `团务记录 ${(r.records || []).length} 条`; }).catch(() => {}),
    api('/api/pu-records', { silent: true }).then((r) => { counts.pu_pocket = `申报记录 ${r.stats.total} 条（已登记 ${r.stats.registered || 0} · 已申报 ${r.stats.submitted || 0}${r.stats.pending ? ' · 待审 ' + r.stats.pending : ''}）`; }).catch(() => {}),
  ]);
  const names = {}; d.integrations.forEach((i) => { names[i.code] = i.name; });
  const modeLabel = d.modes || {};
  const cards = d.integrations.map((it) => {
    const keys = (INT_FIELD_ORDER[it.code] || Object.keys(it.config || {})).filter((k) => k in (it.config || {}) || k in (it.secrets || {}));
    const fields = keys.map((k) => {
      const lab = INT_FIELD_LABEL[k] || [k, ''];
      const isSecret = it.secrets && k in it.secrets;
      const val = isSecret ? '' : (it.config[k] || '');
      const ph = isSecret ? (it.secrets[k] ? '已保存（留空不修改）' : '未设置') : (lab[1] || '');
      return `<label class="fld">${esc(lab[0])}<input class="input" type="${isSecret ? 'password' : 'text'}" name="cfg_${k}" value="${esc(val)}" placeholder="${esc(ph)}" ${it.can_manage ? '' : 'disabled'} autocomplete="off"></label>`;
    }).join('');
    const hasSecret = it.secrets && Object.values(it.secrets).some(Boolean);
    const syncBtn = it.code === 'zhihui_tuandjian' ? `<button class="btn soft sm" data-act="syncZhihui">同步智慧团建</button>` : (it.code === 'pu_pocket' ? `<button class="btn soft sm" data-act="syncPu">同步 PU 申报</button>` : (it.code === 'hhu_oa' ? `<button class="btn soft sm" data-act="oaSync">同步 OA 通知</button>` : `<a class="btn soft sm" href="#/qq-album">进入 QQ 群相册</a>`));
    const canEdit = it.can_manage;
    return `<div class="card pad int-card">
      <div class="row between wrap" style="align-items:flex-start">
        <div class="grow"><div class="row wrap"><b style="font-size:15px">${esc(it.name)}</b>${pill(it.category, 'accent')}${pill(it.mode_label, 'info')}${pill(it.status, ['已连接', '已同步', '已导入'].includes(it.status) ? 'ok' : (it.status.includes('异常') ? 'danger' : (['待配置', '待同步'].includes(it.status) ? 'warn' : '')))}${it.enabled ? '' : pill('已停用', 'muted')}</div>
          <div class="tiny muted" style="margin-top:3px">归口：${esc(it.owner_name || '')} · 目标平台：<a class="link" href="${esc(it.target_url)}" target="_blank" rel="noopener">${esc(it.target_url)}</a>${canEdit ? '' : ' · 仅班长或归口班委可配置'}</div>
          <div class="tiny muted" style="margin-top:4px">${esc(it.last_message || '')}</div>
          <div class="tiny muted" style="margin-top:2px">最近同步：${it.last_sync_at ? fmt(it.last_sync_at, true) : '尚未同步'}${it.config && it.config.endpoint ? ' · 接口地址：' + esc(it.config.endpoint) : ''}</div>
          <div class="tiny muted" style="margin-top:2px">已同步数据：${esc(counts[it.code] || '—')}</div></div>
        <div class="row wrap">${it.can_sync ? syncBtn : ''}${canEdit ? `<button class="btn ghost sm" data-act="intTest" data-code="${esc(it.code)}">测试连接</button>` : ''}</div>
      </div>
      <form data-form="intSave" data-code="${esc(it.code)}" class="stack" style="margin-top:10px;gap:10px">
        <div class="form-grid">
          <label class="fld">接入方式<select class="input" name="mode" ${canEdit ? '' : 'disabled'}>${(it.modes || ['manual']).map((m) => `<option value="${m}" ${m === it.mode ? 'selected' : ''}>${esc(modeLabel[m] || m)}</option>`).join('')}</select></label>
          <label class="fld">状态<input class="input" value="${it.enabled ? '启用' : '停用'}" disabled></label>
        </div>
        <div class="form-grid">${fields}</div>
        <div class="row wrap">
          ${canEdit ? `<label class="check"><input type="checkbox" name="enabled" ${it.enabled ? 'checked' : ''}> 启用该对接平台</label>${hasSecret ? `<label class="check"><input type="checkbox" name="clear_secret"> 清除已保存的令牌 / Cookie</label>` : ''}
          <button class="btn sm" type="submit">保存配置</button>` : '<span class="tiny muted">只读：你无权修改该平台配置。</span>'}
          <a class="link small" href="#/oa-inbox">OA 收件箱 →</a>
        </div>
      </form>
    </div>`;
  }).join('');
  const runs = d.runs && d.runs.length ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>时间</th><th>平台</th><th>动作</th><th>结果</th><th>操作人</th><th>说明</th></tr></thead><tbody>${d.runs.map((r) => `<tr><td class="tiny">${fmt(r.created_at, true)}</td><td class="tiny">${esc(names[r.code] || r.code)}</td><td class="tiny">${esc(r.action)}</td><td>${pill(r.status === 'ok' ? '成功' : (r.status === 'partial' ? '部分成功' : '失败'), r.status === 'ok' ? 'ok' : (r.status === 'failed' ? 'danger' : 'warn'))}</td><td class="tiny">${esc(r.requested_by_name || '系统')}</td><td class="tiny muted">${esc(r.message || '')}</td></tr>`).join('')}</tbody></table></div>` : '<div class="empty">暂无同步 / 测试记录</div>';
  return `<div class="page-head"><div><h2>对接平台</h2><p>四个外部平台的接入配置、连接测试与数据同步：QQ 群相册（宣传委员）、智慧团建（团支书）、PU 口袋校园（组织委员）、学校 OA（班长）。当前四个平台均已接入本机 HTTP 中转接口网关，可测试连接、调整接口配置并一键同步到对应业务页面。</p></div><a class="btn ghost" href="#/oa-inbox">打开 OA 收件箱 →</a></div>
  <div class="stack">
    <div class="banner info"><b>本机 HTTP 中转接口网关</b><span>网关随服务自动启动，统一提供 QQ 群相册 / 智慧团建 / PU 口袋校园 / 学校 OA 四组数据接口，均需携带接口令牌校验（Authorization: Bearer 令牌）；测试连接返回 HTTP 200 即为连通，同步后数据进入对应业务页面并按标题匹配关联活动。</span></div>
    <div class="banner info"><b>接入方式说明</b><span>手工导入 / 本地清单：在对应业务页面直接上传 / 登记，或把导出 JSON / 图片放入项目 data/imports/ 对应目录后点同步；HTTP 中转接口：填写中转接口地址与 Token（可选 Cookie），系统以 GET 请求读取 JSON。中转接口返回约定：QQ 群相册返回 {"items":[{qq_photo_id, album_name, caption, uploader_nick, taken_at, file|image_url|data, category?}]}；OA 返回 {"items":[{source_id,title,doc_no,publisher,published_at,url,body,category?}]}；PU 返回 {"items":[{item_name,category,external_no,state,note,activity_title?}]}；智慧团建返回 {"items":[{type,title,held_at,place,note,state}]}。图片用 file / image_url 时需可通过接口或 data/imports 目录访问，HTTP 接口还需能访问图片地址。令牌仅保存于本机数据库，页面不回显。</span></div>
    ${cards}
    <div class="card pad"><div class="section-title">最近同步与测试记录 <span class="sub">最近 12 条</span></div>${runs}</div>
  </div>`;
}

async function viewOaInbox() {
  const d = await api('/api/oa-notices');
  S._oa = d;
  const st = d.stats, integ = d.integration || {};
  const rows = d.items.map((it) => {
    const pending = it.state === '待处理';
    return `<div class="card pad oa-card">
      <div class="row wrap"><span class="pill accent row-pill">${esc(it.category || '班级通知')}</span>${pill(it.state, pending ? 'warn' : (it.state === '已转通知' ? 'ok' : 'muted'))}<span class="grow"></span><span class="tiny muted">${fmt(it.published_at, true)}</span></div>
      <div class="notice-title">${esc(it.title)}</div>
      <div class="notice-meta"><span>${esc(it.publisher || '—')}</span>${it.doc_no ? `<span>${esc(it.doc_no)}</span>` : ''}<span>建议归口：${esc(it.suggest_owner_name || '班长')}</span><span>拉取：${fmt(it.fetched_at)}</span></div>
      <div class="quote" style="margin-top:8px">${esc(it.body || '（无正文，请查看原文链接）')}</div>
      <div class="row wrap" style="margin-top:10px">
        <a class="link small" href="${esc(it.url || 'https://mynew.hhu.edu.cn/#/students')}" target="_blank" rel="noopener">查看原文 / OA 页面 ↗</a>
        <span class="grow"></span>
        ${it.notice_id ? `<a class="btn soft sm" href="#/notice/${it.notice_id}">查看已生成的班级通知 →</a>` : ''}
        ${pending && d.perms.can_convert ? `<button class="btn sm" data-act="oaConvert" data-id="${it.id}">转为班级通知</button><button class="btn ghost sm" data-act="oaIgnore" data-id="${it.id}">忽略</button>` : ''}
      </div></div>`;
  }).join('');
  const manual = d.perms.can_convert ? `<details class="card pad"><summary style="cursor:pointer;font-weight:700">粘贴 / 导入 OA 通知 JSON <span class="muted small" style="font-weight:400">批量导入学校办公通知</span></summary>
      <form data-form="oaImport" class="stack" style="margin-top:10px;gap:8px">
        <textarea class="input" name="payload" rows="5" placeholder='{"items":[{"source_id":"oa-001","title":"关于……的通知","publisher":"教务处","published_at":"2026-12-18","url":"https://mynew.hhu.edu.cn/...","body":"通知正文","category":"学习考试"}]}' required></textarea>
        <div class="row wrap"><button class="btn sm" type="submit">导入通知</button><span class="tiny muted">格式：{"items":[...]} 或直接数组；相同 source_id 自动去重。也可把文件放到 data/imports/oa/notices.json 后点同步。</span></div>
      </form></details>` : '';
  return `<div class="page-head"><div><h2>学校 OA 收件箱</h2><p>来源：学校网上办事服务大厅（mynew.hhu.edu.cn/#/students）。外部平台需统一身份认证，本系统通过中转接口 / 手工粘贴 JSON / 本地清单读取后在此归类，归口班委确认转为班级通知（进入原有发布 / 审核链）。</p></div>
      <div class="row wrap">${d.perms.can_sync ? `<button class="btn" data-act="oaSync">同步 OA 通知</button>` : ''}<a class="btn ghost" href="#/integrations">OA 接口配置 →</a></div></div>
  <div class="stack">
    <div class="banner info"><b>当前接入：${esc(integ.mode_label || '手工导入')} · ${esc(integ.status || '待同步')}</b><span>${esc(integ.last_message || '')}${integ.last_sync_at ? '（最近同步 ' + fmt(integ.last_sync_at) + '）' : ''}${d.perms.can_convert ? '' : ' · 仅班委可转为班级通知'}</span></div>
    ${manual}
    <div class="stat-cards">
      <div class="card stat-card"><div class="lbl">收件总数</div><div class="num">${st.total}</div></div>
      <div class="card stat-card"><div class="lbl">待处理</div><div class="num">${st.pending}</div></div>
      <div class="card stat-card"><div class="lbl">已转通知</div><div class="num">${st.converted}</div></div>
      <div class="card stat-card"><div class="lbl">已忽略</div><div class="num">${st.ignored}</div></div>
    </div>
    ${rows || '<div class="empty">收件箱为空。可点击「同步 OA 通知」（读取本地清单或中转接口），或粘贴 OA 通知 JSON 导入。</div>'}
    <div class="card pad"><div class="section-title">转通知规则</div><div class="tiny muted">· 转为班级通知时生成一条草稿，归口默认按 OA 分类映射（可改，但非班长只能转入本人归口岗位）；· 草稿通知沿用原有发布流程：普通通知归口可直接发布，重要 / 紧急通知提交班长审核；· 来源系统固定记录为「网上办事服务大厅（学校OA）」，保留原文标题、文号、原文链接与发布时间，不篡改原文。</div></div>
  </div>`;
}

/* ---------------- actions ---------------- */
const SUP = { counselor: '辅导员', head_teacher: '班导师', mentor: '助学导师' };

async function doDecideExport(id, approve) {
  let note = '';
  if (approve) {
    note = prompt('审核意见（可留空 = 通过）', '同意外发');
    if (note === null) return;
  } else {
    note = prompt('驳回理由（必填）', '');
    if (note === null) return;
    if (!note.trim()) return toast('驳回必须填写理由', false);
  }
  await mutate(() => api(`/api/photo-export-requests/${id}/decide`, { method: 'POST', body: { approve: !!approve, note: note || '' } }), approve ? '已通过，已生成水印版' : '已驳回');
}

const ACTIONS = {
  closeModal() { closeModal(); },
  async logout() { try { await api('/api/logout', { method: 'POST' }); } catch (e) {} S.me = null; S.term = null; closeModal(); if (S.publicMode) { location.hash = '#/home'; location.reload(); return; } await loadLoginInfo(); render(); },
  copyEl(el) { const t = document.getElementById(el.dataset.target); if (t) copyText(t.value); },
  noticeTab(el) { S.noticeTab = el.dataset.tab; render(); },
  appealTab(el) { S.appealTab = el.dataset.tab; render(); },
  calPrev() { S.calMonth = monthAdd(S.calMonth, -1); S.calSel = ''; render(); },
  calNext() { S.calMonth = monthAdd(S.calMonth, 1); S.calSel = ''; render(); },
  calPick(el) {
    const dt = el.dataset.date || '';
    if (!dt) return;
    const ym = dt.slice(0, 7);
    if (ym !== S.calMonth) S.calMonth = ym;
    S.calSel = dt;
    render();
  },

  async receipt(el) { await mutate(() => api(`/api/notices/${el.dataset.id}/receipts/me`, { method: 'POST', body: { action: el.dataset.action } }), el.dataset.action === 'confirm' ? '已确认收到' : (el.dataset.action === 'signup' ? '已报名' : '已记录')); },
  async receiptSubmit(el) {
    const nid = el.dataset.id;
    const content = ($('#subText') || {}).value || '';
    const fi = $('#subFile');
    let data = null, filename = null;
    if (fi && fi.files && fi.files[0]) { try { data = await readAsDataURL(fi.files[0]); filename = fi.files[0].name; } catch (e) { return toast(e.message, false); } }
    if (!content.trim() && !data) return toast('请填写提交内容或选择附件', false);
    await mutate(() => api(`/api/notices/${nid}/receipts/me`, { method: 'POST', body: { action: 'submit', content, data, filename } }), '已提交，等待审核');
  },
  async receiptLeave(el) { const reason = prompt('请假原因（仅归口、班长、督导可见）', ''); if (reason === null) return; if (!reason.trim()) return toast('请填写请假原因', false); await mutate(() => api(`/api/notices/${el.dataset.id}/receipts/me`, { method: 'POST', body: { action: 'leave', remark: reason } }), '已请假'); },
  async receiptCancel(el) { await mutate(() => api(`/api/notices/${el.dataset.id}/receipts/me`, { method: 'POST', body: { action: 'cancel' } }), '已取消'); },
  async proxyConfirm(el) {
    const note = prompt(`代 ${el.dataset.name} 标记「已线下确认」的原因（必填，将留痕）`, '');
    if (note === null) return; if (!note.trim()) return toast('代标记必须填写原因', false);
    await mutate(() => api(`/api/notices/${el.dataset.nid}/receipts/proxy`, { method: 'POST', body: { member_ids: [Number(el.dataset.mid)], field: 'confirm', note } }), '已代标记');
  },
  async proxySubmit(el) {
    const note = prompt(`代 ${el.dataset.name} 标记「已线下提交」的原因（必填；只能标状态，不能代填内容）`, '');
    if (note === null) return; if (!note.trim()) return toast('代标记必须填写原因', false);
    await mutate(() => api(`/api/notices/${el.dataset.nid}/receipts/proxy`, { method: 'POST', body: { member_ids: [Number(el.dataset.mid)], field: 'submit', note } }), '已代标记为线下提交');
  },
  async subApprove(el) { const note = prompt(`通过 ${el.dataset.name} 的提交（审核意见可留空）`, '通过'); if (note === null) return; await mutate(() => api(`/api/notices/${el.dataset.nid}/receipts/${el.dataset.rid}/review`, { method: 'POST', body: { approve: true, note } }), '已通过'); },
  async subReturn(el) { const note = prompt(`退回 ${el.dataset.name} 的提交，填写补正意见（必填）`, ''); if (note === null) return; if (!note.trim()) return toast('退回必须填写意见', false); await mutate(() => api(`/api/notices/${el.dataset.nid}/receipts/${el.dataset.rid}/review`, { method: 'POST', body: { approve: false, note } }), '已退回补正'); },
  async reviewNotice(el) {
    const id = el.dataset.id, approve = el.dataset.approve === '1';
    let note = '';
    if (approve) { note = prompt('审核意见（可留空）', '同意发布'); if (note === null) return; }
    else { note = prompt('退回原因（必填）', ''); if (note === null) return; if (!note.trim()) return toast('请填写退回原因', false); }
    await mutate(() => api(`/api/notices/${id}/review`, { method: 'POST', body: { approve, note: note || '' } }), approve ? '已通过并发布，已生成 27 条回执' : '已退回修改');
  },
  async publishNotice(el) { await mutate(() => api(`/api/notices/${el.dataset.id}/publish`, { method: 'POST' }), '已提交 / 已发布'); },
  async remind(el) {
    try { const r = await api(`/api/notices/${el.dataset.id}/remind`, { method: 'POST', body: { scope: el.dataset.scope } }); toast(`已记录催办：${r.count} 人（${r.names.slice(0, 6).join('、')}${r.count > 6 ? ' 等' : ''}）`); await render(); } catch (e) { toast(e.message, false); }
  },
  async closeNotice(el) { if (!confirm('确认关闭该通知？关闭后成员不能再提交回执。')) return; await mutate(() => api(`/api/notices/${el.dataset.id}/close`, { method: 'POST' }), '已关闭，可导出未交名单'); },
  async archiveNotice(el) { if (!confirm('确认归档该通知？归档后仅可查看。')) return; await mutate(() => api(`/api/notices/${el.dataset.id}/archive`, { method: 'POST' }), '已归档'); },
  async escalate(el) { if (!confirm('将记录「已通报辅导员」并留痕（仅逾期且紧急的通知可通报）。继续？')) return; await mutate(() => api(`/api/notices/${el.dataset.id}/escalate`, { method: 'POST' }), '已记录通报'); },
  noticeUpdate(el) {
    const id = el.dataset.id;
    openModal('补充 / 变更 / 撤回', `<label class="fld">类型<select class="input" name="type"><option>补充</option><option>变更</option><option>撤回</option></select></label>
      <label class="fld">说明<textarea class="input" name="content" rows="3" placeholder="如：截止时间顺延至 12 月 22 日 18:00；或撤回原因…" required></textarea></label>`, async (fd) => {
      await api(`/api/notices/${id}/updates`, { method: 'POST', body: { type: fd.get('type'), content: fd.get('content') } });
      toast('已记录'); await refresh();
    }, { submitText: '保存' });
  },

  async actSignup(el) { await mutate(() => api(`/api/activities/${el.dataset.id}/participants/me`, { method: 'POST', body: { action: 'signup' } }), '已更新参与状态'); },
  async actLeave(el) { const reason = prompt('请假原因（仅活动负责人、班长、督导可见）', ''); if (reason === null) return; if (!reason.trim()) return toast('请填写请假原因', false); await mutate(() => api(`/api/activities/${el.dataset.id}/participants/me`, { method: 'POST', body: { action: 'leave', reason } }), '已请假'); },
  async actCancel(el) { await mutate(() => api(`/api/activities/${el.dataset.id}/participants/me`, { method: 'POST', body: { action: 'cancel' } }), '已取消'); },
  async actPublish(el) { if (!confirm('发布后将为全班 27 人生成参与名单，确认发布？')) return; await mutate(() => api(`/api/activities/${el.dataset.id}/publish`, { method: 'POST' }), '活动已发布'); },
  async actArchive(el) { if (!confirm('归档后活动相册转为只读。系统会检查：已登记签到 + 已填写总结。继续？')) return; await mutate(() => api(`/api/activities/${el.dataset.id}/archive`, { method: 'POST' }), '活动已归档'); },
  actOutput(el) {
    const id = el.dataset.id;
    openModal('添加总结 / 通讯稿', `<div class="form-grid"><label class="fld">类型<select class="input" name="type"><option>总结</option><option>通讯稿</option><option>简讯</option></select></label>
      <label class="fld">标题<input class="input" name="title" placeholder="如：立冬茶话会活动总结"></label>
      <label class="fld full">正文<textarea class="input" name="content" rows="7" placeholder="总结约 400 字；通讯稿 ≥500 字，需人工撰写，系统不编造。" required></textarea></label></div>`, async (fd) => {
      await api(`/api/activities/${id}/outputs`, { method: 'POST', body: { type: fd.get('type'), title: fd.get('title'), content: fd.get('content') } });
      toast('已保存'); await refresh();
    }, { submitText: '保存产出' });
  },
  async saveSummary(el) { const text = ($('#sumText') || {}).value || ''; if (text.trim().length < 10) return toast('总结太短，请至少写几句', false); await mutate(() => api(`/api/activities/${el.dataset.id}`, { method: 'PATCH', body: { summary_text: text } }), '总结已保存'); },

  newAlbum() {
    openModal('新建主题相册', `<label class="fld">相册名<input class="input" name="title" placeholder="如：军训 / 运动会 / 班级文化" required></label>`, async (fd) => {
      const r = await api('/api/albums', { method: 'POST', body: { title: fd.get('title') } });
      closeModal(); location.hash = '#/album/' + r.id; await render();
    }, { submitText: '创建' });
  },
  lightbox(el) { openLightbox(Number(el.dataset.id)); },
  async photoEdit(el) {
    const pid = el.dataset.id, alb = S._album, ph = alb.photos.find((x) => x.id === Number(pid));
    openModal('编辑照片信息', `<label class="fld">图注（10–25 字，用于通讯稿与检索）<input class="input" name="caption" value="${esc(ph.caption || '')}" maxlength="60"></label>
      <div class="form-grid"><label class="fld">环节<input class="input" name="segment" value="${esc(ph.segment || '')}" placeholder="如：活动开始 / 合影"></label>
      <label class="fld">场景标签<input class="input" name="scene_tags" value="${esc(ph.scene_tags || '')}" placeholder="如：合影、室内"></label>
      <label class="fld">入镜许可<select class="input" name="consent_state">${CONSENT.map((c) => `<option ${c === ph.consent_state ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      <label class="fld">敏感性<select class="input" name="sensitivity"><option value="normal" ${ph.sensitivity === 'normal' ? 'selected' : ''}>普通</option><option value="restricted" ${ph.sensitivity === 'restricted' ? 'selected' : ''}>受限（不可外发）</option></select></label></div>`, async (fd) => {
      await api('/api/photos/' + pid, { method: 'PATCH', body: { caption: fd.get('caption'), segment: fd.get('segment'), scene_tags: fd.get('scene_tags'), consent_state: fd.get('consent_state'), sensitivity: fd.get('sensitivity') } });
      toast('已保存'); await refresh();
    }, { submitText: '保存' });
  },
  async photoApprove(el) { await mutate(() => api(`/api/photos/${el.dataset.id}/review`, { method: 'POST', body: { approve: true } }), '已通过，班内可见'); },
  async photoReturn(el) { const note = prompt('退回原因（必填）', ''); if (note === null) return; if (!note.trim()) return toast('请填写退回原因', false); await mutate(() => api(`/api/photos/${el.dataset.id}/review`, { method: 'POST', body: { approve: false, note } }), '已退回'); },
  photoRaw(el) { window.open(`/api/photos/${el.dataset.id}/raw`, '_blank'); },
  photoExport(el) {
    const pid = el.dataset.id, ph = S._album.photos.find((x) => x.id === Number(pid));
    const chans = (S.term.channels || []);
    openModal('申请外发（提交水印版）', `<div class="tiny muted">当前照片：${esc(ph.caption || '（无图注）')} · 许可：${esc(ph.consent_state)} · ${ph.sensitivity === 'restricted' ? '受限照片（不可外发）' : '普通'}</div>
      <label class="fld">外发渠道<select class="input" name="channel">${chans.map((c) => `<option value="${c.code}">${esc(c.name)}（审核：${esc(POS[c.reviewer] || SUP[c.reviewer] || c.reviewer)}）</option>`).join('')}</select></label>
      <label class="fld">用途<textarea class="input" name="purpose" rows="2" placeholder="如：学院公众号活动报道配图" required></textarea></label>`, async (fd) => {
      await api('/api/photo-export-requests', { method: 'POST', body: { photo_id: Number(pid), channel: fd.get('channel'), purpose: fd.get('purpose') } });
      toast('已提交，等待渠道审核'); await refresh();
    }, { submitText: '提交申请' });
  },
  async decideExport(el) { await doDecideExport(el.dataset.id, el.dataset.approve === '1'); },

  newAppeal() {
    openModal('提交诉求与建议', `<div class="banner info">心理困扰、宿舍内部矛盾、违纪举报请走线下（心理委员 / 辅导员 / 班主任）；本系统不为其建公开台账。</div>
      <label class="fld">分类<select class="input" name="category" id="apCat"><option>学习</option><option>生活后勤</option><option>活动</option><option>班委工作</option><option>其他</option></select></label>
      <label class="fld">标题<input class="input" name="title" placeholder="一句话说明诉求" required></label>
      <label class="fld">内容<textarea class="input" name="content" rows="4" placeholder="具体情况与期望的处理方式" required></textarea></label>
      <label class="check"><input type="checkbox" name="anonymous"> 匿名提交（不记录姓名、学号、IP；只凭回执码查看答复）</label>
      <label class="fld">联系方式（选填，仅办理人与班长可见）<input class="input" name="contact" placeholder="如：QQ / 手机号"></label>`, async (fd) => {
      const r = await api('/api/appeals', { method: 'POST', body: { category: fd.get('category'), title: fd.get('title'), content: fd.get('content'), anonymous: !!fd.get('anonymous'), contact: fd.get('contact') } });
      closeModal();
      if (r.anonymous) {
        showInfoModal('匿名诉求已提交', `<div class="banner info">请保存回执码：凭它查看答复与继续沟通。系统不会记录你的身份。</div><div class="center"><span class="code-box">${esc(r.code)}</span></div><div class="tiny muted center">编号 ${esc(r.no)}</div>`);
      } else { toast('已提交，等待班长受理'); }
      await render();
    }, { submitText: '提交' });
  },
  async acceptAppeal(el) {
    if (!confirm('按分类默认归口受理该诉求？受理后 7 天内需反馈。')) return;
    await mutate(() => api(`/api/appeals/${el.dataset.id}/accept`, { method: 'POST', body: {} }), '已受理并分派');
  },
  async closeAppeal(el) {
    const sat = prompt('关闭并评价：输入 已解决 / 部分解决 / 未解决 / 未评价', '已解决');
    if (sat === null) return;
    await mutate(() => api(`/api/appeals/${el.dataset.id}/close`, { method: 'POST', body: { satisfaction: sat.trim() } }), '已关闭');
  },
  async anonClose(el) {
    const sat = prompt('关闭并评价：输入 已解决 / 部分解决 / 未解决 / 未评价', '已解决');
    if (sat === null) return;
    const code = el.dataset.code;
    await mutate(async () => { await api('/api/appeals/by-code/close', { method: 'POST', body: { code, satisfaction: sat.trim() } }); const r = await api('/api/appeals/by-code?code=' + encodeURIComponent(code)); S.anonAppeal = r.appeal; }, '已关闭');
  },
  async todoToggle(el) { await mutate(() => api(`/api/todos/${el.dataset.id}`, { method: 'PATCH', body: { state: el.dataset.state } })); },

  wbTab(el) { const h = '#/workbench?code=' + el.dataset.code; if (location.hash === h) render(); else location.hash = h; },
  qqCatFilter(el) { S.qqCat = el.dataset.cat || ''; S.qqSel = {}; render(); },
  qqStatusFilter(el) { S.qqStatus = el.dataset.status || ''; S.qqSel = {}; render(); },
  qqPreview(el) {
    const it = ((S._qq || {}).items || []).find((x) => x.id === Number(el.dataset.id));
    if (!it) return;
    openModal('群相册照片预览', `<img class="lightbox-img" src="${it.thumb_url}" alt="">
      <div><b>${esc(it.caption || '（无说明）')}</b></div>
      <div class="tiny muted">相册：${esc(it.album_name || '未分相册')} · 上传者：${esc(it.uploader_nick || '未知')} · 拍摄：${fmtDate(it.taken_at)} · 分类：${esc(it.category)}</div>
      <div class="tiny muted">${it.matched_activity_title ? '匹配活动：' + esc(it.matched_activity_title) : '未匹配活动'}</div>`, null, { wide: true });
  },
  qqEdit(el) {
    const it = ((S._qq || {}).items || []).find((x) => x.id === Number(el.dataset.id));
    if (!it) return;
    const d = S._qq;
    openModal('编辑群相册条目', `<label class="fld">照片说明（图注）<input class="input" name="caption" value="${esc(it.caption || '')}" maxlength="60"></label>
      <div class="form-grid">
        <label class="fld">上传者昵称<input class="input" name="uploader_nick" value="${esc(it.uploader_nick || '')}"></label>
        <label class="fld">分类<select class="input" name="category">${(d.categories || []).map((c) => `<option ${c === it.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>
        <label class="fld full">关联活动<select class="input" name="matched_activity_id"><option value="">不关联活动</option>${(d.activities || []).map((a) => `<option value="${a.id}" ${a.id === it.matched_activity_id ? 'selected' : ''}>${esc(a.title)}</option>`).join('')}</select></label>
      </div>`, async (fd) => {
      await api(`/api/qq-album/items/${it.id}`, { method: 'PATCH', body: { caption: fd.get('caption'), uploader_nick: fd.get('uploader_nick'), category: fd.get('category'), matched_activity_id: fd.get('matched_activity_id') ? Number(fd.get('matched_activity_id')) : null } });
      toast('已保存'); await refresh();
    }, { submitText: '保存' });
  },
  async qqIgnore(el) { await mutate(() => api(`/api/qq-album/items/${el.dataset.id}`, { method: 'PATCH', body: { status: '已忽略' } }), '已忽略该条目（不会导入相册）'); },
  async qqRestore(el) { await mutate(() => api(`/api/qq-album/items/${el.dataset.id}`, { method: 'PATCH', body: { status: '待导入' } }), '已恢复为待导入'); },
  async qqImportSel(el) {
    const ids = $$('input[data-change="qqPick"]:checked').map((x) => Number(x.dataset.id));
    if (!ids.length) return toast('请先勾选要导入的照片', false);
    await qqDoImport(ids);
  },
  async qqImportAll(el) {
    const ids = (((S._qq || {}).items) || []).filter((x) => x.status === '待导入').map((x) => x.id);
    if (!ids.length) return toast('没有待导入的条目', false);
    await qqDoImport(ids);
  },
  async qqScan(el) { await mutate(async () => { const r = await api('/api/integrations/qq_group_album/scan', { method: 'POST', body: {} }); toast(r.message || '已读取群相册'); }, null); },

  async intTest(el) {
    try { const r = await api(`/api/integrations/${el.dataset.code}/test`, { method: 'POST', body: {} }); toast(r.message || (r.ok ? '连接成功' : '连接失败'), !!r.ok); await render(); }
    catch (e) { toast(e.message, false); }
  },
  async syncZhihui(el) { await mutate(async () => { const r = await api('/api/integrations/zhihui_tuandjian/sync', { method: 'POST', body: {} }); toast(r.message || '已同步智慧团建'); }, null); },
  async syncPu(el) { await mutate(async () => { const r = await api('/api/integrations/pu_pocket/sync', { method: 'POST', body: {} }); toast(r.message || '已同步 PU 口袋校园'); }, null); },
  async oaSync(el) { await mutate(async () => { const r = await api('/api/integrations/hhu_oa/sync', { method: 'POST', body: {} }); toast(r.message || '已同步学校 OA 通知'); }, null); },
  oaConvert(el) {
    const it = ((S._oa || {}).items || []).find((x) => x.id === Number(el.dataset.id));
    if (!it) return;
    const cats = (S._oa || {}).categories || [];
    const owners = ['president', 'secretary', 'academic', 'organizer', 'publicity', 'life', 'psych', 'arts', 'sports'];
    openModal('转为班级通知', `<div class="quote">${esc(it.title)}</div>
      <div class="form-grid">
        <label class="fld">通知分类（决定默认归口）<select class="input" name="category" data-change="oaCatPick">${cats.map((c) => `<option value="${esc(c.name)}" data-owner="${esc(c.owner)}" ${c.name === it.category ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></label>
        <label class="fld">归口岗位<select class="input" name="owner_code" id="oaOwner">${owners.map((c) => `<option value="${c}" ${c === (it.suggest_owner || 'president') ? 'selected' : ''}>${esc(POS[c] || c)}</option>`).join('')}</select></label>
        <label class="fld">截止时间（留空 = 3 天后 18:00）<input class="input" type="datetime-local" name="due_at"></label>
      </div>
      <div class="tiny muted">将生成一条草稿通知（需阅读 + 确认收到），来源记为「网上办事服务大厅（学校OA）」，保留原文标题 / 文号 / 链接；之后在通知详情页发布或提交审核。${isPresident() ? '' : '非班长只能选择本人归口岗位。'}</div>`, async (fd) => {
      const body = { category: fd.get('category'), owner_code: fd.get('owner_code') };
      const due = fd.get('due_at'); if (due) body.due_at = due + ':00';
      const r = await api(`/api/oa-notices/${it.id}/convert`, { method: 'POST', body });
      closeModal(); toast('已生成草稿 ' + r.no + '，请发布或提交审核');
      location.hash = '#/notice/' + r.notice_id;
    }, { submitText: '生成通知草稿' });
  },
  async oaIgnore(el) { await mutate(() => api(`/api/oa-notices/${el.dataset.id}/ignore`, { method: 'POST', body: {} }), '已忽略该 OA 通知'); },
  async roleTaskToggle(el) { await mutate(() => api(`/api/workbench/tasks/${el.dataset.id}`, { method: 'PATCH', body: { state: el.dataset.state } }), el.dataset.state === '已完成' ? '已标记完成' : '已恢复待办'); },

  /* ---- 资料文件（按班委岗位职责上传 / 管理） ---- */
  docCatFilter(el) { S.docsCat = el.dataset.cat || ''; render(); },
  docActFilter(el) {
    const v = String(el.dataset.id != null ? el.dataset.id : (el.value || ''));
    const h = '#/documents' + (v ? '?activity_id=' + encodeURIComponent(v) : '');
    if (location.hash === h) render(); else location.hash = h;
  },
  actTypeFilter(el) { S.actType = el.dataset.type || ''; render(); },
  docEdit(el) {
    const doc = ((S._docs || {}).documents || []).find((x) => x.id === Number(el.dataset.id));
    if (!doc) return;
    const cats = (S._docs || {}).categories || [];
    const acts = ((S._docsActs || []).length ? S._docsActs : ((S._docs || {}).activities || []));
    openModal('编辑资料信息', `<label class="fld">资料标题<input class="input" name="title" value="${esc(doc.title)}" required maxlength="120"></label>
      <div class="form-grid">
        <label class="fld">资料分类<select class="input" name="category">${cats.map((c) => `<option ${c === doc.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>
        <label class="fld">可见范围<select class="input" name="visibility"><option value="全班" ${doc.visibility === '全班' ? 'selected' : ''}>全班可见</option><option value="班委" ${doc.visibility === '班委' ? 'selected' : ''}>仅班委与老师</option></select></label>
        <label class="fld full">关联活动（选填）<select class="input" name="activity_id"><option value="">不关联活动</option>${acts.map((a) => `<option value="${a.id}" ${Number(doc.activity_id) === a.id ? 'selected' : ''}>${esc(a.type)} · ${esc(a.title)}</option>`).join('')}</select></label>
      </div>
      <label class="fld">资料说明<textarea class="input" name="description" rows="2" maxlength="600">${esc(doc.description || '')}</textarea></label>
      <label class="fld">替换文件（选填，留空保留原文件：${esc(doc.file_name)}）<input class="input" type="file" name="file"></label>
      <div class="tiny muted">归口岗位：${esc(doc.owner_name || '')}（归口不变；分类需符合该岗位职责范围）。</div>`, async (fd) => {
      const fi = fd.get('file');
      if (fi && fi.size > 0) {
        await uploadFD('/api/documents/' + doc.id, fd, 'PATCH');
      } else {
        await api('/api/documents/' + doc.id, { method: 'PATCH', body: { title: fd.get('title'), category: fd.get('category'), visibility: fd.get('visibility'), description: fd.get('description') || '', activity_id: fd.get('activity_id') || null } });
      }
      toast('资料已更新'); await refresh();
    }, { submitText: '保存' });
  },
  async docDelete(el) {
    if (!confirm('确认删除该资料文件？文件将从服务器磁盘删除，且不可恢复。')) return;
    await mutate(() => api('/api/documents/' + el.dataset.id, { method: 'DELETE' }), '资料已删除');
  },

  /* ---- 网址导航 ---- */
  linkCatFilter(el) { S.linksCat = el.dataset.cat || ''; render(); },
  linkCopy(el) { copyText(el.dataset.url || ''); },
  linkOpen(el) {
    const id = el.dataset.id, url = el.dataset.url || '';
    if (url) window.open(url, '_blank', 'noopener');
    if (!isGuest()) api('/api/links/' + id + '/click', { method: 'POST', body: {} }).catch(() => {});
  },
  linkNew() {
    const d = S._links || {};
    const cats = d.categories || [];
    const my = d.my_codes || [];
    openModal('添加网址', `<label class="fld">名称<input class="input" name="title" placeholder="如：河海大学教务系统" required maxlength="80"></label>
      <label class="fld">网址（可省略 https://）<input class="input" name="url" placeholder="如：https://jwc.hhu.edu.cn" required></label>
      <div class="form-grid">
        <label class="fld">分类<select class="input" name="category">${cats.map((c) => `<option ${c === '常用工具' ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>
        <label class="fld">归口岗位<select class="input" name="owner_code">${my.map((c) => `<option value="${c}">${esc(POS[c] || c)}</option>`).join('')}</select></label>
      </div>
      <label class="fld">说明（选填）<input class="input" name="description" maxlength="300" placeholder="用途、适用对象等"></label>
      <label class="check"><input type="checkbox" name="pinned"> 置顶显示</label>`, async (fd) => {
      const body = { title: fd.get('title'), url: fd.get('url'), category: fd.get('category'), description: fd.get('description') || '', pinned: !!fd.get('pinned') };
      const oc = fd.get('owner_code'); if (oc) body.owner_code = oc;
      await api('/api/links', { method: 'POST', body });
      toast('网址已添加'); await refresh();
    }, { submitText: '添加' });
  },
  linkEdit(el) {
    const l = ((S._links || {}).links || []).find((x) => x.id === Number(el.dataset.id));
    if (!l) return;
    const d = S._links || {};
    const cats = d.categories || [];
    const my = d.my_codes || [];
    const ownerCodes = Array.from(new Set([l.owner_code].concat(my).filter(Boolean)));
    openModal('编辑网址', `<label class="fld">名称<input class="input" name="title" value="${esc(l.title)}" required maxlength="80"></label>
      <label class="fld">网址<input class="input" name="url" value="${esc(l.url)}" required></label>
      <div class="form-grid">
        <label class="fld">分类<select class="input" name="category">${cats.map((c) => `<option ${c === l.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>
        <label class="fld">归口岗位<select class="input" name="owner_code">${ownerCodes.map((c) => `<option value="${c}" ${c === l.owner_code ? 'selected' : ''}>${esc(POS[c] || c)}</option>`).join('')}</select></label>
      </div>
      <label class="fld">说明<input class="input" name="description" value="${esc(l.description || '')}" maxlength="300"></label>
      <label class="check"><input type="checkbox" name="pinned" ${l.pinned ? 'checked' : ''}> 置顶显示</label>`, async (fd) => {
      const body = { title: fd.get('title'), url: fd.get('url'), category: fd.get('category'), description: fd.get('description') || '', pinned: !!fd.get('pinned') };
      const oc = fd.get('owner_code'); if (oc) body.owner_code = oc;
      await api('/api/links/' + l.id, { method: 'PATCH', body });
      toast('网址已更新'); await refresh();
    }, { submitText: '保存' });
  },
  async linkDelete(el) {
    if (!confirm('确认删除该网址？')) return;
    await mutate(() => api('/api/links/' + el.dataset.id, { method: 'DELETE' }), '网址已删除');
  },

  /* ---- 群相册 / 相册 / 照片管理 ---- */
  albumEdit(el) {
    const id = el.dataset.id;
    let alb = (S._album && String(S._album.id) === String(id)) ? S._album : null;
    if (!alb) alb = (((S._albums || {}).albums || []).find((a) => String(a.id) === String(id)) || {});
    openModal('编辑相册', `<label class="fld">相册名称<input class="input" name="title" value="${esc(alb.title || '')}" required maxlength="80"></label>`, async (fd) => {
      await api('/api/albums/' + id, { method: 'PATCH', body: { title: fd.get('title') } });
      toast('相册已更新'); await refresh();
    }, { submitText: '保存' });
  },
  async albumToggle(el) {
    const status = el.dataset.status === 'readonly' ? 'readonly' : 'normal';
    await mutate(() => api('/api/albums/' + el.dataset.id, { method: 'PATCH', body: { status } }), status === 'readonly' ? '已设为只读（暂停上传）' : '已恢复可上传');
  },
  async albumDelete(el) {
    if (!confirm('确认删除该主题相册？相册内所有照片与文件将一并删除，且不可恢复。')) return;
    const id = el.dataset.id;
    try {
      await api('/api/albums/' + id, { method: 'DELETE' });
      toast('相册已删除'); closeModal();
      if (/^#\/album\//.test(location.hash || '')) location.hash = '#/albums'; else await render();
    } catch (e) { toast(e.message, false); }
  },
  async photoDelete(el) {
    if (!confirm('确认删除该照片？原图与展示图都会从服务器删除且不可恢复（若由 QQ 群相册导入，对应条目会回到待导入）。')) return;
    await mutate(() => api('/api/photos/' + el.dataset.id, { method: 'DELETE' }), '照片已删除');
  },

  /* ---- 管理设置（成员 / 岗位 / 班级信息 / 修改密码） ---- */
  changePwd() {
    openModal('修改密码', `<div class="tiny muted">初始密码规则：学生为学号后 6 位；老师 / 助学导师为 hhu@2026。新密码至少 6 位。</div>
      <label class="fld">原密码<input class="input" type="password" name="old_password" required autocomplete="current-password"></label>
      <label class="fld">新密码（至少 6 位）<input class="input" type="password" name="new_password" required minlength="6" autocomplete="new-password"></label>
      <label class="fld">确认新密码<input class="input" type="password" name="confirm_password" required minlength="6" autocomplete="new-password"></label>`, async (fd) => {
      const np = fd.get('new_password') || '';
      if (np !== (fd.get('confirm_password') || '')) throw new Error('两次输入的新密码不一致');
      await api('/api/me/password', { method: 'POST', body: { old_password: fd.get('old_password'), new_password: np } });
      toast('密码已修改，下次登录请使用新密码'); closeModal();
    }, { submitText: '确认修改' });
  },
  memberEdit(el) {
    const kind = el.dataset.kind, id = Number(el.dataset.id);
    const m = (kind === 'supervisor' ? ((S._admin || {}).supervisors || []) : ((S._admin || {}).members || [])).find((x) => x.id === id);
    if (!m) return;
    if (kind === 'supervisor') {
      openModal('编辑老师 / 助学导师', `<label class="fld">姓名<input class="input" name="name" value="${esc(m.name)}" required maxlength="40"></label>
        <label class="fld">备注<input class="input" name="note" value="${esc(m.note || '')}" maxlength="200" placeholder="如：计算机与软件学院辅导员"></label>`, async (fd) => {
        await api('/api/admin/members/' + id, { method: 'PATCH', body: { name: fd.get('name'), note: fd.get('note') || '' } });
        toast('已保存'); await refresh();
      }, { submitText: '保存' });
      return;
    }
    openModal('编辑学生信息', `<label class="fld">姓名<input class="input" name="name" value="${esc(m.name)}" required maxlength="40"></label>
      <div class="form-grid">
        <label class="fld">学号<input class="input" name="student_no" value="${esc(m.student_no || '')}" maxlength="30"></label>
        <label class="fld">性别<select class="input" name="gender"><option value="" ${!m.gender ? 'selected' : ''}>未填</option><option ${m.gender === '男' ? 'selected' : ''}>男</option><option ${m.gender === '女' ? 'selected' : ''}>女</option></select></label>
        <label class="fld">政治面貌<select class="input" name="political_status">${['团员', '中共预备党员', '中共党员', '群众'].map((p) => `<option ${p === (m.political_status || '团员') ? 'selected' : ''}>${p}</option>`).join('')}</select></label>
        <label class="fld">备注<input class="input" name="note" value="${esc(m.note || '')}" maxlength="200"></label>
      </div>`, async (fd) => {
      await api('/api/admin/members/' + id, { method: 'PATCH', body: { name: fd.get('name'), student_no: fd.get('student_no') || '', gender: fd.get('gender') || '', political_status: fd.get('political_status') || '', note: fd.get('note') || '' } });
      toast('已保存'); await refresh();
    }, { submitText: '保存' });
  },
  async memberDelete(el) {
    if (!confirm(`确认删除成员「${el.dataset.name}」？将同时清理其回执、待办等关联记录，且不可恢复（在岗班委 / 督导需先免去岗位）。`)) return;
    await mutate(() => api('/api/admin/members/' + el.dataset.id, { method: 'DELETE' }), '成员已删除');
  },
  async memberReset(el) {
    if (!confirm(`确认重置「${el.dataset.name}」的密码为初始密码？`)) return;
    try { const r = await api('/api/admin/members/' + el.dataset.id + '/reset-password', { method: 'POST', body: {} }); toast(`已重置，初始密码：${r.initial_password}`); await render(); }
    catch (e) { toast(e.message, false); }
  },
  studentNew() {
    openModal('添加学生', `<label class="fld">姓名<input class="input" name="name" required maxlength="40"></label>
      <div class="form-grid">
        <label class="fld">学号<input class="input" name="student_no" maxlength="30"></label>
        <label class="fld">性别<select class="input" name="gender"><option value="">未填</option><option>男</option><option>女</option></select></label>
        <label class="fld">政治面貌<select class="input" name="political_status"><option selected>团员</option><option>中共预备党员</option><option>中共党员</option><option>群众</option></select></label>
        <label class="fld">备注<input class="input" name="note" maxlength="200"></label>
      </div>
      <div class="tiny muted">新成员初始密码：学号后 6 位（未填学号时为 hhu@2026），保存后会提示具体密码。</div>`, async (fd) => {
      const r = await api('/api/admin/members', { method: 'POST', body: { kind: 'student', name: fd.get('name'), student_no: fd.get('student_no') || '', gender: fd.get('gender') || '', political_status: fd.get('political_status') || '团员', note: fd.get('note') || '' } });
      closeModal(); toast(`已添加，初始密码：${r.initial_password}`); await render();
    }, { submitText: '添加' });
  },
  supervisorNew() {
    openModal('添加老师 / 助学导师', `<label class="fld">姓名<input class="input" name="name" required maxlength="40"></label>
      <label class="fld">角色<select class="input" name="role_code"><option value="counselor">辅导员</option><option value="head_teacher">班导师</option><option value="mentor" selected>助学导师</option></select></label>
      <label class="fld">备注<input class="input" name="note" maxlength="200" placeholder="如：计算机与软件学院辅导员"></label>
      <div class="tiny muted">老师 / 助学导师初始密码为 hhu@2026。</div>`, async (fd) => {
      const r = await api('/api/admin/members', { method: 'POST', body: { kind: 'supervisor', name: fd.get('name'), role_code: fd.get('role_code'), note: fd.get('note') || '' } });
      closeModal(); toast(`已添加，初始密码：${r.initial_password}`); await render();
    }, { submitText: '添加' });
  },
  assignNew(el) {
    const code = el.dataset.code;
    const d = S._admin || {};
    const pos = (d.positions || []).find((p) => p.code === code);
    const opts = (d.members || []).map((m) => `<option value="${m.id}">${esc(m.name)}${m.student_no ? '（' + esc(m.student_no) + '）' : ''}${m.codes && m.codes.length ? ' · 现任 ' + esc(m.post_label || '') : ''}</option>`).join('');
    openModal('任命岗位：' + (pos ? pos.label : code), `<label class="fld">选择学生<select class="input" name="member_id" required>${opts}</select></label>
      ${code === 'life' ? `<label class="fld">性别席位<select class="input" name="seat"><option value="">按成员性别自动</option><option value="male">男席</option><option value="female">女席</option></select></label>` : ''}
      <div class="tiny muted">同一岗位同时仅一名在岗（生活委员男 / 女席各一）；若已有在岗成员，请先免去原岗位。</div>`, async (fd) => {
      const body = { member_id: Number(fd.get('member_id')), code };
      if (code === 'life' && fd.get('seat')) body.seat = fd.get('seat');
      await api('/api/admin/assignments', { method: 'POST', body });
      toast('已任命'); await refresh();
    }, { submitText: '任命' });
  },
  async assignDelete(el) {
    if (!el.dataset.id) return toast('缺少岗位记录 ID', false);
    if (!confirm(`确认免去 ${el.dataset.name || ''} 的岗位「${el.dataset.label || ''}」？`)) return;
    await mutate(() => api('/api/admin/assignments/' + el.dataset.id, { method: 'DELETE' }), '已免去岗位');
  },
};

async function qqDoImport(ids) {
  const sel = $('#qqTarget');
  const body = { ids };
  if (sel && sel.value) body.target_album_id = Number(sel.value);
  await mutate(async () => { const r = await api('/api/qq-album/import', { method: 'POST', body }); toast(r.message || '导入完成', !r.failed); if (r.failed && r.errors && r.errors.length) toast(r.errors[0], false); S.qqSel = {}; }, null);
}

/* ---------------- change handlers ---------------- */
const CHANGES = {
  async checkin(el) {
    const sel = el, aid = sel.dataset.aid, mid = sel.dataset.mid, state = sel.value || null;
    let reason = '';
    if (state === '补签') { reason = prompt('补签原因（必填，将留痕）', ''); if (reason === null || !reason.trim()) { toast('补签必须填写原因', false); await render(); return; } }
    if (state === '缺席' || state === '已签到') { /* 直接提交 */ }
    try { await api(`/api/activities/${aid}/checkin`, { method: 'POST', body: { member_id: Number(mid), state, reason: reason || '' } }); toast('签到已更新'); await render(); }
    catch (e) { toast(e.message, false); await render(); }
  },
  noticeCategory(el) {
    const opt = el.options[el.selectedIndex];
    const owner = opt && opt.dataset.owner;
    const sel = $('#ownerSelect');
    if (owner && sel) {
      const hasOpt = Array.from(sel.options).some((o) => o.value === owner);
      if (hasOpt) sel.value = owner;
      else toast('该分类默认归口不是你，已保留你的岗位作为归口', false);
    }
  },
  ttGo(el) { const w = Number(el.value) || 1; const h = '#/timetable?week=' + w; if (location.hash === h) render(); else location.hash = h; },
  schGo(el) { const w = Number(el.value) || 1; const h = '#/schedule?week=' + w; if (location.hash === h) render(); else location.hash = h; },
  oaCatPick(el) {
    const opt = el.options[el.selectedIndex];
    const owner = opt && opt.dataset.owner;
    const sel = $('#oaOwner');
    if (owner && sel && Array.from(sel.options).some((o) => o.value === owner)) sel.value = owner;
  },
  qqPick(el) { S.qqSel = S.qqSel || {}; S.qqSel[Number(el.dataset.id)] = !!el.checked; render(); },
  qqTarget(el) { S.qqTarget = el.value; },
  async qqCatSet(el) {
    try { await api(`/api/qq-album/items/${el.dataset.id}`, { method: 'PATCH', body: { category: el.value } }); toast('分类已更新'); await render(); }
    catch (e) { toast(e.message, false); await render(); }
  },
  async qqActSet(el) {
    try { await api(`/api/qq-album/items/${el.dataset.id}`, { method: 'PATCH', body: { matched_activity_id: el.value ? Number(el.value) : null } }); toast('关联活动已更新'); await render(); }
    catch (e) { toast(e.message, false); await render(); }
  },
  async leagueState(el) {
    try { await api(`/api/league-records/${el.dataset.id}`, { method: 'PATCH', body: { state: el.value } }); toast('状态已更新'); await render(); }
    catch (e) { toast(e.message, false); await render(); }
  },
  async puState(el) {
    try { await api(`/api/pu-records/${el.dataset.id}`, { method: 'PATCH', body: { state: el.value } }); toast('状态已更新'); await render(); }
    catch (e) { toast(e.message, false); await render(); }
  },
  docCatPick(el) {
    const d = S._docs || {};
    const co = (d.category_owners || {})[el.value];
    const sel = $('#docOwnerSel');
    if (co && sel && Array.from(sel.options).some((o) => o.value === co.code)) sel.value = co.code;
  },
  docOwnerFilter(el) { S.docsOwner = el.value || ''; render(); },
  docSearch(el) { S.docsQ = String(el.value || '').trim(); render(); },
  linkSearch(el) { S.linksQ = String(el.value || '').trim(); render(); },
};

/* ---------------- modal lightbox ---------------- */
function openLightbox(pid) {
  const alb = S._album;
  const ph = alb.photos.find((x) => x.id === Number(pid));
  if (!ph) return;
  const p = alb.perms;
  const btns = [];
  if (ph.can_edit || p.can_manage) btns.push(`<button class="btn ghost sm" data-act="photoEdit" data-id="${ph.id}">编辑图注 / 标签 / 许可</button>`);
  if (p.can_review) {
    if (ph.review_state !== 'in_class') btns.push(`<button class="btn sm" data-act="photoApprove" data-id="${ph.id}">通过（班内可见）</button>`);
    btns.push(`<button class="btn danger sm" data-act="photoReturn" data-id="${ph.id}">退回</button>`);
  }
  if (p.can_raw) btns.push(`<button class="btn ghost sm" data-act="photoRaw" data-id="${ph.id}">下载原图（留痕）</button>`);
  if (p.is_committee) btns.push(`<button class="btn soft sm" data-act="photoExport" data-id="${ph.id}">申请外发</button>`);
  if (ph.can_delete || p.can_manage) btns.push(`<button class="btn danger sm" data-act="photoDelete" data-id="${ph.id}">删除照片</button>`);
  const body = `<img class="lightbox-img" src="${ph.url_display}" alt="">
    <div class="row wrap"><span class="pill accent row-pill">${esc(ph.segment || '未分环节')}</span>${pill(ph.review_state === 'in_class' ? '班内可见' : (ph.review_state === 'pending_review' ? '待审核' : (ph.review_state === 'returned' ? '已退回' : ph.review_state)), ph.review_state === 'in_class' ? 'ok' : 'warn')}${ph.sensitivity === 'restricted' ? pill('受限 · 不可外发', 'danger') : ''}${pill('入镜许可：' + ph.consent_state)}</div>
    <div><b>${esc(ph.caption || '（暂无图注）')}</b></div>
    <div class="tiny muted">拍摄 ${fmt(ph.taken_at, true)} · 上传 ${fmt(ph.uploaded_at)} · ${esc(ph.uploader_name || '')} · ${ph.width}×${ph.height}${ph.scene_tags ? ' · 标签：' + esc(ph.scene_tags) : ''}${ph.review_note ? ' · 审核意见：' + esc(ph.review_note) : ''}</div>
    ${btns.length ? `<div class="row wrap">${btns.join('')}</div>` : ''}
    ${!p.is_committee ? '<div class="tiny muted">展示图为 1600px 压缩版；原图下载仅宣传委员 / 班长（及经审批的督导）可用，且每次留痕。</div>' : ''}`;
  openModal('照片', body, null, { wide: true });
}

/* ---------------- forms ---------------- */
function readAsDataURL(file) {
  return new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = () => rej(new Error('读取文件失败：' + file.name)); fr.readAsDataURL(file); });
}

const FORMS = {
  async search(f) {
    const q = String(new FormData(f).get('q') || '').trim();
    if (!q) return toast('请输入搜索关键词', false);
    const h = '#/search?q=' + encodeURIComponent(q);
    if (location.hash === h) await render(); else location.hash = h;
  },
  async gate(f) {
    const code = String(new FormData(f).get('code') || '').trim();
    if (!code) return toast('请输入访问口令', false);
    try {
      await api('/api/gate', { method: 'POST', body: { code }, silent: true });
      toast('访问验证通过');
      S.gateOk = true;
      await bootSession();
    } catch (e) { toast(e.message || '访问口令不正确', false); }
  },
  async login(f) {
    const fd = new FormData(f);
    const account = String(fd.get('account') || '').trim();
    const password = String(fd.get('password') || '');
    if (!account || !password) return toast('请输入账号与密码', false);
    try {
      const r = await api('/api/login', { method: 'POST', body: { account, password } });
      S.me = r.me; S.publicMode = !!r.public_mode;
      const m = await api('/api/me');
      S.term = m.term; S.me = m.me; S.publicMode = !!m.public_mode;
      toast('登录成功，欢迎 ' + S.me.name);
      if (location.hash && location.hash.startsWith('#/login')) location.hash = '#/home';
      else if (location.hash && location.hash !== '#/home' && location.hash !== '#/') location.hash = '#/home';
      await render();
    } catch (e) { toast(e.message, false); }
  },
  async noticeNew(f) {
    const fd = new FormData(f);
    const due = fd.get('due_at');
    if (!due) return toast('请填写截止时间', false);
    const body = {
      title: fd.get('title'), category: fd.get('category'), owner_code: fd.get('owner_code'), urgency: fd.get('urgency'),
      visibility: fd.get('visibility'), source_system: fd.get('source_system'), source_title: fd.get('source_title') || undefined,
      source_doc_no: fd.get('source_doc_no'), source_url: fd.get('source_url'), received_channel: fd.get('received_channel'),
      body: fd.get('body'), due_at: due + ':00',
      receipt_config: { read: fd.get('r_read') === 'on', confirm: fd.get('r_confirm') === 'on',
        submit: { enabled: fd.get('r_submit') === 'on', what: fd.get('submit_what') || '材料', review_required: fd.get('r_review') === 'on' },
        signup: { enabled: fd.get('r_signup') === 'on', capacity: fd.get('signup_cap') || null } },
      publish: fd.get('publish') === 'now',
    };
    try {
      const r = await api('/api/notices', { method: 'POST', body });
      const det = await api('/api/notices/' + r.id);
      toast(det.status === 'pending_review' ? '已提交班长审核' : (det.status === 'published' ? '已发布，已生成回执' : '已保存草稿'));
      location.hash = '#/notice/' + r.id; if (location.hash === '#/notice/' + r.id) await render();
    } catch (e) { toast(e.message, false); }
  },
  async activityNew(f) {
    const fd = new FormData(f);
    const body = { title: fd.get('title'), type: fd.get('type'), participation_mode: fd.get('participation_mode'),
      start_at: fd.get('start_at') || null, end_at: fd.get('end_at') || null, location: fd.get('location'),
      signup_deadline: fd.get('signup_deadline') || null, capacity: fd.get('capacity') || null, note: fd.get('note') };
    try { const r = await api('/api/activities', { method: 'POST', body }); toast('已保存草稿，可在活动页发布'); location.hash = '#/activity/' + r.id; if (location.hash === '#/activity/' + r.id) await render(); }
    catch (e) { toast(e.message, false); }
  },
  async photoUpload(f) {
    const albumId = f.dataset.album || (S._album && S._album.id);
    const files = Array.from(f.querySelector('input[type=file]').files || []);
    if (!files.length) return toast('请选择照片', false);
    const fd = new FormData(f);
    const btn = f.querySelector('button[type=submit]'); if (btn) { btn.disabled = true; btn.textContent = '上传中…'; }
    let ok = 0, fail = [];
    for (let i = 0; i < files.length; i++) {
      try {
        const data = await readAsDataURL(files[i]);
        await api(`/api/albums/${albumId}/photos`, { method: 'POST', body: { data, filename: files[i].name, caption: fd.get('caption') || '', segment: fd.get('segment') || '', tags: fd.get('tags') || '', consent: fd.get('consent') || '未采集', sensitivity: fd.get('sensitivity') === 'restricted' ? 'restricted' : 'normal' } });
        ok++;
      } catch (e) { fail.push(files[i].name + '：' + e.message); }
      if (btn) btn.textContent = `上传中 ${i + 1}/${files.length}…`;
    }
    toast(`已上传 ${ok} 张${fail.length ? '，失败 ' + fail.length + ' 张（' + fail[0] + '）' : ''}，待审核后在班内可见`, !fail.length);
    await refresh();
  },
  async todoAdd(f) {
    const fd = new FormData(f); const title = (fd.get('title') || '').trim(); if (!title) return;
    try { await api('/api/todos', { method: 'POST', body: { title } }); await render(); } catch (e) { toast(e.message, false); }
  },
  async appealMsg(f) {
    const content = (new FormData(f).get('content') || '').trim(); if (!content) return;
    await mutate(() => api(`/api/appeals/${f.dataset.id}/messages`, { method: 'POST', body: { content } }), '已发送');
  },
  async appealAnonMsg(f) {
    const content = (new FormData(f).get('content') || '').trim(); if (!content) return;
    const code = f.dataset.code;
    await mutate(async () => { await api('/api/appeals/by-code/messages', { method: 'POST', body: { code, content } }); const r = await api('/api/appeals/by-code?code=' + encodeURIComponent(code)); S.anonAppeal = r.appeal; }, '已发送');
  },
  async objection(f) {
    const content = (new FormData(f).get('content') || '').trim(); if (!content) return;
    await mutate(() => api(`/api/publicity/${f.dataset.id}/objections`, { method: 'POST', body: { content } }), '异议已提交');
  },
  async appealLookup(f) {
    const code = (new FormData(f).get('code') || '').trim().toUpperCase(); if (!code) return;
    try { const r = await api('/api/appeals/by-code?code=' + encodeURIComponent(code), { silent: true }); S.anonAppeal = r.appeal; await render(); }
    catch (e) { toast('未找到该回执码（或你尚未登录）', false); }
  },
  async termForm(f) {
    const fd = new FormData(f);
    await mutate(async () => { await api('/api/admin/term', { method: 'PUT', body: { first_monday: fd.get('first_monday') || '', total_weeks: fd.get('total_weeks') || '' } }); const m = await api('/api/me'); S.term = m.term; }, '已保存');
  },
  async ttImport(f) {
    const file = (f.querySelector('input[type=file]') || {}).files;
    if (!file || !file[0]) return toast('请选择 .xls 课表文件', false);
    if (!/\.xls$/i.test(file[0].name)) return toast('仅支持 .xls 课表文件（不支持 .xlsx / 图片）', false);
    if (file[0].size > 5 * 1024 * 1024) return toast('课表文件不能超过 5MB', false);
    const btn = f.querySelector('button[type=submit]'); if (btn) { btn.disabled = true; btn.textContent = '导入中…'; }
    try {
      const data = await readAsDataURL(file[0]);
      const r = await api('/api/timetable/import', { method: 'POST', body: { data } });
      toast(`课表已导入：${r.entries} 条课程、${r.notes} 条备注`);
      S.route = null; await refresh();
    } catch (e) { toast(e.message || '导入失败', false); if (btn) { btn.disabled = false; btn.textContent = '导入并覆盖课表'; } }
  },
  async roleTaskAdd(f) {
    const fd = new FormData(f);
    const code = f.dataset.code;
    const body = { title: (fd.get('title') || '').trim(), due_at: fd.get('due_at') || null };
    if (!body.title) return toast('请填写待办内容', false);
    await api(`/api/workbench/${code}/tasks`, { method: 'POST', body });
    toast('已登记岗位待办'); await render();
  },
  async leagueAdd(f) {
    const fd = new FormData(f);
    const held = fd.get('held_at');
    const body = { type: fd.get('type'), title: (fd.get('title') || '').trim(), place: fd.get('place') || '', note: fd.get('note') || '', state: '已完成' };
    if (held) body.held_at = held + ':00';
    if (!body.title) return toast('请填写团务记录标题', false);
    await api('/api/league-records', { method: 'POST', body });
    toast('已登记团务记录'); await refresh();
  },
  async puAdd(f) {
    const fd = new FormData(f);
    const body = { item_name: (fd.get('item_name') || '').trim(), category: fd.get('category'), note: fd.get('note') || '', activity_id: fd.get('activity_id') ? Number(fd.get('activity_id')) : null };
    if (!body.item_name) return toast('请填写 PU 项目名称', false);
    await api('/api/pu-records', { method: 'POST', body });
    toast('已登记 PU 申报记录'); await refresh();
  },
  async docUpload(f) {
    const fileInput = f.querySelector('input[type=file]');
    if (!fileInput || !fileInput.files || !fileInput.files[0]) return toast('请选择要上传的文件', false);
    const fd = new FormData(f);
    const btn = f.querySelector('button[type=submit]'); if (btn) { btn.disabled = true; btn.textContent = '上传中…'; }
    try {
      const r = await uploadFD('/api/documents', fd);
      toast('已上传：' + (r.document ? r.document.title : '资料文件') + (r.document && r.document.activity_title ? '（已关联活动：' + r.document.activity_title + '）' : ''));
      S.docsCat = ''; S.docsOwner = ''; S.docsQ = ''; S.docsAct = '';
      if ((location.hash || '').indexOf('?') >= 0) location.hash = '#/documents'; else await refresh();
    } catch (e) { toast(e.message || '上传失败', false); if (btn) { btn.disabled = false; btn.textContent = '上传并保存'; } }
  },
  async qqUpload(f) {
    const fileInput = f.querySelector('input[type=file]');
    if (!fileInput || !fileInput.files || !fileInput.files.length) return toast('请选择照片', false);
    const fd = new FormData(f);
    const btn = f.querySelector('button[type=submit]'); if (btn) { btn.disabled = true; btn.textContent = '上传中…'; }
    try {
      const r = await uploadFD('/api/qq-album/upload', fd);
      toast(r.message || `已上传 ${r.added} 张`, !r.failed);
      if (r.failed && r.errors && r.errors.length) toast(r.errors[0], false);
      S.qqSel = {};
      await refresh();
    } catch (e) { toast(e.message || '上传失败', false); if (btn) { btn.disabled = false; btn.textContent = '上传到待导入区'; } }
  },
  async oaImport(f) {
    const raw = String(new FormData(f).get('payload') || '').trim();
    if (!raw) return toast('请粘贴 OA 通知 JSON', false);
    let parsed;
    try { parsed = JSON.parse(raw); } catch (e) { return toast('JSON 解析失败：' + e.message, false); }
    const items = Array.isArray(parsed) ? parsed : (parsed && Array.isArray(parsed.items) ? parsed.items : null);
    if (!items || !items.length) return toast('JSON 需为数组或 {"items":[...]} 且不能为空', false);
    try {
      const r = await api('/api/integrations/hhu_oa/sync', { method: 'POST', body: { items } });
      toast(r.message || '已导入 OA 通知'); await refresh();
    } catch (e) { toast(e.message, false); }
  },
  async profileForm(f) {
    const fd = new FormData(f);
    await mutate(async () => {
      await api('/api/admin/profile', { method: 'PUT', body: { class_name: fd.get('class_name') || '', college: fd.get('college') || '', campus: fd.get('campus') || '', term_name: fd.get('term_name') || '' } });
      const m = await api('/api/me'); S.term = m.term; S.me = m.me;
    }, '班级信息已保存');
  },
  async intSave(f) {
    const fd = new FormData(f);
    const code = f.dataset.code;
    const cfg = {};
    for (const [k, v] of fd.entries()) {
      if (k.startsWith('cfg_')) cfg[k.slice(4)] = String(v || '').trim();
    }
    const body = { mode: fd.get('mode'), enabled: fd.get('enabled') === 'on', config: cfg };
    if (fd.get('clear_secret') === 'on') cfg.clear_secret = true;
    await api('/api/integrations/' + code, { method: 'PUT', body });
    toast('已保存对接配置'); await render();
  },
};

/* ---------------- router ---------------- */
function parseHash() {
  const raw = (location.hash || '#/home').replace(/^#\/?/, '') || 'home';
  const [p, qs] = raw.split('?');
  const seg = p.split('/').filter(Boolean);
  const q = Object.fromEntries(new URLSearchParams(qs || ''));
  return { name: seg[0] || 'home', id: seg[1] || null, q };
}

async function render() {
  const r = parseHash(); S.route = r;
  const app = $('#app');
  if (!S.gateOk) {
    if (!S.loginInfo) await loadLoginInfo();
    if (!S.gateOk) { app.innerHTML = gateHTML(); window.scrollTo(0, 0); return; }
  }
  if (r.name === 'login') {
    if (S.me && !isGuest()) { location.hash = '#/home'; return; }
    if (!S.loginInfo) await loadLoginInfo();
    app.innerHTML = loginHTML(true);
    window.scrollTo(0, 0);
    return;
  }
  if (!S.me) { if (!S.loginInfo) await loadLoginInfo(); app.innerHTML = loginHTML(); return; }
  let active = r.name, title = '首页', body = '';
  try {
    if (r.name === 'home') { body = await viewHome(); }
    else if (r.name === 'search') { active = 'home'; title = '搜索'; body = await viewSearch(r.q.q || ''); }
    else if (r.name === 'notices') { active = 'notices'; title = '通知'; body = await viewNotices(); }
    else if (r.name === 'notice' && r.id === 'new') { active = 'notices'; title = '转载通知'; body = viewNoticeNew(); }
    else if (r.name === 'notice') { active = 'notices'; title = '通知详情'; body = await viewNoticeDetail(r.id); }
    else if (r.name === 'activities') { active = 'activities'; title = '活动'; body = await viewActivities(); }
    else if (r.name === 'activity' && r.id === 'new') { active = 'activities'; title = '发起活动'; body = viewActivityNew(); }
    else if (r.name === 'activity') { active = 'activities'; title = '活动详情'; body = await viewActivityDetail(r.id); }
    else if (r.name === 'albums') { active = 'albums'; title = '相册'; body = await viewAlbums(); }
    else if (r.name === 'album') { active = 'albums'; title = '相册'; body = await viewAlbumDetail(r.id); }
    else if (r.name === 'documents') {
      active = 'documents'; title = '资料文件';
      const qid = r.q.activity_id || '';
      if (qid !== S.docsAct) { S.docsAct = qid; if (qid) { S.docsCat = ''; S.docsOwner = ''; S.docsQ = ''; } }
      body = await viewDocuments();
    }
    else if (r.name === 'links') { active = 'links'; title = '网址导航'; body = await viewLinks(); }
    else if (r.name === 'members') { active = 'members'; title = '成员与角色'; body = await viewMembers(); }
    else if (r.name === 'timetable') { active = 'timetable'; title = '班级课表'; body = await viewTimetable(r.q.week); }
    else if (r.name === 'schedule') { active = 'schedule'; title = '班级日程'; body = await viewSchedule(r.q.week); }
    else if (r.name === 'workbench') { active = 'workbench'; title = '班委工作台'; body = await viewWorkbench(r.q.code); }
    else if (r.name === 'qq-album') { active = 'qq-album'; title = 'QQ 群相册'; body = await viewQqAlbum(); }
    else if (r.name === 'integrations') { active = 'integrations'; title = '对接平台'; body = await viewIntegrations(); }
    else if (r.name === 'oa-inbox') { active = 'oa-inbox'; title = 'OA 收件箱'; body = await viewOaInbox(); }
    else if (r.name === 'todos') { active = 'todos'; title = '我的待办'; body = await viewTodos(); }
    else if (r.name === 'meetings') { active = 'meetings'; title = '会议与纪要'; body = await viewMeetings(); }
    else if (r.name === 'meeting') { active = 'meetings'; title = '会议纪要'; body = await viewMeetingDetail(r.id); }
    else if (r.name === 'appeals') { active = 'appeals'; title = '诉求与建议'; body = await viewAppeals(); }
    else if (r.name === 'appeal') { active = 'appeals'; title = '诉求详情'; body = await viewAppealDetail(r.id); }
    else if (r.name === 'publicity') {
      active = 'publicity';
      if (r.id) { title = '公示详情'; body = await viewPublicityDetail(r.id); }
      else { title = '公示'; body = await viewPublicity(); }
    }
    else if (r.name === 'admin') { active = 'admin'; title = '管理设置'; body = await viewAdmin(); }
    else { body = '<div class="empty">页面不存在，<a class="link" href="#/home">回到首页</a></div>'; }
  } catch (e) {
    if (e.status === 401) { S.me = null; if (!S.loginInfo) await loadLoginInfo(); app.innerHTML = loginHTML(); return; }
    body = `<div class="empty">加载失败：${esc(e.message)}　<a class="link" href="#/home">回到首页</a></div>`;
  }
  app.innerHTML = shell(active, title, body);
  window.scrollTo(0, 0);
}

/* ---------------- event delegation ---------------- */
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (!el) return;
  const fn = ACTIONS[el.dataset.act];
  if (!fn) return;
  e.preventDefault();
  try { const r = fn(el, e); if (r && r.catch) r.catch((err) => toast(err.message || '操作失败', false)); }
  catch (err) { toast(err.message || '操作失败', false); }
});
document.addEventListener('change', (e) => {
  const el = e.target.closest('[data-change]');
  if (!el) return;
  const fn = CHANGES[el.dataset.change];
  if (fn) { try { const r = fn(el, e); if (r && r.catch) r.catch((err) => toast(err.message || '操作失败', false)); } catch (err) { toast(err.message || '操作失败', false); } }
});
document.addEventListener('submit', async (e) => {
  const mf = e.target.closest('#modal-form');
  if (mf) {
    e.preventDefault();
    if (!MODAL_SUBMIT) return;
    const fd = new FormData(mf);
    try { await MODAL_SUBMIT(fd); } catch (err) { toast(err.message || '操作失败', false); }
    return;
  }
  const f = e.target.closest('form[data-form]');
  if (!f) return;
  e.preventDefault();
  const fn = FORMS[f.dataset.form];
  if (!fn) return;
  try { await fn(f, e); } catch (err) { toast(err.message || '操作失败', false); }
});
window.addEventListener('hashchange', () => { closeModal(); render(); });

/* ---------------- boot ---------------- */
async function bootSession() {
  await loadLoginInfo();
  if (S.gateRequired && !S.gateOk) { S.me = null; render(); return; }
  try { const m = await api('/api/me', { silent: true }); S.me = m.me; S.term = m.term; S.publicMode = !!m.public_mode; }
  catch (e) { S.me = null; S.term = null; }
  render();
}
(async function boot() {
  await loadLoginInfo();
  try {
    const u = new URL(location.href);
    if (u.searchParams.has('gate')) {
      u.searchParams.delete('gate');
      history.replaceState({}, '', u.pathname + (u.search ? u.search : '') + u.hash);
    }
  } catch (e) {}
  if (S.gateRequired && !S.gateOk) { S.me = null; render(); return; }
  await bootSession();
})();

