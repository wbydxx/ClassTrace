#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""班迹 ClassTrace · 班级工作台（本地可运行版）
Python 标准库 + SQLite + Pillow(可选，用于图片处理)。仅绑定 127.0.0.1。
启动：python server.py [--reset]
环境变量：PORT（默认 8765）、CLASSTRACE_HOST（默认 127.0.0.1）、CLASSTRACE_DATA（默认 app/data）
"""
import base64
import csv
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import sqlite3
import sys
import traceback
import time
import uuid
import zipfile
from datetime import date, datetime, timedelta
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
from urllib.request import Request as UrlRequest, urlopen as urlopen_req
from urllib.error import HTTPError, URLError
import hashlib
import email.policy
from email.parser import BytesParser

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except Exception:  # Pillow 不存在时，相册上传会提示不可用
    Image = None

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.abspath(os.environ.get("CLASSTRACE_DATA") or os.path.join(BASE, "data"))
DB_PATH = os.path.join(DATA_DIR, "classtrace.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DOC_DIR = os.path.join(UPLOAD_DIR, "docs")
WEB_DIR = os.path.join(BASE, "web")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")
IMPORTS_DIR = os.path.join(DATA_DIR, "imports")
SEED_DIR = os.path.join(BASE, "seed")
QQ_STAGE_DIR = os.path.join(IMPORTS_DIR, "qq_album", "staged")
PORT = int(os.environ.get("PORT", "8765"))
HOST = os.environ.get("CLASSTRACE_HOST") or ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")

# 本机 HTTP 中转接口网关（gateway.py）：计划与四平台对接通过它读取学校系统数据
GATEWAY_HOST = os.environ.get("CLASSTRACE_GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.environ.get("CLASSTRACE_GATEWAY_PORT", "8770"))
GATEWAY_TOKEN = os.environ.get("CLASSTRACE_GATEWAY_TOKEN", "classtrace-local-gateway-token")
GATEWAY_ENDPOINTS = {
    "qq_group_album": "/api/qq-album",
    "zhihui_tuandjian": "/api/zhihui/league-records",
    "pu_pocket": "/api/pu/pu-records",
    "hhu_oa": "/api/oa/notices",
}
# 公开只读模式：访客免登录只读（查看 / 查询 / 下载），仅数据管理员登录后可写。
# 发布部署副本默认开启（并在构建时置为 True）；本地完整版默认关闭。
# 可用 CLASSTRACE_PUBLIC_READONLY=1/0 或 CLASSTRACE_ACCESS_MODE=public/private 显式覆盖。
_DEFAULT_PUBLIC_READONLY = True
ACCESS_FILE = os.path.join(BASE, "deploy_access.json")


def _load_access_file():
    try:
        if os.path.isfile(ACCESS_FILE):
            with open(ACCESS_FILE, "r", encoding="utf-8") as fh:
                d = json.load(fh) or {}
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}


_ACCESS_CFG = _load_access_file()
_ENV_ACCESS_MODE = os.environ.get("CLASSTRACE_ACCESS_MODE")
_ACCESS_MODE = str((_ENV_ACCESS_MODE if _ENV_ACCESS_MODE is not None else _ACCESS_CFG.get("access_mode", "")) or "").strip().lower()
_ENV_PUBLIC_FLAG = os.environ.get("CLASSTRACE_PUBLIC_READONLY")
_PUBLIC_FLAG = str((_ENV_PUBLIC_FLAG if _ENV_PUBLIC_FLAG is not None else _ACCESS_CFG.get("public_readonly", "")) if (_ENV_PUBLIC_FLAG is not None or _ACCESS_CFG.get("public_readonly", "") != "") else "").strip().lower()
if _PUBLIC_FLAG in ("1", "true", "yes", "on") or _ACCESS_MODE in ("public", "public-readonly", "public_readonly", "readonly"):
    PUBLIC_READONLY = True
elif _PUBLIC_FLAG in ("0", "false", "no", "off") or _ACCESS_MODE in ("private", "full", "local"):
    PUBLIC_READONLY = False
else:
    PUBLIC_READONLY = _DEFAULT_PUBLIC_READONLY
_ENV_ACCESS_CODE = os.environ.get("CLASSTRACE_ACCESS_CODE")
ACCESS_CODE = str((_ENV_ACCESS_CODE if _ENV_ACCESS_CODE is not None else _ACCESS_CFG.get("access_code", "")) or "").strip()
_ENV_LOGIN_SCOPE = os.environ.get("CLASSTRACE_LOGIN_SCOPE")
LOGIN_SCOPE = str((_ENV_LOGIN_SCOPE if _ENV_LOGIN_SCOPE is not None else _ACCESS_CFG.get("login_scope", "all")) or "all").strip().lower()
OWNER_ACCOUNT = str(os.environ.get("CLASSTRACE_OWNER_ACCOUNT") or "admin").strip() or "admin"
OWNER_PASSWORD = str(os.environ.get("CLASSTRACE_OWNER_PASSWORD") or "")
OWNER_FILE = os.path.join(BASE, "deploy_owner.json")
_OWNER_CFG = None


def owner_login_credentials():
    """数据管理员登录凭据：优先环境变量，其次部署目录内未入库的 deploy_owner.json。"""
    global _OWNER_CFG
    if _OWNER_CFG is None:
        acct, pwd = OWNER_ACCOUNT, OWNER_PASSWORD
        if not pwd and os.path.isfile(OWNER_FILE):
            try:
                with open(OWNER_FILE, "r", encoding="utf-8") as fh:
                    d = json.load(fh) or {}
                acct = str(d.get("account") or acct).strip() or acct
                pwd = str(d.get("password") or "")
            except Exception:
                pass
        _OWNER_CFG = (acct, pwd)
    return _OWNER_CFG


# 活动类型 → 资料文件挂接分类（策划书随活动归档进入资料文件模块对应类别）
ACT_TYPE_DOC = {"主题团日": "团务材料", "主题班会": "活动材料", "志愿服务": "活动材料", "班级团建": "文艺素材",
                "学科竞赛与学业互助": "学业资料", "参观实践": "活动材料", "文体赛事": "体育素材",
                "联合活动": "活动材料", "心理健康活动": "心理材料", "其他": "其他"}


def gateway_base():
    return "http://%s:%d" % (GATEWAY_HOST, GATEWAY_PORT)

POSITIONS = {
    "president": "班长", "secretary": "团支书", "academic": "学习委员",
    "organizer": "组织委员", "publicity": "宣传委员", "life": "生活委员",
    "psych": "心理委员", "arts": "文艺委员", "sports": "体育委员",
}
COMMITTEE = set(POSITIONS.keys())
SUPERVISORS = {"counselor": "辅导员", "head_teacher": "班导师", "mentor": "助学导师"}
SUPERVISOR_SEED = [("counselor", "李老师"), ("head_teacher", "周老师"), ("mentor", "陈明学长"), ("mentor", "林悦学姐")]
SUPERVISOR_DEFAULT_PASSWORD = "hhu@2026"
MEMBER_DEFAULT_PASSWORD_HINT = "学生初始密码为学号后 6 位；老师 / 助学导师初始密码为 hhu@2026"

# 班委职责上传文件的分类与归口
DOC_CATS = ["通知资料", "班级制度", "团务材料", "学业资料", "活动材料", "宣传素材", "生活后勤", "心理材料", "文艺素材", "体育素材", "其他"]
DOC_CAT_OWNER = {"通知资料": "president", "班级制度": "president", "团务材料": "secretary", "学业资料": "academic",
                 "活动材料": "organizer", "宣传素材": "publicity", "生活后勤": "life", "心理材料": "psych",
                 "文艺素材": "arts", "体育素材": "sports", "其他": "president"}
DOC_ROLE_CATS = {}
for _cat, _own in DOC_CAT_OWNER.items():
    DOC_ROLE_CATS.setdefault(_own, []).append(_cat)
for _code in COMMITTEE:
    DOC_ROLE_CATS[_code] = DOC_ROLE_CATS.get(_code, [])
DOC_BLOCKED_EXT = {".exe", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".js", ".jar", ".msi", ".dll", ".sh"}

LINK_CATS = ["学校学院", "教务教学", "团学工作", "第二课堂", "学习资源", "生活服务", "常用工具", "其他"]
LINK_SEED = [
    ("河海大学官网", "https://www.hhu.edu.cn/", "学校学院", "学校主页、新闻与机构导航", "president", 90, 1),
    ("河海大学网上办事服务大厅", "https://mynew.hhu.edu.cn/", "教务教学", "学校 OA / 办事大厅入口（需统一身份认证）", "president", 80, 1),
    ("智慧团建", "https://zhtj.youth.cn/zhtj/", "团学工作", "团员管理、组织生活与团务记录（团支书对接）", "secretary", 70, 1),
    ("PU 口袋校园", "https://www.pocketuni.net/", "第二课堂", "第二课堂活动申报与参与记录（组织委员对接）", "organizer", 60, 0),
    ("中国高等教育学生信息网（学信网）", "https://www.chsi.com.cn/", "学习资源", "学籍学历查询与在线验证", "academic", 50, 0),
    ("全国大学英语四、六级考试", "https://cet.neea.edu.cn/", "学习资源", "四六级报名、准考证与成绩查询入口", "academic", 40, 0),
    ("中国大学 MOOC", "https://www.icourse163.org/", "学习资源", "在线开放课程与自主学习资源", "academic", 30, 0),
    ("中国志愿服务网", "https://www.chinavolunteer.cn/", "第二课堂", "志愿服务项目与时长查询（只做入口，不认定时长）", "organizer", 20, 0),
]

DEFAULT_CATEGORIES = [
    {"name": "班级通知", "owner": "president"},
    {"name": "学习考试", "owner": "academic"},
    {"name": "团支部", "owner": "secretary"},
    {"name": "学院通知", "owner": "president"},
    {"name": "奖助评优", "owner": "president"},
    {"name": "实习就业", "owner": "president"},
    {"name": "生活后勤", "owner": "life"},
    {"name": "心理", "owner": "psych"},
    {"name": "体育", "owner": "sports"},
    {"name": "文艺", "owner": "arts"},
    {"name": "组织（PU·志愿）", "owner": "organizer"},
]

DEFAULT_CHANNELS = [
    {"code": "class_official", "name": "班级公众号", "reviewer": "president"},
    {"code": "college_media", "name": "学院新媒体", "reviewer": "counselor"},
    {"code": "league_media", "name": "学院团委新媒体", "reviewer": "mentor"},
]

APPEAL_OWNER = {"学习": "academic", "生活后勤": "life", "活动": "organizer",
                "班委工作": "president", "其他": "president"}

ACTIVITY_TYPES = ["主题团日", "主题班会", "志愿服务", "班级团建", "学科竞赛与学业互助",
                  "参观实践", "文体赛事", "联合活动", "心理健康活动", "其他"]

# 2026 级软件工程 2 班名单：依据教务系统学生名单截图（序号 250–277），按用户要求排除 261 号顾行舟（2688020213）
ROSTER = [
    ("2688020201", "沈清和", "女", "团员"),
    ("2688020202", "陆知遥", "女", "团员"),
    ("2688020203", "宋雨桐", "女", "团员"),
    ("2688020204", "唐嘉言", "女", "团员"),
    ("2688020205", "许星野", "女", "团员"),
    ("2688020206", "何思齐", "女", "团员"),
    ("2688020207", "吕安然", "女", "团员"),
    ("2688020208", "施明远", "男", "团员"),
    ("2688020209", "张书宁", "男", "团员"),
    ("2688020210", "孔令仪", "男", "团员"),
    ("2688020211", "曹亦然", "男", "团员"),
    ("2688020212", "严子墨", "男", "团员"),
    ("2688020214", "华景行", "男", "团员"),
    ("2688020215", "金若溪", "男", "团员"),
    ("2688020216", "魏南乔", "男", "团员"),
    ("2688020217", "陶诗雨", "男", "团员"),
    ("2688020218", "姜云舒", "男", "团员"),
    ("2688020219", "戚文昊", "男", "团员"),
    ("2688020220", "谢知行", "男", "团员"),
    ("2688020221", "邹以宁", "男", "团员"),
    ("2688020222", "柏思远", "男", "团员"),
    ("2688020223", "水灵溪", "男", "团员"),
    ("2688020224", "窦嘉禾", "男", "团员"),
    ("2688020225", "章明哲", "男", "团员"),
    ("2688020226", "云舒然", "男", "团员"),
    ("2688020227", "苏念安", "男", "团员"),
    ("2688020228", "潘子衿", "男", "团员"),
]
ROSTER_EXCLUDED = [("2688020213", "顾行舟", "男")]
ROSTER_SOURCE = "教务系统学生名单截图（序号 250–277，共 28 人），按班级要求排除 261 号顾行舟（2688020213）后为 27 人；学号、性别取自名单；按班级基础信息，全班同学均为团员。"

TT_DAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
TT_SLOTS = [
    {"slot": 1, "label": "第一大节", "periods": "1-2小节", "start": "08:00", "end": "09:35"},
    {"slot": 2, "label": "第二大节", "periods": "3-5小节", "start": "09:50", "end": "12:15"},
    {"slot": 3, "label": "第三大节", "periods": "6-7小节", "start": "14:00", "end": "15:35"},
    {"slot": 4, "label": "第四大节", "periods": "8-9小节", "start": "15:50", "end": "17:25"},
    {"slot": 5, "label": "第五大节", "periods": "10-12小节", "start": "18:30", "end": "20:55"},
]

QQ_CATS = ["主题团日", "主题班会", "志愿服务", "参观实践", "文体赛事", "班级团建", "学业互助", "合影", "其他"]
PU_CATS = ["志愿服务", "社会实践", "文体艺术", "学术科技", "思想引领", "其他"]
PU_STATES = ["待申报", "已申报", "已登记", "未通过"]
LEAGUE_TYPES = ["主题团日", "青年大学习", "推优入党", "组织生活会", "团费收缴", "团员教育评议", "其他"]
LEAGUE_STATES = ["待开展", "已完成"]
ROLE_DUTY = {
    "president": "统筹班委、通知落实、诉求闭环、特色建设、异常上报；班级管理员（名单、岗位、审核链、导出审批）。",
    "secretary": "团员管理、思想引领、青年大学习、主题团日、推优入党、智慧团建、团务归档。",
    "academic": "学风建设、学业帮扶、课程考试竞赛通知、学情统计、学业预警；班级课表维护。",
    "organizer": "PU 第二课堂申报记录、志愿服务/社会实践、活动签到、材料报送。",
    "publicity": "活动影像、事迹挖掘、简讯与通讯稿、班级文化宣传；相册管理、QQ 群相册导入与外发申请。",
    "life": "宿舍走访、夜不归宿日/零报告、后勤诉求、宿舍文化、风险联动；班费（会计/出纳）。",
    "psych": "心理班会、科普宣传、情绪观察、隐私保护、危机上报。",
    "arts": "文艺骨干、节日活动、赛事动员、素材移交。",
    "sports": "校园跑、体育赛事、运动团建、安全提醒。",
}
ROLE_BOUNDARY = {
    "president": "不代填回执内容；不公开敏感台账；不做班内排名；不替代辅导员处理危机。",
    "secretary": "不认定学时/志愿时长；不代填团员信息；推优不做线上投票。",
    "academic": "不排名、不公开个人成绩；不代办学籍/成绩复核；不担保结果。",
    "organizer": "不认定 PU 学时/志愿时长；不代填材料；票决材料不上传公开区。",
    "publicity": "不擅自外发；不拍寝室内部、不拍未同意正脸；不编造图注与事实；群相册照片未确认入镜许可前不可外发。",
    "life": "不公开个人宿舍矛盾/卫生排名；不拍查寝照；班费不接支付；大额须先报备。",
    "psych": "不诊断、不评估、不承担后续责任；不打听不议论；不与生活委员职责混岗。",
    "arts": "不临时征召（须提前摸底排期）；不强制参加。",
    "sports": "不认定体测/体育成绩；不存体测成绩明细；无安全预案不组织高风险活动。",
}
SECRET_KEYS = ("token", "cookie", "api_key", "password")


# ----------------------------------------------------------------------------
# 时间与通用工具
# ----------------------------------------------------------------------------
def now():
    return datetime.now().replace(microsecond=0)


def iso(dt):
    if dt is None:
        return None
    if isinstance(dt, str):
        return dt
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def parse_dt(s):
    if not s:
        return None
    s = str(s).strip().replace(" ", "T")
    if len(s) == 16:
        s += ":00"
    s = s[:19]
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def jdump(obj):
    return json.dumps(obj, ensure_ascii=False)


def jload(s, default=None):
    if not s:
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


def next_no(conn, prefix, table, col):
    year = now().year
    like = f"{prefix}-{year}-%"
    rows = conn.execute(f"SELECT {col} FROM {table} WHERE {col} LIKE ?", (like,)).fetchall()
    mx = 0
    for r in rows:
        try:
            mx = max(mx, int(r[col].rsplit("-", 1)[1]))
        except Exception:
            pass
    return f"{prefix}-{year}-{mx + 1:04d}"


def audit(conn, ctx, action, obj_type="", obj_id="", detail=""):
    me = ctx.get("me") if ctx else None
    conn.execute(
        "INSERT INTO audit_logs(at, actor_id, actor_name, action, object_type, object_id, detail) VALUES (?,?,?,?,?,?,?)",
        (iso(now()), me["id"] if me else None, me["name"] if me else "系统", action, obj_type, str(obj_id or ""), str(detail or "")[:500]),
    )


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# ----------------------------------------------------------------------------
# 数据库
# ----------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS members(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_no TEXT, name TEXT NOT NULL, gender TEXT,
  political_status TEXT, kind TEXT NOT NULL DEFAULT 'student', note TEXT, created_at TEXT,
  password_salt TEXT, password_hash TEXT
);
CREATE TABLE IF NOT EXISTS assignments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL, code TEXT NOT NULL, seat TEXT,
  started_at TEXT, ended_at TEXT
);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS notices(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, title TEXT, category TEXT, urgency TEXT DEFAULT '普通',
  source_system TEXT, source_title TEXT, source_doc_no TEXT, source_url TEXT, source_published_at TEXT,
  received_channel TEXT, body TEXT, owner_code TEXT, owner_member_id INTEGER, co_owners TEXT,
  visibility TEXT DEFAULT '全班', due_at TEXT, receipt_config TEXT, publish_text TEXT, status TEXT DEFAULT 'draft',
  created_by INTEGER, created_at TEXT, published_at TEXT, closed_at TEXT, archived_at TEXT
);
CREATE TABLE IF NOT EXISTS notice_receipts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, notice_id INTEGER NOT NULL, member_id INTEGER NOT NULL,
  read_at TEXT, confirm_state TEXT DEFAULT '未确认', confirm_mode TEXT, confirm_by INTEGER, confirm_at TEXT,
  submit_state TEXT DEFAULT '未提交', submitted_at TEXT, content_text TEXT, file_path TEXT, file_name TEXT,
  review_note TEXT, signup_state TEXT DEFAULT '未报名', signup_at TEXT, remark TEXT, updated_at TEXT,
  UNIQUE(notice_id, member_id)
);
CREATE TABLE IF NOT EXISTS notice_updates(
  id INTEGER PRIMARY KEY AUTOINCREMENT, notice_id INTEGER, type TEXT, content TEXT, by_name TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS activities(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, title TEXT, type TEXT, status TEXT DEFAULT 'draft',
  start_at TEXT, end_at TEXT, location TEXT, participation_mode TEXT DEFAULT 'all', capacity INTEGER,
  signup_deadline TEXT, lead_member_id INTEGER, creator_id INTEGER, note TEXT, summary_text TEXT,
  milestones TEXT, created_at TEXT, archived_at TEXT
);
CREATE TABLE IF NOT EXISTS activity_participants(
  id INTEGER PRIMARY KEY AUTOINCREMENT, activity_id INTEGER, member_id INTEGER,
  signup_state TEXT DEFAULT '默认参加', signup_at TEXT, leave_reason TEXT, leave_approved INTEGER DEFAULT 0,
  signin_state TEXT, signin_at TEXT, signin_by INTEGER, signin_mode TEXT, remark TEXT,
  UNIQUE(activity_id, member_id)
);
CREATE TABLE IF NOT EXISTS activity_staff(
  id INTEGER PRIMARY KEY AUTOINCREMENT, activity_id INTEGER, member_id INTEGER, role TEXT, workgroup TEXT
);
CREATE TABLE IF NOT EXISTS activity_outputs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, activity_id INTEGER, type TEXT, title TEXT, content TEXT,
  author_id INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS albums(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, title TEXT, activity_id INTEGER, type TEXT DEFAULT 'activity',
  cover_photo_id INTEGER, status TEXT DEFAULT 'normal', created_at TEXT
);
CREATE TABLE IF NOT EXISTS photos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, album_id INTEGER, activity_id INTEGER,
  orig_path TEXT, display_path TEXT, width INTEGER, height INTEGER, file_name TEXT,
  taken_at TEXT, uploaded_by INTEGER, uploaded_at TEXT, caption TEXT, segment TEXT, segment_order INTEGER DEFAULT 0,
  scene_tags TEXT, consent_state TEXT DEFAULT '未采集', sensitivity TEXT DEFAULT 'normal',
  review_state TEXT DEFAULT 'pending_review', review_note TEXT, reviewed_by INTEGER, reviewed_at TEXT,
  exif_cleaned INTEGER DEFAULT 1, source TEXT DEFAULT 'upload'
);
CREATE TABLE IF NOT EXISTS photo_export_requests(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, photo_id INTEGER, channel TEXT, purpose TEXT,
  requester_id INTEGER, reviewer_code TEXT, state TEXT DEFAULT 'pending', review_note TEXT,
  watermarked_path TEXT, created_at TEXT, decided_at TEXT, withdrawn INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meetings(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, title TEXT, type TEXT, start_at TEXT, end_at TEXT,
  location TEXT, host_name TEXT, recorder_name TEXT, reviewer_name TEXT, attendees TEXT, agenda TEXT,
  minutes_text TEXT, decisions TEXT, status TEXT DEFAULT 'published', published_at TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS appeals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, code TEXT, category TEXT, title TEXT, content TEXT,
  anonymous INTEGER DEFAULT 0, contact TEXT, submitter_id INTEGER, state TEXT DEFAULT '待受理',
  handler_code TEXT, handler_member_id INTEGER, created_at TEXT, accepted_at TEXT, due_at TEXT,
  first_reply_at TEXT, closed_at TEXT, satisfaction TEXT
);
CREATE TABLE IF NOT EXISTS appeal_messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, appeal_id INTEGER, sender_type TEXT, sender_id INTEGER,
  sender_name TEXT, content TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS publicity(
  id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT, type TEXT, title TEXT, content TEXT,
  publish_start TEXT, publish_end TEXT, state TEXT DEFAULT 'publicizing', created_by INTEGER,
  confirmed_by INTEGER, created_at TEXT, archived_at TEXT
);
CREATE TABLE IF NOT EXISTS objections(
  id INTEGER PRIMARY KEY AUTOINCREMENT, publicity_id INTEGER, submitter_id INTEGER, content TEXT,
  state TEXT DEFAULT 'pending', reply TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS todos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, due_at TEXT, state TEXT DEFAULT '待办',
  assignee_member_id INTEGER, created_by INTEGER, created_at TEXT, completed_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor_id INTEGER, actor_name TEXT, action TEXT,
  object_type TEXT, object_id TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS timetable_entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT, term TEXT, owner_member_id INTEGER, student_no TEXT,
  day INTEGER, slot INTEGER, slot_label TEXT, start_time TEXT, end_time TEXT,
  course TEXT, teacher TEXT, weeks_raw TEXT, weeks_json TEXT, periods TEXT, location TEXT,
  source TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS timetable_notes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, term TEXT, course TEXT, teacher TEXT, weeks_text TEXT, raw TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS integrations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, name TEXT, category TEXT, target_url TEXT,
  mode TEXT DEFAULT 'manual', enabled INTEGER DEFAULT 1, config TEXT, status TEXT DEFAULT '未配置',
  owner_code TEXT, last_sync_at TEXT, last_message TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS integration_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, action TEXT, status TEXT, message TEXT,
  requested_by INTEGER, requested_by_name TEXT, created_at TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS integration_snapshots(
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, title TEXT, payload TEXT, imported_by INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS qq_album_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, integration_code TEXT DEFAULT 'qq_group_album', qq_photo_id TEXT UNIQUE,
  album_name TEXT, file_name TEXT, caption TEXT, uploader_nick TEXT, taken_at TEXT, category TEXT,
  matched_activity_id INTEGER, target_album_id INTEGER, status TEXT DEFAULT '待导入',
  staged_path TEXT, byte_size INTEGER, error TEXT, imported_photo_id INTEGER, imported_at TEXT,
  imported_by INTEGER, source_mode TEXT, raw_json TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS oa_notices(
  id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT UNIQUE, title TEXT, doc_no TEXT, publisher TEXT,
  published_at TEXT, url TEXT, body TEXT, category TEXT, state TEXT DEFAULT '待处理', notice_id INTEGER,
  fetched_at TEXT, batch_id TEXT, raw_json TEXT
);
CREATE TABLE IF NOT EXISTS pu_records(
  id INTEGER PRIMARY KEY AUTOINCREMENT, activity_id INTEGER, item_name TEXT, category TEXT, note TEXT,
  state TEXT DEFAULT '待申报', submitted_at TEXT, registered_at TEXT, external_no TEXT,
  created_by INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS league_records(
  id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, title TEXT, held_at TEXT, place TEXT, note TEXT,
  state TEXT DEFAULT '已完成', created_by INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS role_tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, title TEXT, detail TEXT, due_at TEXT,
  state TEXT DEFAULT '待办', created_by INTEGER, created_at TEXT, completed_at TEXT
);
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, category TEXT NOT NULL, owner_code TEXT,
  description TEXT, notice_id INTEGER, activity_id INTEGER, visibility TEXT DEFAULT '全班', file_path TEXT, file_name TEXT,
  mime TEXT, size INTEGER DEFAULT 0, uploaded_by INTEGER, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS links(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, url TEXT NOT NULL, category TEXT,
  description TEXT, owner_code TEXT, sort_order INTEGER DEFAULT 0, pinned INTEGER DEFAULT 0,
  click_count INTEGER DEFAULT 0, created_by INTEGER, created_at TEXT, updated_at TEXT
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def copy_seed_data():
    """首次启动时把随仓库分发的示例数据（seed/imports、seed/gateway）复制到数据目录（不覆盖已有文件）。
    已有数据库（含真实数据部署）时不复制，避免混入示例文件。"""
    if os.path.exists(DB_PATH) or not os.path.isdir(SEED_DIR):
        return
    for sub, dst_root in (("imports", IMPORTS_DIR), ("gateway", os.path.join(DATA_DIR, "gateway"))):
        src_root = os.path.join(SEED_DIR, sub)
        if not os.path.isdir(src_root):
            continue
        for root, _dirs, files in os.walk(src_root):
            rel = os.path.relpath(root, src_root)
            dst = dst_root if rel == "." else os.path.join(dst_root, rel)
            os.makedirs(dst, exist_ok=True)
            for fn in files:
                sp2 = os.path.join(root, fn)
                dp2 = os.path.join(dst, fn)
                if not os.path.exists(dp2):
                    shutil.copy2(sp2, dp2)


def init_db(reset=False):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    for d in (os.path.join(UPLOAD_DIR, "orig"), os.path.join(UPLOAD_DIR, "display"), DOC_DIR, EXPORT_DIR,
              QQ_STAGE_DIR, os.path.join(IMPORTS_DIR, "oa"), os.path.join(IMPORTS_DIR, "qq_album"),
              os.path.join(IMPORTS_DIR, "pu"), os.path.join(IMPORTS_DIR, "zhihui"), os.path.join(IMPORTS_DIR, "library")):
        os.makedirs(d, exist_ok=True)
    copy_seed_data()
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    fresh = not os.path.exists(DB_PATH)
    conn = connect()
    conn.executescript(SCHEMA)
    if fresh or not conn.execute("SELECT 1 FROM members LIMIT 1").fetchone():
        seed(conn)
    else:
        migrate_db(conn)
    conn.commit()
    conn.close()


# ------------------------------- 种子数据 ----------------------------------
def make_demo_image(path, title, subtitle, color1, color2, w=1200, h=800):
    if Image is None:
        return False
    img = Image.new("RGB", (w, h), color1)
    px = img.load()
    c1 = tuple(int(color1[i:i + 2], 16) for i in (1, 3, 5))
    c2 = tuple(int(color2[i:i + 2], 16) for i in (1, 3, 5))
    for y in range(h):
        t = y / max(1, h - 1)
        row = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = row
    d = ImageDraw.Draw(img)
    font_big = font_small = None
    for fp in ("C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(fp):
            try:
                font_big = ImageFont.truetype(fp, 56)
                font_small = ImageFont.truetype(fp, 26)
                break
            except Exception:
                pass
    if font_big:
        d.text((70, h // 2 - 90), title, font=font_big, fill=(255, 255, 255))
        d.text((72, h // 2 + 10), subtitle, font=font_small, fill=(240, 238, 255))
    img.save(path, "JPEG", quality=88)
    return True


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt.encode("utf-8"), 120000)
    return salt, dk.hex()


def verify_password(password, salt, expected):
    if not salt or not expected:
        return False
    _, got = hash_password(password, salt)
    return secrets.compare_digest(got, expected)


def initial_password(student_no, kind):
    if kind == "student":
        no = str(student_no or "").strip()
        return no[-6:] if len(no) >= 6 else (no or "123456")
    return SUPERVISOR_DEFAULT_PASSWORD


def set_member_password(conn, mid, password):
    salt, h = hash_password(password)
    conn.execute("UPDATE members SET password_salt=?, password_hash=? WHERE id=?", (salt, h, mid))


def create_member(conn, name, student_no, gender, political_status, kind, note, created_at, password=None):
    pwd = password or initial_password(student_no, kind)
    salt, h = hash_password(pwd)
    cur = conn.execute(
        """INSERT INTO members(student_no,name,gender,political_status,kind,note,created_at,password_salt,password_hash)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (student_no or "", name, gender, political_status, kind, note or "", created_at, salt, h),
    )
    return cur.lastrowid, pwd


# 真实学校链接（登陆页 / 网址管理初始数据）
def seed_links(conn, t):
    if conn.execute("SELECT 1 FROM links LIMIT 1").fetchone():
        return
    pres = find_member_by_code(conn, "president")
    order = {"president": 100, "secretary": 90, "organizer": 85, "academic": 80}
    for title, url, cat, desc, owner, sort_order, pinned in LINK_SEED:
        conn.execute(
            """INSERT INTO links(title,url,category,description,owner_code,sort_order,pinned,click_count,created_by,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (title, url, cat, desc, owner, sort_order, pinned, 0, pres, t, t),
        )


def save_upload_file(blob, folder, original_name):
    ext = os.path.splitext(original_name or "")[1].lower()
    if ext not in ("",) and (len(ext) > 12 or not all(c.isalnum() or c == "." for c in ext)):
        ext = ""
    uid = uuid.uuid4().hex[:16]
    sub = os.path.join(UPLOAD_DIR, folder)
    os.makedirs(sub, exist_ok=True)
    rel = folder + "/" + uid + ext
    with open(os.path.join(UPLOAD_DIR, rel), "wb") as f:
        f.write(blob)
    return rel


def seed_documents(conn, t):
    """把班课表原件归档到资料文件，作为学业资料。"""
    if conn.execute("SELECT 1 FROM documents WHERE category='学业资料' LIMIT 1").fetchone():
        return
    src = os.path.join(IMPORTS_DIR, "timetable_2688020226.xls")
    if not os.path.isfile(src):
        return
    with open(src, "rb") as f:
        blob = f.read()
    rel = save_upload_file(blob, "docs", "timetable_2688020226.xls")
    owner = find_member_by_code(conn, "academic")
    conn.execute(
        """INSERT INTO documents(title,category,owner_code,description,notice_id,visibility,file_path,file_name,mime,size,
           uploaded_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("2026-2027 学年第一学期班级课表", "学业资料", "academic",
         "2026-2027 学年第一学期班级课程安排表（供全班查询与下载）。",
         None, "全班", rel, "timetable_2688020226.xls", "application/vnd.ms-excel", len(blob), owner, t, t),
    )


def seed_library_archive(conn, t):
    """把资料库里的活动策划书按 10 类归档为活动，并把策划书挂接到资料文件对应类别。幂等可重跑。"""
    man_fp = os.path.join(IMPORTS_DIR, "library", "archive_manifest.json")
    if not os.path.isfile(man_fp):
        return {"activities": 0, "documents": 0}
    try:
        man = json.loads(io.open(man_fp, encoding="utf-8").read())
    except Exception as e:
        sys.stderr.write("[seed_library_archive] 名单解析失败：%s\n" % e)
        return {"activities": 0, "documents": 0}
    items = man.get("items") if isinstance(man, dict) else man
    lib_dir = os.path.dirname(man_fp)
    added_a = added_d = 0
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()[:160]
        if not title:
            continue
        typ = it.get("type") if it.get("type") in ACTIVITY_TYPES else "其他"
        doc_cat = it.get("doc_category") if it.get("doc_category") in DOC_CATS else ACT_TYPE_DOC.get(typ, "其他")
        owner = DOC_CAT_OWNER.get(doc_cat, "president")
        lead_id = find_member_by_code(conn, owner)
        act = conn.execute("SELECT id FROM activities WHERE title=?", (title,)).fetchone()
        if not act:
            status = it.get("status") if it.get("status") in ACT_STATUS else "archived"
            cur = conn.execute(
                """INSERT INTO activities(no,title,type,status,start_at,end_at,location,participation_mode,capacity,
                   signup_deadline,lead_member_id,creator_id,note,summary_text,milestones,created_at,archived_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (next_no(conn, "A", "activities", "no"), title, typ, status, it.get("start_at"), it.get("end_at"),
                 it.get("location") or "", "all", None, None, lead_id, lead_id, it.get("note") or "",
                 it.get("summary") or "", jdump(it.get("milestones") or {}), it.get("created_at") or t, it.get("archived_at")))
            aid = cur.lastrowid
            added_a += 1
        else:
            aid = act["id"]
        files = it.get("files") or []
        for k, f in enumerate(files):
            if not isinstance(f, dict):
                continue
            fname = os.path.basename(str(f.get("name") or "策划书").replace("\\", "/"))[:180] or "策划书"
            stored = str(f.get("stored") or "").replace("\\", "/").lstrip("/")
            fp = os.path.normpath(os.path.join(lib_dir, stored))
            if not stored or not safe_under(lib_dir, fp) or not os.path.isfile(fp):
                continue
            if conn.execute("SELECT 1 FROM documents WHERE activity_id=? AND file_name=?", (aid, fname)).fetchone():
                continue
            with open(fp, "rb") as fh:
                blob = fh.read()
            rel = save_upload_file(blob, "docs/" + owner, fname)
            mime = f.get("mime") or mimetypes.guess_type(fname)[0] or "application/octet-stream"
            if len(files) == 1:
                dtitle = title[:90] + " 策划书"
            else:
                tag = "PDF" if "pdf" in mime else ("Word" if "wordprocessingml" in mime else "附件 %d" % (k + 1))
                dtitle = title[:80] + " 策划书（%s）" % tag
            desc = "活动策划书归档｜活动类型：%s｜%s%s" % (
                typ, "状态：%s" % ACT_STATUS.get(it.get("status"), "已归档"),
                ("｜" + str(it.get("note") or "")[:120]) if it.get("note") else "")
            conn.execute(
                """INSERT INTO documents(title,category,owner_code,description,notice_id,activity_id,visibility,file_path,
                   file_name,mime,size,uploaded_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (dtitle[:120], doc_cat, owner, desc[:600], None, aid, "全班", rel, fname, mime, len(blob), lead_id,
                 it.get("created_at") or t, it.get("created_at") or t))
            added_d += 1
    return {"activities": added_a, "documents": added_d}


def ensure_gateway_integrations(conn, t):
    """首次初始化时把四个对接平台配置为指向本机 HTTP 中转接口网关（之后尊重用户在页面的修改）。幂等。"""
    done = conn.execute("SELECT value FROM settings WHERE key='gateway_integrations_version'").fetchone()
    if done and done["value"] == "1":
        return False
    base = gateway_base()
    for code, path in GATEWAY_ENDPOINTS.items():
        row = get_integration_row(conn, code)
        if not row:
            continue
        cfg = jload(row["config"], {})
        cfg["endpoint"] = base + path
        cfg["token"] = GATEWAY_TOKEN
        msg = "已接入本机 HTTP 中转接口网关：%s（令牌已保存）。点击「测试连接」检查连通性，点击同步拉取数据。" % (base + path)
        conn.execute("UPDATE integrations SET mode='http_api', config=?, status=?, last_message=?, updated_at=? WHERE code=?",
                     (jdump(cfg), "待同步", msg, t, code))
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('gateway_integrations_version','1')")
    return True


def seed(conn):
    t = iso(now())
    today = now()

    # ---- 班级成员：27 人（依据教务系统名单截图，按要求排除 261 号顾行舟；全班均为团员）----
    ids = {}
    for no, n, gender, pol in ROSTER:
        mid, _ = create_member(conn, n, no, gender, "团员", "student", "", t)
        ids[n] = mid

    # 班委岗位（10 个岗位，生活委员男女各 1）
    posts = [("戚文昊", "president", None), ("陆知遥", "secretary", None), ("华景行", "academic", None),
             ("云舒然", "organizer", None), ("潘子衿", "publicity", None), ("严子墨", "life", "male"),
             ("许星野", "life", "female"), ("张书宁", "psych", None), ("水灵溪", "arts", None),
             ("魏南乔", "sports", None)]
    for n, code, seat in posts:
        conn.execute("INSERT INTO assignments(member_id,code,seat,started_at) VALUES (?,?,?,?)",
                     (ids[n], code, seat, "2026-09-01T00:00:00"))

    # 督导与助学导师：辅导员李老师、班导师周老师、助学导师陈明学长 / 林悦学姐
    for code, name in SUPERVISOR_SEED:
        sid, _ = create_member(conn, name, "", "", "", "supervisor", SUPERVISORS[code], t)
        conn.execute("INSERT INTO assignments(member_id,code,seat,started_at) VALUES (?,?,?,?)",
                     (sid, code, None, "2026-09-01T00:00:00"))

    settings = {
        "class_name": "2026级软件工程2班",
        "college": "河海大学计算机与软件学院",
        "campus": "江宁校区",
        "term_name": "2026-2027 学年第一学期",
        "first_monday": "2026-09-07",
        "total_weeks": "20",
        "categories": jdump(DEFAULT_CATEGORIES),
        "channels": jdump(DEFAULT_CHANNELS),
        "roster_source": ROSTER_SOURCE,
        "timetable_owner_no": "2688020226",
        "data_schema_version": "3",
    }
    for k, v in settings.items():
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)", (k, v))

    def first_member(code):
        return find_member_by_code(conn, code)

    # ---- 会议纪要（两份真实纪要内容的浓缩）----
    d1_decisions = [
        "班规首条“严禁使用AI”修改为“适度使用AI助手辅助”。",
        "学分、学时事务中，班委仅提供联系方式与信息渠道，不承担审查及后续责任；结果由学生本人向学校核对，异议可找班委协商。",
        "“关注身心健康”条款明确落实到心理委员与生活委员；心理委员职责限于科普、日常关怀与谈话，不承担后续责任。",
        "新增两项班规：禁止嘲笑打击、营造友善环境；严守心理隐私、禁止造谣传播。",
        "增设“宿舍内部沟通无果后向班委求助”的矛盾处理流程。",
        "网络规范条款补充“禁止破解、爬虫、倒卖数据、使用盗版工具”等内容，并在文本中标注强调。",
        "删除“班级红黑榜”条款。",
        "“反对个人崇拜与官僚主义”条款删去前半句官方表述，保留关于班级建设目标的后半句并作文字修改。",
        "体育活动相关条款加入“后果自负”表述。",
        "“通讯员”职责由团支书、宣传委员、组织委员协商分配，班规不作统一指定。",
        "查寝分工：生活委员负责违规物品排查与异常上报，心理委员负责心理健康。",
        "班级财务由两位生活委员协商管理，参照“会计与出纳”分离原则，账、钱分设，互相监督。",
        "文艺委员开展才艺摸底并提前规划团建活动，避免临时征召相关文艺人才。",
        "班规修改统一采用打字记录，逐条反馈；定稿后先报班导师周老师过目，再发班委群。",
        "班规定稿后召开线下班会审议，会上抽3分钟通读。",
    ]
    conn.execute(
        """INSERT INTO meetings(no,title,type,start_at,end_at,location,host_name,recorder_name,reviewer_name,attendees,
           agenda,minutes_text,decisions,status,published_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("M-2026-0001", "软工26_2班第一次班委会议纪要", "班委会", "2026-10-17T21:05:00", "2026-10-17T21:39:00",
         "腾讯会议（线上）", "戚文昊", "云舒然", "陆知遥", "全体班委（文艺委员水灵溪中途到会）",
         "班规修订制定与班委职责划分",
         "会议逐条讨论班规初稿，重点解决表述过硬、班委权责边界不清、条款陈旧重复三类问题；并逐项明确班委分工与职责边界。"
         "形成关于作业规范、学分学时事务边界、身心健康与心理、宿舍管理、网络合规、班级财务（会计/出纳分离）、文艺人才摸底等 15 项议定事项。"
         "会议确认：班委以班规为履职依据，明确“做什么、不做什么”；学分学时事务只提供渠道，不承担审查、代办与结果担保。",
         jdump(d1_decisions), "published", "2026-10-18T12:00:00", "2026-10-18T12:00:00"),
    )
    conn.execute(
        """INSERT INTO meetings(no,title,type,start_at,end_at,location,host_name,recorder_name,reviewer_name,attendees,
           agenda,minutes_text,decisions,status,published_at,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("M-2026-0002", "26软工2班团支部 2026.10.28 入党推优大会会议纪要", "推优大会",
         "2026-10-28T15:50:00", "2026-10-28T17:00:00", "河海大学江宁校区致高楼 A508", "陆知遥", "云舒然", "", 
         "应到 27 人（均为团员），实到 27 人；27 名团员全部到会有投票权",
         "推荐优秀团员作为入党积极分子人选",
         "支部团员 27 名、实到 27 名（100%），符合不少于三分之二（18 人）的到会要求。推优名额 4 名，经资格审核列入候选人 16 名，"
         "以无记名投票差额产生。第一轮回收选票 25 张，1 张所选人数少于 12 人认定无效，有效票 24 张：陆知遥、曹亦然各 24 票，"
         "严子墨、华景行、金若溪各 23 票；对剩余名额进行第二轮表决：严子墨 13 票、华景行 10 票、金若溪 9 票。"
         "最终陆知遥、曹亦然、严子墨、华景行 4 人取得推优资格。结果会后在班级群公示 5 个工作日，期满无异议报学院团委备案。",
         jdump(["确认实到有投票权团员 27 名，会议及投票结果有效。", "确认 16 名候选人按学号顺序完成自我评述。",
                "认定 1 张选票无效，本轮有效选票 24 张。", "确定陆知遥、曹亦然、严子墨、华景行 4 名团员取得推优资格。",
                "推优结果在班级群公示 5 个工作日，接受全体同学监督。", "公示期满无异议后报学院团委备案。"]),
         "published", "2026-10-29T09:00:00", "2026-10-28T18:30:00"),
    )

    # ---- 公示（推优结果，真实结果）----
    conn.execute(
        """INSERT INTO publicity(no,type,title,content,publish_start,publish_end,state,created_by,confirmed_by,created_at,archived_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ("P-2026-0001", "推优", "2026 年秋季学期入党推优结果公示",
         "经 2026 年 10 月 28 日团支部推优大会无记名投票表决，下列 4 名团员取得推优资格（按得票情况）：陆知遥（24 票）、曹亦然（24 票）、严子墨（23 票，第二轮 13 票）、华景行（23 票，第二轮 10 票）。\n"
         "推优名额 4 名，候选人 16 名，第一轮有效选票 24 张（1 张无效）。公示期为 5 个工作日。公示期内如有异议，可向团支部反映；公示期满无异议后，按程序报学院团委备案。",
         "2026-10-29", "2026-11-04", "archived", first_member("secretary"), first_member("president"),
         "2026-10-29T09:05:00", "2026-11-05T09:00:00"),
    )

    # 推优大会团务记录（来自真实会议纪要）
    sec = find_member_by_code(conn, "secretary")
    conn.execute("INSERT INTO league_records(type,title,held_at,place,note,state,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                 ("推优入党", "2026 年秋季学期入党推优大会", "2026-10-28T15:50:00", "河海大学江宁校区致高楼 A508",
                  "应到 27 人、实到 27 人；推优名额 4 名，候选人 16 名，经无记名投票产生；结果已按程序公示并报学院团委备案。",
                  "已完成", sec, t))

    seed_timetable(conn, t, today)
    seed_integrations(conn, t)
    ensure_gateway_integrations(conn, t)
    seed_links(conn, t)
    seed_documents(conn, t)
    seed_library_archive(conn, t)
    audit(conn, None, "seed", "system", "", "初始化班级基础数据（27 名学生、10 个班委岗位、4 位督导/助学导师、课表、会议纪要、公示、常用网址、资料、活动策划书归档）")
    conn.commit()


def migrate_db(conn):
    """兼容旧版数据：补齐字段、移除演示样例、更新基础信息。"""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(members)").fetchall()}
    if "password_salt" not in cols:
        conn.execute("ALTER TABLE members ADD COLUMN password_salt TEXT")
    if "password_hash" not in cols:
        conn.execute("ALTER TABLE members ADD COLUMN password_hash TEXT")
    doc_cols = {r[1] for r in conn.execute("PRAGMA table_info(documents)").fetchall()}
    if "activity_id" not in doc_cols:
        conn.execute("ALTER TABLE documents ADD COLUMN activity_id INTEGER")
    t = iso(now())
    sv = conn.execute("SELECT value FROM settings WHERE key='data_schema_version'").fetchone()
    try:
        version = int(sv["value"]) if sv else 0
    except Exception:
        version = 0
    if version < 2:
        # 1) 所有学生均为团员
        conn.execute("UPDATE members SET political_status='团员' WHERE kind='student'")
        # 2) 删除旧演示通知
        demo_nids = [r["id"] for r in conn.execute(
            "SELECT id FROM notices WHERE title LIKE '%演示%' OR body LIKE '%演示样例%' OR publish_text LIKE '%演示%'").fetchall()]
        for nid in demo_nids:
            conn.execute("DELETE FROM notice_receipts WHERE notice_id=?", (nid,))
            conn.execute("DELETE FROM notice_updates WHERE notice_id=?", (nid,))
            conn.execute("DELETE FROM notices WHERE id=?", (nid,))
        # 3) 删除演示照片及其文件
        rows = conn.execute("SELECT * FROM photos WHERE source='demo' OR caption LIKE '%示例图片%' OR scene_tags LIKE '%示例%'").fetchall()
        for r in rows:
            for rel in (r["orig_path"], r["display_path"]):
                if rel:
                    fp = os.path.normpath(os.path.join(UPLOAD_DIR, rel))
                    if safe_under(UPLOAD_DIR, fp) and os.path.isfile(fp):
                        try: os.remove(fp)
                        except Exception: pass
            conn.execute("DELETE FROM photo_export_requests WHERE photo_id=?", (r["id"],))
            conn.execute("DELETE FROM photos WHERE id=?", (r["id"],))
        # 删除示例相册与演示活动
        conn.execute("DELETE FROM albums WHERE title LIKE '%示例相册%'")
        demo_aids = [r["id"] for r in conn.execute("SELECT id FROM activities WHERE title LIKE '%【演示】%' OR note LIKE '%演示%' OR title LIKE '%演示%'").fetchall()]
        for aid in demo_aids:
            conn.execute("DELETE FROM activity_participants WHERE activity_id=?", (aid,))
            conn.execute("DELETE FROM activity_staff WHERE activity_id=?", (aid,))
            conn.execute("DELETE FROM activity_outputs WHERE activity_id=?", (aid,))
            conn.execute("DELETE FROM albums WHERE activity_id=?", (aid,))
            conn.execute("DELETE FROM activities WHERE id=?", (aid,))
        # 清空旧种子为归档活动生成的模拟出勤
        old_tea = conn.execute("SELECT id FROM activities WHERE title LIKE '%立冬茶话会%' AND status='archived'").fetchall()
        for r in old_tea:
            conn.execute("DELETE FROM activity_participants WHERE activity_id=?", (r["id"],))
        # 4) 删除演示 QQ 群相册条目与演示 OA / PU
        qrows = conn.execute("SELECT * FROM qq_album_items WHERE source_mode='demo' OR qq_photo_id LIKE 'demo-%'").fetchall()
        for r in qrows:
            if r["staged_path"]:
                fp = os.path.join(QQ_STAGE_DIR, os.path.basename(r["staged_path"]))
                if os.path.isfile(fp):
                    try: os.remove(fp)
                    except Exception: pass
            conn.execute("DELETE FROM qq_album_items WHERE id=?", (r["id"],))
        conn.execute("DELETE FROM oa_notices WHERE source_id LIKE 'demo-%' OR title LIKE '%演示%'")
        conn.execute("DELETE FROM pu_records WHERE item_name LIKE '%演示%' OR note LIKE '%演示%'")
        # 5) 重建督导与助学导师（辅导员李老师 / 班导师周老师 / 助学导师陈明学长、林悦学姐）
        sup_ids = [r["id"] for r in conn.execute("SELECT id FROM members WHERE kind='supervisor'").fetchall()]
        for sid in sup_ids:
            conn.execute("DELETE FROM assignments WHERE member_id=?", (sid,))
            conn.execute("DELETE FROM members WHERE id=?", (sid,))
        for code, name in SUPERVISOR_SEED:
            sid, _ = create_member(conn, name, "", "", "", "supervisor", SUPERVISORS[code], t)
            conn.execute("INSERT INTO assignments(member_id,code,seat,started_at) VALUES (?,?,?,?)",
                         (sid, code, None, "2026-09-01T00:00:00"))
        # 6) 命名字段与对接平台去演示化
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('roster_source',?)", (ROSTER_SOURCE,))
        msgs = {
            "qq_group_album": "手工导入模式：可在 QQ 群相册页直接上传照片到待导入区，或把图片 / manifest.json 放入 data/imports/qq_album 后扫描；也可配置 HTTP 中转接口。",
            "zhihui_tuandjian": "手工导入模式：在团务工作台直接登记，或导入 data/imports/zhihui/league_records.json；也可配置 HTTP 中转接口。",
            "pu_pocket": "手工导入模式：在组织委员工作台直接登记 PU 申报，或导入 data/imports/pu/pu_records.json；也可配置 HTTP 中转接口。",
            "hhu_oa": "手工导入模式：在 OA 收件箱粘贴 / 导入 JSON，或导入 data/imports/oa/notices.json；也可配置 HTTP 中转接口。",
        }
        for code, msg in msgs.items():
            conn.execute("UPDATE integrations SET mode='manual', status='待配置', last_message=?, last_sync_at=NULL, updated_at=? WHERE code=?",
                         (msg, t, code))
        conn.execute("UPDATE integrations SET last_message=? WHERE code='qq_group_album' AND COALESCE(last_sync_at,'')=''", (msgs["qq_group_album"],))
        conn.execute("DELETE FROM audit_logs WHERE detail LIKE '%演示%' OR action='seed'")
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('data_schema_version','3')")
    # 为尚无密码的成员设置初始密码（新导入/历史数据）
    rows = conn.execute("SELECT id, student_no, kind FROM members WHERE COALESCE(password_hash,'')=''").fetchall()
    for r in rows:
        set_member_password(conn, r["id"], initial_password(r["student_no"], r["kind"]))
    # 确保全部学生为团员（按班级基础信息）
    conn.execute("UPDATE members SET political_status='团员' WHERE kind='student' AND political_status!='团员'")
    seed_links(conn, t)
    seed_documents(conn, t)
    # 课表资料标题 / 说明去除来源性表述；清理旧来源口径设置
    conn.execute("UPDATE documents SET title=?, description=? WHERE category='学业资料' AND file_name='timetable_2688020226.xls'",
                 ("2026-2027 学年第一学期班级课表", "2026-2027 学年第一学期班级课程安排表（供全班查询与下载）。"))
    conn.execute("DELETE FROM settings WHERE key IN ('timetable_scope_note','timetable_source_file')")
    # 活动策划书归档 + 四平台本机中转接口网关配置（幂等）
    seed_library_archive(conn, t)
    ensure_gateway_integrations(conn, t)
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('data_schema_version','3')")


# ----------------------------------------------------------------------------
# 会话与权限
# ----------------------------------------------------------------------------
SESSIONS = {}
OWNER_SESSIONS = set()
GATE_SESSIONS = set()


def gate_passed(cookie):
    """访问口令门禁：设置 ACCESS_CODE 后，必须持有有效 ct_gate Cookie 才能调用接口。"""
    if not ACCESS_CODE:
        return True
    if cookie:
        for part in cookie.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                if k == "ct_gate" and v in GATE_SESSIONS:
                    return True
    return False


def _issue_gate_token():
    if len(GATE_SESSIONS) > 5000:
        GATE_SESSIONS.clear()
    token = secrets.token_urlsafe(32)
    GATE_SESSIONS.add(token)
    return token


def guest_member():
    """公开只读模式下未登录访客使用的虚拟只读身份（不落库、无任何岗位权限）。"""
    return {"id": 0, "student_no": "", "name": "访客", "gender": "", "political_status": "", "kind": "guest", "note": "",
            "created_at": "", "codes": [], "assignments": [], "seats": {}, "is_committee": False, "is_president": False,
            "is_supervisor": False, "post_label": "访客 · 只读浏览"}


def member_full(conn, mid):
    r = conn.execute("SELECT * FROM members WHERE id=?", (mid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d.pop("password_hash", None)
    d.pop("password_salt", None)
    aa = conn.execute("SELECT id, code, seat FROM assignments WHERE member_id=? AND ended_at IS NULL ORDER BY id", (mid,)).fetchall()
    d["codes"] = [x["code"] for x in aa]
    d["assignments"] = [{"id": x["id"], "code": x["code"], "seat": x["seat"]} for x in aa]
    d["seats"] = {x["code"]: x["seat"] for x in aa if x["seat"]}
    d["is_committee"] = bool(set(d["codes"]) & COMMITTEE)
    d["is_president"] = "president" in d["codes"]
    d["is_supervisor"] = d["kind"] == "supervisor"
    labels = []
    for c in d["codes"]:
        lab = POSITIONS.get(c, SUPERVISORS.get(c, c))
        if c == "life":
            lab += "（男）" if d["seats"].get("life") == "male" else "（女）"
        if lab not in labels:
            labels.append(lab)
    d["post_label"] = "、".join(labels) or ("老师" if d["kind"] == "supervisor" else "成员")
    return d


def ctx_has(ctx, *codes):
    return bool(set(ctx["me"]["codes"]) & set(codes))


def require(ctx):
    if not ctx.get("me"):
        raise ApiError(401, "UNAUTHENTICATED", "请先登录")


def require_committee(ctx):
    require(ctx)
    if not ctx["me"]["is_committee"] and not ctx["me"]["is_president"]:
        raise ApiError(403, "FORBIDDEN", "仅班委可操作")


def require_president(ctx):
    require(ctx)
    if not ctx["me"]["is_president"]:
        raise ApiError(403, "FORBIDDEN", "仅班长可操作")


def students(conn):
    return conn.execute("SELECT id, name FROM members WHERE kind='student' ORDER BY id").fetchall()


def find_member_by_code(conn, code, seat=None):
    sql = ("SELECT m.id FROM members m JOIN assignments a ON a.member_id=m.id "
           "WHERE a.code=? AND a.ended_at IS NULL AND m.kind='student'")
    args = [code]
    if seat:
        sql += " AND a.seat=?"
        args.append(seat)
    sql += " ORDER BY a.id LIMIT 1"
    r = conn.execute(sql, args).fetchone()
    return r["id"] if r else None


def settings_dict(conn):
    return {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM settings").fetchall()}


def term_info(conn):
    s = settings_dict(conn)
    week = None
    info = "教学周 未设置"
    fm = parse_dt(s.get("first_monday") or "")
    if fm:
        s["first_monday"] = fm.strftime("%Y-%m-%d")
        days = (now().date() - fm.date()).days
        if days >= 0:
            week = days // 7 + 1
            info = f"第 {week} 教学周"
            if not week:
                info = "教学周 未设置"
        else:
            info = "教学周 未开始"
    return {"name": s.get("term_name", ""), "first_monday": s.get("first_monday", ""),
            "total_weeks": s.get("total_weeks", ""), "week": week, "label": info,
            "class_name": s.get("class_name", ""), "college": s.get("college", ""),
            "campus": s.get("campus", ""), "categories": jload(s.get("categories"), []),
            "channels": jload(s.get("channels"), [])}


# ----------------------------------------------------------------------------
# 序列化与统计
# ----------------------------------------------------------------------------
def notice_stats(conn, nid):
    rows = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=?", (nid,)).fetchall()
    cfg = jload_by_notice(conn, nid)
    st = {"total": len(rows), "read": 0, "confirmed": 0, "confirmed_self": 0, "confirmed_proxy": 0,
          "exempt": 0, "submitted": 0, "approved": 0, "needs_fix": 0, "not_submitted": 0,
          "signed": 0, "waitlist": 0, "leave": 0, "overdue": False}
    for r in rows:
        if r["read_at"]:
            st["read"] += 1
        if r["confirm_state"] == "已确认":
            st["confirmed"] += 1
            st["confirmed_self"] += 1
        elif r["confirm_state"] == "已线下确认":
            st["confirmed"] += 1
            st["confirmed_proxy"] += 1
        elif r["confirm_state"] == "已豁免":
            st["exempt"] += 1
        ss = r["submit_state"]
        if ss == "已提交":
            st["submitted"] += 1
        elif ss == "已通过":
            st["approved"] += 1
        elif ss == "需补正":
            st["needs_fix"] += 1
        elif ss == "未提交":
            st["not_submitted"] += 1
        if r["signup_state"] == "已报名":
            st["signed"] += 1
        elif r["signup_state"] == "候补":
            st["waitlist"] += 1
        elif r["signup_state"] == "已请假":
            st["leave"] += 1
    due = parse_dt(conn.execute("SELECT due_at FROM notices WHERE id=?", (nid,)).fetchone()["due_at"])
    st["overdue"] = bool(due and now() > due)
    st["enabled"] = {"read": bool(cfg.get("read")), "confirm": bool(cfg.get("confirm")),
                     "submit": bool((cfg.get("submit") or {}).get("enabled")),
                     "signup": bool((cfg.get("signup") or {}).get("enabled"))}
    st["confirm_rate"] = round(st["confirmed"] / st["total"] * 100) if st["total"] and st["enabled"]["confirm"] else None
    return st


def jload_by_notice(conn, nid):
    r = conn.execute("SELECT receipt_config FROM notices WHERE id=?", (nid,)).fetchone()
    return jload(r["receipt_config"], {}) if r else {}


def receipt_json(r):
    if not r:
        return None
    d = dict(r)
    d["has_file"] = bool(d.get("file_path"))
    d.pop("file_path", None)
    return d


def notice_brief(conn, ctx, n, with_receipt=True):
    me = ctx.get("me")
    d = {k: n[k] for k in ("id", "no", "title", "category", "urgency", "source_system", "owner_code",
                            "visibility", "due_at", "status", "published_at", "created_at", "closed_at")}
    d["owner_name"] = conn.execute("SELECT name FROM members WHERE id=?", (n["owner_member_id"],)).fetchone()["name"] if n["owner_member_id"] else ""
    d["stats"] = notice_stats(conn, n["id"])
    d["receipt"] = None
    if me and me["kind"] == "student" and with_receipt:
        r = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=? AND member_id=?", (n["id"], me["id"])).fetchone()
        d["receipt"] = receipt_json(r)
    return d


def can_view_notice(ctx, n):
    me = ctx.get("me")
    if not me:
        return False
    if n["owner_member_id"] == me["id"] or n["owner_code"] in me["codes"]:
        return True
    if me["is_president"]:
        return True
    if me["is_supervisor"]:
        return n["status"] not in ("draft", "pending_review")
    if me["is_committee"]:
        return n["status"] not in ("draft", "pending_review", "withdrawn") and n["visibility"] in ("全班", "班委")
    return n["visibility"] == "全班" and n["status"] in ("published", "closed", "reported", "archived")


def notice_detail(conn, ctx, n):
    me = ctx["me"]
    d = notice_brief(conn, ctx, n, with_receipt=True)
    d.update({k: n[k] for k in ("source_title", "source_doc_no", "source_url", "source_published_at", "received_channel",
                                 "body", "receipt_config", "publish_text", "archived_at", "created_by")})
    d["receipt_config"] = jload(n["receipt_config"], {})
    d["updates"] = [dict(r) for r in conn.execute("SELECT * FROM notice_updates WHERE notice_id=? ORDER BY id DESC", (n["id"],)).fetchall()]
    can_manage = (n["owner_code"] in me["codes"]) or me["is_president"]
    can_owner = n["owner_code"] in me["codes"]
    d["perms"] = {
        "can_manage": can_manage, "can_review": me["is_president"] and n["status"] == "pending_review",
        "can_proxy": can_manage, "can_export": can_manage or me["is_supervisor"],
        "can_publish": (can_owner or me["is_president"]) and n["status"] in ("draft", "pending_review"),
        "can_escalate": can_manage and n["urgency"] == "紧急",
        "is_member": me["kind"] == "student",
    }
    if can_manage:
        rows = conn.execute(
            "SELECT r.*, m.name, m.political_status FROM notice_receipts r JOIN members m ON m.id=r.member_id WHERE r.notice_id=? ORDER BY m.id",
            (n["id"],)).fetchall()
        d["receipts"] = [receipt_json(r) | {"name": r["name"], "political_status": r["political_status"]} for r in rows]
    else:
        d["receipts"] = []
    d["status_label"] = NOTICE_STATUS.get(n["status"], n["status"])
    # 通知附件（资料文件模块中关联到本通知的文件）
    atts = conn.execute("SELECT * FROM documents WHERE notice_id=? ORDER BY id", (n["id"],)).fetchall()
    d["attachments"] = [document_json(conn, ctx, r) for r in atts if doc_visible(ctx, r)]
    return d


NOTICE_STATUS = {"draft": "草稿", "pending_review": "待审核", "published": "已发布", "closed": "已截止",
                 "reported": "已反馈", "archived": "已归档", "withdrawn": "已撤回"}


def activity_stats(rows):
    total = len(rows)
    st = {"total": total, "recorded": False, "leave": 0, "expected": 0, "present": 0, "late": 0,
          "absent": 0, "signed_up": 0, "waitlist": 0}
    if not total:
        return st
    st["recorded"] = any(r["signin_state"] for r in rows)
    for r in rows:
        if r["signup_state"] == "已请假":
            st["leave"] += 1
        elif r["signup_state"] in ("默认参加", "已报名"):
            st["expected"] += 1
        if r["signup_state"] == "已报名":
            st["signed_up"] += 1
        if r["signup_state"] == "候补":
            st["waitlist"] += 1
        if r["signin_state"] in ("已签到", "迟到", "早退", "补签"):
            st["present"] += 1
            if r["signin_state"] in ("迟到", "早退"):
                st["late"] += 1
        elif r["signin_state"] == "缺席":
            st["absent"] += 1
    st["absent"] = st["absent"] or max(0, st["expected"] - st["present"])
    st["rate"] = round(st["present"] / st["expected"] * 100) if st["expected"] else 0
    return st


def activity_brief(conn, a, with_stats=True):
    d = {k: a[k] for k in ("id", "no", "title", "type", "status", "start_at", "end_at", "location",
                            "participation_mode", "capacity", "signup_deadline", "note", "created_at", "archived_at")}
    ld = conn.execute("SELECT name FROM members WHERE id=?", (a["lead_member_id"],)).fetchone() if a["lead_member_id"] else None
    d["lead_name"] = ld["name"] if ld else ""
    d["milestones"] = jload(a["milestones"], {})
    if with_stats:
        rows = conn.execute("SELECT * FROM activity_participants WHERE activity_id=?", (a["id"],)).fetchall()
        d["stats"] = activity_stats(rows)
    return d


ACT_STATUS = {"draft": "策划中", "published": "已发布", "ongoing": "进行中", "wrapup": "收尾中",
              "archived": "已归档", "cancelled": "已取消"}
MILESTONES = [("plan", "策划书"), ("reported", "已报备"), ("notice", "已发通知"), ("signup_done", "报名截止"),
              ("checkin_done", "签到完成"), ("pu_declared", "PU 登记"), ("photos_ready", "相册整理"),
              ("summary", "总结"), ("news", "通讯稿"), ("reported_out", "已报送"), ("archived", "归档")]


def album_visible_photo(conn, ctx, p):
    me = ctx["me"]
    if me["is_committee"] or me["is_supervisor"]:
        return True
    return p["review_state"] == "in_class" and p["sensitivity"] != "restricted"


def photo_json(p, include_paths=False):
    d = {k: p[k] for k in ("id", "album_id", "activity_id", "width", "height", "taken_at", "uploaded_at", "caption",
                            "segment", "segment_order", "scene_tags", "consent_state", "sensitivity", "review_state",
                            "review_note", "source", "reviewed_at")}
    d["uploader_name"] = p["uploader_name"] if "uploader_name" in p.keys() else ""
    d["url_display"] = f"/api/photos/{p['id']}/display"
    d["url_raw"] = f"/api/photos/{p['id']}/raw"
    return d


def appeal_brief(a):
    return {k: a[k] for k in ("id", "no", "code", "category", "title", "content", "anonymous", "state",
                              "handler_code", "created_at", "accepted_at", "due_at", "first_reply_at",
                              "closed_at", "satisfaction")}


# ----------------------------------------------------------------------------
# 路由
# ----------------------------------------------------------------------------
ROUTES = []


def route(method, pattern):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn))
        return fn
    return deco


class Raw:
    def __init__(self, data, ctype="application/octet-stream", headers=None, status=200):
        self.data, self.ctype, self.headers, self.status = data, ctype, headers or {}, status


def qint(ctx, key, default=0):
    try:
        return int(ctx["query"].get(key, [str(default)])[0])
    except Exception:
        return default


# ------------------------------- 认证 / 首页 --------------------------------
@route("POST", r"/api/gate")
def api_gate(ctx):
    if not ACCESS_CODE:
        return {"ok": True, "gate_ok": True}
    code = str(ctx["json"].get("code") or "").strip()
    if not code or not secrets.compare_digest(code.encode("utf-8"), ACCESS_CODE.encode("utf-8")):
        time.sleep(0.35)
        raise ApiError(401, "GATE_FAILED", "访问口令不正确，请向班长确认")
    token = _issue_gate_token()
    ctx["set_cookie"] = f"ct_gate={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000"
    return {"ok": True, "gate_ok": True}


@route("POST", r"/api/login")
def api_login(ctx):
    conn = ctx["conn"]
    data = ctx["json"]
    account = str(data.get("account") or data.get("name") or "").strip()
    password = data.get("password")
    if not account or password is None or str(password) == "":
        raise ApiError(422, "VALIDATION", "请输入账号与密码")
    if PUBLIC_READONLY:
        oa, op = owner_login_credentials()
        acct = str(data.get("account") or data.get("name") or "").strip()
        pwd = str(data.get("password") or "")
        if not op:
            raise ApiError(503, "OWNER_NOT_CONFIGURED", "站点已启用公开只读模式，尚未配置数据管理员密码，请联系站点维护者")
        ok_a = secrets.compare_digest(acct.encode("utf-8"), oa.encode("utf-8"))
        ok_p = secrets.compare_digest(pwd.encode("utf-8"), op.encode("utf-8"))
        if not (ok_a and ok_p):
            raise ApiError(401, "AUTH_FAILED", "访客无需登录即可只读浏览；仅数据管理员可登录管理")
        r = conn.execute(
            "SELECT m.* FROM members m JOIN assignments a ON a.member_id=m.id "
            "WHERE a.code='president' AND a.ended_at IS NULL AND m.kind='student' ORDER BY m.id LIMIT 1").fetchone()
        if not r:
            r = conn.execute("SELECT * FROM members WHERE kind='student' ORDER BY id LIMIT 1").fetchone()
        if not r:
            raise ApiError(500, "NO_OWNER", "系统中没有可用的管理员成员")
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = r["id"]
        OWNER_SESSIONS.add(token)
        ctx["set_cookie"] = f"ct_session={token}; Path=/; HttpOnly; SameSite=Lax"
        full = member_full(conn, r["id"])
        audit(conn, {"me": full}, "login", "member", r["id"])
        return {"me": full, "owner": True, "public_mode": True}
    # 完整 / 私有模式：数据管理员账号可直登（映射为班长身份并保留管理员权限）
    oa, op = owner_login_credentials()
    if op and account == oa and secrets.compare_digest(str(password).encode("utf-8"), op.encode("utf-8")):
        r = conn.execute(
            "SELECT m.* FROM members m JOIN assignments a ON a.member_id=m.id "
            "WHERE a.code='president' AND a.ended_at IS NULL AND m.kind='student' ORDER BY m.id LIMIT 1").fetchone()
        if not r:
            r = conn.execute("SELECT * FROM members WHERE kind='student' ORDER BY id LIMIT 1").fetchone()
        if not r:
            raise ApiError(500, "NO_OWNER", "系统中没有可用的管理员成员")
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = r["id"]
        OWNER_SESSIONS.add(token)
        ctx["set_cookie"] = f"ct_session={token}; Path=/; HttpOnly; SameSite=Lax"
        full = member_full(conn, r["id"])
        audit(conn, {"me": full}, "login", "member", r["id"])
        return {"me": full, "owner": True, "public_mode": False}
    r = conn.execute(
        "SELECT * FROM members WHERE name=? OR (student_no<>'' AND student_no=?) ORDER BY CASE WHEN name=? THEN 0 ELSE 1 END, id LIMIT 1",
        (account, account, account),
    ).fetchone()
    if not r or not verify_password(str(password), r["password_salt"], r["password_hash"]):
        time.sleep(0.2)
        raise ApiError(401, "AUTH_FAILED", "账号或密码错误（班委初始密码为学号后 6 位，老师 / 助学导师为 hhu@2026）")
    full = member_full(conn, r["id"])
    if LOGIN_SCOPE == "committee" and r["kind"] == "student" and not full["is_committee"]:
        raise ApiError(403, "FORBIDDEN", "本站仅对班委与老师开放，普通同学账号未开通访问")
    token = secrets.token_urlsafe(24)
    SESSIONS[token] = r["id"]
    ctx["set_cookie"] = f"ct_session={token}; Path=/; HttpOnly; SameSite=Lax"
    audit(conn, {"me": full}, "login", "member", r["id"])
    return {"me": full, "owner": False, "public_mode": False}


@route("POST", r"/api/logout")
def api_logout(ctx):
    tok = ctx.get("session_token")
    if tok:
        SESSIONS.pop(tok, None)
        OWNER_SESSIONS.discard(tok)
    ctx["clear_cookie"] = "ct_session=; Path=/; Max-Age=0"
    return {"ok": True}


@route("GET", r"/api/me")
def api_me(ctx):
    require(ctx)
    conn = ctx["conn"]
    return {"me": ctx["me"], "term": term_info(conn), "public_mode": PUBLIC_READONLY,
            "owner": bool(ctx.get("is_owner"))}


@route("GET", r"/api/login-info")
def api_login_info(ctx):
    gate_required = bool(ACCESS_CODE)
    if gate_required and not gate_passed(ctx.get("cookie")):
        # 未通过访问口令：不返回任何班级、成员或督导信息
        return {"gate_required": True, "gate_ok": False, "public_mode": PUBLIC_READONLY,
                "login_scope": LOGIN_SCOPE if not PUBLIC_READONLY else ""}
    conn = ctx["conn"]
    s = settings_dict(conn)
    sups = []
    for r in conn.execute("SELECT m.id, m.name, a.code FROM members m LEFT JOIN assignments a ON a.member_id=m.id AND a.ended_at IS NULL WHERE m.kind='supervisor' ORDER BY m.id").fetchall():
        sups.append({"name": r["name"], "role": SUPERVISORS.get(r["code"], "督导")})
    hint = "班委请使用本人姓名或学号登录，初始密码为学号后 6 位；老师 / 助学导师初始密码为 hhu@2026" if LOGIN_SCOPE == "committee" else MEMBER_DEFAULT_PASSWORD_HINT
    out = {"class_name": s.get("class_name", ""), "college": s.get("college", ""),
           "campus": s.get("campus", ""), "password_hint": hint,
           "student_count": len(students(conn)), "supervisors": sups,
           "public_mode": PUBLIC_READONLY, "owner_login_only": PUBLIC_READONLY,
           "owner_configured": bool(owner_login_credentials()[1]),
           "gate_required": gate_required, "gate_ok": True, "login_scope": LOGIN_SCOPE}
    if PUBLIC_READONLY:
        out["password_hint"] = ""
        out["guest_ready"] = True
    return out


@route("GET", r"/api/meta")
def api_meta(ctx):
    conn = ctx["conn"]
    ti = term_info(conn)
    return {"term": ti, "positions": POSITIONS, "activity_types": ACTIVITY_TYPES}


@route("GET", r"/api/dashboard")
def api_dashboard(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    ti = term_info(conn)
    ns = conn.execute("SELECT * FROM notices WHERE status NOT IN ('draft','pending_review','withdrawn') ORDER BY COALESCE(published_at, created_at) DESC").fetchall()
    visible = [n for n in ns if can_view_notice(ctx, n)]
    pending = []
    if me["kind"] == "student":
        for n in visible:
            if n["status"] not in ("published", "closed"):
                continue
            r = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=? AND member_id=?", (n["id"], me["id"])).fetchone()
            cfg = jload(n["receipt_config"], {})
            if not r:
                continue
            need = []
            if cfg.get("confirm") and r["confirm_state"] == "未确认" and not (cfg.get("submit") or {}).get("enabled") and r["submit_state"] in ("未提交",):
                need.append("确认收到")
            if cfg.get("confirm") and r["confirm_state"] == "未确认":
                need.append("确认收到")
            if (cfg.get("submit") or {}).get("enabled") and r["submit_state"] in ("未提交", "需补正"):
                need.append("提交材料" if r["submit_state"] == "未提交" else "补正材料")
            if (cfg.get("signup") or {}).get("enabled") and r["signup_state"] in ("未报名", "候补") and r["signup_state"] != "已请假":
                need.append("报名接龙")
            if need:
                pending.append({**notice_brief(conn, ctx, n), "need": sorted(set(need))})
    acts = conn.execute("SELECT * FROM activities WHERE status IN ('published','ongoing','wrapup') ORDER BY COALESCE(start_at, created_at)").fetchall()
    albums = conn.execute("SELECT * FROM albums WHERE status != 'hidden' ORDER BY id DESC LIMIT 4").fetchall()
    alb_out = []
    for a in albums:
        cnt = conn.execute("SELECT COUNT(*) c FROM photos WHERE album_id=? AND review_state='in_class' AND sensitivity!='restricted'", (a["id"],)).fetchone()["c"]
        cov = conn.execute("SELECT id FROM photos WHERE id=?", (a["cover_photo_id"],)).fetchone() if a["cover_photo_id"] else None
        alb_out.append({"id": a["id"], "no": a["no"], "title": a["title"], "type": a["type"], "count": cnt,
                        "cover": f"/api/photos/{cov['id']}/display" if cov else None})
    timeline = []
    for a in conn.execute("SELECT * FROM activities WHERE status='archived' ORDER BY COALESCE(start_at, archived_at) DESC LIMIT 5").fetchall():
        timeline.append({"date": (a["start_at"] or a["archived_at"] or a["created_at"] or "")[:10], "type": "活动", "title": a["title"], "link": f"#/activity/{a['id']}"})
    for m in conn.execute("SELECT * FROM meetings WHERE status='published' ORDER BY start_at DESC LIMIT 3").fetchall():
        timeline.append({"date": (m["start_at"] or "")[:10], "type": "会议", "title": m["title"], "link": f"#/meeting/{m['id']}"})
    for p in conn.execute("SELECT * FROM publicity ORDER BY publish_start DESC LIMIT 3").fetchall():
        timeline.append({"date": p["publish_start"], "type": "公示", "title": p["title"], "link": f"#/publicity/{p['id']}"})
    timeline.sort(key=lambda x: x["date"], reverse=True)
    pub = conn.execute("SELECT * FROM publicity WHERE state IN ('publicizing','pending_confirm') ORDER BY id DESC LIMIT 1").fetchone()
    tt_today = timetable_today_entries(conn, ti)
    tt_week_count = 0
    if ti["week"]:
        for r in conn.execute("SELECT weeks_json FROM timetable_entries").fetchall():
            if ti["week"] in jload(r["weeks_json"], []):
                tt_week_count += 1
    tt_info = {"configured": bool(conn.execute("SELECT 1 FROM timetable_entries LIMIT 1").fetchone()), "week": ti["week"],
               "today_label": TT_DAYS[now().isoweekday() - 1], "today": tt_today, "week_count": tt_week_count}
    fm_dt = parse_dt(ti.get("first_monday") or "")
    together_days = max(0, (now().date() - fm_dt.date()).days + 1) if fm_dt else 0
    return {
        "term": ti, "class": {"name": ti["class_name"], "college": ti["college"], "campus": ti["campus"]},
        "timetable": tt_info, "today": now().strftime("%Y-%m-%d"), "together_days": together_days,
        "counts": {"students": len(students(conn)), "named": conn.execute("SELECT COUNT(*) c FROM members WHERE kind='student' AND name NOT LIKE '待补%'").fetchone()["c"],
                   "committee": len(conn.execute("SELECT DISTINCT m.id FROM members m JOIN assignments a ON a.member_id=m.id WHERE a.code IN ('president','secretary','academic','organizer','publicity','life','psych','arts','sports') AND a.ended_at IS NULL").fetchall()),
                   "notices_live": len([n for n in visible if n["status"] in ("published", "closed")]),
                   "activities_live": len(acts), "appeals_open": conn.execute("SELECT COUNT(*) c FROM appeals WHERE state IN ('待受理','已受理')").fetchone()["c"] if me["is_committee"] else 0},
        "pending": pending[:6], "notices": [notice_brief(conn, ctx, n) for n in visible[:6]],
        "activities": [activity_brief(conn, a) for a in acts[:4]], "albums": alb_out,
        "timeline": timeline[:8], "publicity_now": dict(pub) if pub else None,
    }


@route("GET", r"/api/calendar")
def api_calendar(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    q = ctx["query"]
    month = ((q.get("month") or [""])[0] or "").strip()
    if not re.match(r"^\d{4}-\d{2}$", month) or not (1 <= int(month[5:7]) <= 12):
        month = now().strftime("%Y-%m")
    y, m = int(month[:4]), int(month[5:7])
    start = f"{y:04d}-{m:02d}-01"
    end = f"{y + 1:04d}-01-01" if m == 12 else f"{y:04d}-{m + 1:02d}-01"

    def in_month(v):
        return bool(v) and start <= str(v)[:10] < end

    events = []
    for n in conn.execute("SELECT * FROM notices WHERE status NOT IN ('draft','pending_review','withdrawn','archived')").fetchall():
        if can_view_notice(ctx, n) and in_month(n["due_at"]):
            events.append({"date": n["due_at"][:10], "kind": "通知", "title": n["title"], "link": f"#/notice/{n['id']}"})
    for a in conn.execute("SELECT * FROM activities WHERE status != 'cancelled' AND start_at IS NOT NULL AND start_at != ''").fetchall():
        if in_month(a["start_at"]):
            events.append({"date": a["start_at"][:10], "kind": "活动", "title": a["title"], "link": f"#/activity/{a['id']}"})
    for mt in conn.execute("SELECT * FROM meetings WHERE status='published' AND start_at IS NOT NULL AND start_at != ''").fetchall():
        if in_month(mt["start_at"]):
            events.append({"date": mt["start_at"][:10], "kind": "会议", "title": mt["title"], "link": f"#/meeting/{mt['id']}"})
    for p in conn.execute("SELECT * FROM publicity").fetchall():
        if in_month(p["publish_start"]):
            events.append({"date": p["publish_start"][:10], "kind": "公示", "title": p["title"], "link": f"#/publicity/{p['id']}"})
        if in_month(p["publish_end"]) and str(p["publish_end"])[:10] != str(p["publish_start"])[:10]:
            events.append({"date": p["publish_end"][:10], "kind": "公示", "title": p["title"] + "（公示截止）", "link": f"#/publicity/{p['id']}"})
    for t in personal_todos(conn, me):
        if t.get("state") != "已完成" and in_month(t.get("due_at")):
            events.append({"date": str(t["due_at"])[:10], "kind": "待办", "title": t["title"], "link": "#/todos"})
    events.sort(key=lambda x: (x["date"], x["kind"], x["title"]))
    days = {}
    for e in events:
        days.setdefault(e["date"], [])
        if e["kind"] not in days[e["date"]]:
            days[e["date"]].append(e["kind"])
    return {"month": month, "year": y, "month_num": m, "today": now().strftime("%Y-%m-%d"),
            "events": events[:240], "days": {k: sorted(v) for k, v in days.items()}}


@route("POST", r"/api/me/password")
def api_me_password(ctx):
    require(ctx)
    if PUBLIC_READONLY:
        raise ApiError(403, "FORBIDDEN", "公开部署模式下数据管理员密码由部署配置管理，不支持在页面修改")
    conn = ctx["conn"]
    me = ctx["me"]
    d = ctx["json"]
    old = str(d.get("old_password") or "")
    new = str(d.get("new_password") or "")
    row = conn.execute("SELECT password_salt, password_hash FROM members WHERE id=?", (me["id"],)).fetchone()
    if not verify_password(old, row["password_salt"], row["password_hash"]):
        raise ApiError(422, "VALIDATION", "原密码不正确")
    if len(new) < 6:
        raise ApiError(422, "VALIDATION", "新密码至少 6 位")
    set_member_password(conn, me["id"], new)
    audit(conn, ctx, "password.change", "member", me["id"])
    return {"ok": True}


@route("GET", r"/api/members")
def api_members(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    rows = conn.execute("SELECT * FROM members WHERE kind='student' ORDER BY id").fetchall()
    out = []
    for r in rows:
        mf = member_full(conn, r["id"])
        item = {"id": r["id"], "name": r["name"], "post": mf["post_label"] if mf["codes"] else "成员",
                "codes": mf["codes"], "seats": mf["seats"], "political_status": r["political_status"],
                "pending": r["name"].startswith("待补"), "note": r["note"]}
        if me["is_committee"] or me["is_supervisor"]:
            item["student_no"] = r["student_no"] or "待补"
            item["gender"] = r["gender"] or "—"
        out.append(item)
    supervisors = []
    for r in conn.execute("SELECT * FROM members WHERE kind='supervisor' ORDER BY id").fetchall():
        a = conn.execute("SELECT code FROM assignments WHERE member_id=?", (r["id"],)).fetchone()
        supervisors.append({"id": r["id"], "name": r["name"], "role": SUPERVISORS.get(a["code"] if a else "", "督导"),
                            "note": r["note"] or "", "code": a["code"] if a else ""})
    return {"members": out, "supervisors": supervisors, "roster_source": settings_dict(conn).get("roster_source", "")}


# ------------------------------- 待办 / 工作台 -------------------------------
def personal_todos(conn, me):
    rows = conn.execute("SELECT * FROM todos WHERE assignee_member_id=? ORDER BY COALESCE(due_at, '9999')", (me["id"],)).fetchall()
    return [dict(r) for r in rows]


@route("GET", r"/api/todos")
def api_todos(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    items = []
    if me["kind"] == "student":
        ns = conn.execute("SELECT * FROM notices WHERE status IN ('published','closed') ORDER BY due_at").fetchall()
        for n in ns:
            if not can_view_notice(ctx, n):
                continue
            r = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=? AND member_id=?", (n["id"], me["id"])).fetchone()
            if not r:
                continue
            cfg = jload(n["receipt_config"], {})
            if cfg.get("read") and not r["read_at"]:
                items.append({"kind": "通知", "text": f"阅读：{n['title']}", "due": n["due_at"], "link": f"#/notice/{n['id']}", "urgent": n["urgency"] != "普通"})
            if cfg.get("confirm") and r["confirm_state"] == "未确认":
                items.append({"kind": "回执", "text": f"确认收到：{n['title']}", "due": n["due_at"], "link": f"#/notice/{n['id']}", "urgent": n["urgency"] != "普通"})
            if (cfg.get("submit") or {}).get("enabled") and r["submit_state"] in ("未提交", "需补正"):
                items.append({"kind": "材料", "text": ("补正材料：" if r["submit_state"] == "需补正" else "提交材料：") + n["title"], "due": n["due_at"], "link": f"#/notice/{n['id']}", "urgent": r["submit_state"] == "需补正"})
            if (cfg.get("signup") or {}).get("enabled") and r["signup_state"] in ("未报名",) and n["status"] == "published":
                items.append({"kind": "报名", "text": f"报名：{n['title']}", "due": n["due_at"], "link": f"#/notice/{n['id']}", "urgent": False})
        for a in conn.execute("SELECT * FROM activities WHERE status IN ('published','ongoing') ORDER BY COALESCE(start_at, created_at)").fetchall():
            p = conn.execute("SELECT * FROM activity_participants WHERE activity_id=? AND member_id=?", (a["id"], me["id"])).fetchone()
            if p and p["signup_state"] == "默认参加" and a["participation_mode"] == "limited" and p["signin_state"] is None:
                pass
    items += [{"kind": "个人", "text": t["title"], "due": t["due_at"], "link": "#/todos", "urgent": False, "id": t["id"], "state": t["state"]} for t in personal_todos(conn, me) if t["state"] != "已完成"]
    items.sort(key=lambda x: x["due"] or "9999")
    return {"items": items, "personal": personal_todos(conn, me)}


@route("POST", r"/api/todos")
def api_todo_create(ctx):
    require(ctx)
    conn = ctx["conn"]
    d = ctx["json"]
    title = (d.get("title") or "").strip()
    if not title:
        raise ApiError(422, "VALIDATION", "请填写待办内容")
    due = parse_dt(d.get("due_at"))
    cur = conn.execute("INSERT INTO todos(title,due_at,state,assignee_member_id,created_by,created_at) VALUES (?,?,?,?,?,?)",
                       (title[:120], iso(due), "待办", ctx["me"]["id"], ctx["me"]["id"], iso(now())))
    return {"id": cur.lastrowid}


@route("PATCH", r"/api/todos/(?P<id>\d+)")
def api_todo_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    tid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM todos WHERE id=?", (tid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "待办不存在")
    if r["assignee_member_id"] != ctx["me"]["id"] and not ctx["me"]["is_president"]:
        raise ApiError(403, "FORBIDDEN", "只能修改自己的待办")
    state = ctx["json"].get("state")
    if state not in ("待办", "已完成"):
        raise ApiError(422, "VALIDATION", "状态不合法")
    conn.execute("UPDATE todos SET state=?, completed_at=? WHERE id=?", (state, iso(now()) if state == "已完成" else None, tid))
    return {"ok": True}


@route("GET", r"/api/workbench")
def api_workbench(ctx):
    require(ctx)
    if ctx["me"].get("kind") == "guest":
        raise ApiError(403, "FORBIDDEN", "班委工作台仅班委与督导可见")
    conn = ctx["conn"]
    me = ctx["me"]
    codes = me["codes"]
    out = {"codes": codes, "committee_codes": [c for c in codes if c in POSITIONS], "post": me["post_label"], "sections": [], "cards": []}
    ns = conn.execute("SELECT * FROM notices ORDER BY id DESC").fetchall()

    # 归口通知待办
    owned = []
    for n in ns:
        if n["owner_code"] in codes and n["status"] in ("published", "closed"):
            st = notice_stats(conn, n["id"])
            owned.append({**notice_brief(conn, ctx, n), "unconfirmed": st["total"] - st["confirmed"] - st["exempt"],
                          "unsubmitted": st["not_submitted"] + st["needs_fix"]})
    out["owned_notices"] = owned

    # 待审核通知（班长）
    if me["is_president"]:
        pr = [notice_brief(conn, ctx, n) for n in ns if n["status"] == "pending_review"]
        out["pending_review_notices"] = pr
        out["desk_appeals"] = [appeal_brief(a) for a in conn.execute("SELECT * FROM appeals WHERE state IN ('待受理','已受理') ORDER BY id DESC").fetchall()]
    # 活动签到/收尾
    act_todo = []
    for a in conn.execute("SELECT * FROM activities WHERE status IN ('published','ongoing','wrapup')").fetchall():
        rows = conn.execute("SELECT * FROM activity_participants WHERE activity_id=?", (a["id"],)).fetchall()
        ab = activity_brief(conn, a)
        started = bool(a["start_at"] and parse_dt(a["start_at"]) and now() >= parse_dt(a["start_at"]))
        if a["status"] == "published" and started and (("organizer" in codes) or me["is_president"]):
            act_todo.append({**ab, "hint": "活动已开始，可签到"})
        elif a["status"] in ("ongoing", "wrapup") or (a["signup_deadline"] and parse_dt(a["signup_deadline"]) and now() >= parse_dt(a["signup_deadline"])):
            act_todo.append({**ab, "hint": "待签到 / 待收尾 / 待归档"})
    out["activities_todo"] = act_todo
    # 相册
    out["pending_photos"] = conn.execute("SELECT COUNT(*) c FROM photos WHERE review_state='pending_review'").fetchone()["c"]
    # 外发待审
    if me["is_committee"] or me["is_supervisor"]:
        chans = [c["code"] for c in (term_info(conn)["channels"] or []) if c["reviewer"] in codes]
        if chans:
            rows = conn.execute("SELECT r.*, p.caption, p.album_id FROM photo_export_requests r JOIN photos p ON p.id=r.photo_id WHERE r.state='pending' ORDER BY r.id DESC").fetchall()
            out["pending_exports"] = [dict(x) for x in rows if x["channel"] in chans]
        else:
            out["pending_exports"] = []
    else:
        out["pending_exports"] = []
    # 卡片的其他数字
    out["meeting_count"] = conn.execute("SELECT COUNT(*) c FROM meetings WHERE status='published'").fetchone()["c"]
    roles_meta = {
        "president": "统筹班委、通知落实、诉求闭环、特色建设、异常上报；班级管理员",
        "secretary": "团员管理、思想引领、青年大学习、主题团日、推优入党、智慧团建、团务归档",
        "academic": "学风建设、学业帮扶、课程考试竞赛通知、学情统计、学业预警",
        "organizer": "PU 第二课堂申报记录、志愿服务/社会实践、活动签到、材料报送",
        "publicity": "活动影像、事迹挖掘、简讯、班级文化宣传；相册管理与外发申请",
        "life": "宿舍走访、夜不归宿日/零报告、后勤诉求、宿舍文化、风险联动；班费（会计/出纳）",
        "psych": "心理班会、科普宣传、情绪观察、隐私保护、危机上报",
        "arts": "文艺骨干、节日活动、赛事动员、素材移交",
        "sports": "校园跑、体育赛事、运动团建、安全提醒",
        "counselor": "辅导员：班级督导、查看汇总、审批学院新媒体外发",
        "head_teacher": "班导师：班规过目、学业预警、活动指导",
        "mentor": "助学导师：学业帮扶、活动指导、外发审核",
    }
    out["role_meta"] = {c: roles_meta.get(c, "") for c in codes}
    return out


# ------------------------------- 通知 --------------------------------------
@route("GET", r"/api/notices")
def api_notices(ctx):
    require(ctx)
    conn = ctx["conn"]
    rows = conn.execute("SELECT * FROM notices ORDER BY COALESCE(published_at, created_at) DESC, id DESC").fetchall()
    out = []
    for n in rows:
        if not can_view_notice(ctx, n):
            continue
        b = notice_brief(conn, ctx, n)
        b["can_manage"] = (n["owner_code"] in ctx["me"]["codes"]) or ctx["me"]["is_president"]
        b["status_label"] = NOTICE_STATUS.get(n["status"], n["status"])
        out.append(b)
    return {"notices": out, "me": {"codes": ctx["me"]["codes"]}}


@route("POST", r"/api/notices")
def api_notice_create(ctx):
    require_committee(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    d = ctx["json"]
    title = (d.get("title") or "").strip()
    if not title:
        raise ApiError(422, "VALIDATION", "请填写通知标题")
    cats = {c["name"]: c["owner"] for c in term_info(conn)["categories"]}
    cat = d.get("category") if d.get("category") in cats else "班级通知"
    owner_code = d.get("owner_code") or cats.get(cat) or "president"
    if owner_code not in COMMITTEE:
        raise ApiError(422, "VALIDATION", "归口岗位不合法")
    if owner_code not in me["codes"] and not me["is_president"]:
        raise ApiError(403, "FORBIDDEN", "只能归口到本人岗位（班长可代任何岗位发布）")
    owner_mid = find_member_by_code(conn, owner_code)
    due = parse_dt(d.get("due_at"))
    if not due:
        raise ApiError(422, "VALIDATION", "请填写截止时间")
    rc_in = d.get("receipt_config") or {}
    rc = {"read": bool(rc_in.get("read")), "confirm": bool(rc_in.get("confirm")),
          "submit": {"enabled": bool((rc_in.get("submit") or {}).get("enabled")),
                     "what": ((rc_in.get("submit") or {}).get("what") or "提交材料"),
                     "format": "both", "review_required": bool((rc_in.get("submit") or {}).get("review_required", True))},
          "signup": {"enabled": bool((rc_in.get("signup") or {}).get("enabled")),
                     "capacity": ((rc_in.get("signup") or {}).get("capacity") or None),
                     "waitlist": True, "leave_allowed": True, "deadline": None}}
    if not any((rc["read"], rc["confirm"], rc["submit"]["enabled"], rc["signup"]["enabled"])):
        rc["confirm"] = True
        rc["read"] = True
    urgency = d.get("urgency") if d.get("urgency") in ("普通", "重要", "紧急") else "普通"
    visibility = d.get("visibility") if d.get("visibility") in ("全班", "班委") else "全班"
    no = next_no(conn, "N", "notices", "no")
    cur = conn.execute(
        """INSERT INTO notices(no,title,category,urgency,source_system,source_title,source_doc_no,source_url,
           source_published_at,received_channel,body,owner_code,owner_member_id,co_owners,visibility,due_at,receipt_config,
           status,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (no, title, cat, urgency, d.get("source_system") or "other", d.get("source_title") or title,
         d.get("source_doc_no") or "", d.get("source_url") or "", iso(parse_dt(d.get("source_published_at"))),
         d.get("received_channel") or "", d.get("body") or "", owner_code, owner_mid, d.get("co_owners") or "",
         visibility, iso(due), jdump(rc), "draft", me["id"], iso(now())),
    )
    nid = cur.lastrowid
    audit(conn, ctx, "notice.create", "notice", nid, title[:60])
    if d.get("publish"):
        publish_notice(conn, ctx, nid)
    return {"id": nid, "no": no}


def render_publish_text(conn, n):
    cfg = jload(n["receipt_config"], {})
    owner_name = conn.execute("SELECT name FROM members WHERE id=?", (n["owner_member_id"],)).fetchone()["name"] if n["owner_member_id"] else ""
    due = parse_dt(n["due_at"])
    short = due.strftime("%m-%d %H:%M") if due else "另行通知"
    todo = []
    if cfg.get("confirm"):
        todo.append("阅读后点「确认收到」")
    if (cfg.get("submit") or {}).get("enabled"):
        todo.append("提交：" + (cfg["submit"].get("what") or "材料"))
    if (cfg.get("signup") or {}).get("enabled"):
        todo.append("报名（限额 %s）" % (cfg["signup"].get("capacity") or "不限"))
    text = (f"【26软工2班 · {n['category']}】{n['title']}\n"
            f"来源：{SRC_LABEL.get(n['source_system'], n['source_system'] or '班内')} ｜ 归口：{POSITIONS.get(n['owner_code'], n['owner_code'])} {owner_name} ｜ 截止：{short}\n"
            f"要做：{'；'.join(todo) if todo else '阅读知悉'}")
    if n["source_url"]:
        text += f"\n原文：{n['source_url']}"
    return text


SRC_LABEL = {"hhu_portal": "网上办事服务大厅", "aolan": "奥蓝学工系统", "counselor_group": "辅导员通知群",
             "college": "学院/团委通知", "academic": "教务通知", "other": "其他来源"}


def publish_notice(conn, ctx, nid):
    me = ctx["me"]
    n = conn.execute("SELECT * FROM notices WHERE id=?", (nid,)).fetchone()
    if not n:
        raise ApiError(404, "NOT_FOUND", "通知不存在")
    if not (n["owner_code"] in me["codes"] or me["is_president"]):
        raise ApiError(403, "FORBIDDEN", "只有归口班委或班长可以发布")
    needs_review = (n["urgency"] in ("重要", "紧急") or n["visibility"] != "全班") and not me["is_president"]
    if n["status"] == "pending_review" and not me["is_president"]:
        raise ApiError(409, "STATE", "该通知正在等待班长审核")
    if n["status"] in ("published", "closed", "archived"):
        raise ApiError(409, "STATE", "通知已发布")
    if needs_review:
        conn.execute("UPDATE notices SET status='pending_review' WHERE id=?", (nid,))
        audit(conn, ctx, "notice.submit_review", "notice", nid)
        return {"status": "pending_review"}
    mids = [r["id"] for r in students(conn)] if n["visibility"] == "全班" else \
        [r["id"] for r in conn.execute(
            "SELECT DISTINCT m.id FROM members m JOIN assignments a ON a.member_id=m.id WHERE m.kind='student' AND a.ended_at IS NULL AND a.code IN ('president','secretary','academic','organizer','publicity','life','psych','arts','sports')").fetchall()]
    conn.executemany("INSERT OR IGNORE INTO notice_receipts(notice_id,member_id,confirm_state,submit_state,signup_state) VALUES (?,?,?,?,?)",
                     [(nid, m, "未确认", "未提交", "未报名") for m in mids])
    text = render_publish_text(conn, n)
    conn.execute("UPDATE notices SET status='published', published_at=?, publish_text=? WHERE id=?", (iso(now()), text, nid))
    audit(conn, ctx, "notice.publish", "notice", nid, f"生成回执 {len(mids)} 条")
    return {"status": "published", "receipts": len(mids)}


@route("POST", r"/api/notices/(?P<id>\d+)/publish")
def api_notice_publish(ctx):
    require_committee(ctx)
    return publish_notice(ctx["conn"], ctx, int(ctx["params"]["id"]))


@route("POST", r"/api/notices/(?P<id>\d+)/review")
def api_notice_review(ctx):
    require_president(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = conn.execute("SELECT * FROM notices WHERE id=?", (nid,)).fetchone()
    if not n or n["status"] != "pending_review":
        raise ApiError(409, "STATE", "该通知不在待审核状态")
    if ctx["json"].get("approve"):
        mids = [r["id"] for r in students(conn)] if n["visibility"] == "全班" else []
        conn.executemany("INSERT OR IGNORE INTO notice_receipts(notice_id,member_id,confirm_state,submit_state,signup_state) VALUES (?,?,?,?,?)",
                         [(nid, m, "未确认", "未提交", "未报名") for m in mids])
        text = render_publish_text(conn, n)
        conn.execute("UPDATE notices SET status='published', published_at=?, publish_text=? WHERE id=?", (iso(now()), text, nid))
        audit(conn, ctx, "notice.review_approve", "notice", nid, f"生成回执 {len(mids)} 条")
        return {"status": "published", "receipts": len(mids)}
    conn.execute("UPDATE notices SET status='draft' WHERE id=?", (nid,))
    conn.execute("INSERT INTO notice_updates(notice_id,type,content,by_name,created_at) VALUES (?,?,?,?,?)",
                 (nid, "审核退回", (ctx["json"].get("note") or "请修改后重新提交")[:300], ctx["me"]["name"], iso(now())))
    audit(conn, ctx, "notice.review_return", "notice", nid)
    return {"status": "draft"}


@route("GET", r"/api/notices/(?P<id>\d+)")
def api_notice_detail(ctx):
    require(ctx)
    conn = ctx["conn"]
    n = conn.execute("SELECT * FROM notices WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not n or not can_view_notice(ctx, n):
        raise ApiError(404, "NOT_FOUND", "通知不存在或无权查看")
    return notice_detail(conn, ctx, n)


def set_receipt_action(conn, ctx, n, r, d):
    me = ctx["me"]
    action = d.get("action")
    cfg = jload(n["receipt_config"], {})
    if n["status"] not in ("published", "closed"):
        raise ApiError(409, "STATE", "通知不在接收状态")
    t = iso(now())
    if action == "read":
        if not r["read_at"]:
            conn.execute("UPDATE notice_receipts SET read_at=?, updated_at=? WHERE id=?", (t, t, r["id"]))
    elif action == "confirm":
        if not cfg.get("confirm"):
            raise ApiError(422, "VALIDATION", "该通知无需确认")
        conn.execute("UPDATE notice_receipts SET read_at=COALESCE(read_at, ?), confirm_state='已确认', confirm_mode='本人', confirm_by=?, confirm_at=?, updated_at=? WHERE id=?",
                     (t, me["id"], t, t, r["id"]))
    elif action == "submit":
        if not (cfg.get("submit") or {}).get("enabled"):
            raise ApiError(422, "VALIDATION", "该通知无需提交材料")
        content = (d.get("content") or "").strip()
        fname = None
        fpath = None
        if d.get("data"):
            fname, fpath = save_receipt_file(d)
        if not content and not fname:
            raise ApiError(422, "VALIDATION", "请填写提交内容或上传文件")
        sub_state = "已提交"
        conn.execute("UPDATE notice_receipts SET read_at=COALESCE(read_at, ?), confirm_state=CASE WHEN ?=1 AND confirm_state='未确认' THEN '已确认' ELSE confirm_state END, confirm_mode=CASE WHEN ?=1 AND confirm_state='未确认' THEN '本人' ELSE confirm_mode END, confirm_at=CASE WHEN ?=1 AND confirm_state='未确认' THEN ? ELSE confirm_at END, submit_state=?, submitted_at=?, content_text=?, file_name=COALESCE(?, file_name), file_path=COALESCE(?, file_path), review_note=NULL, updated_at=? WHERE id=?",
                     (t, 1 if cfg.get("confirm") else 0, 1 if cfg.get("confirm") else 0, 1 if cfg.get("confirm") else 0, t,
                      sub_state, t, content[:2000], fname, fpath, t, r["id"]))
    elif action == "signup":
        sc = cfg.get("signup") or {}
        if not sc.get("enabled"):
            raise ApiError(422, "VALIDATION", "该通知无需报名")
        if n["status"] != "published":
            raise ApiError(409, "STATE", "报名已截止")
        cnt = conn.execute("SELECT COUNT(*) c FROM notice_receipts WHERE notice_id=? AND signup_state='已报名'", (n["id"],)).fetchone()["c"]
        cap = sc.get("capacity")
        state = "候补" if cap and cnt >= int(cap) else "已报名"
        conn.execute("UPDATE notice_receipts SET read_at=COALESCE(read_at, ?), signup_state=?, signup_at=?, updated_at=? WHERE id=?",
                     (t, state, t, t, r["id"]))
    elif action in ("leave", "cancel"):
        if action == "leave":
            conn.execute("UPDATE notice_receipts SET signup_state='已请假', remark=?, updated_at=? WHERE id=?", ((d.get("remark") or "")[:200], t, r["id"]))
        else:
            conn.execute("UPDATE notice_receipts SET signup_state='已取消', updated_at=? WHERE id=?", (t, r["id"]))
            # 候补递补
            wl = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=? AND signup_state='候补' ORDER BY signup_at, id LIMIT 1", (n["id"],)).fetchone()
            if wl:
                conn.execute("UPDATE notice_receipts SET signup_state='已报名', signup_at=?, updated_at=? WHERE id=?", (t, t, wl["id"]))
    else:
        raise ApiError(422, "VALIDATION", "未知操作")


def save_receipt_file(d):
    import io as _io
    raw = d.get("data") or ""
    if "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        blob = base64.b64decode(raw)
    except Exception:
        raise ApiError(422, "VALIDATION", "文件数据无法解析")
    if len(blob) > 8 * 1024 * 1024:
        raise ApiError(413, "TOO_LARGE", "附件不能超过 8MB")
    ext = os.path.splitext((d.get("filename") or "file.bin").replace("\\", "/"))[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".pdf", ".txt", ".docx", ".xlsx", ".zip", ".webp"):
        ext = ".bin"
    fname = (d.get("filename") or ("附件" + ext))[:100]
    rel = f"orig/receipt_{uuid.uuid4().hex[:12]}{ext}"
    with open(os.path.join(UPLOAD_DIR, rel), "wb") as f:
        f.write(blob)
    return fname, rel


@route("POST", r"/api/notices/(?P<id>\d+)/receipts/me")
def api_receipt_me(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if me["kind"] != "student":
        raise ApiError(403, "FORBIDDEN", "督导不参与班级回执")
    nid = int(ctx["params"]["id"])
    n = conn.execute("SELECT * FROM notices WHERE id=?", (nid,)).fetchone()
    if not n or not can_view_notice(ctx, n):
        raise ApiError(404, "NOT_FOUND", "通知不存在")
    r = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=? AND member_id=?", (nid, me["id"])).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "没有你的回执记录（通知可能尚未发布）")
    set_receipt_action(conn, ctx, n, r, ctx["json"])
    return {"ok": True, "receipt": receipt_json(conn.execute("SELECT * FROM notice_receipts WHERE id=?", (r["id"],)).fetchone())}


def _manage_notice(ctx, nid):
    conn = ctx["conn"]
    me = ctx["me"]
    n = conn.execute("SELECT * FROM notices WHERE id=?", (nid,)).fetchone()
    if not n:
        raise ApiError(404, "NOT_FOUND", "通知不存在")
    if not (n["owner_code"] in me["codes"] or me["is_president"]):
        raise ApiError(403, "FORBIDDEN", "仅归口班委或班长可操作")
    return n


@route("POST", r"/api/notices/(?P<id>\d+)/receipts/proxy")
def api_receipt_proxy(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = _manage_notice(ctx, nid)
    d = ctx["json"]
    mids = d.get("member_ids") or []
    field = d.get("field")
    note = (d.get("note") or "").strip()
    if not mids or field not in ("confirm", "submit", "leave"):
        raise ApiError(422, "VALIDATION", "缺少成员或类型")
    if not note:
        raise ApiError(422, "VALIDATION", "代标记必须填写原因")
    t = iso(now())
    done = 0
    for mid in mids:
        r = conn.execute("SELECT * FROM notice_receipts WHERE notice_id=? AND member_id=?", (nid, mid)).fetchone()
        if not r:
            continue
        if field == "confirm":
            conn.execute("UPDATE notice_receipts SET confirm_state='已线下确认', confirm_mode='代标记', confirm_by=?, confirm_at=?, remark=?, updated_at=? WHERE id=?",
                         (ctx["me"]["id"], t, note[:200], t, r["id"]))
        elif field == "submit":
            conn.execute("UPDATE notice_receipts SET submit_state='已通过', submitted_at=COALESCE(submitted_at, ?), review_note=?, remark=?, updated_at=? WHERE id=?",
                         (t, "线下提交，由班委代标记：" + note[:120], note[:200], t, r["id"]))
        else:
            conn.execute("UPDATE notice_receipts SET signup_state='已请假', remark=?, updated_at=? WHERE id=?", (note[:200], t, r["id"]))
        done += 1
    audit(conn, ctx, "notice.proxy_mark", "notice", nid, f"{field} × {done}：{note[:80]}")
    return {"ok": True, "count": done}


@route("POST", r"/api/notices/(?P<id>\d+)/receipts/(?P<rid>\d+)/review")
def api_receipt_review(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    _manage_notice(ctx, nid)
    rid = int(ctx["params"]["rid"])
    r = conn.execute("SELECT * FROM notice_receipts WHERE id=? AND notice_id=?", (rid, nid)).fetchone()
    if not r or r["submit_state"] not in ("已提交", "需补正"):
        raise ApiError(409, "STATE", "该回执没有待审核的提交")
    d = ctx["json"]
    if d.get("approve"):
        conn.execute("UPDATE notice_receipts SET submit_state='已通过', review_note=?, updated_at=? WHERE id=?",
                     ((d.get("note") or "通过")[:200], iso(now()), rid))
        audit(conn, ctx, "notice.submission_approve", "notice_receipt", rid)
    else:
        if not (d.get("note") or "").strip():
            raise ApiError(422, "VALIDATION", "退回补正必须填写意见")
        conn.execute("UPDATE notice_receipts SET submit_state='需补正', review_note=?, updated_at=? WHERE id=?",
                     (d["note"].strip()[:200], iso(now()), rid))
        audit(conn, ctx, "notice.submission_return", "notice_receipt", rid, d["note"][:80])
    return {"ok": True}


@route("POST", r"/api/notices/(?P<id>\d+)/updates")
def api_notice_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = _manage_notice(ctx, nid)
    d = ctx["json"]
    typ = d.get("type") if d.get("type") in ("补充", "变更", "撤回", "催办") else "补充"
    content = (d.get("content") or "").strip()
    if not content:
        raise ApiError(422, "VALIDATION", "请填写说明")
    conn.execute("INSERT INTO notice_updates(notice_id,type,content,by_name,created_at) VALUES (?,?,?,?,?)",
                 (nid, typ, content[:500], ctx["me"]["name"], iso(now())))
    if typ == "撤回" and n["status"] == "published":
        conn.execute("UPDATE notices SET status='withdrawn' WHERE id=?", (nid,))
    audit(conn, ctx, "notice.update", "notice", nid, typ + "：" + content[:80])
    return {"ok": True}


@route("POST", r"/api/notices/(?P<id>\d+)/remind")
def api_notice_remind(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    _manage_notice(ctx, nid)
    scope = ctx["json"].get("scope") or "all"
    rows = conn.execute("SELECT r.*, m.name FROM notice_receipts r JOIN members m ON m.id=r.member_id WHERE r.notice_id=?", (nid,)).fetchall()
    targets = []
    for r in rows:
        if scope in ("unread", "all") and not r["read_at"]:
            targets.append(r["name"])
        elif scope in ("unconfirmed", "all") and r["confirm_state"] == "未确认":
            targets.append(r["name"])
        elif scope in ("unsubmitted", "all") and r["submit_state"] in ("未提交", "需补正"):
            targets.append(r["name"])
        elif scope == "all" and r["confirm_state"] == "未确认":
            targets.append(r["name"])
    targets = sorted(set(targets))
    conn.execute("INSERT INTO notice_updates(notice_id,type,content,by_name,created_at) VALUES (?,?,?,?,?)",
                 (nid, "催办", f"对 {len(targets)} 人发起提醒（{scope}）", ctx["me"]["name"], iso(now())))
    audit(conn, ctx, "notice.remind", "notice", nid, f"{scope}: {len(targets)} 人")
    return {"count": len(targets), "names": targets}


@route("POST", r"/api/notices/(?P<id>\d+)/escalate")
def api_notice_escalate(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = _manage_notice(ctx, nid)
    st = notice_stats(conn, nid)
    if not st["overdue"]:
        raise ApiError(409, "STATE", "只有已过截止时间的通知才可通报")
    if n["urgency"] != "紧急":
        raise ApiError(409, "STATE", "只有「紧急」通知且逾期才可通报辅导员")
    conn.execute("INSERT INTO notice_updates(notice_id,type,content,by_name,created_at) VALUES (?,?,?,?,?)",
                 (nid, "补充", f"已通报辅导员：逾期未完成 {st['not_confirmed'] if False else (st['total'] - st['confirmed'] - st['exempt'])} 人（去标识）", ctx["me"]["name"], iso(now())))
    audit(conn, ctx, "notice.escalate", "notice", nid, "通报辅导员")
    return {"ok": True}


@route("POST", r"/api/notices/(?P<id>\d+)/close")
def api_notice_close(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = _manage_notice(ctx, nid)
    if n["status"] != "published":
        raise ApiError(409, "STATE", "只有已发布的通知可以关闭")
    conn.execute("UPDATE notices SET status='closed', closed_at=? WHERE id=?", (iso(now()), nid))
    audit(conn, ctx, "notice.close", "notice", nid)
    return {"ok": True}


@route("POST", r"/api/notices/(?P<id>\d+)/archive")
def api_notice_archive(ctx):
    require_president(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = conn.execute("SELECT * FROM notices WHERE id=?", (nid,)).fetchone()
    if not n or n["status"] not in ("closed", "reported", "withdrawn"):
        raise ApiError(409, "STATE", "只有已截止/已反馈/已撤回的通知可归档")
    conn.execute("UPDATE notices SET status='archived', archived_at=? WHERE id=?", (iso(now()), nid))
    audit(conn, ctx, "notice.archive", "notice", nid)
    return {"ok": True}


@route("GET", r"/api/notices/(?P<id>\d+)/export.csv")
def api_notice_export(ctx):
    require(ctx)
    conn = ctx["conn"]
    nid = int(ctx["params"]["id"])
    n = conn.execute("SELECT * FROM notices WHERE id=?", (nid,)).fetchone()
    if not n:
        raise ApiError(404, "NOT_FOUND", "通知不存在")
    if not (n["owner_code"] in ctx["me"]["codes"] or ctx["me"]["is_president"] or ctx["me"]["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅归口班委、班长、督导可导出")
    rows = conn.execute("SELECT r.*, m.name FROM notice_receipts r JOIN members m ON m.id=r.member_id WHERE r.notice_id=? ORDER BY m.id", (nid,)).fetchall()

    def safe(v):
        s = "" if v is None else str(v)
        if s[:1] in ("=", "+", "-", "@"):
            s = "'" + s
        return s

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["序号", "姓名", "确认状态", "确认方式", "确认时间", "提交状态", "提交时间", "审核状态", "备注"])
    for i, r in enumerate(rows, start=1):
        w.writerow([i, safe(r["name"]), safe(r["confirm_state"]), safe(r["confirm_mode"] or "—"), safe(r["confirm_at"] or ""),
                    safe(r["submit_state"]), safe(r["submitted_at"] or ""), safe(r["review_note"] or ""), safe(r["remark"] or "")])
    audit(conn, ctx, "notice.export", "notice", nid, f"导出回执 {len(rows)} 行")
    fname = f"通知回执_{n['no']}_{now().strftime('%Y%m%d')}.csv"
    return Raw(buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8",
               {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"})


# ------------------------------- 活动 --------------------------------------
def activity_doc_count(conn, ctx, aid):
    rows = conn.execute("SELECT * FROM documents WHERE activity_id=?", (aid,)).fetchall()
    return sum(1 for r in rows if doc_visible(ctx, r))


@route("GET", r"/api/activities")
def api_activities(ctx):
    require(ctx)
    conn = ctx["conn"]
    rows = conn.execute("SELECT * FROM activities ORDER BY CASE status WHEN 'published' THEN 0 WHEN 'ongoing' THEN 1 WHEN 'wrapup' THEN 2 WHEN 'draft' THEN 3 ELSE 4 END, COALESCE(start_at, '9999') , id DESC").fetchall()
    type_counts = {t: 0 for t in ACTIVITY_TYPES}
    for a in rows:
        type_counts[a["type"] if a["type"] in type_counts else "其他"] += 1
    type_f = (ctx["query"].get("type", [""])[0] or "").strip()
    out = []
    for a in rows:
        if type_f and a["type"] != type_f:
            continue
        b = activity_brief(conn, a)
        b["status_label"] = ACT_STATUS.get(a["status"], a["status"])
        b["can_edit"] = ctx["me"]["is_president"] or a["lead_member_id"] == ctx["me"]["id"] or a["creator_id"] == ctx["me"]["id"]
        b["doc_count"] = activity_doc_count(conn, ctx, a["id"])
        out.append(b)
    return {"activities": out, "types": ACTIVITY_TYPES, "type_counts": type_counts, "total": len(rows), "type": type_f or None}


@route("POST", r"/api/activities")
def api_activity_create(ctx):
    require_committee(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    d = ctx["json"]
    title = (d.get("title") or "").strip()
    if not title:
        raise ApiError(422, "VALIDATION", "请填写活动名称")
    typ = d.get("type") if d.get("type") in ACTIVITY_TYPES else "其他"
    mode = d.get("participation_mode") if d.get("participation_mode") in ("all", "limited") else "all"
    cap = int(d["capacity"]) if (d.get("capacity") or "").isdigit() else None
    start_at = parse_dt(d.get("start_at"))
    end_at = parse_dt(d.get("end_at"))
    if end_at and start_at and end_at < start_at:
        raise ApiError(422, "VALIDATION", "结束时间不能早于开始时间")
    no = next_no(conn, "A", "activities", "no")
    lead = me["id"] if d.get("lead_member_id") in (None, "", me["id"]) else int(d["lead_member_id"])
    cur = conn.execute(
        """INSERT INTO activities(no,title,type,status,start_at,end_at,location,participation_mode,capacity,signup_deadline,
           lead_member_id,creator_id,note,milestones,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (no, title, typ, "draft", iso(start_at), iso(end_at), d.get("location") or "", mode, cap,
         iso(parse_dt(d.get("signup_deadline"))), lead, me["id"], d.get("note") or "", jdump({"plan": False}), iso(now())))
    aid = cur.lastrowid
    conn.execute("INSERT INTO albums(no,title,activity_id,type,status,created_at) VALUES (?,?,?,?,?,?)",
                 (next_no(conn, "AL", "albums", "no"), title + " · 相册", aid, "activity", "normal", iso(now())))
    audit(conn, ctx, "activity.create", "activity", aid, title[:60])
    return {"id": aid, "no": no}


@route("GET", r"/api/activities/(?P<id>\d+)")
def api_activity_detail(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    a = conn.execute("SELECT * FROM activities WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "活动不存在")
    d = activity_brief(conn, a)
    d.update({k: a[k] for k in ("summary_text", "creator_id", "lead_member_id")})
    d["status_label"] = ACT_STATUS.get(a["status"], a["status"])
    d["milestone_meta"] = [{"key": k, "label": v, "done": bool((d["milestones"] or {}).get(k))} for k, v in MILESTONES]
    can_edit = me["is_president"] or a["lead_member_id"] == me["id"] or a["creator_id"] == me["id"]
    can_checkin = me["is_president"] or "organizer" in me["codes"] or a["lead_member_id"] == me["id"]
    d["perms"] = {"can_edit": can_edit, "can_checkin": can_checkin and a["status"] in ("published", "ongoing", "wrapup"),
                  "can_output": can_edit or "publicity" in me["codes"],
                  "can_publish": can_edit and a["status"] == "draft", "can_archive": can_edit and a["status"] in ("ongoing", "wrapup")}
    rows = conn.execute("SELECT p.*, m.name FROM activity_participants p JOIN members m ON m.id=p.member_id WHERE p.activity_id=? ORDER BY m.id", (a["id"],)).fetchall()
    if (me["is_committee"] or me["is_supervisor"]):
        d["participants"] = [{**dict(r), "name": r["name"]} for r in rows]
    else:
        d["participants"] = []
    own = next((dict(r) for r in rows if r["member_id"] == me["id"]), None)
    d["mine"] = own
    alb = conn.execute("SELECT id FROM albums WHERE activity_id=?", (a["id"],)).fetchone()
    d["album_id"] = alb["id"] if alb else None
    d["outputs"] = [dict(r) for r in conn.execute("SELECT o.*, m.name author_name FROM activity_outputs o LEFT JOIN members m ON m.id=o.author_id WHERE activity_id=? ORDER BY o.id DESC", (a["id"],)).fetchall()]
    d["staff"] = [dict(r) for r in conn.execute("SELECT s.*, m.name FROM activity_staff s JOIN members m ON m.id=s.member_id WHERE activity_id=?", (a["id"],)).fetchall()]
    docs = [r for r in conn.execute("SELECT * FROM documents WHERE activity_id=? ORDER BY id", (a["id"],)).fetchall() if doc_visible(ctx, r)]
    d["documents"] = [document_json(conn, ctx, r) for r in docs]
    d["doc_count"] = len(docs)
    return d


@route("PATCH", r"/api/activities/(?P<id>\d+)")
def api_activity_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT * FROM activities WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "活动不存在")
    if not (me["is_president"] or a["lead_member_id"] == me["id"] or a["creator_id"] == me["id"]):
        raise ApiError(403, "FORBIDDEN", "只有活动负责人、创建人或班长可以修改")
    d = ctx["json"]
    ms = jload(a["milestones"], {})
    if isinstance(d.get("milestones"), dict):
        for k in [k for k, _ in MILESTONES] + ["reported", "reported_out"]:
            if k in d["milestones"]:
                ms[k] = bool(d["milestones"][k])
    fields = {"title": d.get("title"), "type": d.get("type"), "location": d.get("location"),
              "note": d.get("note"), "summary_text": d.get("summary_text")}
    sets, args = [], []
    for k, v in fields.items():
        if v is not None:
            sets.append(f"{k}=?")
            args.append(v)
    for k in ("start_at", "end_at", "signup_deadline"):
        if k in d:
            sets.append(f"{k}=?")
            args.append(iso(parse_dt(d.get(k))))
    if "capacity" in d:
        sets.append("capacity=?")
        args.append(int(d["capacity"]) if str(d.get("capacity") or "").isdigit() else None)
    if "participation_mode" in d and d["participation_mode"] in ("all", "limited"):
        sets.append("participation_mode=?")
        args.append(d["participation_mode"])
    sets.append("milestones=?")
    args.append(jdump(ms))
    args.append(aid)
    conn.execute(f"UPDATE activities SET {', '.join(sets)} WHERE id=?", args)
    audit(conn, ctx, "activity.update", "activity", aid)
    return {"ok": True}


@route("POST", r"/api/activities/(?P<id>\d+)/publish")
def api_activity_publish(ctx):
    require(ctx)
    conn = ctx["conn"]
    a = conn.execute("SELECT * FROM activities WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "活动不存在")
    if not (ctx["me"]["is_president"] or a["lead_member_id"] == ctx["me"]["id"] or a["creator_id"] == ctx["me"]["id"]):
        raise ApiError(403, "FORBIDDEN", "只有负责人或班长可以发布")
    if a["status"] != "draft":
        raise ApiError(409, "STATE", "活动已发布")
    mids = [r["id"] for r in students(conn)]
    conn.executemany("INSERT OR IGNORE INTO activity_participants(activity_id,member_id,signup_state) VALUES (?,?,?)",
                     [(a["id"], m, "默认参加" if a["participation_mode"] == "all" else "未报名") for m in mids])
    ms = jload(a["milestones"], {})
    ms["notice"] = True
    conn.execute("UPDATE activities SET status='published', milestones=? WHERE id=?", (jdump(ms), a["id"]))
    audit(conn, ctx, "activity.publish", "activity", a["id"], "已发布（未自动发通知；请在通知中关联）")
    return {"ok": True}


@route("POST", r"/api/activities/(?P<id>\d+)/participants/me")
def api_activity_me(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if me["kind"] != "student":
        raise ApiError(403, "FORBIDDEN", "督导不参与活动报名")
    aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT * FROM activities WHERE id=?", (aid,)).fetchone()
    if not a or a["status"] not in ("published", "ongoing"):
        raise ApiError(409, "STATE", "活动不在可报名状态")
    p = conn.execute("SELECT * FROM activity_participants WHERE activity_id=? AND member_id=?", (aid, me["id"])).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "没有你的参与记录")
    action = ctx["json"].get("action")
    t = iso(now())
    if action == "signup":
        if a["participation_mode"] == "all":
            if p["signup_state"] in ("已请假", "已取消"):
                conn.execute("UPDATE activity_participants SET signup_state='默认参加', signup_at=?, leave_reason=NULL, leave_approved=0 WHERE id=?", (t, p["id"]))
        else:
            if p["signup_state"] in ("已报名", "候补"):
                return {"ok": True, "state": p["signup_state"]}
            if a["signup_deadline"] and parse_dt(a["signup_deadline"]) and now() > parse_dt(a["signup_deadline"]):
                raise ApiError(409, "STATE", "报名已截止")
            cnt = conn.execute("SELECT COUNT(*) c FROM activity_participants WHERE activity_id=? AND signup_state='已报名'", (aid,)).fetchone()["c"]
            state = "候补" if (a["capacity"] and a["capacity"] > 0 and cnt >= a["capacity"]) else "已报名"
            conn.execute("UPDATE activity_participants SET signup_state=?, signup_at=? WHERE id=?", (state, t, p["id"]))
            return {"ok": True, "state": state}
    elif action == "leave":
        reason = (ctx["json"].get("reason") or "").strip()
        if not reason:
            raise ApiError(422, "VALIDATION", "请填写请假原因")
        conn.execute("UPDATE activity_participants SET signup_state='已请假', leave_reason=?, leave_approved=0 WHERE id=?", (reason[:200], p["id"]))
    elif action == "cancel":
        if p["signup_state"] in ("已报名", "已请假", "默认参加"):
            conn.execute("UPDATE activity_participants SET signup_state='已取消' WHERE id=?", (p["id"],))
            if a["participation_mode"] == "limited":
                wl = conn.execute("SELECT * FROM activity_participants WHERE activity_id=? AND signup_state='候补' ORDER BY signup_at, id LIMIT 1", (aid,)).fetchone()
                if wl:
                    conn.execute("UPDATE activity_participants SET signup_state='已报名', signup_at=? WHERE id=?", (t, wl["id"]))
    else:
        raise ApiError(422, "VALIDATION", "未知操作")
    return {"ok": True}


@route("POST", r"/api/activities/(?P<id>\d+)/checkin")
def api_activity_checkin(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT * FROM activities WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "活动不存在")
    if not (me["is_president"] or "organizer" in me["codes"] or a["lead_member_id"] == me["id"]):
        raise ApiError(403, "FORBIDDEN", "仅组织委员、活动负责人或班长可登记签到")
    if a["status"] not in ("published", "ongoing", "wrapup"):
        raise ApiError(409, "STATE", "活动不在可签到状态")
    d = ctx["json"]
    state = d.get("state")
    if state not in ("已签到", "迟到", "早退", "补签", "缺席", None):
        raise ApiError(422, "VALIDATION", "签到状态不合法")
    targets = d.get("member_ids") or ([d["member_id"]] if d.get("member_id") else [])
    if not targets:
        raise ApiError(422, "VALIDATION", "缺少成员")
    t = iso(now())
    for mid in targets:
        p = conn.execute("SELECT * FROM activity_participants WHERE activity_id=? AND member_id=?", (aid, mid)).fetchone()
        if not p:
            continue
        if state is None:
            conn.execute("UPDATE activity_participants SET signin_state=NULL, signin_at=NULL, signin_by=NULL, signin_mode=NULL WHERE id=?", (p["id"],))
        else:
            mode = "补签" if state == "补签" else "勾选"
            remark = (d.get("reason") or "").strip() if state == "补签" else None
            if state == "补签" and not remark:
                raise ApiError(422, "VALIDATION", "补签必须填写原因")
            conn.execute("UPDATE activity_participants SET signin_state=?, signin_at=?, signin_by=?, signin_mode=?, remark=COALESCE(?, remark) WHERE id=?",
                         (state, t, me["id"], mode, remark, p["id"]))
    ms = jload(a["milestones"], {})
    ms["checkin_done"] = conn.execute("SELECT COUNT(*) c FROM activity_participants WHERE activity_id=? AND signin_state IS NOT NULL", (aid,)).fetchone()["c"] > 0
    if a["status"] == "published" and ms.get("checkin_done"):
        conn.execute("UPDATE activities SET status='wrapup', milestones=? WHERE id=?", (jdump(ms), aid))
    else:
        conn.execute("UPDATE activities SET milestones=? WHERE id=?", (jdump(ms), aid))
    audit(conn, ctx, "activity.checkin", "activity", aid, f"{len(targets)} 人 → {state}")
    return {"ok": True}


@route("POST", r"/api/activities/(?P<id>\d+)/outputs")
def api_activity_output(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT * FROM activities WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "活动不存在")
    if not (me["is_president"] or "publicity" in me["codes"] or a["lead_member_id"] == me["id"] or a["creator_id"] == me["id"]):
        raise ApiError(403, "FORBIDDEN", "仅活动负责人、宣传委员或班长可提交产出")
    d = ctx["json"]
    typ = d.get("type") if d.get("type") in ("总结", "通讯稿", "简讯") else "总结"
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    if not title and not content:
        raise ApiError(422, "VALIDATION", "请填写标题或正文")
    cur = conn.execute("INSERT INTO activity_outputs(activity_id,type,title,content,author_id,created_at) VALUES (?,?,?,?,?,?)",
                       (aid, typ, title[:120], content[:5000], me["id"], iso(now())))
    ms = jload(a["milestones"], {})
    if typ == "总结":
        ms["summary"] = True
    elif typ == "通讯稿":
        ms["news"] = True
    conn.execute("UPDATE activities SET milestones=?, summary_text=CASE WHEN ?='总结' AND ?!='' THEN ? ELSE summary_text END WHERE id=?",
                 (jdump(ms), typ, content, content[:2000], aid))
    audit(conn, ctx, "activity.output", "activity", aid, typ)
    return {"id": cur.lastrowid}


@route("POST", r"/api/activities/(?P<id>\d+)/archive")
def api_activity_archive(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT * FROM activities WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "活动不存在")
    if not (me["is_president"] or a["lead_member_id"] == me["id"] or a["creator_id"] == me["id"]):
        raise ApiError(403, "FORBIDDEN", "只有负责人或班长可以归档")
    if a["status"] not in ("ongoing", "wrapup", "published"):
        raise ApiError(409, "STATE", "当前状态不可归档")
    rows = conn.execute("SELECT * FROM activity_participants WHERE activity_id=?", (aid,)).fetchall()
    st = activity_stats(rows)
    if st["recorded"] is False:
        raise ApiError(409, "CHECKLIST", "还没有签到记录，不能归档（先登记签到）")
    ms = jload(a["milestones"], {})
    if not ms.get("summary") and not (a["summary_text"] or "").strip():
        raise ApiError(409, "CHECKLIST", "请先填写活动总结（或提交一份「总结」产出）再归档")
    ms["archived"] = True
    conn.execute("UPDATE activities SET status='archived', archived_at=?, milestones=? WHERE id=?", (iso(now()), jdump(ms), aid))
    conn.execute("UPDATE albums SET status='readonly' WHERE activity_id=?", (aid,))
    audit(conn, ctx, "activity.archive", "activity", aid)
    return {"ok": True}


# ------------------------------- 相册 / 照片 --------------------------------
@route("GET", r"/api/albums")
def api_albums(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    rows = conn.execute("SELECT a.*, ac.title act_title, ac.type act_type, ac.status act_status FROM albums a LEFT JOIN activities ac ON ac.id=a.activity_id ORDER BY a.id DESC").fetchall()
    out = []
    for a in rows:
        photos = conn.execute("SELECT * FROM photos WHERE album_id=? ORDER BY COALESCE(segment_order,0), id", (a["id"],)).fetchall()
        vis = [p for p in photos if album_visible_photo(conn, ctx, p)]
        cov = next((p for p in vis if p["id"] == a["cover_photo_id"]), vis[0] if vis else None)
        lead = _activity_lead(conn, a["activity_id"]) if a["activity_id"] else None
        out.append({"id": a["id"], "no": a["no"], "title": a["title"], "type": a["type"], "status": a["status"],
                    "activity_id": a["activity_id"], "act_title": a["act_title"], "act_type": a["act_type"], "act_status": a["act_status"],
                    "count": len(vis), "total": len(photos), "cover": f"/api/photos/{cov['id']}/display" if cov else None,
                    "can_manage": bool(me["is_president"] or "publicity" in me["codes"]),
                    "can_upload": bool(me["is_committee"]) and ("publicity" in me["codes"] or me["is_president"] or (lead and me["id"] == lead)) and a["status"] != "readonly"})
    return {"albums": out}


def _activity_lead(conn, aid):
    r = conn.execute("SELECT lead_member_id FROM activities WHERE id=?", (aid,)).fetchone()
    return r["lead_member_id"] if r else None


@route("POST", r"/api/albums")
def api_album_create(ctx):
    require_committee(ctx)
    conn = ctx["conn"]
    if not ctx_has(ctx, "publicity") and not ctx["me"]["is_president"]:
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可新建主题相册")
    title = (ctx["json"].get("title") or "").strip()
    if not title:
        raise ApiError(422, "VALIDATION", "请填写相册名")
    cur = conn.execute("INSERT INTO albums(no,title,activity_id,type,status,created_at) VALUES (?,?,?,?,?,?)",
                       (next_no(conn, "AL", "albums", "no"), title[:80], None, "theme", "normal", iso(now())))
    audit(conn, ctx, "album.create", "album", cur.lastrowid, title[:60])
    return {"id": cur.lastrowid}


@route("GET", r"/api/albums/(?P<id>\d+)")
def api_album_detail(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not alb:
        raise ApiError(404, "NOT_FOUND", "相册不存在")
    include_all = me["is_committee"] or me["is_supervisor"]
    photos = conn.execute("SELECT p.*, m.name uploader_name FROM photos p LEFT JOIN members m ON m.id=p.uploaded_by WHERE p.album_id=? ORDER BY COALESCE(p.segment_order,0), p.id", (alb["id"],)).fetchall()
    vis = [p for p in photos if include_all or album_visible_photo(conn, ctx, p)]
    lead = _activity_lead(conn, alb["activity_id"]) if alb["activity_id"] else None
    is_pub = bool(me["is_president"] or "publicity" in me["codes"])
    can_upload = bool(me["kind"] == "student" and me["is_committee"] and is_pub) or bool(me["kind"] == "student" and lead and me["id"] == lead and alb["status"] != "readonly")
    can_upload = bool(can_upload and alb["status"] != "readonly")
    pjs = []
    for p in vis:
        pj = photo_json(p)
        pj["can_edit"] = bool(is_pub or p["uploaded_by"] == me["id"] or (lead and lead == me["id"]))
        pj["can_delete"] = pj["can_edit"]
        pj["can_review"] = bool(is_pub and p["review_state"] in ("pending_review", "returned", "in_class"))
        pjs.append(pj)
    d = {"id": alb["id"], "no": alb["no"], "title": alb["title"], "type": alb["type"], "status": alb["status"],
         "activity_id": alb["activity_id"], "photos": pjs,
         "counts": {"all": len(vis), "pending": sum(1 for p in vis if p["review_state"] == "pending_review"),
                    "returned": sum(1 for p in vis if p["review_state"] == "returned"),
                    "in_class": sum(1 for p in vis if p["review_state"] in ("in_class",))},
         "perms": {"can_upload": bool(can_upload), "can_manage": is_pub, "can_review": bool(me["is_committee"] and is_pub),
                   "can_raw": bool("publicity" in me["codes"] or me["is_president"] or me["is_supervisor"]),
                   "is_committee": bool(me["is_committee"]), "is_president": bool(me["is_president"])}}
    # 外发单：与本人相关或本人是审核人
    reqs = conn.execute("SELECT r.*, p.caption, p.album_id, m.name requester_name FROM photo_export_requests r JOIN photos p ON p.id=r.photo_id LEFT JOIN members m ON m.id=r.requester_id WHERE p.album_id=? ORDER BY r.id DESC", (alb["id"],)).fetchall()
    chans = {c["code"]: c for c in term_info(conn)["channels"]}
    out = []
    for r in reqs:
        ch = chans.get(r["channel"], {})
        ok = (r["requester_id"] == me["id"] or me["is_president"] or (ch.get("reviewer") in me["codes"]) or me["is_supervisor"] or ch.get("reviewer") in me["codes"])
        if ok:
            out.append({**dict(r), "channel_name": ch.get("name", r["channel"]), "can_decide": r["state"] == "pending" and ch.get("reviewer") in me["codes"],
                        "can_download": r["state"] == "approved" and (r["requester_id"] == me["id"] or me["is_committee"] or me["is_supervisor"])})
    d["export_requests"] = out
    if alb["activity_id"]:
        a = conn.execute("SELECT title,status,start_at,location,participation_mode FROM activities WHERE id=?", (alb["activity_id"],)).fetchone()
        d["activity"] = dict(a) if a else None
    return d


@route("POST", r"/api/albums/(?P<id>\d+)/photos")
def api_photo_upload(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if me["kind"] != "student":
        raise ApiError(403, "FORBIDDEN", "督导不参与上传")
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not alb:
        raise ApiError(404, "NOT_FOUND", "相册不存在")
    if alb["status"] == "readonly":
        raise ApiError(409, "STATE", "相册已归档只读")
    lead = _activity_lead(conn, alb["activity_id"]) if alb["activity_id"] else None
    if not ("publicity" in me["codes"] or me["is_president"] or (lead and me["id"] == lead and alb["type"] == "activity")):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员、班长或该活动负责人可上传")
    if Image is None:
        raise ApiError(500, "NO_PIL", "服务器缺少 Pillow，无法处理图片")
    files = request_files(ctx)
    if files:
        blob = files[0]["data"]
        d = dict(request_form(ctx))
    else:
        d = ctx["json"]
        raw = d.get("data") or ""
        if "," in raw:
            raw = raw.split(",", 1)[1]
        try:
            blob = base64.b64decode(raw)
        except Exception:
            raise ApiError(422, "VALIDATION", "图片数据无法解析")
    if not blob:
        raise ApiError(422, "VALIDATION", "请选择要上传的图片")
    if len(blob) > 20 * 1024 * 1024:
        raise ApiError(413, "TOO_LARGE", "单张原图不能超过 20MB")
    try:
        im = Image.open(io.BytesIO(blob))
        im.load()
    except Exception:
        raise ApiError(422, "VALIDATION", "不支持的图片格式（支持 jpg / png / webp）")
    taken_at = d.get("taken_at")
    try:
        ex = im.getexif()
        if ex and ex.get(36867):
            taken_at = taken_at or str(ex.get(36867)).replace(":", "-", 2)[:19].replace(" ", "T")
    except Exception:
        pass
    uid = uuid.uuid4().hex[:12]
    ext = "jpg"
    orig_dir = os.path.join(UPLOAD_DIR, "orig")
    disp_dir = os.path.join(UPLOAD_DIR, "display")
    orig_rel = f"orig/{uid}.{ext}"
    disp_rel = f"display/{uid}.jpg"
    # 原图：按 EXIF 方向矫正但不保留元数据（设计：剥离 EXIF/定位）
    base = ImageOps.exif_transpose(im)
    if base.mode not in ("RGB", "L"):
        base = base.convert("RGB")
    base.save(os.path.join(UPLOAD_DIR, orig_rel), "JPEG", quality=92)
    disp = base.copy()
    disp.thumbnail((1600, 1600))
    disp.save(os.path.join(UPLOAD_DIR, disp_rel), "JPEG", quality=85)
    caption = (d.get("caption") or "").strip()[:60]
    tags = (d.get("tags") or "").strip()[:100]
    consent = d.get("consent") if d.get("consent") in ("已同意", "未同意", "未采集", "匿名不适用") else "未采集"
    sens = "restricted" if d.get("sensitivity") == "restricted" else "normal"
    cur = conn.execute(
        """INSERT INTO photos(album_id,activity_id,orig_path,display_path,width,height,file_name,taken_at,uploaded_by,
           uploaded_at,caption,segment,segment_order,scene_tags,consent_state,sensitivity,review_state,exif_cleaned,source)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (alb["id"], alb["activity_id"], orig_rel, disp_rel, base.width, base.height, uid + "." + ext, taken_at or iso(now()),
         me["id"], iso(now()), caption, (d.get("segment") or "").strip()[:30],
         int(d.get("segment_order") or 0), tags, consent, sens, "pending_review", 1, "upload"))
    audit(conn, ctx, "photo.upload", "photo", cur.lastrowid, f"相册 {alb['id']}")
    return {"id": cur.lastrowid, "review_state": "pending_review"}


@route("PATCH", r"/api/photos/(?P<id>\d+)")
def api_photo_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    pid = int(ctx["params"]["id"])
    p = conn.execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "照片不存在")
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (p["album_id"],)).fetchone()
    lead = _activity_lead(conn, alb["activity_id"]) if alb["activity_id"] else None
    can_edit = ("publicity" in me["codes"]) or me["is_president"] or p["uploaded_by"] == me["id"] or (lead and lead == me["id"])
    if not can_edit:
        raise ApiError(403, "FORBIDDEN", "仅上传者、宣传委员、活动负责人或班长可编辑")
    d = ctx["json"]
    fields = {}
    for k, lim in (("caption", 60), ("segment", 30), ("scene_tags", 100)):
        if k in d:
            fields[k] = (d.get(k) or "").strip()[:lim]
    if "consent_state" in d and d["consent_state"] in ("已同意", "未同意", "未采集", "匿名不适用"):
        fields["consent_state"] = d["consent_state"]
    if "sensitivity" in d and d["sensitivity"] in ("normal", "restricted"):
        fields["sensitivity"] = d["sensitivity"]
    if "segment_order" in d and str(d["segment_order"]).isdigit():
        fields["segment_order"] = int(d["segment_order"])
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    conn.execute(f"UPDATE photos SET {', '.join(k + '=?' for k in fields)} WHERE id=?", list(fields.values()) + [pid])
    audit(conn, ctx, "photo.update", "photo", pid, ",".join(fields.keys()))
    return {"ok": True}


@route("POST", r"/api/photos/(?P<id>\d+)/review")
def api_photo_review(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not ("publicity" in me["codes"] or me["is_president"]):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可审核照片")
    pid = int(ctx["params"]["id"])
    p = conn.execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "照片不存在")
    if p["review_state"] not in ("pending_review", "returned", "in_class"):
        raise ApiError(409, "STATE", "当前状态不可审核")
    d = ctx["json"]
    if d.get("approve"):
        conn.execute("UPDATE photos SET review_state='in_class', review_note=?, reviewed_by=?, reviewed_at=? WHERE id=?",
                     ((d.get("note") or "")[:200], me["id"], iso(now()), pid))
        audit(conn, ctx, "photo.review_approve", "photo", pid)
    else:
        if not (d.get("note") or "").strip():
            raise ApiError(422, "VALIDATION", "退回必须填写原因")
        conn.execute("UPDATE photos SET review_state='returned', review_note=?, reviewed_by=?, reviewed_at=? WHERE id=?",
                     (d["note"].strip()[:200], me["id"], iso(now()), pid))
        audit(conn, ctx, "photo.review_return", "photo", pid, d["note"][:80])
    return {"ok": True}


def _send_photo(conn, ctx, pid, kind):
    me = ctx["me"]
    p = conn.execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "照片不存在")
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (p["album_id"],)).fetchone()
    is_comm = me["is_committee"] or me["is_supervisor"]
    if kind == "raw":
        if not ("publicity" in me["codes"] or me["is_president"] or me["is_supervisor"]):
            raise ApiError(403, "FORBIDDEN", "仅宣传委员、班长或经审批的督导可下载原图")
        audit(conn, ctx, "photo.raw_download", "photo", pid)
        path = os.path.join(UPLOAD_DIR, p["orig_path"])
        ctype = "image/jpeg"
    else:
        vis = is_comm or (p["review_state"] == "in_class" and p["sensitivity"] != "restricted" and alb["status"] != "hidden")
        if not vis:
            raise ApiError(403, "FORBIDDEN", "照片未通过审核或不可见")
        path = os.path.join(UPLOAD_DIR, p["display_path"])
        ctype = "image/jpeg"
    if not os.path.exists(path):
        raise ApiError(404, "NOT_FOUND", "图片文件缺失")
    with open(path, "rb") as f:
        data = f.read()
    return Raw(data, ctype, {"Cache-Control": "private, max-age=300"})


@route("GET", r"/api/photos/(?P<id>\d+)/display")
def api_photo_display(ctx):
    require(ctx)
    return _send_photo(ctx["conn"], ctx, int(ctx["params"]["id"]), "display")


@route("GET", r"/api/photos/(?P<id>\d+)/raw")
def api_photo_raw(ctx):
    require(ctx)
    return _send_photo(ctx["conn"], ctx, int(ctx["params"]["id"]), "raw")


@route("POST", r"/api/photo-export-requests")
def api_export_request(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if me["kind"] != "student":
        raise ApiError(403, "FORBIDDEN", "仅班委可提交外发申请")
    d = ctx["json"]
    pid = int(d.get("photo_id") or 0)
    p = conn.execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "照片不存在")
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (p["album_id"],)).fetchone()
    lead = _activity_lead(conn, alb["activity_id"]) if alb["activity_id"] else None
    if not (("publicity" in me["codes"]) or (lead and lead == me["id"])):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或该活动负责人可提交外发")
    if p["review_state"] != "in_class":
        raise ApiError(409, "STATE", "照片尚未通过班内可见审核，不能外发")
    if p["sensitivity"] == "restricted":
        raise ApiError(409, "BLOCKED", "该照片标记为受限（如心理中心内部活动/私密场景），不可外发")
    if p["consent_state"] not in ("已同意", "匿名不适用"):
        raise ApiError(409, "BLOCKED", "入镜许可未确认（当前：%s），请先取得同意或仅选无正脸照片" % p["consent_state"])
    chans = {c["code"]: c for c in term_info(conn)["channels"]}
    ch = d.get("channel")
    if ch not in chans:
        raise ApiError(422, "VALIDATION", "请选择外发渠道")
    purpose = (d.get("purpose") or "").strip()
    if not purpose:
        raise ApiError(422, "VALIDATION", "请填写外发用途")
    no = next_no(conn, "EX", "photo_export_requests", "no")
    cur = conn.execute("INSERT INTO photo_export_requests(no,photo_id,channel,purpose,requester_id,reviewer_code,state,created_at) VALUES (?,?,?,?,?,?,?,?)",
                       (no, pid, ch, purpose[:200], me["id"], chans[ch]["reviewer"], "pending", iso(now())))
    audit(conn, ctx, "photo_export.request", "photo_export", cur.lastrowid, f"{ch}: {purpose[:60]}")
    return {"id": cur.lastrowid, "no": no, "state": "pending", "reviewer": chans[ch]["reviewer"]}


@route("POST", r"/api/photo-export-requests/(?P<id>\d+)/decide")
def api_export_decide(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    rid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM photo_export_requests WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "外发单不存在")
    if r["reviewer_code"] not in me["codes"]:
        raise ApiError(403, "FORBIDDEN", "当前渠道的审核人不是你")
    if r["state"] != "pending":
        raise ApiError(409, "STATE", "外发单已处理")
    d = ctx["json"]
    if not d.get("approve"):
        if not (d.get("note") or "").strip():
            raise ApiError(422, "VALIDATION", "驳回必须填写理由")
        conn.execute("UPDATE photo_export_requests SET state='rejected', review_note=?, decided_at=? WHERE id=?",
                     (d["note"].strip()[:200], iso(now()), rid))
        audit(conn, ctx, "photo_export.reject", "photo_export", rid, d["note"][:80])
        return {"state": "rejected"}
    p = conn.execute("SELECT * FROM photos WHERE id=?", (r["photo_id"],)).fetchone()
    wm_rel = None
    try:
        src = os.path.join(UPLOAD_DIR, p["display_path"])
        im = Image.open(src).convert("RGBA")
        w, h = im.size
        font = None
        for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
            if os.path.exists(fp):
                try:
                    font = ImageFont.truetype(fp, max(18, w // 32))
                    break
                except Exception:
                    pass
        overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        text = "2026级软件工程2班 · 班内留存"
        bbox = od.textbbox((0, 0), text, font=font) if font else (0, 0, 200, 30)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x, y = max(12, w - tw - 36), max(12, h - th - 36)
        od.rectangle([x - 12, y - 8, x + tw + 12, y + th + 8], fill=(20, 16, 40, 110))
        od.text((x, y), text, font=font, fill=(255, 255, 255, 220))
        out = Image.alpha_composite(im, overlay).convert("RGB")
        uid = uuid.uuid4().hex[:10]
        wm_rel = f"exports/watermarked_{r['no']}_{uid}.jpg"
        os.makedirs(EXPORT_DIR, exist_ok=True)
        out.save(os.path.join(BASE, "data", wm_rel), "JPEG", quality=88)
    except Exception:
        wm_rel = None
    conn.execute("UPDATE photo_export_requests SET state='approved', review_note=?, decided_at=?, watermarked_path=? WHERE id=?",
                 ((d.get("note") or "通过")[:200], iso(now()), wm_rel, rid))
    audit(conn, ctx, "photo_export.approve", "photo_export", rid, "已生成水印版")
    return {"state": "approved"}


@route("GET", r"/api/photo-export-requests/(?P<id>\d+)/download")
def api_export_download(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    rid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM photo_export_requests WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "外发单不存在")
    if r["state"] != "approved":
        raise ApiError(409, "STATE", "外发单未通过审核")
    if not (r["requester_id"] == me["id"] or me["is_committee"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "无权下载")
    if not r["watermarked_path"] or not os.path.exists(os.path.join(BASE, "data", r["watermarked_path"])):
        raise ApiError(404, "NOT_FOUND", "水印版文件不存在")
    audit(conn, ctx, "photo_export.download", "photo_export", rid)
    with open(os.path.join(BASE, "data", r["watermarked_path"]), "rb") as f:
        data = f.read()
    return Raw(data, "image/jpeg", {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(r['no'] + '_watermarked.jpg')}"})


# ------------------------------- 会议 --------------------------------------
@route("GET", r"/api/meetings")
def api_meetings(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    rows = conn.execute("SELECT * FROM meetings ORDER BY start_at DESC").fetchall()
    out = []
    for m in rows:
        if not (me["is_committee"] or me["is_supervisor"]) and m["status"] != "published":
            continue
        d = {k: m[k] for k in ("id", "no", "title", "type", "start_at", "end_at", "location", "host_name", "recorder_name", "reviewer_name", "status", "published_at")}
        d["decision_count"] = len(jload(m["decisions"], []))
        out.append(d)
    return {"meetings": out}


@route("GET", r"/api/meetings/(?P<id>\d+)")
def api_meeting_detail(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    m = conn.execute("SELECT * FROM meetings WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not m or (not (me["is_committee"] or me["is_supervisor"]) and m["status"] != "published"):
        raise ApiError(404, "NOT_FOUND", "会议不存在")
    d = dict(m)
    d["decisions"] = jload(m["decisions"], [])
    return d


# ------------------------------- 诉求 --------------------------------------
@route("GET", r"/api/appeals")
def api_appeals(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    view = ctx["query"].get("view", ["mine"])[0]
    rows = conn.execute("SELECT * FROM appeals ORDER BY id DESC").fetchall()
    out = []
    for a in rows:
        if view == "desk" and me["is_president"]:
            out.append(appeal_brief(a) | {"submitter_name": "匿名" if a["anonymous"] else conn.execute("SELECT name FROM members WHERE id=?", (a["submitter_id"],)).fetchone()["name"]})
        elif view == "handled" and a["handler_member_id"] == me["id"]:
            out.append(appeal_brief(a) | {"submitter_name": "匿名" if a["anonymous"] else conn.execute("SELECT name FROM members WHERE id=?", (a["submitter_id"],)).fetchone()["name"]})
        elif view == "mine" and a["submitter_id"] == me["id"]:
            out.append(appeal_brief(a) | {"submitter_name": me["name"]})
    return {"appeals": out, "handler": any(a["handler_member_id"] == me["id"] for a in rows)}


@route("POST", r"/api/appeals")
def api_appeal_create(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if me["kind"] != "student":
        raise ApiError(403, "FORBIDDEN", "仅同学可提交诉求")
    d = ctx["json"]
    cat = d.get("category") if d.get("category") in APPEAL_OWNER else "其他"
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    if not title or not content:
        raise ApiError(422, "VALIDATION", "请填写标题与内容")
    anon = bool(d.get("anonymous"))
    code = secrets.token_hex(3).upper()
    no = next_no(conn, "AP", "appeals", "no")
    cur = conn.execute(
        "INSERT INTO appeals(no,code,category,title,content,anonymous,contact,submitter_id,state,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (no, code, cat, title[:100], content[:2000], 1 if anon else 0,
         "" if anon else (d.get("contact") or "")[:100], None if anon else me["id"], "待受理", iso(now())))
    audit(conn, ctx, "appeal.create", "appeal", cur.lastrowid, "匿名" if anon else "实名")
    return {"id": cur.lastrowid, "no": no, "code": code, "anonymous": anon}


@route("GET", r"/api/appeals/by-code")
def api_appeal_by_code(ctx):
    code = (ctx["query"].get("code", [""])[0] or "").strip().upper()
    if not code:
        raise ApiError(422, "VALIDATION", "请输入回执码")
    conn = ctx["conn"]
    a = conn.execute("SELECT * FROM appeals WHERE code=?", (code,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "回执码不存在")
    d = {k: a[k] for k in ("id", "no", "code", "category", "title", "content", "anonymous", "state", "created_at", "accepted_at", "due_at", "first_reply_at", "closed_at", "satisfaction", "handler_code")}
    d["messages"] = [{"sender_type": m["sender_type"], "sender_name": "匿名同学" if (a["anonymous"] and m["sender_type"] == "提交人") else m["sender_name"], "content": m["content"], "created_at": m["created_at"]}
                     for m in conn.execute("SELECT * FROM appeal_messages WHERE appeal_id=? ORDER BY id", (a["id"],)).fetchall()]
    return {"appeal": d}


@route("POST", r"/api/appeals/by-code/messages")
def api_appeal_code_message(ctx):
    """匿名诉求：凭回执码追加留言（不依赖登录身份，也不落身份）。"""
    conn = ctx["conn"]
    d = ctx["json"]
    code = (d.get("code") or "").strip().upper()
    content = (d.get("content") or "").strip()
    a = conn.execute("SELECT * FROM appeals WHERE code=?", (code,)).fetchone() if code else None
    if not a or not a["anonymous"]:
        raise ApiError(404, "NOT_FOUND", "回执码不存在")
    if not content:
        raise ApiError(422, "VALIDATION", "请填写内容")
    if a["state"] == "已归档":
        raise ApiError(409, "STATE", "诉求已归档，不能再追加留言")
    conn.execute("INSERT INTO appeal_messages(appeal_id,sender_type,sender_id,sender_name,content,created_at) VALUES (?,?,?,?,?,?)",
                 (a["id"], "提交人", None, "匿名同学", content[:1000], iso(now())))
    audit(conn, None, "appeal.code_message", "appeal", a["id"], "回执码留言")
    return {"ok": True}


@route("POST", r"/api/appeals/by-code/close")
def api_appeal_code_close(ctx):
    """匿名诉求：凭回执码关闭并评价。"""
    conn = ctx["conn"]
    d = ctx["json"]
    code = (d.get("code") or "").strip().upper()
    a = conn.execute("SELECT * FROM appeals WHERE code=?", (code,)).fetchone() if code else None
    if not a or not a["anonymous"]:
        raise ApiError(404, "NOT_FOUND", "回执码不存在")
    if a["state"] not in ("已反馈", "已受理", "待受理"):
        raise ApiError(409, "STATE", "当前状态不可关闭")
    sat = d.get("satisfaction")
    if sat not in ("已解决", "部分解决", "未解决", "未评价"):
        sat = "未评价"
    conn.execute("UPDATE appeals SET state='已归档', closed_at=?, satisfaction=? WHERE id=?", (iso(now()), sat, a["id"]))
    audit(conn, None, "appeal.code_close", "appeal", a["id"], sat)
    return {"ok": True}


def _load_appeal(ctx, aid, need_manage=False):
    conn = ctx["conn"]
    me = ctx["me"]
    a = conn.execute("SELECT * FROM appeals WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "诉求不存在")
    is_owner = a["submitter_id"] == me["id"]
    is_handler = a["handler_member_id"] == me["id"]
    if not (is_owner or is_handler or me["is_president"] or me["is_supervisor"] or (not a["anonymous"] and False)):
        raise ApiError(404, "NOT_FOUND", "诉求不存在或无权查看")
    if need_manage and not (is_handler or me["is_president"]):
        raise ApiError(403, "FORBIDDEN", "仅办理人或班长可操作")
    return a


@route("GET", r"/api/appeals/(?P<id>\d+)")
def api_appeal_detail(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    a = _load_appeal(ctx, int(ctx["params"]["id"]))
    d = appeal_brief(a)
    d["contact"] = a["contact"]
    d["submitter_name"] = "匿名" if a["anonymous"] else (conn.execute("SELECT name FROM members WHERE id=?", (a["submitter_id"],)).fetchone() or {"name": ""})["name"]
    d["handler_name"] = ""
    if a["handler_member_id"]:
        hr = conn.execute("SELECT name FROM members WHERE id=?", (a["handler_member_id"],)).fetchone()
        d["handler_name"] = hr["name"] if hr else ""
    msgs = []
    for m in conn.execute("SELECT * FROM appeal_messages WHERE appeal_id=? ORDER BY id", (a["id"],)).fetchall():
        if a["anonymous"] and m["sender_type"] == "提交人":
            m = dict(m)
            m["sender_name"] = "匿名同学"
        msgs.append(dict(m))
    d["messages"] = msgs
    d["perms"] = {"can_accept": me["is_president"] and a["state"] == "待受理",
                  "can_reply": (a["handler_member_id"] == me["id"] or me["is_president"]) and a["state"] in ("已受理", "已反馈", "需补充"),
                  "can_msg": (a["submitter_id"] == me["id"] and a["state"] in ("待受理", "已受理", "已反馈", "需补充")),
                  "can_close": (a["submitter_id"] == me["id"] or me["is_president"]) and a["state"] in ("已反馈", "已受理"),
                  "can_assign": me["is_president"] and a["state"] in ("待受理", "已受理")}
    return d


@route("POST", r"/api/appeals/(?P<id>\d+)/accept")
def api_appeal_accept(ctx):
    require(ctx)
    require_president(ctx)
    conn = ctx["conn"]
    aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT * FROM appeals WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "诉求不存在")
    if a["state"] not in ("待受理", "已受理"):
        raise ApiError(409, "STATE", "当前状态不可受理")
    d = ctx["json"]
    code = d.get("handler_code") or APPEAL_OWNER.get(a["category"], "president")
    if code not in COMMITTEE:
        raise ApiError(422, "VALIDATION", "办理岗位不合法")
    mid = find_member_by_code(conn, code, "male" if code == "life" and a["category"] == "生活后勤" else None) or find_member_by_code(conn, code)
    t = now()
    conn.execute("UPDATE appeals SET state='已受理', handler_code=?, handler_member_id=?, accepted_at=COALESCE(accepted_at, ?), due_at=? WHERE id=?",
                 (code, mid, iso(t), iso(t + timedelta(days=7)), aid))
    conn.execute("INSERT INTO appeal_messages(appeal_id,sender_type,sender_id,sender_name,content,created_at) VALUES (?,?,?,?,?,?)",
                 (aid, "系统", None, "系统", f"班长已受理，分派给 {POSITIONS.get(code, code)} 办理。", iso(t)))
    audit(conn, ctx, "appeal.accept", "appeal", aid, code)
    return {"ok": True, "handler_code": code}


@route("POST", r"/api/appeals/(?P<id>\d+)/messages")
def api_appeal_message(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = _load_appeal(ctx, aid)
    content = (ctx["json"].get("content") or "").strip()
    if not content:
        raise ApiError(422, "VALIDATION", "请填写内容")
    if me["is_president"]:
        stype = "班长"
    elif a["handler_member_id"] == me["id"]:
        stype = "办理人"
    elif a["submitter_id"] == me["id"]:
        stype = "提交人"
    else:
        raise ApiError(403, "FORBIDDEN", "仅当事人、办理人或班长可发言")
    if a["state"] == "待受理" and stype == "提交人":
        conn.execute("INSERT INTO appeal_messages(appeal_id,sender_type,sender_id,sender_name,content,created_at) VALUES (?,?,?,?,?,?)",
                     (aid, stype, me["id"], "匿名同学" if a["anonymous"] and stype == "提交人" else me["name"], content[:1000], iso(now())))
        return {"ok": True}
    if stype in ("办理人", "班长") and a["state"] == "已受理":
        conn.execute("UPDATE appeals SET state='已反馈', first_reply_at=COALESCE(first_reply_at, ?) WHERE id=?", (iso(now()), aid))
    conn.execute("INSERT INTO appeal_messages(appeal_id,sender_type,sender_id,sender_name,content,created_at) VALUES (?,?,?,?,?,?)",
                 (aid, stype, me["id"], "匿名同学" if a["anonymous"] and stype == "提交人" else me["name"], content[:1000], iso(now())))
    audit(conn, ctx, "appeal.message", "appeal", aid, stype)
    return {"ok": True}


@route("POST", r"/api/appeals/(?P<id>\d+)/feedback")
def api_appeal_feedback(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = _load_appeal(ctx, aid, need_manage=True)
    content = (ctx["json"].get("content") or "").strip()
    if not content:
        raise ApiError(422, "VALIDATION", "请填写反馈内容")
    t = iso(now())
    conn.execute("INSERT INTO appeal_messages(appeal_id,sender_type,sender_id,sender_name,content,created_at) VALUES (?,?,?,?,?,?)",
                 (aid, "办理人" if a["handler_member_id"] == me["id"] else "班长", me["id"], me["name"], content[:1000], t))
    conn.execute("UPDATE appeals SET state='已反馈', first_reply_at=COALESCE(first_reply_at, ?) WHERE id=?", (t, aid))
    audit(conn, ctx, "appeal.feedback", "appeal", aid)
    return {"ok": True}


@route("POST", r"/api/appeals/(?P<id>\d+)/close")
def api_appeal_close(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    aid = int(ctx["params"]["id"])
    a = _load_appeal(ctx, aid)
    if not (a["submitter_id"] == me["id"] or me["is_president"]):
        raise ApiError(403, "FORBIDDEN", "仅提交人或班长可关闭")
    if a["state"] not in ("已反馈", "已受理", "待受理"):
        raise ApiError(409, "STATE", "当前状态不可关闭")
    sat = ctx["json"].get("satisfaction")
    if sat not in ("已解决", "部分解决", "未解决", "未评价"):
        sat = "未评价"
    conn.execute("UPDATE appeals SET state='已归档', closed_at=?, satisfaction=? WHERE id=?", (iso(now()), sat, aid))
    audit(conn, ctx, "appeal.close", "appeal", aid, sat)
    return {"ok": True}


# ------------------------------- 公示 --------------------------------------
@route("GET", r"/api/publicity")
def api_publicity(ctx):
    require(ctx)
    conn = ctx["conn"]
    rows = conn.execute("SELECT * FROM publicity ORDER BY publish_start DESC").fetchall()
    out = []
    for p in rows:
        d = {k: p[k] for k in ("id", "no", "type", "title", "publish_start", "publish_end", "state")}
        d["objection_count"] = conn.execute("SELECT COUNT(*) c FROM objections WHERE publicity_id=?", (p["id"],)).fetchone()["c"]
        out.append(d)
    return {"publicity": out}


@route("GET", r"/api/publicity/(?P<id>\d+)")
def api_publicity_detail(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    p = conn.execute("SELECT * FROM publicity WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "公示不存在")
    d = dict(p)
    d["objections"] = []
    if me["is_committee"] or me["is_supervisor"]:
        d["objections"] = [dict(o) for o in conn.execute("SELECT o.*, m.name submitter_name FROM objections o LEFT JOIN members m ON m.id=o.submitter_id WHERE o.publicity_id=?", (p["id"],)).fetchall()]
    else:
        d["objections"] = [dict(o) for o in conn.execute("SELECT * FROM objections WHERE publicity_id=? AND submitter_id=?", (p["id"], me["id"])).fetchall()]
    return d


@route("POST", r"/api/publicity/(?P<id>\d+)/objections")
def api_objection(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if me["kind"] != "student":
        raise ApiError(403, "FORBIDDEN", "仅同学可提异议")
    pid = int(ctx["params"]["id"])
    p = conn.execute("SELECT * FROM publicity WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "公示不存在")
    if p["state"] != "publicizing":
        raise ApiError(409, "STATE", "公示期已结束，不能提交异议")
    content = (ctx["json"].get("content") or "").strip()
    if not content:
        raise ApiError(422, "VALIDATION", "请填写异议内容")
    cur = conn.execute("INSERT INTO objections(publicity_id,submitter_id,content,state,created_at) VALUES (?,?,?,?,?)",
                       (pid, me["id"], content[:1000], "pending", iso(now())))
    audit(conn, ctx, "publicity.objection", "publicity", pid)
    return {"id": cur.lastrowid}


# ------------------------------- 管理 --------------------------------------
def admin_roster(conn):
    out_members = []
    for r in conn.execute("SELECT * FROM members WHERE kind='student' ORDER BY id").fetchall():
        mf = member_full(conn, r["id"])
        out_members.append({"id": r["id"], "name": r["name"], "student_no": r["student_no"] or "", "gender": r["gender"] or "",
                            "political_status": r["political_status"] or "", "note": r["note"] or "",
                            "assignments": mf["assignments"], "codes": mf["codes"], "post_label": mf["post_label"]})
    out_sup = []
    for r in conn.execute("SELECT * FROM members WHERE kind='supervisor' ORDER BY id").fetchall():
        mf = member_full(conn, r["id"])
        out_sup.append({"id": r["id"], "name": r["name"], "note": r["note"] or "", "assignments": mf["assignments"],
                        "codes": mf["codes"], "post_label": mf["post_label"]})
    positions = [{"code": c, "label": POSITIONS[c], "duty": ROLE_DUTY.get(c, ""), "boundary": ROLE_BOUNDARY.get(c, "")} for c in POSITIONS]
    return out_members, out_sup, positions


@route("GET", r"/api/admin")
def api_admin(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not (me["is_president"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅班长或督导可查看管理设置")
    ti = term_info(conn)
    logs = [dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 60").fetchall()]
    members, supervisors, positions = admin_roster(conn)
    counts = {
        "students": len(members),
        "named": len([m for m in members if m["name"] and not m["name"].startswith("待补")]),
        "pending_names": len([m for m in members if m["name"].startswith("待补")]),
        "committee": len([m for m in members if m["codes"]]),
        "supervisors": len(supervisors),
    }
    s = settings_dict(conn)
    tt_stats = {"entries": conn.execute("SELECT COUNT(*) c FROM timetable_entries").fetchone()["c"],
                "notes": conn.execute("SELECT COUNT(*) c FROM timetable_notes").fetchone()["c"]}
    return {"term": ti, "counts": counts, "audit": logs, "members": members, "supervisors": supervisors,
            "positions": positions, "can_edit": bool(me["is_president"]),
            "roster_source": s.get("roster_source", ""), "tt_stats": tt_stats,
            "password_hint": MEMBER_DEFAULT_PASSWORD_HINT}


@route("PUT", r"/api/admin/term")
def api_admin_term(ctx):
    require(ctx)
    require_president(ctx)
    conn = ctx["conn"]
    d = ctx["json"]
    fm = d.get("first_monday") or ""
    if fm:
        dt = parse_dt(fm + "T00:00:00" if len(fm) == 10 else fm)
        if not dt:
            raise ApiError(422, "VALIDATION", "日期格式应为 YYYY-MM-DD")
        fm = dt.strftime("%Y-%m-%d")
    tw = str(d.get("total_weeks") or "").strip()
    if tw and not tw.isdigit():
        raise ApiError(422, "VALIDATION", "总周数应为数字")
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('first_monday',?)", (fm,))
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES ('total_weeks',?)", (tw,))
    audit(conn, ctx, "admin.term", "settings", "", f"first_monday={fm}; total_weeks={tw}")
    return {"ok": True}


@route("POST", r"/api/admin/members")
def api_admin_member_create(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; d = ctx["json"]
    kind = d.get("kind") if d.get("kind") in ("student", "supervisor") else "student"
    name = str(d.get("name") or "").strip()[:40]
    if not name:
        raise ApiError(422, "VALIDATION", "请填写姓名")
    note = str(d.get("note") or "").strip()[:200]
    if kind == "supervisor":
        role_code = d.get("role_code") or d.get("code")
        if role_code not in SUPERVISORS:
            raise ApiError(422, "VALIDATION", "督导角色不合法")
        mid, pwd = create_member(conn, name, "", "", "", "supervisor", note or SUPERVISORS[role_code], iso(now()))
        conn.execute("INSERT INTO assignments(member_id,code,seat,started_at) VALUES (?,?,?,?)", (mid, role_code, None, iso(now())))
        audit(conn, ctx, "admin.member_create", "member", mid, "督导：" + name)
        return {"id": mid, "initial_password": pwd}
    student_no = str(d.get("student_no") or "").strip()[:30]
    if student_no and conn.execute("SELECT 1 FROM members WHERE student_no=?", (student_no,)).fetchone():
        raise ApiError(409, "DUPLICATE", "学号已存在")
    gender = d.get("gender") if d.get("gender") in ("男", "女") else ""
    pol = str(d.get("political_status") or "团员").strip()[:20] or "团员"
    mid, pwd = create_member(conn, name, student_no, gender, pol, "student", note, iso(now()))
    audit(conn, ctx, "admin.member_create", "member", mid, name)
    return {"id": mid, "initial_password": pwd}


@route("PATCH", r"/api/admin/members/(?P<id>\d+)")
def api_admin_member_update(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; d = ctx["json"]
    mid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM members WHERE id=?", (mid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "成员不存在")
    fields = {}
    if "name" in d:
        name = str(d.get("name") or "").strip()[:40]
        if not name:
            raise ApiError(422, "VALIDATION", "姓名不能为空")
        fields["name"] = name
    if "student_no" in d and r["kind"] == "student":
        no = str(d.get("student_no") or "").strip()[:30]
        if no and conn.execute("SELECT 1 FROM members WHERE student_no=? AND id<>?", (no, mid)).fetchone():
            raise ApiError(409, "DUPLICATE", "学号已存在")
        fields["student_no"] = no
    if "gender" in d and r["kind"] == "student":
        fields["gender"] = d.get("gender") if d.get("gender") in ("男", "女") else ""
    if "political_status" in d and r["kind"] == "student":
        fields["political_status"] = str(d.get("political_status") or "").strip()[:20]
    if "note" in d:
        fields["note"] = str(d.get("note") or "").strip()[:200]
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    conn.execute("UPDATE members SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [mid])
    audit(conn, ctx, "admin.member_update", "member", mid, ",".join(fields.keys()))
    return {"ok": True}


@route("DELETE", r"/api/admin/members/(?P<id>\d+)")
def api_admin_member_delete(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; mid = int(ctx["params"]["id"]); me = ctx["me"]
    if mid == me["id"]:
        raise ApiError(409, "STATE", "不能删除当前登录的自己")
    r = conn.execute("SELECT * FROM members WHERE id=?", (mid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "成员不存在")
    active = conn.execute("SELECT COUNT(*) c FROM assignments WHERE member_id=? AND ended_at IS NULL", (mid,)).fetchone()["c"]
    if active:
        raise ApiError(409, "STATE", "该成员仍在岗（班委或督导角色），请先在角色管理中免去岗位")
    conn.execute("DELETE FROM notice_receipts WHERE member_id=?", (mid,))
    conn.execute("UPDATE notice_receipts SET confirm_by=NULL WHERE confirm_by=?", (mid,))
    conn.execute("DELETE FROM todos WHERE assignee_member_id=?", (mid,))
    conn.execute("DELETE FROM activity_participants WHERE member_id=?", (mid,))
    conn.execute("DELETE FROM assignments WHERE member_id=?", (mid,))
    conn.execute("UPDATE documents SET uploaded_by=NULL WHERE uploaded_by=?", (mid,))
    conn.execute("UPDATE links SET created_by=NULL WHERE created_by=?", (mid,))
    conn.execute("UPDATE photos SET uploaded_by=NULL WHERE uploaded_by=?", (mid,))
    conn.execute("DELETE FROM members WHERE id=?", (mid,))
    audit(conn, ctx, "admin.member_delete", "member", mid, r["name"])
    return {"ok": True}


@route("POST", r"/api/admin/members/(?P<id>\d+)/reset-password")
def api_admin_member_reset_password(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; mid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM members WHERE id=?", (mid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "成员不存在")
    pwd = initial_password(r["student_no"], r["kind"])
    set_member_password(conn, mid, pwd)
    audit(conn, ctx, "admin.password_reset", "member", mid, r["name"])
    return {"ok": True, "initial_password": pwd}


@route("POST", r"/api/admin/assignments")
def api_admin_assignment_create(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; d = ctx["json"]
    try:
        mid = int(d.get("member_id"))
    except Exception:
        raise ApiError(422, "VALIDATION", "请选择成员")
    code = d.get("code")
    if code not in COMMITTEE:
        raise ApiError(422, "VALIDATION", "岗位不合法")
    m = conn.execute("SELECT * FROM members WHERE id=? AND kind='student'", (mid,)).fetchone()
    if not m:
        raise ApiError(404, "NOT_FOUND", "成员不存在（仅学生可担任班委）")
    if conn.execute("SELECT 1 FROM assignments WHERE member_id=? AND code=? AND ended_at IS NULL", (mid, code)).fetchone():
        raise ApiError(409, "DUPLICATE", "该成员已担任此岗位")
    seat = None
    if code == "life":
        seat = d.get("seat") if d.get("seat") in ("male", "female") else None
        if not seat:
            seat = "male" if m["gender"] == "男" else ("female" if m["gender"] == "女" else None)
        if not seat:
            raise ApiError(422, "VALIDATION", "生活委员须指定性别席位（男 / 女）")
        other = conn.execute("SELECT member_id FROM assignments WHERE code='life' AND seat=? AND ended_at IS NULL", (seat,)).fetchone()
        if other:
            raise ApiError(409, "STATE", "该性别生活委员席位已有在岗成员，请先免去原岗位")
    else:
        other = conn.execute("SELECT member_id FROM assignments WHERE code=? AND ended_at IS NULL", (code,)).fetchone()
        if other:
            raise ApiError(409, "STATE", "该岗位已有在岗成员，请先免去原岗位")
    cur = conn.execute("INSERT INTO assignments(member_id,code,seat,started_at) VALUES (?,?,?,?)", (mid, code, seat, iso(now())))
    audit(conn, ctx, "admin.assignment_create", "assignment", cur.lastrowid, f"{POSITIONS[code]} -> {m['name']}")
    return {"id": cur.lastrowid}


@route("DELETE", r"/api/admin/assignments/(?P<id>\d+)")
def api_admin_assignment_delete(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; aid = int(ctx["params"]["id"])
    a = conn.execute("SELECT a.*, m.name FROM assignments a JOIN members m ON m.id=a.member_id WHERE a.id=?", (aid,)).fetchone()
    if not a:
        raise ApiError(404, "NOT_FOUND", "岗位记录不存在")
    if a["ended_at"]:
        return {"ok": True}
    if a["code"] == "president":
        cnt = conn.execute("SELECT COUNT(*) c FROM assignments WHERE code='president' AND ended_at IS NULL AND id<>?", (aid,)).fetchone()["c"]
        if cnt == 0:
            raise ApiError(409, "STATE", "班级至少保留一名班长")
    conn.execute("UPDATE assignments SET ended_at=? WHERE id=?", (iso(now()), aid))
    audit(conn, ctx, "admin.assignment_delete", "assignment", aid, f"{POSITIONS.get(a['code'], a['code'])} 免去 {a['name']}")
    return {"ok": True}


@route("PUT", r"/api/admin/profile")
def api_admin_profile(ctx):
    require(ctx); require_president(ctx)
    conn = ctx["conn"]; d = ctx["json"]
    for key, label, limit in (("class_name", "班级名称", 60), ("college", "学院", 60), ("campus", "校区", 30), ("term_name", "学期", 60)):
        if key in d:
            val = str(d.get(key) or "").strip()[:limit]
            if key == "class_name" and not val:
                raise ApiError(422, "VALIDATION", "班级名称不能为空")
            conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)", (key, val))
    audit(conn, ctx, "admin.profile", "settings", "", "更新班级信息")
    return {"ok": True}


# ============================================================================
# 扩展模块：教务课表 / 班级日程 / 对接平台 / QQ 群相册 / 学校 OA / 岗位工作台
# ============================================================================
MODE_LABEL = {"manual": "手工导入", "manifest": "本地清单", "http_api": "HTTP 中转接口"}
INT_ORDER = ["qq_group_album", "zhihui_tuandjian", "pu_pocket", "hhu_oa"]
INT_MODES = {
    "qq_group_album": ["manual", "manifest", "http_api"],
    "zhihui_tuandjian": ["manual", "http_api"],
    "pu_pocket": ["manual", "http_api"],
    "hhu_oa": ["manual", "http_api"],
}
INT_CONFIG_KEYS = {
    "qq_group_album": ["group_name", "group_id", "source_dir", "endpoint", "token"],
    "zhihui_tuandjian": ["endpoint", "token", "org", "branch", "source_dir"],
    "pu_pocket": ["endpoint", "token", "school", "class_name", "source_dir"],
    "hhu_oa": ["endpoint", "token", "cookie", "source_dir", "note"],
}


def short_err(e):
    try:
        if isinstance(e, HTTPError):
            return "HTTP %s" % e.code
        if isinstance(e, URLError):
            return str(e.reason)[:100]
    except Exception:
        pass
    return str(e)[:100]


def safe_under(base, target):
    base = os.path.normcase(os.path.abspath(base))
    t = os.path.normcase(os.path.abspath(target))
    return t == base or t.startswith(base + os.sep)


def http_get_bytes(url, token=None, cookie=None, timeout=8, max_bytes=4 * 1024 * 1024):
    if not re.match(r"^https?://", url or "", re.I):
        raise ValueError("接口地址需为 http:// 或 https:// 开头")
    headers = {"User-Agent": "ClassTrace-Local/1.0", "Accept": "application/json, */*;q=0.8"}
    if token:
        headers["Authorization"] = "Bearer " + str(token)
    if cookie:
        headers["Cookie"] = str(cookie)
    req = UrlRequest(url, headers=headers)
    with urlopen_req(req, timeout=timeout) as r:
        data = r.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("返回内容过大（超过 %d 字节）" % max_bytes)
        return r.status, (r.headers.get("Content-Type") or ""), data


# ------------------------------- 课表解析 ----------------------------------
def parse_weeks(text):
    out = []
    for part in re.split(r"[,，、;；\s]+", text or ""):
        part = part.strip().rstrip("周")
        m = re.match(r"^(\d+)\s*[-~－—]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 1 <= a <= b <= 40:
                out.extend(range(a, b + 1))
        elif part.isdigit():
            v = int(part)
            if 1 <= v <= 40:
                out.append(v)
    return sorted(set(out))


def tidy_location(s):
    s = re.sub(r"\s+", " ", (s or "")).strip()
    m = re.match(r"^([\u4e00-\u9fa5]{2,7})\1(.*)$", s)
    if m:
        rest = m.group(2).strip()
        return m.group(1) + ((" " + rest) if rest and re.match(r"[A-Za-z0-9]", rest) else rest)
    m2 = re.match(r"^([\u4e00-\u9fa5]{2,5}[A-Z]区)([\u4e00-\u9fa5]{2,5})([A-Za-z0-9].*)$", s)
    if m2 and (m2.group(2) in m2.group(1) or m2.group(2)[:2] in m2.group(1)):
        return m2.group(1) + " " + m2.group(3)
    return s


def parse_timetable_xls(path):
    """解析教务系统「学生个人课表」.xls（合并展示的矩阵表格式）。"""
    import xlrd
    wb = xlrd.open_workbook(path)
    sh = wb.sheet_by_index(0)

    def cell(r, c):
        if r < 0 or r >= sh.nrows or c < 0 or c >= sh.ncols:
            return ""
        return str(sh.cell_value(r, c)).replace("\r", "").strip()

    head = cell(0, 0)
    m = re.search(r"河海大学\s+(.+?)\s*学生个人课表", head)
    owner_name = m.group(1).strip() if m else ""
    row1 = cell(1, 0)
    tm = re.search(r"学年学期[：:]\s*([0-9]{4}-[0-9]{4}-[0-9])", row1)
    term = tm.group(1) if tm else ""
    pm = re.search(r"打印日期[：:]\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", row1)
    printed_at = pm.group(1) if pm else ""

    header_row, day_cols = None, {}
    for r in range(min(sh.nrows, 8)):
        row_vals = [cell(r, c) for c in range(sh.ncols)]
        if any(v == "星期一" or v.startswith("星期一") for v in row_vals):
            header_row = r
            for c, v in enumerate(row_vals):
                for i, d in enumerate(TT_DAYS):
                    if v.startswith(d) or v.startswith(["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][i]):
                        day_cols[c] = i + 1
            break
    if header_row is None:
        raise ValueError("未找到「星期一…星期日」表头，可能不是有效的课表文件")
    if not day_cols:
        day_cols = {c: c for c in range(1, 8)}

    entries, notes = [], []
    for r in range(header_row + 1, sh.nrows):
        label = cell(r, 0)
        remark = next((cell(r, c) for c in range(sh.ncols) if "备注" in cell(r, c)), "")
        if remark:
            body = remark.split("备注", 1)[1].lstrip("：: ")
            for seg in re.split(r"[;；]", body):
                seg = seg.strip()
                if not seg:
                    continue
                nm = re.match(r"^(.+?)\s+([^\s]+)\s+([\d,\-]+周)$", seg)
                if nm:
                    notes.append({"course": nm.group(1).strip(), "teacher": nm.group(2).strip(), "weeks_text": nm.group(3).strip(), "raw": seg})
                else:
                    notes.append({"course": seg[:80], "teacher": "", "weeks_text": "", "raw": seg})
            continue
        if not label:
            continue
        slot_def = next((sl for sl in TT_SLOTS if label.startswith(sl["label"])), None)
        if not slot_def:
            continue
        for c, day in day_cols.items():
            val = cell(r, c)
            if not val:
                continue
            for block in re.split(r"\n\s*\n", val):
                lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
                if not lines:
                    continue
                wi = next((i for i, ln in enumerate(lines) if "([周])" in ln or "[周]" in ln), None)
                if wi is None:
                    continue
                wline = lines[wi]
                weeks_raw = re.split(r"\(\[周\]\)|\[周\]", wline)[0].strip()
                weeks = parse_weeks(weeks_raw)
                if not weeks:
                    continue
                pr = re.search(r"\[([^\]]+节)\]", wline)
                periods = pr.group(1) if pr else ""
                teacher = lines[wi - 1] if wi >= 1 else ""
                course = " ".join(lines[:wi - 1]).strip() if wi >= 2 else lines[0]
                course = re.sub(r"\s+", " ", course).strip()
                location = tidy_location(" ".join(lines[wi + 1:]))
                entries.append({
                    "day": day, "slot": slot_def["slot"], "slot_label": slot_def["label"],
                    "start_time": slot_def["start"], "end_time": slot_def["end"], "course": course,
                    "teacher": teacher, "weeks_raw": weeks_raw, "weeks": weeks, "periods": periods, "location": location,
                })
    if not entries:
        raise ValueError("未解析到任何课程条目")
    return {"owner_name": owner_name, "term": term, "printed_at": printed_at, "entries": entries, "notes": notes}


def _rel_source(path):
    if not path or not os.path.exists(path):
        return path or ""
    try:
        return os.path.relpath(os.path.abspath(path), BASE).replace("\\", "/")
    except Exception:
        return os.path.abspath(path).replace("\\", "/")


def insert_timetable(conn, data, student_no, source_file, t):
    owner = conn.execute("SELECT id FROM members WHERE student_no=?", (student_no,)).fetchone()
    owner_id = owner["id"] if owner else None
    conn.execute("DELETE FROM timetable_entries")
    conn.execute("DELETE FROM timetable_notes")
    src = "xls:" + os.path.basename(source_file or "")
    for e in data["entries"]:
        conn.execute(
            """INSERT INTO timetable_entries(term,owner_member_id,student_no,day,slot,slot_label,start_time,end_time,
               course,teacher,weeks_raw,weeks_json,periods,location,source,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (data.get("term") or "", owner_id, student_no, e["day"], e["slot"], e["slot_label"], e["start_time"], e["end_time"],
             e["course"], e["teacher"], e["weeks_raw"], jdump(e["weeks"]), e["periods"], e["location"], src, t))
    for n in data["notes"]:
        conn.execute("INSERT INTO timetable_notes(term,course,teacher,weeks_text,raw,created_at) VALUES (?,?,?,?,?,?)",
                     (data.get("term") or "", n["course"], n["teacher"], n["weeks_text"], n["raw"], t))
    vals = {"timetable_owner_no": student_no, "timetable_owner_name": data.get("owner_name") or "",
            "timetable_term_code": data.get("term") or "", "timetable_printed_at": data.get("printed_at") or "",
            "timetable_imported_at": t, "timetable_source_file": _rel_source(source_file)}
    for k, v in vals.items():
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)", (k, v))
    return {"entries": len(data["entries"]), "notes": len(data["notes"])}


def seed_timetable(conn, t, today):
    path = os.path.join(IMPORTS_DIR, "timetable_2688020226.xls")
    if not os.path.isfile(path):
        return
    try:
        data = parse_timetable_xls(path)
        insert_timetable(conn, data, "2688020226", path, t)
    except Exception as e:
        sys.stderr.write("[seed_timetable] %s\n" % e)


def tt_row_json(r):
    return {"id": r["id"], "day": r["day"], "slot": r["slot"], "slot_label": r["slot_label"],
            "start_time": r["start_time"], "end_time": r["end_time"], "course": r["course"], "teacher": r["teacher"],
            "weeks_raw": r["weeks_raw"], "weeks": jload(r["weeks_json"], []), "periods": r["periods"],
            "location": r["location"]}


def max_week_number(conn):
    s = settings_dict(conn)
    tw = int(s["total_weeks"]) if str(s.get("total_weeks") or "").isdigit() else 20
    mx = 0
    for r in conn.execute("SELECT weeks_json FROM timetable_entries").fetchall():
        w = jload(r["weeks_json"], [])
        if w:
            mx = max(mx, max(w))
    return max(tw, mx, 1)


def week_monday(conn, week):
    s = settings_dict(conn)
    fm = parse_dt(s.get("first_monday") or "")
    if not fm:
        return None
    return fm.date() + timedelta(days=(week - 1) * 7)


def timetable_today_entries(conn, ti):
    """当前教学周、今天（周几）的课程。"""
    if not ti.get("week"):
        return []
    today = now().isoweekday()
    rows = conn.execute("SELECT * FROM timetable_entries WHERE day=? ORDER BY slot, id", (today,)).fetchall()
    return [tt_row_json(r) for r in rows if ti["week"] in jload(r["weeks_json"], [])]


@route("GET", r"/api/timetable")
def api_timetable(ctx):
    require(ctx)
    conn = ctx["conn"]
    s = settings_dict(conn)
    rows = conn.execute("SELECT * FROM timetable_entries ORDER BY day, slot, id").fetchall()
    ti = term_info(conn)
    total = max_week_number(conn)
    cw = ti["week"] or 1
    wp = ctx["query"].get("week", [str(cw)])[0]
    week = max(1, min(total, int(wp))) if str(wp).isdigit() else min(total, cw)
    entries = [tt_row_json(r) for r in rows if week in jload(r["weeks_json"], [])]
    notes = [dict(r) for r in conn.execute("SELECT * FROM timetable_notes ORDER BY id").fetchall()]
    me = ctx["me"]
    can_import = bool(me["is_president"] or "academic" in me["codes"])
    today = now().isoweekday()
    today_entries = [e for e in entries if e["day"] == today]
    return {
        "term": s.get("term_name", ""),
        "first_monday": s.get("first_monday", ""), "total_weeks": total, "current_week": ti["week"], "week": week,
        "week_label": "第 %d 教学周" % week + ("（本周）" if ti["week"] == week else ""),
        "days": TT_DAYS, "slots": TT_SLOTS, "entries": entries, "notes": notes,
        "today": {"weekday": today, "label": TT_DAYS[today - 1], "entries": today_entries, "is_current_week": week == ti["week"]},
        "stats": {"week_courses": len(entries), "today_courses": len(today_entries), "total_entries": len(rows)},
        "perms": {"can_import": can_import},
    }


@route("POST", r"/api/timetable/import")
def api_timetable_import(ctx):
    require(ctx)
    me = ctx["me"]
    conn = ctx["conn"]
    if not (me["is_president"] or "academic" in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅学习委员或班长可导入课表")
    d = ctx["json"]
    raw = d.get("data") or ""
    if "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        blob = base64.b64decode(raw)
    except Exception:
        raise ApiError(422, "VALIDATION", "文件数据无法解析，请重新选择 .xls 课表文件")
    if not blob:
        raise ApiError(422, "VALIDATION", "文件内容为空")
    if len(blob) > 5 * 1024 * 1024:
        raise ApiError(413, "TOO_LARGE", "课表文件不能超过 5MB")
    if not blob.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise ApiError(422, "VALIDATION", "仅支持 .xls 课表文件（旧版 Excel 二进制格式），不支持 xlsx/csv")
    student_no = str(d.get("student_no") or "").strip() or str(settings_dict(conn).get("timetable_owner_no") or "2688020226")
    if not conn.execute("SELECT 1 FROM members WHERE student_no=? AND kind='student'", (student_no,)).fetchone():
        raise ApiError(422, "VALIDATION", "课表所属学号不在班级名单内：%s" % student_no)
    tmp_dir = os.path.join(IMPORTS_DIR, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp = os.path.join(tmp_dir, "upload_%s.xls" % uuid.uuid4().hex[:8])
    with open(tmp, "wb") as f:
        f.write(blob)
    try:
        data = parse_timetable_xls(tmp)
    except Exception as e:
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise ApiError(422, "VALIDATION", "课表解析失败：%s" % str(e)[:80])
    dest = os.path.join(IMPORTS_DIR, "timetable_%s.xls" % student_no)
    try:
        os.replace(tmp, dest)
    except Exception:
        dest = tmp
    n = insert_timetable(conn, data, student_no, dest, iso(now()))
    audit(conn, ctx, "timetable.import", "timetable", student_no, "%d 门次 / %d 条备注" % (n["entries"], n["notes"]))
    return {"ok": True, "entries": n["entries"], "notes": n["notes"]}


@route("GET", r"/api/schedule")
def api_schedule(ctx):
    require(ctx)
    conn = ctx["conn"]
    ti = term_info(conn)
    total = max_week_number(conn)
    cw = ti["week"] or 1
    wp = ctx["query"].get("week", [str(cw)])[0]
    week = max(1, min(total, int(wp))) if str(wp).isdigit() else min(total, cw)
    mon = week_monday(conn, week)
    days = []
    counts = {"课程": 0, "通知": 0, "活动": 0, "会议": 0, "公示": 0}
    if mon:
        sun = mon + timedelta(days=6)
        by_day = {}
        for i in range(7):
            d = mon + timedelta(days=i)
            by_day[d.isoformat()] = {"date": d.isoformat(), "weekday": TT_DAYS[i], "is_today": d == now().date(), "items": []}

        def add(date_iso, kind, time_txt, title, sub, link, pill="", pill_cls=""):
            box = by_day.get(date_iso)
            if not box:
                return
            box["items"].append({"kind": kind, "time": time_txt, "title": title, "sub": sub, "link": link, "pill": pill, "pill_cls": pill_cls})

        for r in conn.execute("SELECT * FROM timetable_entries ORDER BY day, slot, id").fetchall():
            if week not in jload(r["weeks_json"], []):
                continue
            dt = mon + timedelta(days=r["day"] - 1)
            sub = " · ".join(x for x in [r["teacher"], r["location"], r["periods"]] if x)
            add(dt.isoformat(), "课程", r["start_time"], r["course"], sub, "#/timetable?week=%d" % week, r["periods"] or r["slot_label"], "")
            counts["课程"] += 1

        for n in conn.execute("SELECT * FROM notices WHERE status IN ('published','closed')").fetchall():
            due = parse_dt(n["due_at"])
            if not due or not (mon <= due.date() <= sun) or not can_view_notice(ctx, n):
                continue
            overdue = now() > due
            add(due.date().isoformat(), "通知", due.strftime("%H:%M"), n["title"],
                "%s · 归口 %s %s" % (n["category"], POSITIONS.get(n["owner_code"], n["owner_code"]), ""), "#/notice/%d" % n["id"],
                "已截止" if overdue else "截止", "danger" if overdue else "warn")
            counts["通知"] += 1

        for a in conn.execute("SELECT * FROM activities WHERE status IN ('published','ongoing','wrapup')").fetchall():
            st = parse_dt(a["start_at"])
            if not st or not (mon <= st.date() <= sun):
                continue
            add(st.date().isoformat(), "活动", st.strftime("%H:%M"), a["title"], " · ".join(x for x in [a["type"], a["location"] or ""] if x),
                "#/activity/%d" % a["id"], ACT_STATUS.get(a["status"], a["status"]), "ok")
            counts["活动"] += 1

        for m in conn.execute("SELECT * FROM meetings WHERE status='published'").fetchall():
            st = parse_dt(m["start_at"])
            if not st or not (mon <= st.date() <= sun):
                continue
            add(st.date().isoformat(), "会议", st.strftime("%H:%M"), m["title"], " · ".join(x for x in [m["type"], m["location"] or ""] if x),
                "#/meeting/%d" % m["id"], m["type"], "info")
            counts["会议"] += 1

        for p in conn.execute("SELECT * FROM publicity WHERE state IN ('publicizing','archived')").fetchall():
            ed = parse_dt(p["publish_end"] or "")
            if not ed or not (mon <= ed.date() <= sun):
                continue
            add(ed.date().isoformat(), "公示", "全天", p["title"], "%s · 公示截止" % p["type"], "#/publicity/%d" % p["id"],
                "公示中" if p["state"] == "publicizing" else "已归档", "warn" if p["state"] == "publicizing" else "muted")
            counts["公示"] += 1

        order = {"课程": 0, "通知": 1, "活动": 2, "会议": 3, "公示": 4}
        for box in by_day.values():
            box["items"].sort(key=lambda x: (x["time"] or "99:99", order.get(x["kind"], 9)))
            days.append(box)
        label = "第 %d 教学周 · %s 至 %s" % (week, mon.strftime("%m-%d"), sun.strftime("%m-%d"))
        rng = {"start": mon.isoformat(), "end": sun.isoformat()}
    else:
        label, rng = "教学周未设置", None
    return {"week": week, "total_weeks": total, "current_week": ti["week"], "label": label, "range": rng,
            "days": days, "counts": counts, "configured": bool(mon)}


# ------------------------------- 对接平台 ----------------------------------
def seed_integrations(conn, t):
    defs = [
        ("qq_group_album", "QQ 群相册 · 26级软工2班通知群", "照片来源", "https://qzone.qq.com/", "publicity", "manual", "待同步",
         "QQ 群相册无公开读取接口：可在群相册页直接上传照片到待导入区，或把导出图片 / manifest.json 放入 data/imports/qq_album 目录扫描；也可配置 HTTP 中转接口。",
         {"group_name": "26级软工2班通知群", "group_id": "", "source_dir": "data/imports/qq_album", "endpoint": "", "token": ""}),
        ("zhihui_tuandjian", "智慧团建", "团务系统", "https://zhtj.youth.cn/zhtj/", "secretary", "manual", "待同步",
         "智慧团建需团员账号登录：可在团务工作台直接登记团务记录，或导入 data/imports/zhihui/league_records.json；也可配置 HTTP 中转接口。",
         {"endpoint": "", "token": "", "org": "河海大学计算机与软件学院", "branch": "2026级软件工程2班团支部", "source_dir": "data/imports/zhihui"}),
        ("pu_pocket", "PU 口袋校园", "第二课堂", "https://www.pocketuni.net/", "organizer", "manual", "待同步",
         "PU 口袋校园需登录且无公开接口：可在组织委员工作台直接登记申报记录，或导入 data/imports/pu/pu_records.json；也可配置 HTTP 中转接口。",
         {"endpoint": "", "token": "", "school": "河海大学", "class_name": "2026级软件工程2班", "source_dir": "data/imports/pu"}),
        ("hhu_oa", "学校 OA · 网上办事服务大厅", "通知来源", "https://mynew.hhu.edu.cn/#/students", "president", "manual", "待同步",
         "学校 OA 需统一身份认证：可在 OA 收件箱粘贴 / 导入 JSON，或导入 data/imports/oa/notices.json；也可配置 HTTP 中转接口。",
         {"endpoint": "", "token": "", "cookie": "", "source_dir": "data/imports/oa", "note": "OA 页面入口：https://mynew.hhu.edu.cn/#/students"}),
    ]
    for code, name, cat, url, owner, mode, status, msg, cfg in defs:
        conn.execute(
            """INSERT OR IGNORE INTO integrations(code,name,category,target_url,mode,enabled,config,status,owner_code,last_message,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code, name, cat, url, mode, 1, jdump(cfg), status, owner, msg, t, t))


def get_integration_row(conn, code):
    return conn.execute("SELECT * FROM integrations WHERE code=?", (code,)).fetchone()


def integration_can_manage(me, row):
    return bool(me["is_president"] or (row and row["owner_code"] in me["codes"]))


def integration_can_sync(me, row):
    if integration_can_manage(me, row):
        return True
    if row and row["code"] == "hhu_oa" and me["is_committee"]:
        return True
    return False


def integration_to_json(row, me):
    cfg = jload(row["config"], {})
    pub = {k: v for k, v in cfg.items() if k not in SECRET_KEYS}
    secrets = {k: bool(str(cfg.get(k) or "").strip()) for k in SECRET_KEYS}
    owner = row["owner_code"]
    return {"code": row["code"], "name": row["name"], "category": row["category"], "target_url": row["target_url"],
            "mode": row["mode"], "mode_label": MODE_LABEL.get(row["mode"], row["mode"]), "enabled": bool(row["enabled"]),
            "status": row["status"], "owner_code": owner, "owner_name": POSITIONS.get(owner, SUPERVISORS.get(owner, owner)),
            "last_sync_at": row["last_sync_at"], "last_message": row["last_message"], "config": pub, "secrets": secrets,
            "can_manage": bool(integration_can_manage(me, row)), "can_sync": bool(integration_can_sync(me, row)),
            "modes": INT_MODES.get(row["code"], []), "updated_at": row["updated_at"]}


def log_integration_run(conn, ctx, code, action, status, message, detail=""):
    me = ctx.get("me") if ctx else None
    conn.execute("INSERT INTO integration_runs(code,action,status,message,requested_by,requested_by_name,created_at,detail) VALUES (?,?,?,?,?,?,?,?)",
                 (code, action, status, str(message or "")[:500], me["id"] if me else None, me["name"] if me else "系统", iso(now()), str(detail or "")[:1500]))


def resolve_data_dir(rel, default_rel):
    rel = str(rel or default_rel).strip() or default_rel
    p = rel if os.path.isabs(rel) else os.path.join(BASE, rel)
    p = os.path.normpath(p)
    data_root = os.path.join(BASE, "data")
    if not safe_under(data_root, p):
        raise ApiError(422, "VALIDATION", "导入目录必须位于项目 data/ 目录内（当前：%s）" % rel)
    os.makedirs(p, exist_ok=True)
    return p


@route("GET", r"/api/integrations")
def api_integrations(ctx):
    require(ctx)
    me = ctx["me"]
    if not (me["is_committee"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅班委与督导可查看对接平台")
    conn = ctx["conn"]
    rows = conn.execute("SELECT * FROM integrations").fetchall()
    rows = sorted(rows, key=lambda r: INT_ORDER.index(r["code"]) if r["code"] in INT_ORDER else 99)
    runs = [dict(r) for r in conn.execute("SELECT * FROM integration_runs ORDER BY id DESC LIMIT 12").fetchall()]
    return {"integrations": [integration_to_json(r, me) for r in rows], "runs": runs, "modes": MODE_LABEL}


@route("PUT", r"/api/integrations/(?P<code>[a-z_]+)")
def api_integration_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    code = ctx["params"]["code"]
    row = get_integration_row(conn, code)
    if not row:
        raise ApiError(404, "NOT_FOUND", "对接平台不存在")
    if not integration_can_manage(me, row):
        raise ApiError(403, "FORBIDDEN", "仅班长或该平台归口班委可配置")
    d = ctx["json"]
    mode = d.get("mode", row["mode"])
    if mode not in INT_MODES.get(code, ["manual"]):
        raise ApiError(422, "VALIDATION", "不支持的接入方式")
    cfg = jload(row["config"], {})
    inc = d.get("config") if isinstance(d.get("config"), dict) else {}
    for k in INT_CONFIG_KEYS.get(code, []):
        if k not in inc:
            continue
        v = str(inc.get(k) if inc.get(k) is not None else "").strip()[:500]
        if k in SECRET_KEYS:
            if v:
                cfg[k] = v
            continue
        cfg[k] = v
    if inc.get("clear_secret"):
        for k in SECRET_KEYS:
            cfg.pop(k, None)
    enabled = 1 if d.get("enabled", bool(row["enabled"])) else 0
    status = "已配置（未测试）"
    conn.execute("UPDATE integrations SET mode=?, enabled=?, config=?, status=?, updated_at=? WHERE code=?",
                 (mode, enabled, jdump(cfg), status, iso(now()), code))
    audit(conn, ctx, "integration.update", "integration", code, "mode=%s enabled=%s" % (mode, enabled))
    return {"ok": True, "integration": integration_to_json(get_integration_row(conn, code), me)}


@route("POST", r"/api/integrations/(?P<code>[a-z_]+)/test")
def api_integration_test(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    code = ctx["params"]["code"]
    row = get_integration_row(conn, code)
    if not row:
        raise ApiError(404, "NOT_FOUND", "对接平台不存在")
    if not integration_can_manage(me, row):
        raise ApiError(403, "FORBIDDEN", "仅班长或该平台归口班委可测试连接")
    cfg = jload(row["config"], {})
    mode = row["mode"]
    if mode in ("manual", "manifest"):
        msg = "本地导入模式：无需外部连接；按页面提示上传文件或放入 JSON 清单即可。"
        log_integration_run(conn, ctx, code, "test", "ok", msg)
        conn.execute("UPDATE integrations SET status=?, last_message=?, updated_at=? WHERE code=?", ("本地导入", msg, iso(now()), code))
        return {"ok": True, "message": msg}
    endpoint = cfg.get("endpoint")
    if not endpoint:
        msg = "尚未填写接口地址（endpoint），无法测试连接。"
        log_integration_run(conn, ctx, code, "test", "failed", msg)
        return {"ok": False, "message": msg}
    try:
        st, ct, _ = http_get_bytes(endpoint, token=cfg.get("token"), cookie=cfg.get("cookie"), timeout=6, max_bytes=64 * 1024)
        msg = "连通成功：HTTP %s" % st
        conn.execute("UPDATE integrations SET status=?, last_message=?, updated_at=? WHERE code=?", ("已连接", msg, iso(now()), code))
        log_integration_run(conn, ctx, code, "test", "ok", msg)
        return {"ok": True, "message": msg}
    except Exception as e:
        msg = "连接失败：%s" % short_err(e)
        conn.execute("UPDATE integrations SET status=?, last_message=?, updated_at=? WHERE code=?", ("连接异常", msg, iso(now()), code))
        log_integration_run(conn, ctx, code, "test", "failed", msg)
        return {"ok": False, "message": msg}


# ------------------------------- QQ 群相册 --------------------------------
def guess_qq_category(text):
    t = text or ""
    rules = [
        ("主题团日", ("团日", "团课", "入团", "团员", "推优", "团支部")),
        ("主题班会", ("班会", "主题班会", "班会课")),
        ("志愿服务", ("志愿", "清扫", "公益", "服务", "迎新")),
        ("参观实践", ("参观", "实践", "企业", "研学", "走访", "数睿")),
        ("文体赛事", ("运动", "比赛", "赛事", "球", "跑", "晚会", "文艺", "歌唱", "合唱", "辩论", "观赛")),
        ("学业互助", ("答疑", "互助", "复习", "备考", "四级", "六级", "考试", "学习", "分享会")),
        ("班级团建", ("团建", "茶话", "聚餐", "破冰", "聚会", "联欢", "节日")),
        ("合影", ("合影", "合照", "集体照", "大合照")),
    ]
    for cat, kws in rules:
        if any(k in t for k in kws):
            return cat
    return "其他"


def match_activity_id(conn, text):
    """按标题语段 / 连续 4 字以上重合给活动打分，取最贴合的活动（避免「长征精神」误配到同词不同活动）。"""
    t = (text or "").strip()
    if not t:
        return None
    rows = conn.execute("SELECT id, title FROM activities WHERE status != 'draft' ORDER BY (CASE status WHEN 'archived' THEN 1 ELSE 0 END), id DESC").fetchall()
    blob = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", t)
    best_id, best_score = None, 0
    for a in rows:
        title = a["title"]
        score = 0
        if len(t) >= 3 and t in title:
            score = 1000 + len(t)
        else:
            for seg in re.split(r'[“”"\'·：:（）()\s—\-【】\[\]「」]+', title):
                if len(seg) >= 3 and seg in t:
                    score = max(score, 100 + len(seg))
            if score == 0 and blob:
                clean = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", title)
                hits = {clean[i:i + 4] for i in range(max(0, len(clean) - 3)) if clean[i:i + 4] in blob}
                if len(hits) >= 2:
                    score = 10 * len(hits)
        if score > best_score:
            best_id, best_score = a["id"], score
    return best_id


def save_qq_staged(blob, qq_photo_id):
    """把 QQ 群相册原图规范化为 JPEG 稳定存入暂存目录（同时剥离 EXIF），返回文件名。"""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", qq_photo_id)[:32] or "qq"
    digest = hashlib.md5(blob).hexdigest()[:8]
    name = "qq_%s_%s.jpg" % (safe, digest)
    dest = os.path.join(QQ_STAGE_DIR, name)
    os.makedirs(QQ_STAGE_DIR, exist_ok=True)
    if Image is not None:
        im = Image.open(io.BytesIO(blob))
        im.load()
        base = ImageOps.exif_transpose(im)
        if base.mode not in ("RGB", "L"):
            base = base.convert("RGB")
        if max(base.size) > 2400:
            base.thumbnail((2400, 2400))
        base.save(dest, "JPEG", quality=90)
    else:
        with open(dest, "wb") as f:
            f.write(blob)
    return name


def qq_ingest_items(conn, items, source_dir=None, source_mode="manual", token=None, base_url=None, limit=200):
    added = skipped = failed = 0
    errors = []
    if not isinstance(items, list):
        raise ApiError(422, "VALIDATION", "items 应为图片条目列表")
    for idx, it in enumerate(items[:limit]):
        try:
            if not isinstance(it, dict):
                raise ValueError("条目格式错误")
            blob = None
            raw_b64 = it.get("data") or it.get("image_base64")
            if raw_b64:
                s = str(raw_b64)
                if "," in s[:80]:
                    s = s.split(",", 1)[1]
                blob = base64.b64decode(s)
            elif it.get("file"):
                rel = str(it["file"]).replace("\\", "/").lstrip("/")
                if not source_dir:
                    raise ValueError("缺少 source_dir，无法读取本地文件")
                fp = os.path.normpath(os.path.join(source_dir, rel))
                if not safe_under(source_dir, fp):
                    raise ValueError("文件路径越界")
                if not os.path.isfile(fp):
                    raise ValueError("文件不存在：%s" % rel)
                if os.path.getsize(fp) > 15 * 1024 * 1024:
                    raise ValueError("图片超过 15MB")
                with open(fp, "rb") as f:
                    blob = f.read()
            elif it.get("image_url"):
                url = str(it["image_url"])
                if url.startswith("/") and base_url:
                    url = base_url.split("/")[0] + "//" + base_url.split("/")[2] + url
                st, ct, blob = http_get_bytes(url, token=token, timeout=8, max_bytes=15 * 1024 * 1024)
            if not blob:
                raise ValueError("缺少图片数据（data / file / image_url 至少一项）")
            if len(blob) > 15 * 1024 * 1024:
                raise ValueError("图片超过 15MB")
            if Image is not None:
                try:
                    chk = Image.open(io.BytesIO(blob))
                    chk.verify()
                except Exception:
                    raise ValueError("不是可识别的图片格式")
            qq_id = str(it.get("qq_photo_id") or it.get("id") or "").strip()[:80]
            if not qq_id:
                qq_id = "auto-" + hashlib.md5(blob).hexdigest()[:12]
            if conn.execute("SELECT 1 FROM qq_album_items WHERE qq_photo_id=?", (qq_id,)).fetchone():
                skipped += 1
                continue
            staged = save_qq_staged(blob, qq_id)
            album_name = str(it.get("album_name") or it.get("album") or "未分相册").strip()[:80]
            caption = str(it.get("caption") or it.get("title") or "").strip()[:120]
            uploader = str(it.get("uploader_nick") or it.get("uploader") or "").strip()[:60]
            taken = parse_dt(it.get("taken_at"))
            taken_s = iso(taken) if taken else ""
            text = " ".join([album_name, caption, str(it.get("file_name") or it.get("file") or "")])
            cat = it.get("category") if it.get("category") in QQ_CATS else guess_qq_category(text)
            matched = match_activity_id(conn, text)
            raw_json = jdump({k: it.get(k) for k in ("qq_photo_id", "album_name", "album", "caption", "uploader_nick", "uploader", "taken_at", "file_name", "file", "image_url") if it.get(k) is not None})
            conn.execute(
                """INSERT INTO qq_album_items(integration_code,qq_photo_id,album_name,file_name,caption,uploader_nick,taken_at,category,
                   matched_activity_id,status,staged_path,byte_size,source_mode,raw_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                ("qq_group_album", qq_id, album_name, str(it.get("file_name") or (qq_id + ".jpg"))[:80], caption, uploader,
                 taken_s, cat, matched, "待导入", staged, os.path.getsize(os.path.join(QQ_STAGE_DIR, staged)), source_mode, raw_json[:1500], iso(now())))
            added += 1
        except Exception as e:
            failed += 1
            if len(errors) < 4:
                errors.append("第 %d 项：%s" % (idx + 1, str(e)[:80]))
    return {"added": added, "skipped": skipped, "failed": failed, "errors": errors}


QQ_DEMO_ITEMS = [
    ("demo-qq-0001", "立冬茶话会", "立冬茶话会现场，同学们围坐交流（演示样例）", "林间风", 11, "#6952ed", "#3aa0a0"),
    ("demo-qq-0002", "主题团日", "雨花台主题团日合影留念（演示样例）", "小满", 34, "#c0392b", "#6952ed"),
    ("demo-qq-0003", "志愿服务", "洁美楼道志愿服务，清扫公寓公共区域（演示样例）", "清河", 27, "#2f8f83", "#6952ed"),
    ("demo-qq-0004", "期末互助答疑会", "期末互助答疑会现场，学习委员组织答疑（演示样例）", "晚舟", 1, "#3a6fd8", "#6952ed"),
    ("demo-qq-0005", "主题班会", "小雪节气综合主题班会（演示样例）", "松间照", 21, "#d88a3a", "#6952ed"),
    ("demo-qq-0006", "班级合影", "班级集体合影（演示样例）", "云边", 40, "#8e44ad", "#3aa0a0"),
]


def seed_qq_demo(conn, t, today):
    os.makedirs(QQ_STAGE_DIR, exist_ok=True)
    for fn in os.listdir(QQ_STAGE_DIR):
        if fn.startswith("demo_qq_") and fn.endswith(".jpg"):
            try:
                os.remove(os.path.join(QQ_STAGE_DIR, fn))
            except Exception:
                pass
    for i, (qid, album, caption, uploader, days_ago, c1, c2) in enumerate(QQ_DEMO_ITEMS, start=1):
        fname = "demo_qq_%04d.jpg" % i
        fpath = os.path.join(QQ_STAGE_DIR, fname)
        if Image is not None:
            make_demo_image(fpath, "%02d %s" % (i, album), "演示样例 · 非真实 QQ 群相册照片", c1, c2, 900, 600)
        else:
            with open(fpath, "wb") as f:
                f.write(b"")
        text = " ".join([album, caption])
        conn.execute(
            """INSERT OR IGNORE INTO qq_album_items(integration_code,qq_photo_id,album_name,file_name,caption,uploader_nick,taken_at,category,
               matched_activity_id,status,staged_path,byte_size,source_mode,raw_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("qq_group_album", qid, album, "IMG_%04d.jpg" % i, caption, uploader, iso(today - timedelta(days=days_ago)),
             guess_qq_category(text), match_activity_id(conn, text), "待导入", fname, os.path.getsize(fpath), "demo",
             jdump({"demo": True, "qq_photo_id": qid}), t))


def qq_item_json(conn, r):
    d = {k: r[k] for k in ("id", "qq_photo_id", "album_name", "file_name", "caption", "uploader_nick", "taken_at", "category",
                            "matched_activity_id", "target_album_id", "status", "error", "imported_photo_id", "imported_at",
                            "source_mode", "created_at", "byte_size")}
    d["thumb_url"] = "/api/qq-album/items/%d/thumb" % r["id"]
    staged = os.path.join(QQ_STAGE_DIR, os.path.basename(r["staged_path"] or ""))
    d["has_file"] = bool(r["staged_path"]) and os.path.isfile(staged)
    a = conn.execute("SELECT title FROM activities WHERE id=?", (r["matched_activity_id"],)).fetchone() if r["matched_activity_id"] else None
    d["matched_activity_title"] = a["title"] if a else ""
    al = conn.execute("SELECT title FROM albums WHERE id=?", (r["target_album_id"],)).fetchone() if r["target_album_id"] else None
    d["target_album_title"] = al["title"] if al else ""
    return d


@route("POST", r"/api/integrations/qq_group_album/scan")
def api_qq_scan(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    row = get_integration_row(conn, "qq_group_album")
    if not row:
        raise ApiError(404, "NOT_FOUND", "QQ 群相册对接未初始化")
    if not integration_can_manage(me, row):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可读取 / 扫描 QQ 群相册")
    cfg = jload(row["config"], {})
    d = ctx["json"]
    mode = row["mode"]
    try:
        if isinstance(d.get("items"), list):
            src_dir = resolve_data_dir(cfg.get("source_dir"), "data/imports/qq_album")
            res = qq_ingest_items(conn, d["items"], source_dir=src_dir, source_mode="manual_push", token=cfg.get("token"))
            msg = "手工推送：新增 %d 张，重复跳过 %d 张，失败 %d 张" % (res["added"], res["skipped"], res["failed"])
        elif mode in ("manual", "manifest"):
            src_dir = resolve_data_dir(cfg.get("source_dir"), "data/imports/qq_album")
            manifest = os.path.join(src_dir, "manifest.json")
            items = []
            from_manifest = False
            if os.path.isfile(manifest):
                try:
                    parsed = json.loads(io.open(manifest, encoding="utf-8").read())
                except Exception as e:
                    raise ApiError(422, "VALIDATION", "manifest.json 解析失败：%s" % str(e)[:80])
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                from_manifest = True
            else:
                for fn in sorted(os.listdir(src_dir)):
                    if os.path.splitext(fn)[1].lower() in (".jpg", ".jpeg", ".png", ".webp"):
                        items.append({"qq_photo_id": "dir-" + hashlib.md5(fn.encode("utf-8")).hexdigest()[:10],
                                      "file": fn, "album_name": os.path.basename(src_dir), "caption": os.path.splitext(fn)[0][:60]})
            if not items:
                raise ApiError(409, "EMPTY", "待导入区为空：请先上传照片到待导入区，或把图片 / manifest.json 放入目录 %s" % os.path.relpath(src_dir, BASE))
            res = qq_ingest_items(conn, items, source_dir=src_dir, source_mode=("manifest" if from_manifest else "manual"), token=cfg.get("token"))
            msg = "读取本地导入目录：新增 %d 张，重复跳过 %d 张，失败 %d 张" % (res["added"], res["skipped"], res["failed"])
        elif mode == "http_api":
            endpoint = cfg.get("endpoint")
            if not endpoint:
                raise ApiError(409, "NOT_CONFIGURED", "请先在对接平台为 QQ 群相册填写中转接口地址（endpoint）")
            try:
                st, ct, data = http_get_bytes(endpoint, token=cfg.get("token"), timeout=8, max_bytes=2 * 1024 * 1024)
            except Exception as e:
                raise ApiError(502, "UPSTREAM", "读取外部接口失败：%s" % short_err(e))
            try:
                parsed = json.loads(data.decode("utf-8"))
            except Exception:
                raise ApiError(502, "UPSTREAM", "外部接口返回的不是合法 JSON")
            items = parsed.get("items") if isinstance(parsed, dict) else parsed
            res = qq_ingest_items(conn, items, source_dir=resolve_data_dir(cfg.get("source_dir"), "data/imports/qq_album"),
                                  source_mode="http_api", token=cfg.get("token"), base_url=endpoint)
            msg = "读取中转接口：新增 %d 张，重复跳过 %d 张，失败 %d 张" % (res["added"], res["skipped"], res["failed"])
        else:
            raise ApiError(422, "VALIDATION", "不支持的接入方式")
    except ApiError as e:
        log_integration_run(conn, ctx, "qq_group_album", "scan", "failed", e.message)
        conn.execute("UPDATE integrations SET last_message=?, updated_at=? WHERE code='qq_group_album'", (e.message[:300], iso(now())))
        raise
    conn.execute("UPDATE integrations SET last_sync_at=?, last_message=?, status=? WHERE code='qq_group_album'",
                 (iso(now()), msg[:300], "已同步"))
    log_integration_run(conn, ctx, "qq_group_album", "scan", "ok", msg, detail=jdump(res))
    audit(conn, ctx, "qq_album.scan", "integration", "qq_group_album", msg)
    res["errors"] = res.get("errors") or []
    return {**res, "message": msg, "mode": mode}


@route("GET", r"/api/qq-album/items")
def api_qq_items(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not (me["is_committee"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅班委与督导可查看 QQ 群相册导入项")
    row = get_integration_row(conn, "qq_group_album")
    cfg = jload(row["config"], {}) if row else {}
    q = ctx["query"]
    status = (q.get("status", [""])[0] or "").strip()
    cat = (q.get("category", [""])[0] or "").strip()
    rows = conn.execute("SELECT * FROM qq_album_items ORDER BY CASE status WHEN '待导入' THEN 0 WHEN '已导入' THEN 1 ELSE 2 END, id").fetchall()
    items = [qq_item_json(conn, r) for r in rows if (not status or r["status"] == status) and (not cat or r["category"] == cat)]
    stats = {"total": len(rows), "pending": sum(1 for r in rows if r["status"] == "待导入"),
             "imported": sum(1 for r in rows if r["status"] == "已导入"),
             "ignored": sum(1 for r in rows if r["status"] == "已忽略"),
             "failed": sum(1 for r in rows if r["error"])}
    cat_counts = {c: sum(1 for r in rows if r["category"] == c and r["status"] != "已忽略") for c in QQ_CATS}
    albums = [dict(r) for r in conn.execute("SELECT id, title, type, activity_id, status FROM albums ORDER BY (CASE status WHEN 'readonly' THEN 1 ELSE 0 END), id DESC").fetchall() if r["status"] != "readonly"]
    acts = [dict(r) for r in conn.execute("SELECT id, title, status FROM activities WHERE status != 'draft' ORDER BY id DESC").fetchall()]
    can_manage = bool(row and integration_can_manage(me, row))
    return {"items": items, "stats": stats, "categories": QQ_CATS, "cat_counts": cat_counts, "albums": albums,
            "activities": acts,
            "config": {"group_name": cfg.get("group_name", "26级软工2班通知群"), "mode": row["mode"] if row else "manual",
                       "mode_label": MODE_LABEL.get(row["mode"], row["mode"]) if row else "", "source_dir": cfg.get("source_dir", "data/imports/qq_album"),
                       "last_sync_at": row["last_sync_at"] if row else "", "last_message": row["last_message"] if row else ""},
            "perms": {"can_manage": can_manage, "can_view": True}}


@route("GET", r"/api/qq-album/items/(?P<id>\d+)/thumb")
def api_qq_item_thumb(ctx):
    require(ctx)
    me = ctx["me"]
    conn = ctx["conn"]
    if not (me["is_committee"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅班委与督导可查看待导入照片")
    it = conn.execute("SELECT * FROM qq_album_items WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not it:
        raise ApiError(404, "NOT_FOUND", "相册条目不存在")
    fp = os.path.join(QQ_STAGE_DIR, os.path.basename(it["staged_path"] or ""))
    if not it["staged_path"] or not os.path.isfile(fp):
        raise ApiError(404, "NOT_FOUND", "预览文件缺失，请重新扫描")
    with open(fp, "rb") as f:
        data = f.read()
    return Raw(data, "image/jpeg", {"Cache-Control": "private, max-age=120"})


@route("PATCH", r"/api/qq-album/items/(?P<id>\d+)")
def api_qq_item_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    row = get_integration_row(conn, "qq_group_album")
    if not (row and integration_can_manage(me, row)):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可修改群相册条目分类")
    it = conn.execute("SELECT * FROM qq_album_items WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not it:
        raise ApiError(404, "NOT_FOUND", "相册条目不存在")
    if it["status"] == "已导入":
        raise ApiError(409, "STATE", "已导入的照片请到对应相册中编辑")
    d = ctx["json"]
    fields = {}
    if "category" in d:
        if d["category"] not in QQ_CATS:
            raise ApiError(422, "VALIDATION", "分类不合法")
        fields["category"] = d["category"]
    if "caption" in d:
        fields["caption"] = (d.get("caption") or "").strip()[:120]
    if "uploader_nick" in d:
        fields["uploader_nick"] = (d.get("uploader_nick") or "").strip()[:60]
    if "matched_activity_id" in d:
        v = d.get("matched_activity_id")
        if v in (None, "", 0, "0"):
            fields["matched_activity_id"] = None
        else:
            v = int(v)
            if not conn.execute("SELECT 1 FROM activities WHERE id=?", (v,)).fetchone():
                raise ApiError(422, "VALIDATION", "关联活动不存在")
            fields["matched_activity_id"] = v
    if "target_album_id" in d:
        v = d.get("target_album_id")
        if v in (None, "", 0, "0"):
            fields["target_album_id"] = None
        else:
            v = int(v)
            al = conn.execute("SELECT * FROM albums WHERE id=?", (v,)).fetchone()
            if not al:
                raise ApiError(422, "VALIDATION", "目标相册不存在")
            if al["status"] == "readonly":
                raise ApiError(409, "STATE", "目标相册已归档只读，不能导入")
            fields["target_album_id"] = v
    if "status" in d:
        if it["status"] == "待导入" and d["status"] == "已忽略":
            fields["status"] = "已忽略"
        elif it["status"] == "已忽略" and d["status"] == "待导入":
            fields["status"] = "待导入"
        elif d["status"] != it["status"]:
            raise ApiError(409, "STATE", "状态只能切换「待导入 / 已忽略」")
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    conn.execute("UPDATE qq_album_items SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [it["id"]])
    audit(conn, ctx, "qq_album.update", "qq_album_item", it["id"], ",".join(fields.keys()))
    return {"ok": True}


def ensure_qq_theme_album(conn):
    title = "QQ群相册 · 26级软工2班通知群"
    r = conn.execute("SELECT * FROM albums WHERE title=? AND type='theme'", (title,)).fetchone()
    if r:
        return r
    no = next_no(conn, "AL", "albums", "no")
    cur = conn.execute("INSERT INTO albums(no,title,activity_id,type,status,created_at) VALUES (?,?,?,?,?,?)",
                       (no, title, None, "theme", "normal", iso(now())))
    return conn.execute("SELECT * FROM albums WHERE id=?", (cur.lastrowid,)).fetchone()


@route("POST", r"/api/qq-album/import")
def api_qq_import(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    row = get_integration_row(conn, "qq_group_album")
    if not (row and integration_can_manage(me, row)):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可导入 QQ 群相册照片")
    if Image is None:
        raise ApiError(500, "NO_PIL", "服务器缺少 Pillow，无法处理照片")
    d = ctx["json"]
    ids = d.get("ids")
    rows = conn.execute("SELECT * FROM qq_album_items WHERE status='待导入' ORDER BY id").fetchall()
    if isinstance(ids, list) and ids:
        idset = set()
        for x in ids:
            try:
                idset.add(int(x))
            except Exception:
                pass
        rows = [r for r in rows if r["id"] in idset]
    if not rows:
        raise ApiError(409, "STATE", "没有可导入的待导入项（可能已导入、已忽略或未选择）")
    imported = failed = 0
    errors = []
    used_album = None
    for r in rows:
        try:
            fp = os.path.join(QQ_STAGE_DIR, os.path.basename(r["staged_path"] or ""))
            if not r["staged_path"] or not os.path.isfile(fp):
                raise ValueError("暂存文件缺失，请重新扫描")
            album = None
            wanted = d.get("target_album_id") or r["target_album_id"] or None
            if wanted:
                album = conn.execute("SELECT * FROM albums WHERE id=?", (int(wanted),)).fetchone()
                if album and album["status"] == "readonly":
                    album = None
            if album is None and r["matched_activity_id"]:
                album = conn.execute("SELECT a.* FROM albums a WHERE a.activity_id=? AND a.type='activity'", (r["matched_activity_id"],)).fetchone()
                if album and album["status"] == "readonly":
                    album = None
            if album is None:
                album = ensure_qq_theme_album(conn)
            im = Image.open(fp)
            im.load()
            base = ImageOps.exif_transpose(im)
            if base.mode not in ("RGB", "L"):
                base = base.convert("RGB")
            uid = uuid.uuid4().hex[:12]
            orig_rel = "orig/%s.jpg" % uid
            disp_rel = "display/%s.jpg" % uid
            base.save(os.path.join(UPLOAD_DIR, orig_rel), "JPEG", quality=92)
            disp = base.copy()
            disp.thumbnail((1600, 1600))
            disp.save(os.path.join(UPLOAD_DIR, disp_rel), "JPEG", quality=85)
            cur = conn.execute(
                """INSERT INTO photos(album_id,activity_id,orig_path,display_path,width,height,file_name,taken_at,uploaded_by,
                   uploaded_at,caption,segment,segment_order,scene_tags,consent_state,sensitivity,review_state,exif_cleaned,source)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (album["id"], album["activity_id"], orig_rel, disp_rel, base.width, base.height, r["file_name"] or (uid + ".jpg"),
                 r["taken_at"] or iso(now()), me["id"], iso(now()), r["caption"] or "", "", 0, r["category"] or "",
                 "未采集", "normal", "pending_review", 1, "qq_album"))
            conn.execute("UPDATE qq_album_items SET status='已导入', imported_photo_id=?, imported_at=?, imported_by=?, target_album_id=?, error=NULL WHERE id=?",
                         (cur.lastrowid, iso(now()), me["id"], album["id"], r["id"]))
            imported += 1
            used_album = album["id"]
        except Exception as e:
            failed += 1
            if len(errors) < 4:
                errors.append("第 %d 项：%s" % (r["id"], str(e)[:80]))
            conn.execute("UPDATE qq_album_items SET error=? WHERE id=?", (str(e)[:200], r["id"]))
    msg = "导入 %d 张（待宣传委员审核后班内可见），失败 %d 张；入镜许可默认「未采集」，外发前需补充确认。" % (imported, failed)
    conn.execute("UPDATE integrations SET last_message=?, last_sync_at=? WHERE code='qq_group_album'", (msg[:300], iso(now())))
    log_integration_run(conn, ctx, "qq_group_album", "import", "ok" if not failed else "partial", msg,
                        detail=jdump({"imported": imported, "failed": failed, "errors": errors[:4]}))
    audit(conn, ctx, "qq_album.import", "qq_group_album", "", msg)
    return {"imported": imported, "failed": failed, "errors": errors, "message": msg, "album_id": used_album}


# ------------------------------- 学校 OA ------------------------------------
OA_GUESS_RULES = [
    ("团支部", ("团员", "团日", "团支部", "青年大学习", "团费", "团组织", "团委", "推优")),
    ("奖助评优", ("奖学金", "助学金", "资助", "评优", "评先", "奖助", "困难生", "综测")),
    ("实习就业", ("实习", "就业", "招聘", "双选", "生涯", "求职", "用人单位")),
    ("心理", ("心理", "咨询", "情绪", "危机")),
    ("体育", ("体育", "运动", "体测", "校运会", "赛场")),
    ("文艺", ("文艺", "晚会", "合唱", "艺术", "文化节", "歌手")),
    ("生活后勤", ("宿舍", "公寓", "后勤", "水电", "维修", "医保", "医疗", "食堂", "生活")),
    ("学习考试", ("考试", "教务", "选课", "课堂", "教学", "成绩", "学籍", "四六级", "课程", "考场", "毕业", "论文")),
]


def guess_oa_category(text):
    t = text or ""
    for cat, kws in OA_GUESS_RULES:
        if any(k in t for k in kws):
            return cat
    return "班级通知"


def seed_oa_demo(conn, t, today):
    demo = [
        ("demo-oa-2026-001", "关于开展 2026-2027 学年第一学期期末教学检查的通知（演示样例）", "河海教〔2026〕演示 1 号", "教务处",
         iso(today - timedelta(days=1)), "https://mynew.hhu.edu.cn/#/students",
         "【演示样例，非真实 OA 通知】为做好期末教学工作，请各班级配合课程教学检查，核对课表与考试安排，按要求反馈班级教学秩序情况。", "学习考试"),
        ("demo-oa-2026-002", "关于做好 2026 年寒假学生离校及留校登记工作的通知（演示样例）", "学工〔2026〕演示 2 号", "学生工作处",
         iso(today - timedelta(days=2)), "https://mynew.hhu.edu.cn/#/students",
         "【演示样例，非真实 OA 通知】请各班统计寒假离校、留校及返乡去向信息，离校前做好宿舍安全检查，按时汇总报辅导员。", "班级通知"),
    ]
    for sid, title, doc_no, pub, pub_at, url, body, cat in demo:
        conn.execute(
            """INSERT OR IGNORE INTO oa_notices(source_id,title,doc_no,publisher,published_at,url,body,category,state,fetched_at,batch_id,raw_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, title, doc_no, pub, pub_at, url, body, cat, "待处理", t, "seed-demo", jdump({"demo": True})))


def oa_json(conn, r):
    d = {k: r[k] for k in ("id", "source_id", "title", "doc_no", "publisher", "published_at", "url", "body", "category",
                            "state", "notice_id", "fetched_at", "batch_id")}
    cats = {c["name"]: c["owner"] for c in term_info(conn)["categories"]}
    owner = cats.get(r["category"], "president")
    d["suggest_owner"] = owner
    d["suggest_owner_name"] = POSITIONS.get(owner, owner)
    d["is_demo"] = False
    return d


def oa_ingest_items(conn, items, source_label, source_mode="manual"):
    added = skipped = failed = 0
    cats = [c["name"] for c in term_info(conn)["categories"]]
    batch = "oa-" + uuid.uuid4().hex[:8]
    if not isinstance(items, list):
        raise ApiError(422, "VALIDATION", "items 应为通知列表")
    for it in items[:100]:
        if not isinstance(it, dict):
            failed += 1
            continue
        title = str(it.get("title") or "").strip()[:200]
        if not title:
            failed += 1
            continue
        source_id = str(it.get("source_id") or it.get("id") or ("imp-" + hashlib.md5((title + str(it.get("published_at") or "")).encode("utf-8")).hexdigest()[:12]))[:80]
        if conn.execute("SELECT 1 FROM oa_notices WHERE source_id=?", (source_id,)).fetchone():
            skipped += 1
            continue
        cat = it.get("category") if it.get("category") in cats else guess_oa_category(title + " " + str(it.get("body") or ""))
        pub = parse_dt(it.get("published_at"))
        pub_s = iso(pub) if pub else (str(it.get("published_at") or "")[:19] or iso(now()))
        try:
            conn.execute(
                """INSERT INTO oa_notices(source_id,title,doc_no,publisher,published_at,url,body,category,state,fetched_at,batch_id,raw_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (source_id, title, str(it.get("doc_no") or "")[:60], str(it.get("publisher") or "")[:60], pub_s, str(it.get("url") or "")[:300],
                 str(it.get("body") or "")[:5000], cat, "待处理", iso(now()), batch,
                 jdump({k: it.get(k) for k in ("source_id", "title", "doc_no", "publisher", "published_at", "url", "source", "demo") if it.get(k) is not None})[:1000]))
            added += 1
        except Exception:
            failed += 1
    return {"added": added, "skipped": skipped, "failed": failed}


@route("POST", r"/api/integrations/hhu_oa/sync")
def api_oa_sync(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not me["is_committee"]:
        raise ApiError(403, "FORBIDDEN", "仅班委可同步学校 OA 通知")
    row = get_integration_row(conn, "hhu_oa")
    cfg = jload(row["config"], {}) if row else {}
    mode = row["mode"] if row else "manual"
    d = ctx["json"]
    items = d.get("items") if isinstance(d.get("items"), list) else None
    source_label = "手工导入"
    msg = ""
    try:
        if items is None:
            if mode == "manual":
                src_dir = resolve_data_dir(cfg.get("source_dir"), "data/imports/oa")
                fp = os.path.join(src_dir, "notices.json")
                if not os.path.isfile(fp):
                    raise ApiError(409, "EMPTY", "未找到 data/imports/oa/notices.json；也可以在页面直接粘贴/上传 JSON 导入")
                try:
                    parsed = json.loads(io.open(fp, encoding="utf-8").read())
                except Exception as e:
                    raise ApiError(422, "VALIDATION", "notices.json 解析失败：%s" % str(e)[:80])
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                source_label = "目录清单导入"
            elif mode == "http_api":
                endpoint = cfg.get("endpoint")
                if not endpoint:
                    raise ApiError(409, "NOT_CONFIGURED", "请先在对接平台为学校 OA 填写中转接口地址（endpoint）")
                try:
                    st, ct, data = http_get_bytes(endpoint, token=cfg.get("token"), cookie=cfg.get("cookie"), timeout=8, max_bytes=2 * 1024 * 1024)
                except Exception as e:
                    raise ApiError(502, "UPSTREAM", "读取 OA 接口失败：%s" % short_err(e))
                try:
                    parsed = json.loads(data.decode("utf-8"))
                except Exception:
                    raise ApiError(502, "UPSTREAM", "OA 接口返回的不是合法 JSON")
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                source_label = "OA 中转接口"
        if items:
            res = oa_ingest_items(conn, items, source_label)
            msg = "%s：新增 %d 条，重复跳过 %d 条，失败 %d 条" % (source_label, res["added"], res["skipped"], res["failed"])
            status = "已导入"
        else:
            res = {"added": 0, "skipped": 0, "failed": 0}
            status = "已连接"
    except ApiError as e:
        log_integration_run(conn, ctx, "hhu_oa", "sync", "failed", e.message)
        raise
    conn.execute("UPDATE integrations SET last_sync_at=?, last_message=?, status=? WHERE code='hhu_oa'", (iso(now()), msg[:300], status))
    log_integration_run(conn, ctx, "hhu_oa", "sync", "ok", msg, detail=jdump(res))
    audit(conn, ctx, "oa.sync", "integration", "hhu_oa", msg)
    return {**res, "message": msg, "mode": mode}


@route("GET", r"/api/oa-notices")
def api_oa_list(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not (me["is_committee"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅班委与督导可查看学校 OA 收件箱")
    rows = conn.execute("SELECT * FROM oa_notices ORDER BY CASE state WHEN '待处理' THEN 0 WHEN '已转通知' THEN 1 ELSE 2 END, COALESCE(published_at, fetched_at) DESC, id DESC").fetchall()
    state = ctx["query"].get("state", [""])[0]
    items = [oa_json(conn, r) for r in rows if not state or r["state"] == state]
    stats = {"total": len(rows), "pending": sum(1 for r in rows if r["state"] == "待处理"),
             "converted": sum(1 for r in rows if r["state"] == "已转通知"), "ignored": sum(1 for r in rows if r["state"] == "已忽略")}
    row = get_integration_row(conn, "hhu_oa")
    return {"items": items, "stats": stats, "categories": term_info(conn)["categories"],
            "integration": integration_to_json(row, me) if row else None,
            "perms": {"can_convert": bool(me["is_committee"]), "can_sync": bool(me["is_committee"])}}


@route("POST", r"/api/oa-notices/(?P<id>\d+)/convert")
def api_oa_convert(ctx):
    require(ctx)
    require_committee(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    oa = conn.execute("SELECT * FROM oa_notices WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not oa:
        raise ApiError(404, "NOT_FOUND", "OA 通知不存在")
    if oa["state"] == "已转通知":
        raise ApiError(409, "STATE", "该 OA 通知已转为班级通知")
    if oa["state"] == "已忽略":
        raise ApiError(409, "STATE", "该 OA 通知已忽略，不能转为通知")
    d = ctx["json"]
    ti = term_info(conn)
    cats = {c["name"]: c["owner"] for c in ti["categories"]}
    cat = oa["category"] if oa["category"] in cats else "班级通知"
    owner_code = d.get("owner_code") or cats.get(cat, "president")
    if owner_code not in COMMITTEE:
        raise ApiError(422, "VALIDATION", "归口岗位不合法")
    if owner_code not in me["codes"] and not me["is_president"]:
        raise ApiError(403, "FORBIDDEN", "只能将 OA 通知转入本人归口岗位（班长可代任意岗位）")
    owner_mid = find_member_by_code(conn, owner_code)
    due = parse_dt(d.get("due_at"))
    if not due:
        due = (now() + timedelta(days=3)).replace(hour=18, minute=0, second=0, microsecond=0)
    rc = {"read": True, "confirm": True, "submit": {"enabled": False, "what": "", "format": "both", "review_required": True}, "signup": {"enabled": False}}
    no = next_no(conn, "N", "notices", "no")
    sp = parse_dt(oa["published_at"]) or now()
    cur = conn.execute(
        """INSERT INTO notices(no,title,category,urgency,source_system,source_title,source_doc_no,source_url,source_published_at,
           received_channel,body,owner_code,owner_member_id,visibility,due_at,receipt_config,status,created_by,created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (no, oa["title"], cat, "普通", "hhu_portal", oa["title"], oa["doc_no"] or "", oa["url"] or "", iso(sp), "学校OA",
         oa["body"] or "（OA 通知原文未含正文，请点开原文链接查看）", owner_code, owner_mid, "全班", iso(due), jdump(rc),
         "draft", me["id"], iso(now())))
    conn.execute("UPDATE oa_notices SET state='已转通知', notice_id=? WHERE id=?", (cur.lastrowid, oa["id"]))
    audit(conn, ctx, "oa.convert", "oa_notice", oa["id"], "→ notice %d (%s)" % (cur.lastrowid, owner_code))
    return {"notice_id": cur.lastrowid, "no": no, "status": "draft", "owner_code": owner_code}


@route("POST", r"/api/oa-notices/(?P<id>\d+)/ignore")
def api_oa_ignore(ctx):
    require(ctx)
    require_committee(ctx)
    conn = ctx["conn"]
    oa = conn.execute("SELECT * FROM oa_notices WHERE id=?", (int(ctx["params"]["id"]),)).fetchone()
    if not oa:
        raise ApiError(404, "NOT_FOUND", "OA 通知不存在")
    if oa["state"] != "待处理":
        raise ApiError(409, "STATE", "仅待处理的 OA 通知可忽略")
    conn.execute("UPDATE oa_notices SET state='已忽略' WHERE id=?", (oa["id"],))
    audit(conn, ctx, "oa.ignore", "oa_notice", oa["id"])
    return {"ok": True}


# ------------------------------- PU / 团务台账 ------------------------------
def require_role_or_president(ctx, code):
    require(ctx)
    me = ctx["me"]
    if not (me["is_president"] or code in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅%s或班长可操作" % POSITIONS.get(code, code))


def pu_json(conn, r):
    d = dict(r)
    a = conn.execute("SELECT title FROM activities WHERE id=?", (r["activity_id"],)).fetchone() if r["activity_id"] else None
    d["activity_title"] = a["title"] if a else ""
    c = conn.execute("SELECT name FROM members WHERE id=?", (r["created_by"],)).fetchone() if r["created_by"] else None
    d["creator_name"] = c["name"] if c else ""
    return d


def league_json(conn, r):
    d = dict(r)
    c = conn.execute("SELECT name FROM members WHERE id=?", (r["created_by"],)).fetchone() if r["created_by"] else None
    d["creator_name"] = c["name"] if c else ""
    return d


@route("GET", r"/api/pu-records")
def api_pu_list(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not (me["is_president"] or me["is_supervisor"] or "organizer" in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅组织委员、班长与督导可查看 PU 申报台账")
    rows = conn.execute("SELECT * FROM pu_records ORDER BY (CASE state WHEN '待申报' THEN 0 WHEN '已申报' THEN 1 ELSE 2 END), id DESC").fetchall()
    stats = {"total": len(rows), "pending": sum(1 for r in rows if r["state"] == "待申报"), "submitted": sum(1 for r in rows if r["state"] == "已申报"),
             "registered": sum(1 for r in rows if r["state"] == "已登记"), "rejected": sum(1 for r in rows if r["state"] == "未通过")}
    return {"records": [pu_json(conn, r) for r in rows], "stats": stats, "categories": PU_CATS, "states": PU_STATES,
            "activities": [dict(r) for r in conn.execute("SELECT id,title,status FROM activities WHERE status != 'draft' ORDER BY id DESC").fetchall()],
            "perms": {"can_manage": bool(me["is_president"] or "organizer" in me["codes"])}}


@route("POST", r"/api/pu-records")
def api_pu_create(ctx):
    require_role_or_president(ctx, "organizer")
    conn = ctx["conn"]
    d = ctx["json"]
    name = (d.get("item_name") or "").strip()[:120]
    if not name:
        raise ApiError(422, "VALIDATION", "请填写 PU 申报项目名称")
    cat = d.get("category") if d.get("category") in PU_CATS else "其他"
    aid = d.get("activity_id")
    if aid in ("", 0, "0"):
        aid = None
    if aid:
        aid = int(aid)
        if not conn.execute("SELECT 1 FROM activities WHERE id=?", (aid,)).fetchone():
            raise ApiError(422, "VALIDATION", "关联活动不存在")
    cur = conn.execute("INSERT INTO pu_records(activity_id,item_name,category,note,state,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
                       (aid, name, cat, (d.get("note") or "").strip()[:500], "待申报", ctx["me"]["id"], iso(now())))
    audit(conn, ctx, "pu_record.create", "pu_record", cur.lastrowid, name[:60])
    return {"id": cur.lastrowid}


@route("PATCH", r"/api/pu-records/(?P<id>\d+)")
def api_pu_update(ctx):
    require_role_or_president(ctx, "organizer")
    conn = ctx["conn"]
    rid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM pu_records WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "PU 申报记录不存在")
    d = ctx["json"]
    fields = {}
    if "state" in d:
        if d["state"] not in PU_STATES:
            raise ApiError(422, "VALIDATION", "状态不合法")
        fields["state"] = d["state"]
        if d["state"] == "已申报" and not r["submitted_at"]:
            fields["submitted_at"] = iso(now())
        if d["state"] == "已登记":
            fields["registered_at"] = iso(now())
    for k, lim in (("item_name", 120), ("note", 500), ("external_no", 60)):
        if k in d:
            v = (d.get(k) or "").strip()[:lim]
            if k == "item_name" and not v:
                raise ApiError(422, "VALIDATION", "项目名称不能为空")
            fields[k] = v
    if "category" in d:
        if d["category"] not in PU_CATS:
            raise ApiError(422, "VALIDATION", "分类不合法")
        fields["category"] = d["category"]
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    conn.execute("UPDATE pu_records SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [rid])
    audit(conn, ctx, "pu_record.update", "pu_record", rid, ",".join(fields.keys()))
    return {"ok": True}


@route("POST", r"/api/integrations/pu_pocket/sync")
def api_pu_sync(ctx):
    require_role_or_president(ctx, "organizer")
    conn = ctx["conn"]
    row = get_integration_row(conn, "pu_pocket")
    cfg = jload(row["config"], {}) if row else {}
    mode = row["mode"] if row else "manual"
    d = ctx["json"]
    items = d.get("items") if isinstance(d.get("items"), list) else None
    msg = ""
    added = updated = skipped = 0
    try:
        if items is None:
            if mode == "manual":
                src_dir = resolve_data_dir(cfg.get("source_dir"), "data/imports/pu")
                fp = os.path.join(src_dir, "pu_records.json")
                if not os.path.isfile(fp):
                    raise ApiError(409, "EMPTY", "未找到 data/imports/pu/pu_records.json，或直接在页面登记申报记录")
                try:
                    parsed = json.loads(io.open(fp, encoding="utf-8").read())
                except Exception as e:
                    raise ApiError(422, "VALIDATION", "pu_records.json 解析失败：%s" % str(e)[:80])
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                status = "已连接"
            elif mode == "http_api":
                endpoint = cfg.get("endpoint")
                if not endpoint:
                    raise ApiError(409, "NOT_CONFIGURED", "请先在对接平台为 PU 口袋校园填写中转接口地址（endpoint）")
                try:
                    st, ct, data = http_get_bytes(endpoint, token=cfg.get("token"), timeout=8, max_bytes=2 * 1024 * 1024)
                except Exception as e:
                    raise ApiError(502, "UPSTREAM", "读取 PU 接口失败：%s" % short_err(e))
                try:
                    parsed = json.loads(data.decode("utf-8"))
                except Exception:
                    raise ApiError(502, "UPSTREAM", "PU 接口返回的不是合法 JSON")
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                status = "已连接"
        if items:
            for it in items[:200]:
                if not isinstance(it, dict):
                    skipped += 1
                    continue
                name = str(it.get("item_name") or it.get("title") or "").strip()[:120]
                if not name:
                    skipped += 1
                    continue
                ext = str(it.get("external_no") or "").strip()[:60]
                state = it.get("state") if it.get("state") in PU_STATES else "待申报"
                cat = it.get("category") if it.get("category") in PU_CATS else "其他"
                note = str(it.get("note") or "").strip()[:500]
                act_id = match_activity_id(conn, str(it.get("activity_title") or it.get("activity") or "")) if (it.get("activity_title") or it.get("activity")) else None
                exist = None
                if ext:
                    exist = conn.execute("SELECT * FROM pu_records WHERE external_no=?", (ext,)).fetchone()
                if not exist:
                    exist = conn.execute("SELECT * FROM pu_records WHERE item_name=? AND IFNULL(external_no,'')=IFNULL(?,'')", (name, ext)).fetchone()
                if exist:
                    fields = {"state": state, "category": cat, "note": note, "external_no": ext or exist["external_no"]}
                    if state == "已申报" and not exist["submitted_at"]:
                        fields["submitted_at"] = iso(now())
                    if state == "已登记":
                        fields["registered_at"] = iso(now())
                    conn.execute("UPDATE pu_records SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [exist["id"]])
                    updated += 1
                else:
                    conn.execute("INSERT INTO pu_records(activity_id,item_name,category,note,state,external_no,submitted_at,registered_at,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                 (act_id, name, cat, note, state, ext, iso(now()) if state in ("已申报", "已登记") else None,
                                  iso(now()) if state == "已登记" else None, ctx["me"]["id"], iso(now())))
                    added += 1
            msg = "PU 导入：新增 %d 条，更新 %d 条，跳过 %d 条" % (added, updated, skipped)
            status = "已连接"
        conn.execute("INSERT INTO integration_snapshots(code,title,payload,imported_by,created_at) VALUES (?,?,?,?,?)",
                     ("pu_pocket", "PU 申报同步", jdump({"added": added, "updated": updated, "skipped": skipped, "items": [i for i in (items or []) if isinstance(i, dict)][:20]}), ctx["me"]["id"], iso(now())))
    except ApiError as e:
        log_integration_run(conn, ctx, "pu_pocket", "sync", "failed", e.message)
        raise
    conn.execute("UPDATE integrations SET last_sync_at=?, last_message=?, status=? WHERE code='pu_pocket'", (iso(now()), msg[:300], status))
    log_integration_run(conn, ctx, "pu_pocket", "sync", "ok", msg, detail=jdump({"added": added, "updated": updated, "skipped": skipped}))
    audit(conn, ctx, "pu.sync", "integration", "pu_pocket", msg)
    return {"added": added, "updated": updated, "skipped": skipped, "message": msg, "mode": mode}


@route("GET", r"/api/league-records")
def api_league_list(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not (me["is_committee"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅班委与督导可查看团务台账")
    rows = conn.execute("SELECT * FROM league_records ORDER BY COALESCE(held_at, created_at) DESC, id DESC").fetchall()
    return {"records": [league_json(conn, r) for r in rows], "types": LEAGUE_TYPES, "states": LEAGUE_STATES,
            "perms": {"can_manage": bool(me["is_president"] or "secretary" in me["codes"])}}


@route("POST", r"/api/league-records")
def api_league_create(ctx):
    require_role_or_president(ctx, "secretary")
    conn = ctx["conn"]
    d = ctx["json"]
    typ = d.get("type") if d.get("type") in LEAGUE_TYPES else "其他"
    title = (d.get("title") or "").strip()[:160]
    if not title:
        raise ApiError(422, "VALIDATION", "请填写团务记录标题")
    held = parse_dt(d.get("held_at"))
    cur = conn.execute("INSERT INTO league_records(type,title,held_at,place,note,state,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                       (typ, title, iso(held) if held else None, (d.get("place") or "").strip()[:120], (d.get("note") or "").strip()[:500],
                        d.get("state") if d.get("state") in LEAGUE_STATES else "已完成", ctx["me"]["id"], iso(now())))
    audit(conn, ctx, "league_record.create", "league_record", cur.lastrowid, typ + "：" + title[:40])
    return {"id": cur.lastrowid}


@route("PATCH", r"/api/league-records/(?P<id>\d+)")
def api_league_update(ctx):
    require_role_or_president(ctx, "secretary")
    conn = ctx["conn"]
    rid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM league_records WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "团务记录不存在")
    d = ctx["json"]
    fields = {}
    if "type" in d:
        if d["type"] not in LEAGUE_TYPES:
            raise ApiError(422, "VALIDATION", "团务类型不合法")
        fields["type"] = d["type"]
    for k, lim in (("title", 160), ("place", 120), ("note", 500)):
        if k in d:
            v = (d.get(k) or "").strip()[:lim]
            if k == "title" and not v:
                raise ApiError(422, "VALIDATION", "标题不能为空")
            fields[k] = v
    if "held_at" in d:
        v = parse_dt(d.get("held_at"))
        fields["held_at"] = iso(v) if v else None
    if "state" in d:
        if d["state"] not in LEAGUE_STATES:
            raise ApiError(422, "VALIDATION", "状态不合法")
        fields["state"] = d["state"]
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    conn.execute("UPDATE league_records SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [rid])
    audit(conn, ctx, "league_record.update", "league_record", rid, ",".join(fields.keys()))
    return {"ok": True}


@route("POST", r"/api/integrations/zhihui_tuandjian/sync")
def api_zhihui_sync(ctx):
    require_role_or_president(ctx, "secretary")
    conn = ctx["conn"]
    row = get_integration_row(conn, "zhihui_tuandjian")
    cfg = jload(row["config"], {}) if row else {}
    mode = row["mode"] if row else "manual"
    d = ctx["json"]
    items = d.get("items") if isinstance(d.get("items"), list) else None
    msg = ""
    added = skipped = 0
    try:
        if items is None:
            if mode == "manual":
                src_dir = resolve_data_dir(cfg.get("source_dir"), "data/imports/zhihui")
                fp = os.path.join(src_dir, "league_records.json")
                if not os.path.isfile(fp):
                    raise ApiError(409, "EMPTY", "未找到 data/imports/zhihui/league_records.json，或直接在团务台账登记")
                try:
                    parsed = json.loads(io.open(fp, encoding="utf-8").read())
                except Exception as e:
                    raise ApiError(422, "VALIDATION", "league_records.json 解析失败：%s" % str(e)[:80])
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                status = "已连接"
            elif mode == "http_api":
                endpoint = cfg.get("endpoint")
                if not endpoint:
                    raise ApiError(409, "NOT_CONFIGURED", "请先在对接平台为智慧团建填写中转接口地址（endpoint）")
                try:
                    st, ct, data = http_get_bytes(endpoint, token=cfg.get("token"), timeout=8, max_bytes=2 * 1024 * 1024)
                except Exception as e:
                    raise ApiError(502, "UPSTREAM", "读取智慧团建接口失败：%s" % short_err(e))
                try:
                    parsed = json.loads(data.decode("utf-8"))
                except Exception:
                    raise ApiError(502, "UPSTREAM", "智慧团建接口返回的不是合法 JSON")
                items = parsed.get("items") if isinstance(parsed, dict) else parsed
                status = "已连接"
        if items:
            for it in items[:200]:
                if not isinstance(it, dict):
                    skipped += 1
                    continue
                title = str(it.get("title") or "").strip()[:160]
                if not title:
                    skipped += 1
                    continue
                typ = it.get("type") if it.get("type") in LEAGUE_TYPES else "其他"
                held = parse_dt(it.get("held_at"))
                if conn.execute("SELECT 1 FROM league_records WHERE title=? AND type=?", (title, typ)).fetchone():
                    skipped += 1
                    continue
                conn.execute("INSERT INTO league_records(type,title,held_at,place,note,state,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                             (typ, title, iso(held) if held else None, str(it.get("place") or "")[:120], str(it.get("note") or "")[:500],
                              it.get("state") if it.get("state") in LEAGUE_STATES else "已完成", ctx["me"]["id"], iso(now())))
                added += 1
            msg = "智慧团建导入：新增 %d 条，重复/无效跳过 %d 条" % (added, skipped)
            status = "已连接"
        conn.execute("INSERT INTO integration_snapshots(code,title,payload,imported_by,created_at) VALUES (?,?,?,?,?)",
                     ("zhihui_tuandjian", "智慧团建同步", jdump({"added": added, "skipped": skipped, "items": [i for i in (items or []) if isinstance(i, dict)][:20]}), ctx["me"]["id"], iso(now())))
    except ApiError as e:
        log_integration_run(conn, ctx, "zhihui_tuandjian", "sync", "failed", e.message)
        raise
    conn.execute("UPDATE integrations SET last_sync_at=?, last_message=?, status=? WHERE code='zhihui_tuandjian'", (iso(now()), msg[:300], status))
    log_integration_run(conn, ctx, "zhihui_tuandjian", "sync", "ok", msg, detail=jdump({"added": added, "skipped": skipped}))
    audit(conn, ctx, "zhihui.sync", "integration", "zhihui_tuandjian", msg)
    return {"added": added, "skipped": skipped, "message": msg, "mode": mode}


# ------------------------------- 岗位工作台面板 ----------------------------
def panel_notices(conn, ctx, key, title, sub, where_sql, args=(), empty="暂无相关通知"):
    rows = conn.execute("SELECT * FROM notices WHERE " + where_sql + " ORDER BY COALESCE(published_at, created_at) DESC LIMIT 20", tuple(args)).fetchall()
    items = []
    for n in rows:
        if not can_view_notice(ctx, n):
            continue
        st = notice_stats(conn, n["id"])
        sub_txt = "%s · 归口 %s · 截止 %s" % (n["category"], POSITIONS.get(n["owner_code"], n["owner_code"]), (n["due_at"] or "—").replace("T", " ")[:16])
        if n["status"] in ("published", "closed"):
            extra = []
            if st["enabled"].get("confirm"):
                extra.append("已确认 %d/%d" % (st["confirmed"], st["total"]))
            if st["enabled"].get("submit"):
                extra.append("已交 %d" % (st["approved"] + st["submitted"]))
            if extra:
                sub_txt += " · " + " · ".join(extra)
        cls = "warn" if n["status"] == "pending_review" else ("ok" if n["status"] == "published" else "muted")
        items.append({"id": n["id"], "title": n["title"], "sub": sub_txt, "link": "#/notice/%d" % n["id"],
                      "pill": NOTICE_STATUS.get(n["status"], n["status"]), "pill_cls": cls})
    return {"key": key, "title": title, "sub": sub, "kind": "notice", "items": items, "empty": empty}


def panel_activities(conn, key, title, sub, where_sql, args=(), empty="暂无相关活动"):
    rows = conn.execute("SELECT * FROM activities WHERE " + where_sql + " ORDER BY COALESCE(start_at, created_at) DESC LIMIT 20", tuple(args)).fetchall()
    items = []
    for a in rows:
        items.append({"id": a["id"], "title": a["title"],
                      "sub": "%s · %s%s" % (a["type"], (a["start_at"] or "时间待定").replace("T", " ")[:16], (" · " + a["location"]) if a["location"] else ""),
                      "link": "#/activity/%d" % a["id"], "pill": ACT_STATUS.get(a["status"], a["status"]),
                      "pill_cls": "ok" if a["status"] == "published" else "muted"})
    return {"key": key, "title": title, "sub": sub, "kind": "activity", "items": items, "empty": empty}


def panel_tasks(conn, code, can_edit):
    rows = conn.execute("SELECT t.*, m.name creator_name FROM role_tasks t LEFT JOIN members m ON m.id=t.created_by WHERE t.code=? ORDER BY (CASE t.state WHEN '已完成' THEN 1 ELSE 0 END), COALESCE(t.due_at,'9999'), t.id DESC", (code,)).fetchall()
    items = [{"id": r["id"], "title": r["title"], "sub": " · ".join(x for x in [(r["detail"] or ""), (("登记人 " + r["creator_name"]) if r["creator_name"] else "")] if x),
              "state": r["state"], "due_at": r["due_at"], "pill": r["state"], "pill_cls": "ok" if r["state"] == "已完成" else "accent"} for r in rows]
    return {"key": "tasks", "title": "岗位待办与记录", "sub": "本岗位自行登记与跟进（不改动他人工作台）", "kind": "task",
            "can_add": bool(can_edit), "items": items, "empty": "暂无岗位待办，可在下方添加"}


@route("GET", r"/api/workbench/(?P<code>[a-z_]+)")
def api_workbench_role(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    code = ctx["params"]["code"]
    if code not in POSITIONS:
        raise ApiError(404, "NOT_FOUND", "岗位不存在")
    holds = code in me["codes"]
    if not (holds or me["is_president"] or me["is_supervisor"]):
        raise ApiError(403, "FORBIDDEN", "仅本岗位班委、班长或督导可查看该岗位工作台")
    can_act = bool(holds or me["is_president"])
    ti = term_info(conn)
    metrics = []
    sections = []
    integration = None

    def metric(label, value, sub=""):
        metrics.append({"label": label, "value": value, "sub": sub})

    def integ_of(ic):
        row = get_integration_row(conn, ic)
        return integration_to_json(row, me) if row else None

    if code == "president":
        pr = conn.execute("SELECT * FROM notices WHERE status='pending_review' ORDER BY id DESC").fetchall()
        pp = conn.execute("SELECT COUNT(*) c FROM photos WHERE review_state='pending_review'").fetchone()["c"]
        ao = conn.execute("SELECT * FROM appeals WHERE state IN ('待受理','已受理') ORDER BY id DESC LIMIT 20").fetchall()
        ex = conn.execute("SELECT r.*, p.caption, p.album_id FROM photo_export_requests r JOIN photos p ON p.id=r.photo_id WHERE r.state='pending' ORDER BY r.id DESC").fetchall()
        metric("待审通知", len(pr)); metric("待审照片", pp); metric("待处理诉求", len(ao)); metric("外发待审", len(ex))
        sections.append({"key": "pending_review", "title": "待我审核的通知", "sub": "重要 / 紧急 / 非全班通知需班长审核后发布", "kind": "review_notice",
                         "items": [{"id": n["id"], "title": n["title"], "sub": "%s · 归口 %s · 提交 %s" % (n["category"], POSITIONS.get(n["owner_code"], n["owner_code"]), (n["created_at"] or "")[:16].replace("T", " ")),
                                    "link": "#/notice/%d" % n["id"], "pill": n["urgency"], "pill_cls": "warn"} for n in pr], "empty": "没有待审核的通知"})
        sections.append({"key": "desk_appeals", "title": "诉求受理台", "sub": "24 小时内受理并按分类分派", "kind": "desk_appeal",
                         "items": [{"id": a["id"], "title": a["title"], "sub": "%s · %s · %s · 提交 %s" % (a["category"], a["state"], "匿名" if a["anonymous"] else "实名", (a["created_at"] or "")[:16].replace("T", " ")),
                                    "link": "#/appeal/%d" % a["id"], "pill": a["state"], "pill_cls": "warn" if a["state"] == "待受理" else "info", "can_accept": a["state"] == "待受理"} for a in ao], "empty": "没有待处理诉求"})
        chans = {c["code"]: c for c in ti["channels"]}
        sections.append({"key": "exports", "title": "外发待审", "sub": "按渠道审核：公众号→班长；学院新媒体→辅导员；团委新媒体→班导师", "kind": "export_review",
                         "items": [{"id": r["id"], "title": "%s · %s" % (r["no"], r["caption"] or "（无图注）"),
                                    "sub": "%s · 用途：%s · 申请人 %s" % (chans.get(r["channel"], {}).get("name", r["channel"]), r["purpose"], (conn.execute("SELECT name FROM members WHERE id=?", (r["requester_id"],)).fetchone() or {"name": ""})["name"]),
                                    "link": "#/album/%d" % r["album_id"], "pill": "待审核", "pill_cls": "warn"} for r in ex], "empty": "没有待审核的外发申请"})
        ints = conn.execute("SELECT * FROM integrations").fetchall()
        ints = sorted(ints, key=lambda r: INT_ORDER.index(r["code"]) if r["code"] in INT_ORDER else 99)
        sections.append({"key": "integrations", "title": "对接平台", "sub": "QQ 群相册 / 智慧团建 / PU 口袋校园 / 学校 OA", "kind": "link",
                         "items": [{"title": x["name"], "sub": "%s · %s" % (MODE_LABEL.get(x["mode"], x["mode"]), x["status"]), "link": "#/integrations", "pill": x["owner_code"] and POSITIONS.get(x["owner_code"], "") or "班长", "pill_cls": "accent"} for x in ints], "empty": ""})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "secretary":
        cnt_members = conn.execute("SELECT COUNT(*) c FROM members WHERE kind='student' AND political_status='团员'").fetchone()["c"]
        yq = conn.execute("SELECT COUNT(*) c FROM notices WHERE owner_code='secretary' AND title LIKE '%青年大学习%' AND status IN ('published','closed')").fetchone()["c"]
        tdr = conn.execute("SELECT COUNT(*) c FROM activities WHERE type='主题团日'").fetchone()["c"]
        cnt_rec = conn.execute("SELECT COUNT(*) c FROM league_records").fetchone()["c"]
        metric("团员", cnt_members); metric("青年大学习通知", yq); metric("主题团日", tdr); metric("团务记录", cnt_rec)
        integration = integ_of("zhihui_tuandjian")
        sections.append(panel_notices(conn, ctx, "youth_study", "青年大学习", "按通知回执统计完成情况，不作任何认定", "owner_code='secretary' AND title LIKE '%青年大学习%' AND status IN ('published','closed','pending_review')", (), "暂无青年大学习通知"))
        sections.append(panel_notices(conn, ctx, "league_notices", "团支部归口通知", "团支书归口发布的通知及回执进度", "owner_code='secretary' AND (title NOT LIKE '%青年大学习%' OR title IS NULL) AND status IN ('published','closed','pending_review')", (), "暂无团支部归口通知"))
        sections.append(panel_activities(conn, "league_acts", "主题团日活动", "主题团日活动的策划、签到与归档", "type='主题团日'", (), "暂无主题团日活动"))
        lrows = conn.execute("SELECT * FROM league_records ORDER BY COALESCE(held_at, created_at) DESC, id DESC LIMIT 20").fetchall()
        sections.append({"key": "league", "title": "团务台账", "sub": "主题团日 / 青年大学习 / 推优入党 / 组织生活会 / 团费 / 教育评议", "kind": "league", "can_add": can_act,
                         "states": LEAGUE_STATES, "items": [{"id": r["id"], "title": r["title"], "sub": "%s%s%s" % (r["type"], (" · " + r["held_at"].replace("T", " ")[:16]) if r["held_at"] else "", (" · " + r["place"]) if r["place"] else ""), "state": r["state"]} for r in lrows], "empty": "暂无团务记录"})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "academic":
        entries_now = []
        if ti["week"]:
            for r in conn.execute("SELECT * FROM timetable_entries ORDER BY day, slot, id").fetchall():
                if ti["week"] in jload(r["weeks_json"], []):
                    entries_now.append(tt_row_json(r))
        today_entries = timetable_today_entries(conn, ti)
        nt = conn.execute("SELECT COUNT(*) c FROM notices WHERE owner_code='academic' AND status IN ('published','closed','pending_review')").fetchone()["c"]
        ac = conn.execute("SELECT COUNT(*) c FROM activities WHERE type='学科竞赛与学业互助'").fetchone()["c"]
        metric("本周课程", len(entries_now), "第 %s 周" % ti["week"] if ti["week"] else "教学周未设置"); metric("今日课程", len(today_entries)); metric("学习类通知", nt); metric("学业互助活动", ac)
        sections.append({"key": "today_classes", "title": "今日课程", "sub": (ti["label"] or "") + " · 本周课程安排", "kind": "link",
                         "items": [{"title": e["course"], "sub": "%s–%s · %s · %s" % (e["start_time"], e["end_time"], e["teacher"], e["location"]), "link": "#/timetable", "pill": e["periods"] or e["slot_label"], "pill_cls": "accent"} for e in today_entries], "empty": "今天没有课"})
        sections.append({"key": "timetable_link", "title": "班级课表", "sub": "查看每周课表、切换教学周；可导入更新课程表", "kind": "link",
                         "items": [{"title": "打开班级课表", "sub": "第 %s 周 · 共 %d 门次" % (ti["week"], len(entries_now)), "link": "#/timetable", "pill": "查看", "pill_cls": "accent"}], "empty": ""})
        sections.append(panel_notices(conn, ctx, "acad_notices", "学习类通知", "学习委员归口的课程 / 考试 / 竞赛通知", "(owner_code='academic' OR category='学习考试') AND status IN ('published','closed','pending_review')", (), "暂无学习类通知"))
        sections.append(panel_activities(conn, "acad_acts", "学业互助活动", "答疑、备考分享、学科竞赛与学业帮扶", "type='学科竞赛与学业互助'", (), "暂无学业互助活动"))
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "organizer":
        pr = conn.execute("SELECT * FROM pu_records").fetchall()
        act_need = conn.execute("SELECT COUNT(*) c FROM activities WHERE status IN ('published','ongoing','wrapup')").fetchone()["c"]
        vol = conn.execute("SELECT COUNT(*) c FROM activities WHERE type IN ('志愿服务','参观实践')").fetchone()["c"]
        metric("PU 申报记录", len(pr)); metric("待申报", sum(1 for r in pr if r["state"] == "待申报")); metric("待签到/收尾活动", act_need); metric("志愿与实践活动", vol)
        integration = integ_of("pu_pocket")
        sections.append(panel_activities(conn, "organizer_acts", "待签到与收尾活动", "活动签到由组织委员 / 负责人 / 班长登记；补签须填原因", "status IN ('published','ongoing','wrapup')", (), "当前没有需要签到或收尾的活动"))
        sections.append(panel_activities(conn, "organizer_vol", "志愿服务与实践活动", "PU 第二课堂相关活动来源", "type IN ('志愿服务','参观实践')", (), "暂无志愿服务 / 实践活动"))
        sections.append({"key": "pu", "title": "PU 申报台账", "sub": "仅登记申报记录与状态，不认定学时 / 志愿时长", "kind": "pu", "can_add": can_act,
                         "states": PU_STATES, "categories": PU_CATS, "items": [{"id": r["id"], "title": r["item_name"], "sub": "%s%s%s" % (r["category"], (" · " + r["external_no"]) if r["external_no"] else "", (" · " + r["note"]) if r["note"] else ""), "state": r["state"], "activity_id": r["activity_id"], "note": r["note"] or "", "external_no": r["external_no"] or ""} for r in pr], "empty": "暂无 PU 申报记录"})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "publicity":
        pp = conn.execute("SELECT COUNT(*) c FROM photos WHERE review_state='pending_review'").fetchone()["c"]
        qp = conn.execute("SELECT COUNT(*) c FROM qq_album_items WHERE status='待导入'").fetchone()["c"]
        qi = conn.execute("SELECT COUNT(*) c FROM qq_album_items WHERE status='已导入'").fetchone()["c"]
        my_exp = conn.execute("SELECT COUNT(*) c FROM photo_export_requests WHERE state='pending' AND requester_id=?", (me["id"],)).fetchone()["c"]
        ac = conn.execute("SELECT COUNT(*) c FROM albums WHERE status != 'hidden'").fetchone()["c"]
        metric("待审照片", pp); metric("QQ 群相册待导入", qp, "已导入 %d" % qi); metric("我的外发申请", my_exp); metric("相册", ac)
        integration = integ_of("qq_group_album")
        sections.append({"key": "qq", "title": "QQ 群相册（26级软工2班通知群）", "sub": "读取群相册照片 → 分类 → 导入相册（先审后展示）", "kind": "link",
                         "items": [{"title": "进入 QQ 群相册导入", "sub": "待导入 %d 张 · 已导入 %d 张 · 接入方式：%s" % (qp, qi, MODE_LABEL.get(integration["mode"], integration["mode"]) if integration else "—"), "link": "#/qq-album", "pill": "去处理", "pill_cls": "accent"}], "empty": ""})
        sections.append({"key": "albums", "title": "相册与照片审核", "sub": "上传后先审后展示；原图仅宣传委员 / 班长 / 督导可下并留痕", "kind": "link",
                         "items": [{"title": "待审照片 %d 张" % pp, "sub": "进入相册逐张通过 / 退回", "link": "#/albums", "pill": "审核", "pill_cls": "warn" if pp else "ok"}], "empty": ""})
        exp_rows = conn.execute("SELECT r.*, p.caption FROM photo_export_requests r JOIN photos p ON p.id=r.photo_id WHERE r.requester_id=? ORDER BY r.id DESC LIMIT 10", (me["id"],)).fetchall()
        sections.append({"key": "my_exports", "title": "我的外发申请", "sub": "入镜许可未确认或受限照片会被拦截；通过后生成水印版", "kind": "link",
                         "items": [{"title": "%s · %s" % (r["no"], r["caption"] or "（无图注）"), "sub": "用途：%s · %s" % (r["purpose"], {"pending": "待审核", "approved": "已通过", "rejected": "已驳回"}.get(r["state"], r["state"])), "link": "#/albums", "pill": {"pending": "待审核", "approved": "已通过", "rejected": "已驳回"}.get(r["state"], r["state"]), "pill_cls": "ok" if r["state"] == "approved" else ("warn" if r["state"] == "pending" else "danger")} for r in exp_rows], "empty": "暂无外发申请"})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "life":
        ln = conn.execute("SELECT COUNT(*) c FROM notices WHERE owner_code='life' AND status IN ('published','closed')").fetchone()["c"]
        la = conn.execute("SELECT * FROM appeals WHERE category='生活后勤' OR handler_code='life' ORDER BY id DESC LIMIT 20").fetchall()
        metric("生活后勤通知", ln); metric("生活类诉求", len(la), "办理中 %d" % sum(1 for a in la if a["state"] in ("已受理", "已反馈"))); metric("岗位待办", conn.execute("SELECT COUNT(*) c FROM role_tasks WHERE code='life' AND state='待办'").fetchone()["c"])
        sections.append(panel_notices(conn, ctx, "life_notices", "生活后勤通知", "归口生活委员的通知与回执进度", "(owner_code='life' OR category='生活后勤') AND status IN ('published','closed','pending_review')", (), "暂无生活后勤通知"))
        sections.append({"key": "life_appeals", "title": "生活类诉求", "sub": "诉求按分类默认归口生活委员办理；匿名诉求不显示提交人", "kind": "appeal",
                         "items": [{"id": a["id"], "title": a["title"], "sub": "%s · %s · 提交 %s" % (a["category"], "匿名" if a["anonymous"] else "实名", (a["created_at"] or "")[:16].replace("T", " ")), "link": "#/appeal/%d" % a["id"], "pill": a["state"], "pill_cls": "ok" if a["state"] in ("已归档", "已反馈") else "warn"} for a in la], "empty": "暂无生活类诉求"})
        sections.append({"key": "life_note", "title": "说明：班费与宿舍台账", "sub": "二期受限台账边界", "kind": "note", "items": [], "note": "班费账本（会计 / 出纳分离）与宿舍走访、夜不归宿日 / 零报告属二期受限台账（S3 / S4），本期只保留职责入口，不建公开台账；涉及个人宿舍矛盾、违纪举报请走线下渠道。"})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "psych":
        pn = conn.execute("SELECT COUNT(*) c FROM notices WHERE owner_code='psych' OR category='心理'").fetchone()["c"]
        pa = conn.execute("SELECT COUNT(*) c FROM activities WHERE type='心理健康活动'").fetchone()["c"]
        metric("心理类通知", pn); metric("心理健康活动", pa); metric("岗位待办", conn.execute("SELECT COUNT(*) c FROM role_tasks WHERE code='psych' AND state='待办'").fetchone()["c"])
        sections.append(panel_notices(conn, ctx, "psych_notices", "心理类通知", "心理委员归口的科普与心理班会通知", "(owner_code='psych' OR category='心理') AND status IN ('published','closed','pending_review')", (), "暂无心理类通知"))
        sections.append(panel_activities(conn, "psych_acts", "心理健康活动", "心理班会、科普宣传等心理健康活动", "type='心理健康活动'", (), "暂无心理健康活动"))
        sections.append({"key": "psych_note", "title": "边界说明", "sub": "隐私保护优先", "kind": "note", "items": [], "note": "心理委员职责限于科普、日常关怀与谈话，不诊断、不评估、不承担后续责任；心理困扰、情绪危机请走线下（心理委员 / 辅导员），不进公开台账；心理事件台账属二期 S4 受限库。"})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "arts":
        acts = conn.execute("SELECT * FROM activities WHERE type='班级团建' OR title LIKE '%文艺%' OR title LIKE '%晚会%' OR title LIKE '%合唱%' OR title LIKE '%才艺%' OR title LIKE '%歌手%' OR title LIKE '%节日%' ORDER BY COALESCE(start_at, created_at) DESC LIMIT 20").fetchall()
        outs = conn.execute("SELECT o.*, a.title act_title FROM activity_outputs o JOIN activities a ON a.id=o.activity_id ORDER BY o.id DESC LIMIT 12").fetchall()
        metric("文艺 / 团建活动", len(acts)); metric("活动产出素材", len(outs)); metric("岗位待办", conn.execute("SELECT COUNT(*) c FROM role_tasks WHERE code='arts' AND state='待办'").fetchone()["c"])
        sections.append({"key": "arts_acts", "title": "文艺与团建活动", "sub": "晚会、合唱、才艺、节日活动与班级团建", "kind": "activity", "items": [{"id": a["id"], "title": a["title"], "sub": "%s · %s" % (a["type"], (a["start_at"] or "时间待定").replace("T", " ")[:16] if a["start_at"] else "时间待定"), "link": "#/activity/%d" % a["id"], "pill": ACT_STATUS.get(a["status"], a["status"]), "pill_cls": "ok" if a["status"] == "published" else "muted"} for a in acts], "empty": "暂无文艺 / 团建活动"})
        sections.append({"key": "arts_outputs", "title": "活动产出素材（移交宣传）", "sub": "通讯稿 / 总结等文字素材，图片见相册", "kind": "link", "items": [{"title": o["title"] or ("（未命名" + o["type"] + "）"), "sub": "%s · %s · %s" % (o["act_title"], o["type"], (o["created_at"] or "")[:16].replace("T", " ")), "link": "#/activity/%d" % o["activity_id"], "pill": o["type"], "pill_cls": "accent"} for o in outs], "empty": "暂无活动产出"})
        sections.append(panel_tasks(conn, code, can_act))

    elif code == "sports":
        sn = conn.execute("SELECT COUNT(*) c FROM notices WHERE owner_code='sports' OR category='体育'").fetchone()["c"]
        sp = conn.execute("SELECT * FROM activities WHERE type='文体赛事' OR title LIKE '%运动%' OR title LIKE '%跑%' OR title LIKE '%球%' OR title LIKE '%体育%' ORDER BY COALESCE(start_at, created_at) DESC LIMIT 20").fetchall()
        metric("体育类通知", sn); metric("文体赛事活动", len(sp)); metric("岗位待办", conn.execute("SELECT COUNT(*) c FROM role_tasks WHERE code='sports' AND state='待办'").fetchone()["c"])
        sections.append(panel_notices(conn, ctx, "sports_notices", "体育类通知", "体育委员归口的赛事、校园跑与体测提醒", "(owner_code='sports' OR category='体育') AND status IN ('published','closed','pending_review')", (), "暂无体育类通知"))
        sections.append({"key": "sports_acts", "title": "文体赛事活动", "sub": "校运会、晨跑、球类赛事与运动团建", "kind": "activity", "items": [{"id": a["id"], "title": a["title"], "sub": "%s · %s" % (a["type"], (a["start_at"] or "时间待定").replace("T", " ")[:16]) if a["start_at"] else "%s · 时间待定" % a["type"], "link": "#/activity/%d" % a["id"], "pill": ACT_STATUS.get(a["status"], a["status"]), "pill_cls": "ok" if a["status"] == "published" else "muted"} for a in sp], "empty": "暂无文体赛事活动"})
        sections.append({"key": "sports_note", "title": "安全提醒", "sub": "不认定体测 / 体育成绩", "kind": "note", "items": [], "note": "运动前做好热身与安全提醒；无安全预案不组织高风险活动；体育委员只做提醒和记录，不认定体测 / 体育成绩，不存体测成绩明细。"})
        sections.append(panel_tasks(conn, code, can_act))

    return {"code": code, "post": POSITIONS[code], "duty": ROLE_DUTY.get(code, ""), "boundary": ROLE_BOUNDARY.get(code, ""),
            "metrics": metrics, "integration": integration, "sections": sections,
            "perms": {"holds": holds, "can_act": can_act, "readonly": not can_act}}


@route("POST", r"/api/workbench/(?P<code>[a-z_]+)/tasks")
def api_role_task_create(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    code = ctx["params"]["code"]
    if code not in POSITIONS:
        raise ApiError(404, "NOT_FOUND", "岗位不存在")
    if not (me["is_president"] or code in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅本岗位班委或班长可登记岗位待办")
    d = ctx["json"]
    title = (d.get("title") or "").strip()[:120]
    if not title:
        raise ApiError(422, "VALIDATION", "请填写待办内容")
    due = parse_dt(d.get("due_at"))
    cur = conn.execute("INSERT INTO role_tasks(code,title,detail,due_at,state,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
                       (code, title, (d.get("detail") or "").strip()[:500], iso(due) if due else None, "待办", me["id"], iso(now())))
    audit(conn, ctx, "role_task.create", "role_task", cur.lastrowid, code + "：" + title[:40])
    return {"id": cur.lastrowid}


@route("PATCH", r"/api/workbench/tasks/(?P<id>\d+)")
def api_role_task_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    tid = int(ctx["params"]["id"])
    t = conn.execute("SELECT * FROM role_tasks WHERE id=?", (tid,)).fetchone()
    if not t:
        raise ApiError(404, "NOT_FOUND", "岗位待办不存在")
    if not (me["is_president"] or t["code"] in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅本岗位班委或班长可修改该待办")
    state = ctx["json"].get("state")
    if state not in ("待办", "已完成"):
        raise ApiError(422, "VALIDATION", "状态不合法")
    conn.execute("UPDATE role_tasks SET state=?, completed_at=? WHERE id=?", (state, iso(now()) if state == "已完成" else None, tid))
    audit(conn, ctx, "role_task.update", "role_task", tid, state)
    return {"ok": True}


def seed_league_pu_demo(conn, t, today):
    """兼容旧函数名：仅保留真实团务记录，不写入任何演示 PU 记录。"""
    if conn.execute("SELECT 1 FROM league_records LIMIT 1").fetchone():
        return
    sec = find_member_by_code(conn, "secretary")
    conn.execute("INSERT INTO league_records(type,title,held_at,place,note,state,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                 ("推优入党", "2026 年秋季学期入党推优大会", "2026-10-28T15:50:00", "河海大学江宁校区致高楼 A508",
                  "应到 27 人、实到 27 人；推优名额 4 名，候选人 16 名，经无记名投票产生；结果已按程序公示并报学院团委备案。",
                  "已完成", sec, t))


# ============================================================================
# 资料文件 / 网址管理 / 相册 CRUD / 群相册上传
# ============================================================================
def request_form(ctx):
    if ctx.get("form") is not None:
        return ctx.get("form") or {}
    return ctx.get("json") or {}


def request_files(ctx, preferred=("file", "files")):
    files = ctx.get("files") or {}
    for key in preferred:
        if files.get(key):
            return files[key]
    out = []
    for arr in files.values():
        out.extend(arr or [])
    return out


def decode_json_upload(ctx):
    d = ctx.get("json") or {}
    raw = d.get("data") or d.get("content_base64") or ""
    if not raw:
        return None, None, None
    raw = str(raw)
    if raw.startswith("data:") and "," in raw:
        head, raw = raw.split(",", 1)
        mime = head[5:].split(";")[0]
    else:
        mime = None
    try:
        blob = base64.b64decode(raw)
    except Exception:
        raise ApiError(422, "VALIDATION", "文件内容无法解析（需 base64 或 multipart 上传）")
    return blob, str(d.get("filename") or d.get("file_name") or "file"), mime


def doc_visible(ctx, row):
    me = ctx["me"]
    if row["visibility"] == "全班":
        return True
    return bool(me["is_committee"] or me["is_supervisor"] or me["is_president"])


def document_json(conn, ctx, r):
    me = ctx["me"]
    up = conn.execute("SELECT name FROM members WHERE id=?", (r["uploaded_by"],)).fetchone() if r["uploaded_by"] else None
    can = bool(me["is_president"] or (me["is_committee"] and (r["owner_code"] in me["codes"] or r["uploaded_by"] == me["id"])))
    act = conn.execute("SELECT title FROM activities WHERE id=?", (r["activity_id"],)).fetchone() if r["activity_id"] else None
    return {
        "id": r["id"], "title": r["title"], "category": r["category"], "owner_code": r["owner_code"],
        "owner_name": POSITIONS.get(r["owner_code"], ""), "description": r["description"] or "",
        "notice_id": r["notice_id"], "activity_id": r["activity_id"], "activity_title": act["title"] if act else "",
        "visibility": r["visibility"] or "全班", "file_name": r["file_name"],
        "mime": r["mime"] or "application/octet-stream", "size": r["size"] or 0,
        "uploaded_by": r["uploaded_by"], "uploader_name": up["name"] if up else "系统",
        "created_at": r["created_at"], "updated_at": r["updated_at"],
        "download_url": "/api/documents/%d/download" % r["id"],
        "preview_url": "/api/documents/%d/download?inline=1" % r["id"],
        "can_manage": can, "can_delete": can,
        "is_image": (r["mime"] or "").startswith("image/"), "is_pdf": (r["mime"] or "") == "application/pdf",
    }


def get_document(conn, did):
    r = conn.execute("SELECT * FROM documents WHERE id=?", (did,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "文件不存在")
    return r


@route("GET", r"/api/documents")
def api_documents(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    q = ctx["query"]
    category = (q.get("category", [""])[0] or "").strip()
    owner = (q.get("owner_code", [""])[0] or "").strip()
    kw = (q.get("q", [""])[0] or "").strip()
    notice_id = q.get("notice_id", [""])[0]
    activity_id = q.get("activity_id", [""])[0]
    rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC, id DESC").fetchall()
    vis = [r for r in rows if doc_visible(ctx, r)]
    items = [r for r in vis if (not category or r["category"] == category) and (not owner or r["owner_code"] == owner)
             and (not notice_id or str(r["notice_id"] or "") == str(notice_id))
             and (not activity_id or str(r["activity_id"] or "") == str(activity_id))
             and (not kw or kw.lower() in ((r["title"] or "") + " " + (r["description"] or "") + " " + (r["file_name"] or "")).lower())]
    cat_counts = {c: sum(1 for r in vis if r["category"] == c) for c in DOC_CATS}
    owner_counts = {c: sum(1 for r in vis if r["owner_code"] == c) for c in POSITIONS}
    my_codes = [c for c in me["codes"] if c in COMMITTEE]
    return {
        "documents": [document_json(conn, ctx, r) for r in items],
        "total": len(items),
        "stats": {"total": len(vis), "bytes": sum((r["size"] or 0) for r in vis),
                  "categories": sum(1 for c in DOC_CATS if cat_counts.get(c)),
                  "owners": sum(1 for c in POSITIONS if owner_counts.get(c)),
                  "linked_activity": sum(1 for r in vis if r["activity_id"])},
        "categories": DOC_CATS,
        "category_owners": {c: {"code": DOC_CAT_OWNER[c], "label": POSITIONS.get(DOC_CAT_OWNER[c], DOC_CAT_OWNER[c])} for c in DOC_CATS},
        "cat_counts": cat_counts,
        "owners": [{"code": c, "label": POSITIONS[c]} for c in POSITIONS],
        "my_codes": my_codes,
        "perms": {"can_upload": bool(my_codes), "is_president": bool(me["is_president"]),
                  "can_manage_all": bool(me["is_president"])},
        "notice_id": notice_id or None,
        "activity_id": activity_id or None,
    }


@route("POST", r"/api/documents")
def api_document_upload(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    if not me["is_committee"]:
        raise ApiError(403, "FORBIDDEN", "仅班委可按岗位职责上传文件")
    f = request_form(ctx)
    files = request_files(ctx)
    if files:
        up = files[0]
        blob, fname, mime = up["data"], up["filename"], up.get("content_type")
    else:
        blob, fname, mime = decode_json_upload(ctx)
    if not blob:
        raise ApiError(422, "VALIDATION", "请选择要上传的文件")
    if len(blob) > 20 * 1024 * 1024:
        raise ApiError(413, "TOO_LARGE", "单个文件不能超过 20MB")
    fname = os.path.basename(str(fname or "file"))[:180]
    ext = os.path.splitext(fname)[1].lower()
    if ext in DOC_BLOCKED_EXT:
        raise ApiError(422, "VALIDATION", "不支持上传可执行文件（%s）" % ext)
    my_codes = [c for c in me["codes"] if c in COMMITTEE]
    cat = str(f.get("category") or "").strip()
    owner = str(f.get("owner_code") or "").strip()
    if not cat and not owner:
        owner = my_codes[0]
        cat = (DOC_ROLE_CATS.get(owner) or ["其他"])[0]
    elif not cat:
        cat = (DOC_ROLE_CATS.get(owner) or ["其他"])[0]
    elif not owner:
        owner = DOC_CAT_OWNER.get(cat, "president") if me["is_president"] else my_codes[0]
    if cat not in DOC_CATS:
        raise ApiError(422, "VALIDATION", "资料分类不合法")
    if owner not in COMMITTEE:
        raise ApiError(422, "VALIDATION", "归口岗位不合法")
    if not me["is_president"]:
        if owner not in my_codes:
            raise ApiError(403, "FORBIDDEN", "只能以本人班委岗位归口上传文件")
        if cat not in (DOC_ROLE_CATS.get(owner, []) + ["其他"]):
            raise ApiError(403, "FORBIDDEN", "该资料分类不属于%s职责范围" % POSITIONS.get(owner, owner))
    title = str(f.get("title") or "").strip()[:120] or os.path.splitext(fname)[0][:120] or "未命名资料"
    desc = str(f.get("description") or "").strip()[:600]
    visibility = f.get("visibility") if f.get("visibility") in ("全班", "班委") else ("班委" if cat == "心理材料" else "全班")
    notice_id = f.get("notice_id")
    if notice_id not in (None, "", "0", 0):
        try:
            notice_id = int(notice_id)
        except Exception:
            raise ApiError(422, "VALIDATION", "关联通知编号不合法")
        n = conn.execute("SELECT * FROM notices WHERE id=?", (notice_id,)).fetchone()
        if not n:
            raise ApiError(404, "NOT_FOUND", "关联通知不存在")
        if not (n["owner_code"] in me["codes"] or me["is_president"]):
            raise ApiError(403, "FORBIDDEN", "只能给本人归口或班长可管理的通知添加附件")
    else:
        notice_id = None
    activity_id = f.get("activity_id")
    if activity_id not in (None, "", "0", 0, "none"):
        try:
            activity_id = int(activity_id)
        except Exception:
            raise ApiError(422, "VALIDATION", "关联活动编号不合法")
        if not conn.execute("SELECT 1 FROM activities WHERE id=?", (activity_id,)).fetchone():
            raise ApiError(404, "NOT_FOUND", "关联活动不存在")
    else:
        activity_id = None
    rel = save_upload_file(blob, "docs/" + owner, fname)
    mime = mime or mimetypes.guess_type(fname)[0] or "application/octet-stream"
    now_s = iso(now())
    cur = conn.execute(
        """INSERT INTO documents(title,category,owner_code,description,notice_id,activity_id,visibility,file_path,file_name,mime,size,uploaded_by,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (title, cat, owner, desc, notice_id, activity_id, visibility, rel, fname, mime, len(blob), me["id"], now_s, now_s),
    )
    audit(conn, ctx, "document.upload", "document", cur.lastrowid, title[:80])
    row = conn.execute("SELECT * FROM documents WHERE id=?", (cur.lastrowid,)).fetchone()
    return {"id": cur.lastrowid, "document": document_json(conn, ctx, row)}


@route("PATCH", r"/api/documents/(?P<id>\d+)")
def api_document_update(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    did = int(ctx["params"]["id"])
    r = get_document(conn, did)
    can = me["is_president"] or (me["is_committee"] and (r["owner_code"] in me["codes"] or r["uploaded_by"] == me["id"]))
    if not can:
        raise ApiError(403, "FORBIDDEN", "仅上传人、归口班委或班长可修改")
    f = request_form(ctx)
    fields = {}
    if "title" in f:
        title = str(f.get("title") or "").strip()[:120]
        if not title:
            raise ApiError(422, "VALIDATION", "标题不能为空")
        fields["title"] = title
    if "description" in f:
        fields["description"] = str(f.get("description") or "").strip()[:600]
    if "category" in f:
        cat = str(f.get("category") or "").strip()
        if cat not in DOC_CATS:
            raise ApiError(422, "VALIDATION", "资料分类不合法")
        owner_for_cat = r["owner_code"]
        if not me["is_president"] and cat not in (DOC_ROLE_CATS.get(owner_for_cat, []) + ["其他"]):
            raise ApiError(403, "FORBIDDEN", "该分类不属于%s职责范围" % POSITIONS.get(owner_for_cat, owner_for_cat))
        fields["category"] = cat
    if "visibility" in f and f.get("visibility") in ("全班", "班委"):
        fields["visibility"] = f.get("visibility")
    if "activity_id" in f:
        aid_raw = f.get("activity_id")
        if aid_raw in (None, "", "0", 0, "none"):
            fields["activity_id"] = None
        else:
            try:
                aid_val = int(aid_raw)
            except Exception:
                raise ApiError(422, "VALIDATION", "关联活动编号不合法")
            if not conn.execute("SELECT 1 FROM activities WHERE id=?", (aid_val,)).fetchone():
                raise ApiError(404, "NOT_FOUND", "关联活动不存在")
            fields["activity_id"] = aid_val
    files = request_files(ctx)
    if files:
        up = files[0]
        blob, fname, mime = up["data"], os.path.basename(up["filename"] or "file")[:180], up.get("content_type")
        if len(blob) > 20 * 1024 * 1024:
            raise ApiError(413, "TOO_LARGE", "单个文件不能超过 20MB")
        if os.path.splitext(fname)[1].lower() in DOC_BLOCKED_EXT:
            raise ApiError(422, "VALIDATION", "不支持上传可执行文件")
        old = os.path.normpath(os.path.join(UPLOAD_DIR, r["file_path"] or ""))
        rel = save_upload_file(blob, "docs/" + r["owner_code"], fname)
        if r["file_path"] and safe_under(UPLOAD_DIR, old) and os.path.isfile(old):
            try: os.remove(old)
            except Exception: pass
        fields.update({"file_path": rel, "file_name": fname, "mime": mime or mimetypes.guess_type(fname)[0] or "application/octet-stream", "size": len(blob)})
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    fields["updated_at"] = iso(now())
    conn.execute("UPDATE documents SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [did])
    audit(conn, ctx, "document.update", "document", did, ",".join(fields.keys()))
    row = get_document(conn, did)
    return {"ok": True, "document": document_json(conn, ctx, row)}


@route("DELETE", r"/api/documents/(?P<id>\d+)")
def api_document_delete(ctx):
    require(ctx)
    conn = ctx["conn"]
    me = ctx["me"]
    did = int(ctx["params"]["id"])
    r = get_document(conn, did)
    can = me["is_president"] or (me["is_committee"] and (r["owner_code"] in me["codes"] or r["uploaded_by"] == me["id"]))
    if not can:
        raise ApiError(403, "FORBIDDEN", "仅上传人、归口班委或班长可删除")
    fp = os.path.normpath(os.path.join(UPLOAD_DIR, r["file_path"] or ""))
    if r["file_path"] and safe_under(UPLOAD_DIR, fp) and os.path.isfile(fp):
        try: os.remove(fp)
        except Exception: pass
    conn.execute("DELETE FROM documents WHERE id=?", (did,))
    audit(conn, ctx, "document.delete", "document", did, r["title"][:80])
    return {"ok": True}


@route("GET", r"/api/documents/(?P<id>\d+)/download")
def api_document_download(ctx):
    require(ctx)
    conn = ctx["conn"]
    did = int(ctx["params"]["id"])
    r = get_document(conn, did)
    if not doc_visible(ctx, r):
        raise ApiError(403, "FORBIDDEN", "该资料仅班委与督导可见")
    fp = os.path.normpath(os.path.join(UPLOAD_DIR, r["file_path"] or ""))
    if not r["file_path"] or not safe_under(UPLOAD_DIR, fp) or not os.path.isfile(fp):
        raise ApiError(404, "NOT_FOUND", "文件已丢失")
    with open(fp, "rb") as fh:
        blob = fh.read()
    inline = ctx["query"].get("inline", [""])[0] in ("1", "true", "yes")
    ctype = r["mime"] or "application/octet-stream"
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", r["file_name"] or "file")
    disp = "inline" if inline and (ctype.startswith("image/") or ctype == "application/pdf" or ctype.startswith("text/")) else "attachment"
    headers = {"Content-Disposition": "%s; filename=\"%s\"; filename*=UTF-8''%s" % (disp, ascii_name, quote(r["file_name"] or "file")),
               "Cache-Control": "private, max-age=60"}
    return Raw(blob, ctype, headers)


# ------------------------------- 网址管理 -----------------------------------
def normalize_link_url(raw):
    u = str(raw or "").strip()
    if not u:
        raise ApiError(422, "VALIDATION", "请填写网址")
    if len(u) > 500:
        raise ApiError(422, "VALIDATION", "网址过长")
    if "://" not in u:
        u = "https://" + u
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ApiError(422, "VALIDATION", "仅支持 http / https 网址")
    if any(ch in u for ch in ("\n", "\r", " ", "\t")):
        raise ApiError(422, "VALIDATION", "网址不能包含空白字符")
    return u


def link_can_manage(me, row):
    if me["is_president"]:
        return True
    return bool(me["is_committee"] and (row["created_by"] == me["id"] or (row["owner_code"] and row["owner_code"] in me["codes"])))


def link_json(conn, ctx, r):
    me = ctx["me"]
    creator = conn.execute("SELECT name FROM members WHERE id=?", (r["created_by"],)).fetchone() if r["created_by"] else None
    return {
        "id": r["id"], "title": r["title"], "url": r["url"], "category": r["category"] or "其他",
        "description": r["description"] or "", "owner_code": r["owner_code"] or "",
        "owner_name": POSITIONS.get(r["owner_code"], "") if r["owner_code"] else "",
        "sort_order": r["sort_order"] or 0, "pinned": bool(r["pinned"]), "click_count": r["click_count"] or 0,
        "creator_name": creator["name"] if creator else "系统", "created_at": r["created_at"], "updated_at": r["updated_at"],
        "can_manage": link_can_manage(me, r),
    }


@route("GET", r"/api/links")
def api_links(ctx):
    require(ctx)
    conn = ctx["conn"]
    q = ctx["query"]
    cat = (q.get("category", [""])[0] or "").strip()
    kw = (q.get("q", [""])[0] or "").strip().lower()
    rows = conn.execute("SELECT * FROM links ORDER BY pinned DESC, sort_order DESC, id ASC").fetchall()
    items = [r for r in rows if (not cat or r["category"] == cat)
             and (not kw or kw in ((r["title"] or "") + " " + (r["description"] or "") + " " + (r["url"] or "")).lower())]
    cat_counts = {c: sum(1 for r in rows if r["category"] == c) for c in LINK_CATS}
    return {"links": [link_json(conn, ctx, r) for r in items], "total": len(items),
            "stats": {"total": len(rows), "pinned": sum(1 for r in rows if r["pinned"]),
                      "categories": sum(1 for c in LINK_CATS if cat_counts.get(c)),
                      "clicks": sum((r["click_count"] or 0) for r in rows)},
            "categories": LINK_CATS, "cat_counts": cat_counts,
            "perms": {"can_add": bool(ctx["me"]["is_committee"]), "is_president": bool(ctx["me"]["is_president"])},
            "my_codes": [c for c in ctx["me"]["codes"] if c in COMMITTEE]}


@route("POST", r"/api/links")
def api_link_create(ctx):
    require(ctx)
    if not ctx["me"]["is_committee"]:
        raise ApiError(403, "FORBIDDEN", "仅班委可添加常用网址")
    conn = ctx["conn"]; me = ctx["me"]; d = ctx["json"]
    title = str(d.get("title") or "").strip()[:80]
    if not title:
        raise ApiError(422, "VALIDATION", "请填写网址名称")
    url = normalize_link_url(d.get("url"))
    if conn.execute("SELECT 1 FROM links WHERE url=?", (url,)).fetchone():
        raise ApiError(409, "DUPLICATE", "该网址已存在")
    cat = d.get("category") if d.get("category") in LINK_CATS else "其他"
    my_codes = [c for c in me["codes"] if c in COMMITTEE]
    owner = str(d.get("owner_code") or "").strip() or my_codes[0]
    if owner not in COMMITTEE:
        raise ApiError(422, "VALIDATION", "归口岗位不合法")
    if not me["is_president"] and owner not in my_codes:
        raise ApiError(403, "FORBIDDEN", "只能以本人班委岗位归口添加网址")
    desc = str(d.get("description") or "").strip()[:300]
    pinned = 1 if d.get("pinned") else 0
    try:
        sort_order = int(d.get("sort_order") or 0)
    except Exception:
        sort_order = 0
    t = iso(now())
    cur = conn.execute(
        """INSERT INTO links(title,url,category,description,owner_code,sort_order,pinned,click_count,created_by,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (title, url, cat, desc, owner, sort_order, pinned, 0, me["id"], t, t),
    )
    audit(conn, ctx, "link.create", "link", cur.lastrowid, title[:60] + " " + url[:120])
    row = conn.execute("SELECT * FROM links WHERE id=?", (cur.lastrowid,)).fetchone()
    return {"id": cur.lastrowid, "link": link_json(conn, ctx, row)}


@route("PATCH", r"/api/links/(?P<id>\d+)")
def api_link_update(ctx):
    require(ctx)
    conn = ctx["conn"]; me = ctx["me"]; lid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM links WHERE id=?", (lid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "网址不存在")
    if not link_can_manage(me, r):
        raise ApiError(403, "FORBIDDEN", "仅创建人、归口班委或班长可修改")
    d = ctx["json"]; fields = {}
    if "title" in d:
        title = str(d.get("title") or "").strip()[:80]
        if not title:
            raise ApiError(422, "VALIDATION", "网址名称不能为空")
        fields["title"] = title
    if "url" in d:
        url = normalize_link_url(d.get("url"))
        if conn.execute("SELECT 1 FROM links WHERE url=? AND id<>?", (url, lid)).fetchone():
            raise ApiError(409, "DUPLICATE", "该网址已存在")
        fields["url"] = url
    if "category" in d:
        if d.get("category") not in LINK_CATS:
            raise ApiError(422, "VALIDATION", "分类不合法")
        fields["category"] = d["category"]
    if "description" in d:
        fields["description"] = str(d.get("description") or "").strip()[:300]
    if "pinned" in d:
        fields["pinned"] = 1 if d.get("pinned") else 0
    if "sort_order" in d:
        try: fields["sort_order"] = int(d.get("sort_order") or 0)
        except Exception: raise ApiError(422, "VALIDATION", "排序值应为整数")
    if "owner_code" in d:
        owner = str(d.get("owner_code") or "").strip()
        if owner not in COMMITTEE:
            raise ApiError(422, "VALIDATION", "归口岗位不合法")
        if not me["is_president"] and owner not in me["codes"]:
            raise ApiError(403, "FORBIDDEN", "只能归口到本人班委岗位")
        fields["owner_code"] = owner
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    fields["updated_at"] = iso(now())
    conn.execute("UPDATE links SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [lid])
    audit(conn, ctx, "link.update", "link", lid, ",".join(fields.keys()))
    row = conn.execute("SELECT * FROM links WHERE id=?", (lid,)).fetchone()
    return {"ok": True, "link": link_json(conn, ctx, row)}


@route("DELETE", r"/api/links/(?P<id>\d+)")
def api_link_delete(ctx):
    require(ctx)
    conn = ctx["conn"]; me = ctx["me"]; lid = int(ctx["params"]["id"])
    r = conn.execute("SELECT * FROM links WHERE id=?", (lid,)).fetchone()
    if not r:
        raise ApiError(404, "NOT_FOUND", "网址不存在")
    if not link_can_manage(me, r):
        raise ApiError(403, "FORBIDDEN", "仅创建人、归口班委或班长可删除")
    conn.execute("DELETE FROM links WHERE id=?", (lid,))
    audit(conn, ctx, "link.delete", "link", lid, r["title"][:60])
    return {"ok": True}


@route("POST", r"/api/links/(?P<id>\d+)/click")
def api_link_click(ctx):
    require(ctx)
    conn = ctx["conn"]; lid = int(ctx["params"]["id"])
    if not conn.execute("SELECT 1 FROM links WHERE id=?", (lid,)).fetchone():
        raise ApiError(404, "NOT_FOUND", "网址不存在")
    conn.execute("UPDATE links SET click_count=COALESCE(click_count,0)+1 WHERE id=?", (lid,))
    return {"ok": True}


# ------------------------------- 相册扩展 CRUD -------------------------------
@route("PATCH", r"/api/albums/(?P<id>\d+)")
def api_album_update(ctx):
    require(ctx)
    conn = ctx["conn"]; me = ctx["me"]; aid = int(ctx["params"]["id"])
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (aid,)).fetchone()
    if not alb:
        raise ApiError(404, "NOT_FOUND", "相册不存在")
    if not (me["is_president"] or "publicity" in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可管理相册")
    d = ctx["json"]; fields = {}
    if "title" in d:
        title = str(d.get("title") or "").strip()[:80]
        if not title:
            raise ApiError(422, "VALIDATION", "相册名不能为空")
        fields["title"] = title
    if "cover_photo_id" in d:
        v = d.get("cover_photo_id")
        if v in (None, "", 0, "0"):
            fields["cover_photo_id"] = None
        else:
            ph = conn.execute("SELECT id FROM photos WHERE id=? AND album_id=?", (int(v), aid)).fetchone()
            if not ph:
                raise ApiError(422, "VALIDATION", "封面照片必须属于该相册")
            fields["cover_photo_id"] = int(v)
    if "status" in d and d.get("status") in ("normal", "readonly"):
        fields["status"] = d.get("status")
    if not fields:
        raise ApiError(422, "VALIDATION", "没有可更新的内容")
    conn.execute("UPDATE albums SET " + ", ".join(k + "=?" for k in fields) + " WHERE id=?", list(fields.values()) + [aid])
    audit(conn, ctx, "album.update", "album", aid, ",".join(fields.keys()))
    return {"ok": True}


@route("DELETE", r"/api/albums/(?P<id>\d+)")
def api_album_delete(ctx):
    require(ctx)
    conn = ctx["conn"]; me = ctx["me"]; aid = int(ctx["params"]["id"])
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (aid,)).fetchone()
    if not alb:
        raise ApiError(404, "NOT_FOUND", "相册不存在")
    if not (me["is_president"] or "publicity" in me["codes"]):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可删除相册")
    if alb["activity_id"]:
        raise ApiError(409, "STATE", "活动相册由活动统一管理，不能单独删除（可修改相册名或设为只读）")
    photos = conn.execute("SELECT * FROM photos WHERE album_id=?", (aid,)).fetchall()
    for p in photos:
        for rel in (p["orig_path"], p["display_path"]):
            if rel:
                fp = os.path.normpath(os.path.join(UPLOAD_DIR, rel))
                if safe_under(UPLOAD_DIR, fp) and os.path.isfile(fp):
                    try: os.remove(fp)
                    except Exception: pass
        conn.execute("DELETE FROM photo_export_requests WHERE photo_id=?", (p["id"],))
    conn.execute("DELETE FROM photos WHERE album_id=?", (aid,))
    conn.execute("DELETE FROM albums WHERE id=?", (aid,))
    audit(conn, ctx, "album.delete", "album", aid, alb["title"])
    return {"ok": True}


@route("DELETE", r"/api/photos/(?P<id>\d+)")
def api_photo_delete(ctx):
    require(ctx)
    conn = ctx["conn"]; me = ctx["me"]; pid = int(ctx["params"]["id"])
    p = conn.execute("SELECT * FROM photos WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ApiError(404, "NOT_FOUND", "照片不存在")
    alb = conn.execute("SELECT * FROM albums WHERE id=?", (p["album_id"],)).fetchone()
    lead = _activity_lead(conn, alb["activity_id"]) if alb and alb["activity_id"] else None
    can = bool(me["is_president"] or "publicity" in me["codes"] or p["uploaded_by"] == me["id"] or (lead and lead == me["id"]))
    if not can:
        raise ApiError(403, "FORBIDDEN", "仅上传者、宣传委员、活动负责人或班长可删除照片")
    for rel in (p["orig_path"], p["display_path"]):
        if rel:
            fp = os.path.normpath(os.path.join(UPLOAD_DIR, rel))
            if safe_under(UPLOAD_DIR, fp) and os.path.isfile(fp):
                try: os.remove(fp)
                except Exception: pass
    conn.execute("DELETE FROM photo_export_requests WHERE photo_id=?", (pid,))
    conn.execute("DELETE FROM photos WHERE id=?", (pid,))
    if alb and alb["cover_photo_id"] == pid:
        nxt = conn.execute("SELECT id FROM photos WHERE album_id=? ORDER BY id LIMIT 1", (alb["id"],)).fetchone()
        conn.execute("UPDATE albums SET cover_photo_id=? WHERE id=?", (nxt["id"] if nxt else None, alb["id"]))
    qq = conn.execute("SELECT id FROM qq_album_items WHERE imported_photo_id=?", (pid,)).fetchone()
    if qq:
        conn.execute("UPDATE qq_album_items SET status='待导入', imported_photo_id=NULL, imported_at=NULL, target_album_id=NULL WHERE id=?", (qq["id"],))
    audit(conn, ctx, "photo.delete", "photo", pid, f"相册 {p['album_id']}")
    return {"ok": True}


# ------------------------------- QQ 群相册上传 -------------------------------
@route("POST", r"/api/qq-album/upload")
def api_qq_upload(ctx):
    require(ctx)
    conn = ctx["conn"]; me = ctx["me"]
    row = get_integration_row(conn, "qq_group_album")
    if not (row and integration_can_manage(me, row)):
        raise ApiError(403, "FORBIDDEN", "仅宣传委员或班长可上传群相册照片")
    if Image is None:
        raise ApiError(500, "NO_PIL", "服务器缺少 Pillow，无法处理图片")
    files = request_files(ctx, preferred=("files", "file"))
    form = request_form(ctx)
    if not files:
        blob, fname, mime = decode_json_upload(ctx)
        if blob:
            files = [{"filename": fname or "qq_photo.jpg", "content_type": mime, "data": blob}]
    if not files:
        raise ApiError(422, "VALIDATION", "请选择要上传的照片（可多选）")
    album_name = str(form.get("album_name") or "26级软工2班通知群").strip()[:80]
    uploader = str(form.get("uploader_nick") or me["name"]).strip()[:60]
    cat_in = form.get("category") if form.get("category") in QQ_CATS else None
    matched = None
    try:
        matched = int(form.get("matched_activity_id")) if form.get("matched_activity_id") else None
    except Exception:
        matched = None
    if matched and not conn.execute("SELECT 1 FROM activities WHERE id=?", (matched,)).fetchone():
        matched = None
    added = failed = 0; errors = []; out_ids = []
    for up in files[:50]:
        fname = os.path.basename(up.get("filename") or "photo.jpg")[:120]
        ext = os.path.splitext(fname)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
            failed += 1; errors.append(fname + "：不支持的图片格式"); continue
        blob = up.get("data") or b""
        if len(blob) > 15 * 1024 * 1024:
            failed += 1; errors.append(fname + "：超过 15MB"); continue
        try:
            chk = Image.open(io.BytesIO(blob)); chk.verify()
        except Exception:
            failed += 1; errors.append(fname + "：不是有效图片"); continue
        qqid = "up-" + uuid.uuid4().hex[:16]
        try:
            staged = save_qq_staged(blob, qqid)
            caption = str(form.get("caption") or os.path.splitext(fname)[0])[:120]
            cat = cat_in or guess_qq_category(album_name + " " + caption + " " + fname)
            mid_act = matched or match_activity_id(conn, album_name + " " + caption + " " + fname)
            cur = conn.execute(
                """INSERT INTO qq_album_items(integration_code,qq_photo_id,album_name,file_name,caption,uploader_nick,taken_at,category,
                   matched_activity_id,status,staged_path,byte_size,source_mode,raw_json,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                ("qq_group_album", qqid, album_name, fname, caption, uploader, iso(now()), cat, mid_act, "待导入",
                 staged, os.path.getsize(os.path.join(QQ_STAGE_DIR, staged)), "upload", jdump({"upload": True, "file_name": fname})[:800], iso(now())),
            )
            added += 1; out_ids.append(cur.lastrowid)
        except Exception as e:
            failed += 1; errors.append(fname + "：" + str(e)[:60])
    msg = "已上传到群相册待导入区：%d 张%s；可在下方修改分类 / 关联活动后导入班级相册。" % (added, ("，失败 %d 张" % failed) if failed else "")
    conn.execute("UPDATE integrations SET last_message=?, updated_at=? WHERE code='qq_group_album'", (msg[:300], iso(now())))
    log_integration_run(conn, ctx, "qq_group_album", "upload", "ok" if not failed else "partial", msg,
                        detail=jdump({"added": added, "failed": failed, "errors": errors[:4]}))
    audit(conn, ctx, "qq_album.upload", "qq_group_album", "", msg)
    return {"added": added, "failed": failed, "errors": errors, "ids": out_ids, "message": msg}


# ----------------------------------------------------------------------------
# HTTP 层
# ----------------------------------------------------------------------------
def dispatch(method, path, query, data, cookie, handler):
    conn = connect()
    multipart = isinstance(data, dict) and "_form" in data
    ctx = {"conn": conn, "query": query, "json": (data or {}), "params": {}, "me": None, "handler": handler,
           "form": (data.get("_form") if multipart else None), "files": (data.get("_files") if multipart else {}) or {},
           "set_cookie": None, "clear_cookie": None, "is_owner": False, "guest": False, "session_token": None,
           "cookie": cookie or ""}
    try:
        if ACCESS_CODE and path not in ("/api/gate", "/api/login-info", "/api/logout") and not gate_passed(cookie):
            raise ApiError(401, "GATE_REQUIRED", "请输入班长分享的访问口令后再访问本站")
        token = None
        if cookie:
            for part in cookie.split(";"):
                if "=" in part:
                    k, v = part.strip().split("=", 1)
                    if k == "ct_session":
                        token = v
        if token and token in SESSIONS:
            ctx["me"] = member_full(conn, SESSIONS[token])
            ctx["session_token"] = token
            ctx["is_owner"] = token in OWNER_SESSIONS
        if PUBLIC_READONLY:
            # 访客：所有 GET（查看 / 查询 / 下载）自动以只读访客身份放行；写操作仅数据管理员会话可执行
            if method == "GET":
                if ctx["me"] is None:
                    ctx["me"] = guest_member()
                    ctx["guest"] = True
            elif path not in ("/api/login", "/api/logout") and not ctx.get("is_owner"):
                raise ApiError(403, "READ_ONLY", "当前为公开只读浏览模式：可查看、查询与下载；上传、发布、修改等操作需数据管理员登录")
        for m, rx, fn in ROUTES:
            if m != method:
                continue
            mt = rx.match(path)
            if mt:
                ctx["params"] = mt.groupdict()
                result = fn(ctx)
                conn.commit()
                handler.pending_cookie = ctx.get("set_cookie") or ctx.get("clear_cookie")
                if isinstance(result, Raw):
                    return result
                return Raw(json.dumps(result, ensure_ascii=False).encode("utf-8"),
                           "application/json; charset=utf-8")
        raise ApiError(404, "NOT_FOUND", "接口不存在")
    except ApiError as e:
        conn.rollback()
        return Raw(json.dumps({"code": e.code, "message": e.message}, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", status=e.status)
    except Exception as e:
        conn.rollback()
        traceback.print_exc()
        return Raw(json.dumps({"code": "SERVER_ERROR", "message": "服务器内部错误：" + str(e)[:160]},
                              ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", status=500)
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "ClassTraceLocal/1.0"
    pending_cookie = None

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (now().strftime("%H:%M:%S"), fmt % args))

    def _read_json(self, size_cap=60 * 1024 * 1024):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        if n > size_cap:
            raise ApiError(413, "TOO_LARGE", "请求过大")
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            raise ApiError(422, "BAD_JSON", "请求体不是合法 JSON")

    def _read_multipart(self, ctype):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {"_form": {}, "_files": {}}
        if n > 80 * 1024 * 1024:
            raise ApiError(413, "TOO_LARGE", "请求过大（上限 80MB）")
        raw = self.rfile.read(n)
        try:
            msg = BytesParser(policy=email.policy.default).parsebytes(
                ("Content-Type: %s\r\nMIME-Version: 1.0\r\n\r\n" % ctype).encode("utf-8", "replace") + raw)
        except Exception:
            raise ApiError(422, "BAD_FORM", "表单数据无法解析")
        form, files = {}, {}
        for part in msg.iter_parts():
            if part.get_content_disposition() != "form-data":
                continue
            name = part.get_param("name", header="content-disposition")
            if not name:
                continue
            payload = part.get_payload(decode=True) or b""
            fname = part.get_filename()
            if fname is not None:
                files.setdefault(name, []).append({"filename": fname, "content_type": part.get_content_type(), "data": payload})
            else:
                if name in form:
                    continue
                charset = part.get_content_charset() or "utf-8"
                form[name] = payload.decode(charset, "replace")
        return {"_form": form, "_files": files}

    def _handle(self, method):
        u = urlparse(self.path)
        path, query = u.path, parse_qs(u.query)
        self.pending_cookie = None
        if path.startswith("/api/"):
            try:
                if method in ("POST", "PATCH", "PUT", "DELETE"):
                    ctype = self.headers.get("Content-Type") or ""
                    if ctype.lower().startswith("multipart/form-data"):
                        data = self._read_multipart(ctype)
                    else:
                        data = self._read_json()
                else:
                    data = {}
            except ApiError as e:
                self._send(Raw(json.dumps({"code": e.code, "message": e.message}, ensure_ascii=False).encode("utf-8"),
                               "application/json; charset=utf-8", status=e.status))
                return
            res = dispatch(method, path, query, data, self.headers.get("Cookie"), self)
            hh = dict(res.headers or {})
            if self.pending_cookie:
                hh["Set-Cookie"] = self.pending_cookie
            self._send(Raw(res.data, res.ctype, hh, res.status))
            return
        if path in ("/", ""):
            path = "/index.html"
        fp = os.path.normpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if not fp.startswith(WEB_DIR) or not os.path.isfile(fp):
            self._send(Raw(b"Not Found", "text/plain; charset=utf-8", status=404))
            return
        ext = os.path.splitext(fp)[1].lower()
        ctype = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}.get(ext) \
            or mimetypes.guess_type(fp)[0] or "application/octet-stream"
        hdrs = {"Cache-Control": "no-store"}
        gate_q = (query.get("gate", [""])[0] or "").strip()
        if ACCESS_CODE and gate_q and path.lower().endswith("index.html") and \
                secrets.compare_digest(gate_q.encode("utf-8"), ACCESS_CODE.encode("utf-8")):
            hdrs["Set-Cookie"] = f"ct_gate={_issue_gate_token()}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000"
        with open(fp, "rb") as f:
            self._send(Raw(f.read(), ctype, hdrs))

    def _send(self, raw):
        self.send_response(raw.status)
        self.send_header("Content-Type", raw.ctype)
        self.send_header("Content-Length", str(len(raw.data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for k, v in (raw.headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(raw.data)
        except Exception:
            pass

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PATCH(self):
        self._handle("PATCH")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    reset = "--reset" in sys.argv
    init_db(reset=reset)
    srv = Server((HOST, PORT), Handler)
    print(f"班迹 ClassTrace 本地版已启动： http://{HOST}:{PORT}")
    if PUBLIC_READONLY:
        oa, op = owner_login_credentials()
        print("访问模式：公开只读（访客免登录查看 / 查询 / 下载；仅数据管理员可写）")
        print(f"数据管理员账号：{oa}｜密码：{'已配置（来自环境变量或 deploy_owner.json）' if op else '未配置！请设置 CLASSTRACE_OWNER_PASSWORD'}")
    else:
        scope_txt = "仅班委与老师可登录" if LOGIN_SCOPE == "committee" else "成员登录后按岗位权限操作"
        print(f"访问模式：完整模式（{scope_txt}）")
    if ACCESS_CODE:
        print("访问口令门禁：已启用（来自环境变量或 deploy_access.json）")
    else:
        print("访问口令门禁：未启用（任何知道网址的人都能打开登录页）")
    try:
        import gateway
        gw = gateway.start_background()
        if gw:
            print(f"本机中转接口网关已启动： http://{gateway.GATEWAY_HOST}:{gateway.GATEWAY_PORT}（四平台 HTTP 中转接口）")
        else:
            print(f"本机中转接口网关未重复启动（{GATEWAY_HOST}:{GATEWAY_PORT} 已在运行或端口被占用）")
    except Exception as e:
        sys.stderr.write(f"本机中转接口网关未启动（可单独运行 python gateway.py）：{e}\n")
    print("按 Ctrl+C 停止。重置为初始基础数据：python server.py --reset")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
