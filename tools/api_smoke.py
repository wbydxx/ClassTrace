# -*- coding: utf-8 -*-
"""班迹 ClassTrace 本地版端到端接口自检（覆盖成员/岗位/资料文件/网址/相册/群相册/OA/课表/工作台）。

用法：
  1) 启动服务（建议用隔离数据目录，避免污染正式数据）：
       set CLASSTRACE_DATA=D:/tmp/ct_test   (PowerShell: $env:CLASSTRACE_DATA=...)
       python server.py --reset
  2) 运行本脚本（端口默认 8765，可用环境变量 SMOKE_PORT 覆盖）：
       python tools/api_smoke.py
脚本会写入测试数据；需要干净初始库时再执行 python server.py --reset。
"""
import base64
import io
import json
import os
import re
import sqlite3
import sys
import uuid
import http.client

HOST = os.environ.get("SMOKE_HOST", "127.0.0.1")
PORT = int(os.environ.get("SMOKE_PORT", "8765"))
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("CLASSTRACE_DATA") or os.path.join(BASE, "data")
DB = os.path.join(DATA_DIR, "classtrace.db")
PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" -> " + str(detail)[:300]) if detail != "" and not cond else ""))


# 27 名学生初始密码 = 学号后 6 位；4 位老师/助学导师 = hhu@2026
PWD = {
    "戚文昊": "020219", "陆知遥": "020202", "华景行": "020214", "云舒然": "020226", "潘子衿": "020228",
    "严子墨": "020212", "许星野": "020205", "张书宁": "020209", "水灵溪": "020223", "魏南乔": "020216",
    "曹亦然": "020211", "沈清和": "020201", "金若溪": "020215",
    "李老师": "hhu@2026", "周老师": "hhu@2026", "陈明学长": "hhu@2026", "林悦学姐": "hhu@2026",
}


class Client:
    def __init__(self):
        self.cookie = None
        self.last_headers = {}

    def _finish(self, r, raw):
        payload = r.read()
        sc = r.getheader("Set-Cookie")
        if sc and sc.startswith("ct_session="):
            self.cookie = sc.split(";", 1)[0]
        ctype = r.getheader("Content-Type") or ""
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        r.close()
        if raw:
            self.last_headers = hdrs
            return r.status, ctype, payload
        try:
            js = json.loads(payload.decode("utf-8"))
        except Exception:
            js = {"_raw": payload[:200]}
        return r.status, js

    def req(self, method, path, body=None, raw=False):
        c = http.client.HTTPConnection(HOST, PORT, timeout=30)
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        return self._finish(r, raw)

    def multipart(self, method, path, fields=None, files=None, raw=False):
        fields = fields or {}
        files = files or []
        boundary = "----ctsmoke" + uuid.uuid4().hex[:12]
        out = io.BytesIO()
        for k, v in fields.items():
            if v is None:
                continue
            out.write(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n' % (boundary, k)).encode("utf-8"))
            out.write(str(v).encode("utf-8"))
            out.write(b"\r\n")
        for field, fname, ctype, blob in files:
            out.write(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
                       % (boundary, field, fname, ctype)).encode("utf-8"))
            out.write(blob)
            out.write(b"\r\n")
        out.write(("--%s--\r\n" % boundary).encode("utf-8"))
        data = out.getvalue()
        c = http.client.HTTPConnection(HOST, PORT, timeout=40)
        headers = {"Content-Type": "multipart/form-data; boundary=" + boundary, "Content-Length": str(len(data))}
        if self.cookie:
            headers["Cookie"] = self.cookie
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        return self._finish(r, raw)

    def login(self, name=None, password=None, account=None):
        pwd = password if password is not None else PWD.get(name or "")
        st, js = self.req("POST", "/api/login", {"account": account or name, "password": pwd})
        assert st == 200, ("login failed", name, st, js)
        return js["me"]


def make_jpeg(w=640, h=480, color=(120, 140, 220)):
    from PIL import Image
    im = Image.new("RGB", (w, h), color)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def make_jpeg_dataurl(**kw):
    return "data:image/jpeg;base64," + base64.b64encode(make_jpeg(**kw)).decode("ascii")


def db_rows(sql, args=()):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def main():
    SFX = uuid.uuid4().hex[:6]
    pub = Client(); pub_me = pub.login("潘子衿")
    pres = Client(); pres_me = pres.login("戚文昊")
    stu = Client(); yu = stu.login("曹亦然")
    acad = Client(); zhang = acad.login("华景行")
    org = Client(); wang = org.login("云舒然")
    sec = Client(); yang = sec.login("陆知遥")
    life_m = Client(); chen = life_m.login("严子墨")
    life_f = Client(); wh = life_f.login("许星野")
    psych = Client(); guo = psych.login("张书宁")
    arts = Client(); zheng = arts.login("水灵溪")
    sports = Client(); bian = sports.login("魏南乔")
    teacher = Client(); yangt = teacher.login("李老师")
    mentor = Client(); liu = mentor.login("陈明学长")
    unknown = Client()

    print("== 1. 登录与初始数据（非演示基线） ==")
    st, js = unknown.req("GET", "/api/login-info")
    sup_names = sorted(s["name"] for s in js.get("supervisors", []))
    check("login-info 返回班级规模 27 人与 4 位老师/助学导师", st == 200 and js.get("student_count") == 27 and sup_names == sorted(["李老师", "周老师", "陈明学长", "林悦学姐"])
          and "软件工程" in js.get("class_name", ""), (st, js))
    check("login-info 给出初始密码规则且无演示样例列表", "学号后 6 位" in js.get("password_hint", "") and "options" not in js and "login-options" not in json.dumps(js, ensure_ascii=False), js)
    st, js = unknown.req("GET", "/api/login-options")
    check("旧演示登录接口 /api/login-options 已下线 404", st == 404, (st, js))
    st, js = unknown.req("POST", "/api/login", {"account": "戚文昊", "password": "wrong-pass"})
    check("错误密码登录 401 AUTH_FAILED", st == 401 and js.get("code") == "AUTH_FAILED", (st, js))
    st, js = unknown.req("POST", "/api/login", {"account": "不存在的人", "password": "020219"})
    check("不存在的账号登录 401", st == 401, (st, js))
    st, js = unknown.req("POST", "/api/login", {"name": "戚文昊"})
    check("仅传姓名的旧登录方式被拒 422", st == 422, (st, js))
    st, js = unknown.req("GET", "/api/me")
    check("未登录访问 /api/me 401", st == 401, (st, js))
    st, js = pres.req("GET", "/api/me")
    check("班长戚文昊密码登录成功", st == 200 and js["me"]["name"] == "戚文昊" and "班长" in js["me"].get("post_label", ""), (st, js.get("me", {}).get("post_label")))
    check("会话信息不回传密码哈希/盐", "password_hash" not in json.dumps(js) and "password_salt" not in json.dumps(js), list(js["me"].keys()))
    by_no = Client()
    me_no = by_no.login(account="2688020219", password="020219")
    check("可用学号 + 密码登录", me_no["name"] == "戚文昊" and me_no["id"] == pres_me["id"], me_no.get("name"))

    st, js = pres.req("GET", "/api/members")
    studs = js.get("members", [])
    sups = js.get("supervisors", [])
    roles = [s["role"] for s in sups]
    check("成员 27 名学生且全部为团员", st == 200 and len(studs) == 27 and all(m.get("political_status") == "团员" for m in studs), (len(studs), sorted(set(str(m.get("political_status")) for m in studs))))
    check("名册无顾行舟，学号/性别齐全", "顾行舟" not in [m["name"] for m in studs] and all(m.get("student_no") and m.get("gender") for m in studs), [m["name"] for m in studs if not m.get("student_no")])
    check("4 位督导/助学导师及角色正确", roles == ["辅导员", "班导师", "助学导师", "助学导师"], roles)
    by_name = {m["name"]: m for m in studs}
    check("10 个班委岗位在岗（含生活委员男/女席）",
          by_name["戚文昊"]["post"] == "班长" and by_name["陆知遥"]["post"] == "团支书" and by_name["华景行"]["post"] == "学习委员"
          and by_name["云舒然"]["post"] == "组织委员" and by_name["潘子衿"]["post"] == "宣传委员"
          and by_name["严子墨"]["post"] == "生活委员（男）" and by_name["许星野"]["post"] == "生活委员（女）"
          and by_name["张书宁"]["post"] == "心理委员" and by_name["水灵溪"]["post"] == "文艺委员" and by_name["魏南乔"]["post"] == "体育委员",
          {n: by_name[n]["post"] for n in ("戚文昊", "严子墨", "许星野", "魏南乔")})

    st, js = pres.req("GET", "/api/admin")
    c = js.get("counts", {})
    check("管理页统计：27 学生/10 班委/4 督导", st == 200 and c.get("students") == 27 and c.get("named") == 27 and c.get("pending_names") == 0 and c.get("committee") == 10 and c.get("supervisors") == 4, c)
    check("管理页返回 9 个岗位定义与可编辑标记", len(js.get("positions", [])) == 9 and js.get("can_edit") is True and any(p["code"] == "president" for p in js["positions"]), len(js.get("positions", [])))
    st, js = stu.req("GET", "/api/admin")
    check("普通成员访问管理页 403", st == 403, (st, js))
    st, js = teacher.req("GET", "/api/admin")
    check("督导只读查看管理页（can_edit=False）", st == 200 and js.get("can_edit") is False, (st, js.get("can_edit")))
    st, js = teacher.req("POST", "/api/admin/members", {"kind": "student", "name": "督导不该能建"})
    check("督导新增成员 403", st == 403, (st, js))

    print("== 2. 成员 / 岗位 / 班级信息管理 ==")
    st, r1 = pres.req("POST", "/api/admin/members", {"kind": "student", "name": "测试同学甲", "student_no": "2688020299", "gender": "男", "political_status": "团员"})
    check("班长新增学生返回初始密码（学号后 6 位）", st == 200 and r1.get("id") and r1.get("initial_password") == "020299", (st, r1))
    t1_id = r1.get("id")
    st, r2 = pres.req("POST", "/api/admin/members", {"kind": "student", "name": "测试同学乙", "student_no": "2688020300", "gender": "女"})
    check("再新增一名学生（默认团员）", st == 200 and r2.get("initial_password") == "020300", (st, r2))
    t2_id = r2.get("id")
    st, js = pres.req("POST", "/api/admin/members", {"kind": "student", "name": "重复学号", "student_no": "2688020299"})
    check("重复学号新增被拒 409", st == 409 and js.get("code") == "DUPLICATE", (st, js))
    st, js = pres.req("POST", "/api/admin/members", {"kind": "student", "name": ""})
    check("空姓名新增被拒 422", st == 422, (st, js))
    tmp1 = Client(); m1 = tmp1.login(account="测试同学甲", password="020299")
    check("新学生用初始密码可登录且为团员", m1.get("political_status") == "团员" and m1.get("kind") == "student", m1.get("post_label"))
    st, js = pres.req("PATCH", f"/api/admin/members/{t1_id}", {"name": "测试同学甲改", "gender": "女", "note": "自动化测试"})
    check("班长编辑学生信息", st == 200, (st, js))
    st, js = pres.req("PATCH", f"/api/admin/members/{t1_id}", {"student_no": "2688020201"})
    check("编辑学号为已存在学号被拒 409", st == 409, (st, js))
    st, js = pres.req("PATCH", f"/api/admin/members/{t1_id}", {})
    check("空更新被拒 422", st == 422, (st, js))
    tmp2 = Client(); tmp2.login(account="测试同学乙", password="020300")
    st, js = tmp2.req("POST", "/api/me/password", {"old_password": "badold", "new_password": "abc12345"})
    check("修改密码原密码错误 422", st == 422, (st, js))
    st, js = tmp2.req("POST", "/api/me/password", {"old_password": "020300", "new_password": "123"})
    check("新密码不足 6 位被拒 422", st == 422, (st, js))
    st, js = tmp2.req("POST", "/api/me/password", {"old_password": "020300", "new_password": "newpass123"})
    check("学生修改密码成功", st == 200, (st, js))
    st, js = Client().req("POST", "/api/login", {"account": "2688020300", "password": "020300"})
    check("旧密码失效 401", st == 401, (st, js))
    tmp2b = Client(); tmp2b.login(account="2688020300", password="newpass123")
    st, js = tmp2b.req("POST", "/api/me/password", {"old_password": "newpass123", "new_password": "020300"})
    check("改回初始密码成功", st == 200, (st, js))
    st, js = pres.req("POST", f"/api/admin/members/{t2_id}/reset-password", {})
    check("班长重置成员密码返回初始密码", st == 200 and js.get("initial_password") == "020300", (st, js))

    st, r3 = pres.req("POST", "/api/admin/members", {"kind": "supervisor", "name": "测试导师", "role_code": "mentor", "note": "自动化测试"})
    check("班长新增助学导师（初始密码 hhu@2026）", st == 200 and r3.get("initial_password") == "hhu@2026", (st, r3))
    t3_id = r3.get("id")
    st, js = pres.req("POST", "/api/admin/members", {"kind": "supervisor", "name": "坏角色", "role_code": "hacker"})
    check("非法督导角色 422", st == 422, (st, js))
    st, js = pres.req("PATCH", f"/api/admin/members/{t3_id}", {"name": "测试导师改", "note": "改为备注"})
    check("编辑督导姓名与备注", st == 200, (st, js))
    st, js = teacher.req("POST", f"/api/admin/members/{t2_id}/reset-password", {})
    check("督导重置密码 403", st == 403, (st, js))

    st, js = pres.req("POST", "/api/admin/assignments", {"member_id": t2_id, "code": "arts"})
    check("任命已占用的文艺委员被拒 409", st == 409, (st, js))
    admin_now = pres.req("GET", "/api/admin")[1]
    zheng_arts = next(a for m in admin_now["members"] if m["id"] == zheng["id"] for a in m["assignments"] if a["code"] == "arts")
    st, js = pres.req("DELETE", f"/api/admin/assignments/{zheng_arts['id']}")
    check("免去文艺委员在岗岗位", st == 200, (st, js))
    st, js = pres.req("POST", "/api/admin/assignments", {"member_id": t2_id, "code": "arts"})
    check("任命新成员为文艺委员", st == 200 and js.get("id"), (st, js))
    tmp2_asg = js["id"]
    st, me2 = tmp2.req("GET", "/api/me")
    check("新任文艺委员获得岗位标识", st == 200 and me2["me"].get("is_committee") is True and "arts" in me2["me"].get("codes", []), me2["me"].get("codes"))
    st, js = pres.req("POST", "/api/admin/assignments", {"member_id": t1_id, "code": "life", "seat": "male"})
    check("生活委员男席已被占用 409", st == 409, (st, js))
    st, js = pres.req("POST", "/api/admin/assignments", {"member_id": t1_id, "code": "life", "seat": "female"})
    check("生活委员女席已被占用 409", st == 409, (st, js))
    st, js = pres.req("DELETE", f"/api/admin/assignments/{tmp2_asg}")
    check("免去新任文艺委员", st == 200, (st, js))
    st, js = pres.req("POST", "/api/admin/assignments", {"member_id": zheng["id"], "code": "arts"})
    check("恢复水灵溪文艺委员岗位", st == 200, (st, js))
    pres_asg = next(a for m in admin_now["members"] if m["id"] == pres_me["id"] for a in m["assignments"] if a["code"] == "president")
    st, js = pres.req("DELETE", f"/api/admin/assignments/{pres_asg['id']}")
    check("免去唯一班长被拒 409", st == 409, (st, js))
    st, js = pres.req("POST", "/api/admin/assignments", {"member_id": 0, "code": "arts"})
    check("任命不存在成员 404", st == 404, (st, js))

    st, js = pres.req("DELETE", f"/api/admin/members/{zheng['id']}")
    check("删除在岗班委被拒 409", st == 409 and "免去" in js.get("message", ""), (st, js))
    st, js = pres.req("DELETE", f"/api/admin/members/{t3_id}")
    check("删除在岗督导被拒 409", st == 409, (st, js))
    st, js = pres.req("DELETE", f"/api/admin/members/{pres_me['id']}")
    check("删除当前登录的自己被拒 409", st == 409, (st, js))
    st, js = pres.req("GET", "/api/admin")
    sup_asg = next(a for s in js["supervisors"] if s["id"] == t3_id for a in s["assignments"])
    st, js = pres.req("DELETE", f"/api/admin/assignments/{sup_asg['id']}")
    check("免去测试导师角色", st == 200, (st, js))
    st, js = pres.req("DELETE", f"/api/admin/members/{t3_id}")
    check("免去后可删除督导", st == 200, (st, js))
    st, js = pres.req("DELETE", f"/api/admin/members/{t2_id}")
    check("删除无岗位的测试学生", st == 200, (st, js))
    st, js = pres.req("DELETE", f"/api/admin/members/{t1_id}")
    check("删除另一名测试学生", st == 200, (st, js))
    st, js = pres.req("GET", "/api/members")
    check("清理后学生数仍为 27、督导仍为 4", len(js["members"]) == 27 and len(js.get("supervisors", [])) == 4, (len(js["members"]), len(js.get("supervisors", []))))

    st, js = pres.req("PUT", "/api/admin/profile", {"class_name": "2026级软件工程2班（测试）", "college": "河海大学计算机与软件学院", "campus": "江宁校区", "term_name": "2026-2027 学年第一学期"})
    check("班长更新班级信息", st == 200, (st, js))
    st, m = pres.req("GET", "/api/me")
    check("班级信息修改后 /api/me 同步", m["term"].get("class_name") == "2026级软件工程2班（测试）", m["term"].get("class_name"))
    st, js = pres.req("PUT", "/api/admin/profile", {"class_name": "   "})
    check("班级名称为空被拒 422", st == 422, (st, js))
    st, js = pres.req("PUT", "/api/admin/profile", {"class_name": "2026级软件工程2班"})
    check("恢复班级名称", st == 200, (st, js))
    st, js = acad.req("PUT", "/api/admin/profile", {"class_name": "x"})
    check("非班长修改班级信息 403", st == 403, (st, js))
    st, js = acad.req("PUT", "/api/admin/term", {"first_monday": "2026-09-07", "total_weeks": "20"})
    check("非班长修改校历 403", st == 403, (st, js))
    st, js = pres.req("PUT", "/api/admin/term", {"first_monday": "2026-09-07", "total_weeks": "20"})
    check("班长保存教学周", st == 200, (st, js))

    print("== 3. 资料文件（按班委岗位职责上传与管理） ==")
    st, js = stu.req("GET", "/api/documents")
    docs0 = js.get("documents", [])
    check("初始资料包含班级课表（学业资料 / 学习委员归口）", st == 200 and len(docs0) >= 1 and any("课表" in d["title"] and d["owner_code"] == "academic" and d["category"] == "学业资料" for d in docs0), [(d["title"], d["owner_code"]) for d in docs0[:4]])
    check("资料接口返回 11 个分类与权限标记", len(js.get("categories", [])) == 11 and js.get("perms", {}).get("can_upload") is False and js.get("perms", {}).get("is_president") is False, js.get("perms"))
    check("资料统计包含总数与字节数", js.get("stats", {}).get("total", 0) >= 1 and js.get("stats", {}).get("bytes", 0) > 0, js.get("stats"))

    acad_ok_body = "期中高数复习要点：极限、导数、积分。".encode("utf-8")
    st, js = acad.multipart("POST", "/api/documents", fields={"title": "高数期中复习要点", "category": "学业资料", "description": "学习委员整理", "visibility": "全班"},
                            files=[("file", "高数复习.txt", "text/plain", acad_ok_body)])
    check("学习委员按职责上传学业资料（multipart）", st == 200 and js.get("document", {}).get("owner_code") == "academic" and js.get("document", {}).get("size") == len(acad_ok_body), (st, js))
    acad_doc = js["document"]
    acad_doc_id = acad_doc["id"]
    st, js = acad.req("POST", "/api/documents", {"filename": "x.txt", "data": base64.b64encode("跨职责".encode("utf-8")).decode(), "title": "跨职责上传", "category": "团务材料"})
    check("学习委员跨职责上传团务材料 403", st == 403, (st, js))
    st, js = acad.multipart("POST", "/api/documents", fields={"title": "冒名归口", "category": "学业资料", "owner_code": "secretary"}, files=[("file", "a.txt", "text/plain", b"abc")])
    check("非班长指定他人归口上传 403", st == 403, (st, js))
    st, js = stu.req("POST", "/api/documents", {"filename": "s.txt", "data": base64.b64encode(b"x").decode(), "title": "学生上传"})
    check("普通成员上传资料 403", st == 403, (st, js))
    st, js = acad.multipart("POST", "/api/documents", fields={"title": "脚本" , "category": "学业资料"}, files=[("file", "evil.exe", "application/octet-stream", b"MZ")])
    check("可执行文件扩展名被拒 422", st == 422, (st, js))
    st, js = acad.multipart("POST", "/api/documents", fields={"title": "空文件", "category": "学业资料"}, files=[])
    check("未选择文件上传被拒 422", st == 422, (st, js))

    st, js = sec.req("POST", "/api/documents", {"filename": "团日活动材料.txt", "data": base64.b64encode("10 月主题团日总结".encode("utf-8")).decode(), "title": "10 月主题团日材料", "category": "团务材料"})
    check("团支书上传团务材料（JSON base64）", st == 200 and js["document"]["owner_code"] == "secretary", (st, js))
    sec_doc_id = js["document"]["id"]
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    st, js = pub.multipart("POST", "/api/documents", fields={"title": "运动会宣传海报", "category": "宣传素材", "visibility": "全班"}, files=[("file", "poster.png", "image/png", png_bytes)])
    check("宣传委员上传宣传素材（图片可预览）", st == 200 and js["document"]["owner_code"] == "publicity" and js["document"]["is_image"] is True, (st, js))
    pub_doc_id = js["document"]["id"]
    st, js = life_m.multipart("POST", "/api/documents", fields={"title": "宿舍安全提示", "category": "生活后勤"}, files=[("file", "安全提示.txt", "text/plain", "宿舍用电安全".encode("utf-8"))])
    check("生活委员上传生活后勤资料", st == 200 and js["document"]["owner_code"] == "life", (st, js))
    st, js = psych.multipart("POST", "/api/documents", fields={"title": "心理科普：期末减压", "category": "心理材料"}, files=[("file", "减压指南.txt", "text/plain", "呼吸放松法".encode("utf-8"))])
    check("心理材料默认仅班委与老师可见", st == 200 and js["document"]["visibility"] == "班委", (st, js))
    psych_doc_id = js["document"]["id"]

    st, js = stu.req("GET", "/api/documents")
    stu_ids = [d["id"] for d in js.get("documents", [])]
    check("普通成员可见全班资料（学习/团务/宣传/生活）", all(i in stu_ids for i in (acad_doc_id, sec_doc_id, pub_doc_id)), stu_ids[:10])
    check("普通成员看不到「班委」可见的心理资料", psych_doc_id not in stu_ids, stu_ids[:10])
    st, js = psych.req("GET", "/api/documents")
    check("班委可见心理资料", psych_doc_id in [d["id"] for d in js.get("documents", [])], len(js.get("documents", [])))
    st, ctype, body = stu.req("GET", f"/api/documents/{psych_doc_id}/download", raw=True)
    check("普通成员下载班委可见资料 403", st == 403, (st, body[:80]))
    st, ctype, body = pres.req("GET", f"/api/documents/{psych_doc_id}/download", raw=True)
    check("班长可下载班委可见资料", st == 200 and body == "呼吸放松法".encode("utf-8"), (st, len(body)))
    st, ctype, body = stu.req("GET", f"/api/documents/{acad_doc_id}/download", raw=True)
    disp = stu.last_headers.get("content-disposition", "")
    check("下载全班资料返回原文件与附件头", st == 200 and body == acad_ok_body and disp.startswith("attachment") and "filename" in disp, (st, disp, body[:30]))
    st, ctype, body = stu.req("GET", f"/api/documents/{pub_doc_id}/download?inline=1", raw=True)
    disp = stu.last_headers.get("content-disposition", "")
    check("图片资料 inline=1 可在线预览", st == 200 and ctype.startswith("image/png") and disp.startswith("inline") and body == png_bytes, (st, ctype, disp))
    st, ctype, body = mentor.req("GET", f"/api/documents/{acad_doc_id}/download", raw=True)
    check("督导可下载资料", st == 200 and body == acad_ok_body, (st, ctype))
    st, js = stu.req("GET", "/api/documents?category=%E5%AD%A6%E4%B8%9A%E8%B5%84%E6%96%99")
    check("按分类筛选学业资料", st == 200 and len(js.get("documents", [])) >= 1 and all(d["category"] == "学业资料" for d in js["documents"]), [(d["title"], d["category"]) for d in js.get("documents", [])])
    st, js = stu.req("GET", "/api/documents?owner_code=publicity")
    check("按归口岗位筛选宣传委员资料", st == 200 and js.get("documents") and all(d["owner_code"] == "publicity" for d in js["documents"]), [(d["title"], d["owner_code"]) for d in js.get("documents", [])])
    st, js = stu.req("GET", "/api/documents?q=" + "%E5%A4%8D%E4%B9%A0")
    check("按关键字搜索资料", st == 200 and any(d["id"] == acad_doc_id for d in js.get("documents", [])), [d["title"] for d in js.get("documents", [])])

    st, js = acad.req("PATCH", f"/api/documents/{acad_doc_id}", {"title": "高数期中复习要点（修订）", "description": "补充积分公式"})
    check("上传人编辑资料标题与说明", st == 200 and js["document"]["title"].endswith("（修订）"), (st, js))
    st, js = sec.req("PATCH", f"/api/documents/{acad_doc_id}", {"title": "越权修改"})
    check("非归口班委编辑资料 403", st == 403, (st, js))
    st, js = acad.req("PATCH", f"/api/documents/{acad_doc_id}", {"category": "团务材料"})
    check("归口班委不能把资料改成其他岗位分类 403", st == 403, (st, js))
    st, js = pres.req("PATCH", f"/api/documents/{acad_doc_id}", {"visibility": "班委"})
    check("班长可调整可见范围为班委", st == 200 and js["document"]["visibility"] == "班委", (st, js))
    st, js = pres.req("PATCH", f"/api/documents/{acad_doc_id}", {"visibility": "全班"})
    old_path = db_rows("SELECT file_path FROM documents WHERE id=?", (acad_doc_id,))[0]["file_path"]
    new_body = "替换后的新版复习资料".encode("utf-8")
    st, js = acad.multipart("PATCH", f"/api/documents/{acad_doc_id}", fields={"title": "高数期中复习要点（新版）", "category": "学业资料"},
                            files=[("file", "高数复习新版.txt", "text/plain", new_body)])
    check("PATCH multipart 替换文件成功", st == 200 and js["document"]["file_name"] == "高数复习新版.txt" and js["document"]["size"] == len(new_body), (st, js))
    st, ctype, body = stu.req("GET", f"/api/documents/{acad_doc_id}/download", raw=True)
    check("下载内容已是替换后的新文件", st == 200 and body == new_body, (st, body[:30]))
    new_path = db_rows("SELECT file_path FROM documents WHERE id=?", (acad_doc_id,))[0]["file_path"]
    check("替换后旧文件已从磁盘清理", new_path != old_path and not os.path.exists(os.path.join(DATA_DIR, "uploads", old_path)) and os.path.exists(os.path.join(DATA_DIR, "uploads", new_path)), (old_path, new_path))

    st, js = sec.req("DELETE", f"/api/documents/{acad_doc_id}")
    check("非归口班委删除资料 403", st == 403, (st, js))
    new_fp = os.path.join(DATA_DIR, "uploads", new_path)
    st, js = acad.req("DELETE", f"/api/documents/{acad_doc_id}")
    check("上传人删除资料并清理磁盘文件", st == 200 and not os.path.exists(new_fp) and not db_rows("SELECT 1 FROM documents WHERE id=?", (acad_doc_id,)), (st, os.path.exists(new_fp)))

    st, js = acad.req("POST", "/api/notices", {"title": "【自动化测试】附件通知：提交复习计划", "category": "学习考试", "urgency": "普通", "body": "请下载附件填写复习计划。", "due_at": "2026-12-31T18:00:00"})
    check("学习委员创建草稿通知（用于附件）", st == 200 and js.get("id"), (st, js))
    nid_att = js["id"]
    st, js = acad.multipart("POST", "/api/documents", fields={"title": "复习计划模板", "category": "学业资料", "notice_id": str(nid_att), "visibility": "全班"},
                            files=[("file", "复习计划模板.txt", "text/plain", "第 1 周：高数".encode("utf-8"))])
    check("上传资料并关联通知附件", st == 200 and js["document"].get("notice_id") == nid_att, (st, js))
    att_id = js["document"]["id"]
    st, js = sec.multipart("POST", "/api/documents", fields={"title": "代挂附件", "category": "团务材料", "notice_id": str(nid_att)}, files=[("file", "x.txt", "text/plain", b"x")])
    check("非归口班委给他人通知挂附件 403", st == 403, (st, js))
    st, js = pres.req("GET", f"/api/notices/{nid_att}")
    check("通知详情返回附件列表", st == 200 and any(a["id"] == att_id for a in js.get("attachments", [])), js.get("attachments"))
    st, js = acad.req("GET", f"/api/documents?notice_id={nid_att}")
    check("按通知筛选附件资料", st == 200 and len(js.get("documents", [])) == 1 and js["documents"][0]["id"] == att_id, [d["title"] for d in js.get("documents", [])])

    print("== 4. 网址导航（后端 CRUD / 权限 / 点击计数） ==")
    st, js = stu.req("GET", "/api/links")
    base_links = js.get("stats", {}).get("total", 0)
    check("初始网址 8 条且普通成员不可添加", st == 200 and base_links >= 8 and js.get("perms", {}).get("can_add") is False and len(js.get("categories", [])) == 8, (st, js.get("stats"), js.get("perms")))
    st, js = stu.req("POST", "/api/links", {"title": "学生不能加", "url": "https://example.com"})
    check("普通成员添加网址 403", st == 403, (st, js))
    st, js = acad.req("POST", "/api/links", {"title": "测试教务入口", "url": "jwc.example.edu.cn/test", "category": "教务教学", "description": "自动化测试网址"})
    check("学委添加网址（自动补 https://）", st == 200 and js["link"]["url"] == "https://jwc.example.edu.cn/test" and js["link"]["owner_code"] == "academic" and js["link"]["can_manage"] is True, (st, js))
    link_id = js["id"]
    st, js = acad.req("POST", "/api/links", {"title": "重复网址", "url": "https://jwc.example.edu.cn/test"})
    check("重复网址被拒 409", st == 409 and js.get("code") == "DUPLICATE", (st, js))
    st, js = acad.req("POST", "/api/links", {"title": "非法协议", "url": "ftp://example.com/a"})
    check("非 http/https 网址被拒 422", st == 422, (st, js))
    st, js = acad.req("POST", "/api/links", {"title": "含空白", "url": "https://example.com/a b"})
    check("含空白的网址被拒 422", st == 422, (st, js))
    st, js = acad.req("POST", "/api/links", {"title": "", "url": "https://example.com/ok"})
    check("网址名称为空被拒 422", st == 422, (st, js))
    st, js = acad.req("PATCH", f"/api/links/{link_id}", {"title": "测试教务入口（新）", "pinned": True})
    check("创建人编辑网址并置顶", st == 200 and js["link"]["title"].endswith("（新）") and js["link"]["pinned"] is True, (st, js))
    st, js = sec.req("PATCH", f"/api/links/{link_id}", {"title": "团支书越权修改"})
    check("非创建人且非归口班委修改网址 403", st == 403, (st, js))
    st, js = pres.req("PATCH", f"/api/links/{link_id}", {"description": "班长补充说明"})
    check("班长可编辑任意网址", st == 200 and js["link"]["description"] == "班长补充说明", (st, js))
    st, js = stu.req("POST", f"/api/links/{link_id}/click", {})
    check("成员点击网址记录计数", st == 200, (st, js))
    st, js = stu.req("GET", "/api/links?q=" + "%E6%B5%8B%E8%AF%95%E6%95%99%E5%8A%A1")
    hit = next((l for l in js.get("links", []) if l["id"] == link_id), None)
    check("搜索网址并验证点击计数为 1", hit is not None and hit["click_count"] == 1, hit)
    st, js = stu.req("GET", "/api/links?category=%E6%95%99%E5%8A%A1%E6%95%99%E5%AD%A6")
    check("按分类筛选网址", st == 200 and all(l["category"] == "教务教学" for l in js.get("links", [])) and any(l["id"] == link_id for l in js["links"]), [l["title"] for l in js.get("links", [])])
    st, js = sec.req("DELETE", f"/api/links/{link_id}")
    check("非创建人删除网址 403", st == 403, (st, js))
    st, js = acad.req("DELETE", f"/api/links/{link_id}")
    check("创建人删除网址成功", st == 200, (st, js))
    st, js = acad.req("PATCH", f"/api/links/{link_id}", {"title": "已删除"})
    check("已删除网址再编辑 404", st == 404, (st, js))
    st, js = pres.req("POST", "/api/links", {"title": "班长默认归口网址", "url": "https://example.org/president", "category": "常用工具"})
    check("班长添加网址默认归口班长", st == 200 and js["link"]["owner_code"] == "president", (st, js))
    st, js = pres.req("DELETE", f"/api/links/{js['id']}")
    check("班长删除自己添加的网址", st == 200, (st, js))
    st, js = stu.req("GET", "/api/links")
    check("清理后网址数量回到基线", st == 200 and js.get("stats", {}).get("total") == base_links, js.get("stats"))

    print("== 5. 群相册（相册 / 照片 CRUD 与审核） ==")
    st, js = stu.req("GET", "/api/albums")
    check("普通成员可查看群相册列表且不可管理", st == 200 and all(a.get("can_manage") is False for a in js.get("albums", [])), (st, len(js.get("albums", []))))
    st, js = stu.req("POST", "/api/albums", {"title": "学生建相册"})
    check("普通成员新建相册 403", st == 403, (st, js))
    st, js = acad.req("POST", "/api/albums", {"title": "学委建相册"})
    check("非宣传委员班委新建相册 403", st == 403, (st, js))
    st, js = pub.req("POST", "/api/albums", {"title": "【自动化测试】主题相册"})
    check("宣传委员新建主题相册", st == 200 and js.get("id"), (st, js))
    alb = js["id"]
    st, js = pub.req("PATCH", f"/api/albums/{alb}", {"title": ""})
    check("相册改名不能为空 422", st == 422, (st, js))
    st, js = pub.req("PATCH", f"/api/albums/{alb}", {"title": "【自动化测试】主题相册（改名）"})
    check("宣传委员编辑相册名", st == 200, (st, js))
    st, js = sec.req("PATCH", f"/api/albums/{alb}", {"title": "越权"})
    check("非宣传委员编辑相册 403", st == 403, (st, js))
    st, js = stu.req("PATCH", f"/api/albums/{alb}", {"title": "越权"})
    check("普通成员编辑相册 403", st == 403, (st, js))

    st, js = pub.req("POST", f"/api/albums/{alb}/photos", {"data": make_jpeg_dataurl(), "caption": "自动化测试照片", "tags": "测试,合影", "segment": "开场", "consent": "未采集", "sensitivity": "normal"})
    check("上传照片进入待审核", st == 200 and js.get("review_state") == "pending_review", (st, js))
    pid = js["id"]
    st, js = stu.req("GET", f"/api/albums/{alb}")
    ids = [p["id"] for p in js.get("photos", [])]
    check("待审核照片对普通成员不可见", st == 200 and pid not in ids, (st, ids))
    st, js = stu.req("GET", f"/api/photos/{pid}/display")
    check("普通成员读取待审核展示图 403", st == 403, (st, js))
    st, js = stu.req("POST", f"/api/albums/{alb}/photos", {"data": make_jpeg_dataurl()})
    check("普通成员上传照片 403", st == 403, (st, js))
    st, js = acad.req("POST", f"/api/albums/{alb}/photos", {"data": make_jpeg_dataurl()})
    check("非宣传委员班委上传照片 403", st == 403, (st, js))
    st, js = pub.req("GET", f"/api/albums/{alb}")
    check("宣传委员相册详情带管理/审核权限", st == 200 and js["perms"].get("can_upload") is True and js["perms"].get("can_manage") is True and js["perms"].get("can_review") is True and js["perms"].get("can_raw") is True, js.get("perms"))
    st, js = stu.req("PATCH", f"/api/photos/{pid}", {"caption": "篡改"})
    check("普通成员编辑照片 403", st == 403, (st, js))
    st, js = sec.req("POST", f"/api/photos/{pid}/review", {"approve": True})
    check("非宣传委员审核照片 403", st == 403, (st, js))
    st, js = pub.req("POST", f"/api/photos/{pid}/review", {"approve": True})
    check("宣传委员审核通过", st == 200, (st, js))
    st, js = stu.req("GET", f"/api/albums/{alb}")
    ids = [p["id"] for p in js.get("photos", [])]
    check("审核通过后成员可见", pid in ids, (st, pid, ids))
    st, ctype, blob = stu.req("GET", f"/api/photos/{pid}/display", raw=True)
    check("成员可读取展示图（JPEG）", st == 200 and blob.startswith(b"\xff\xd8"), st)
    st, js = stu.req("GET", f"/api/photos/{pid}/raw")
    check("普通成员下载原图 403", st == 403, (st, js))
    st, js = mentor.req("GET", f"/api/photos/{pid}/raw")
    check("督导可下载原图（留痕）", st == 200, (st, js))

    st, js = pub.req("PATCH", f"/api/albums/{alb}", {"status": "readonly"})
    check("宣传委员将相册设为只读", st == 200, (st, js))
    st, js = pub.req("POST", f"/api/albums/{alb}/photos", {"data": make_jpeg_dataurl()})
    check("只读相册上传照片 409", st == 409, (st, js))
    st, js = pub.req("PATCH", f"/api/albums/{alb}", {"status": "normal"})
    check("恢复相册可上传", st == 200, (st, js))
    st, js = pub.req("PATCH", f"/api/albums/{alb}", {"status": "bad-value"})
    check("非法相册状态不生效 422", st == 422, (st, js))

    st, js = acad.req("DELETE", f"/api/photos/{pid}")
    check("非上传人且非宣传委员删除照片 403", st == 403, (st, js))
    st, js = pub.req("DELETE", f"/api/photos/{pid}")
    check("宣传委员删除照片成功", st == 200, (st, js))
    st, js = pub.req("GET", f"/api/albums/{alb}")
    check("已删除照片不再出现在相册", pid not in [p["id"] for p in js.get("photos", [])], [p["id"] for p in js.get("photos", [])])

    st, js = org.req("POST", "/api/activities", {"title": "【自动化测试】班级趣味运动会", "type": "班级活动", "participation_mode": "all", "start_at": "2026-12-20T14:00:00", "end_at": "2026-12-20T17:00:00", "location": "江宁校区体育场"})
    check("组织委员发起活动（自动建活动相册）", st == 200 and js.get("id"), (st, js))
    act_id = js["id"]
    st, js = org.req("GET", f"/api/activities/{act_id}")
    act_album = js.get("album_id")
    check("活动关联自动创建的相册", bool(act_album) and js.get("album_id"), js.get("album_id"))
    st, js = org.req("POST", f"/api/activities/{act_id}/publish", {})
    check("组织委员发布活动", st == 200, (st, js))
    st, js = pres.req("DELETE", f"/api/albums/{act_album}")
    check("活动相册不能单独删除 409", st == 409, (st, js))
    st, js = pub.req("POST", f"/api/albums/{act_album}/photos", {"data": make_jpeg_dataurl(color=(200, 120, 90)), "caption": "运动会现场"})
    check("向活动相册上传照片", st == 200, (st, js))
    act_pid = js["id"]
    st, js = pub.req("PATCH", f"/api/albums/{act_album}", {"title": "【自动化测试】运动会 · 相册", "cover_photo_id": act_pid})
    check("活动相册可修改名称与封面", st == 200, (st, js))
    st, js = pub.req("DELETE", f"/api/albums/{alb}")
    check("宣传委员删除主题相册（连带照片）", st == 200, (st, js))
    st, js = pub.req("GET", f"/api/albums/{alb}")
    check("已删除相册详情 404", st == 404, (st, js))
    st, js = stu.req("DELETE", f"/api/albums/{act_album}")
    check("普通成员删除相册 403", st == 403, (st, js))

    print("== 6. QQ 群相册上传 / 分类 / 导入 ==")
    st, js = stu.req("GET", "/api/qq-album/items")
    check("普通成员查看 QQ 群相册 403", st == 403, (st, js))
    st, js = pub.req("GET", "/api/qq-album/items")
    check("宣传委员查看群相册条目与接入配置（已接入本机网关）", st == 200 and "items" in js and "stats" in js and js.get("perms", {}).get("can_manage") is True and js.get("config", {}).get("mode") == "http_api" and js.get("config", {}).get("mode_label") == "HTTP 中转接口", (st, js.get("config"), js.get("perms")))
    st, js = acad.multipart("POST", "/api/qq-album/upload", fields={"album_name": "自动化测试群相册"}, files=[("files", "a.jpg", "image/jpeg", make_jpeg())])
    check("非宣传委员上传群相册照片 403", st == 403, (st, js))
    st, js = pub.multipart("POST", "/api/qq-album/upload",
                           fields={"album_name": "自动化测试群相册", "uploader_nick": "测试同学", "caption": "主题班会现场", "category": ""},
                           files=[("files", "班会现场.jpg", "image/jpeg", make_jpeg()), ("files", "说明.txt", "text/plain", b"not image")])
    check("宣传委员 multipart 上传：成功 1 张、失败 1 个非图片", st == 200 and js.get("added") == 1 and js.get("failed") == 1 and len(js.get("errors", [])) == 1 and len(js.get("ids", [])) == 1, (st, js))
    qq_item_id = js["ids"][0]
    st, js = pub.req("GET", "/api/qq-album/items")
    it = next((x for x in js.get("items", []) if x["id"] == qq_item_id), None)
    check("上传后进入待导入区并自动识别分类（主题班会）", it and it["status"] == "待导入" and it["has_file"] is True and it["category"] == "主题班会" and it["qq_photo_id"].startswith("up-"), it)
    st, ctype, blob = pub.req("GET", f"/api/qq-album/items/{qq_item_id}/thumb", raw=True)
    check("待导入条目缩略图可读取", st == 200 and blob.startswith(b"\xff\xd8"), (st, len(blob)))
    st, js = stu.req("GET", f"/api/qq-album/items/{qq_item_id}/thumb")
    check("普通成员读取群相册缩略图 403", st == 403, (st, js))
    st, js = acad.req("PATCH", f"/api/qq-album/items/{qq_item_id}", {"category": "其他"})
    check("非宣传委员修改条分类 403", st == 403, (st, js))
    st, js = pub.req("PATCH", f"/api/qq-album/items/{qq_item_id}", {"category": "主题团日", "uploader_nick": "王小明", "matched_activity_id": act_id})
    check("宣传委员修改分类 / 上传者 / 关联活动", st == 200, (st, js))
    st, js = pub.req("PATCH", f"/api/qq-album/items/{qq_item_id}", {"status": "已忽略"})
    check("忽略待导入条目", st == 200, (st, js))
    st, js = pub.req("PATCH", f"/api/qq-album/items/{qq_item_id}", {"status": "待导入"})
    check("恢复为待导入", st == 200, (st, js))
    st, js = acad.req("POST", "/api/qq-album/import", {"ids": [qq_item_id]})
    check("非宣传委员导入群相册 403", st == 403, (st, js))
    st, js = pub.req("POST", "/api/qq-album/import", {"ids": [qq_item_id]})
    check("宣传委员导入到匹配活动的相册（待审核）", st == 200 and js.get("imported") == 1 and js.get("failed") == 0 and js.get("album_id") == act_album, (st, js))
    st, js = pub.req("GET", "/api/qq-album/items")
    it = next(x for x in js["items"] if x["id"] == qq_item_id)
    check("导入后条目状态为已导入并记录照片", it["status"] == "已导入" and it.get("imported_photo_id") and it.get("target_album_id") == act_album, it)
    imp_pid = it["imported_photo_id"]
    st, js = pub.req("PATCH", f"/api/qq-album/items/{qq_item_id}", {"category": "其他"})
    check("已导入条目不能再改分类 409", st == 409, (st, js))
    st, js = stu.req("GET", f"/api/albums/{act_album}")
    check("导入照片默认待审核，成员暂不可见", imp_pid not in [p["id"] for p in js.get("photos", [])], imp_pid)
    st, js = pub.req("POST", f"/api/photos/{imp_pid}/review", {"approve": True})
    check("宣传委员审核通过群相册导入照片", st == 200, (st, js))
    st, js = stu.req("GET", f"/api/albums/{act_album}")
    check("审核后成员在相册可见导入照片", imp_pid in [p["id"] for p in js.get("photos", [])], imp_pid)

    st, js = pub.req("POST", "/api/qq-album/upload", {"data": base64.b64encode(make_jpeg(color=(80, 180, 120))).decode(), "filename": "留影.jpg", "album_name": "社区活动影像", "caption": "志愿服务现场", "uploader_nick": "李同学"})
    check("JSON base64 上传群相册照片", st == 200 and js.get("added") == 1, (st, js))
    qq2 = js["ids"][0]
    st, js = pub.req("GET", "/api/qq-album/items")
    it2 = next(x for x in js["items"] if x["id"] == qq2)
    check("第二张按说明识别为志愿服务分类", it2["category"] == "志愿服务", it2.get("category"))
    st, js = pub.req("POST", "/api/qq-album/import", {"ids": [qq2]})
    check("导入未匹配活动的照片进入默认主题相册", st == 200 and js.get("imported") == 1 and js.get("album_id"), (st, js))
    qq_theme_album = js.get("album_id")
    st, js = pub.req("GET", f"/api/albums/{qq_theme_album}")
    check("默认主题相册名为「QQ群相册 · 26级软工2班通知群」", st == 200 and js["title"] == "QQ群相册 · 26级软工2班通知群", js.get("title"))
    st, js = pub.req("DELETE", f"/api/photos/{imp_pid}")
    check("删除相册中由群相册导入的照片", st == 200, (st, js))
    st, js = pub.req("GET", "/api/qq-album/items")
    it = next(x for x in js["items"] if x["id"] == qq_item_id)
    check("删除导入照片后条目回到待导入", it["status"] == "待导入" and not it.get("imported_photo_id"), it)

    st, js = pres.req("PUT", "/api/integrations/qq_group_album", {"mode": "manual", "config": {"source_dir": "data/imports/qq_album"}})
    check("班长临时把群相册切回手工导入模式", st == 200 and (js.get("integration") or {}).get("mode") == "manual", (st, js.get("integration", {}).get("mode")))
    st, js = pub.req("POST", "/api/integrations/qq_group_album/scan", {})
    check("扫描空的本地导入目录返回 409 EMPTY 提示", st == 409 and js.get("code") == "EMPTY", (st, js))
    st, js = acad.req("POST", "/api/integrations/qq_group_album/scan", {})
    check("非宣传委员扫描群相册 403", st == 403, (st, js))
    st, js = pub.req("POST", "/api/integrations/qq_group_album/scan", {"items": [{"qq_photo_id": "smoke-qq-" + SFX, "album_name": "手工推送相册", "caption": "敬老院志愿服务合影", "uploader_nick": "推送同学", "data": make_jpeg_dataurl(color=(180, 140, 90))}]})
    check("手工推送一条群相册照片", st == 200 and js.get("added") == 1, (st, js))
    st, js = pub.req("POST", "/api/integrations/qq_group_album/scan", {"items": [{"qq_photo_id": "smoke-qq-" + SFX, "data": make_jpeg_dataurl()}]})
    check("重复 qq_photo_id 跳过不重复添加", st == 200 and js.get("added") == 0 and js.get("skipped") == 1, (st, js))
    st, js = pub.req("GET", "/api/qq-album/items")
    it3 = next((x for x in js["items"] if x["qq_photo_id"] == "smoke-qq-" + SFX), None)
    check("推送条目出现在待导入区且自动分类为志愿服务", it3 is not None and it3["status"] == "待导入" and it3["category"] == "志愿服务" and it3["has_file"], it3)
    st, js = pub.req("POST", "/api/integrations/qq_group_album/test", {})
    check("群相册手工导入模式测试连接成功", st == 200 and js.get("ok") is True and "本地导入" in js.get("message", ""), (st, js))
    st, js = acad.req("POST", "/api/integrations/qq_group_album/test", {})
    check("非宣传委员测试群相册连接 403", st == 403, (st, js))

    print("== 7. 学校 OA 收件箱与转通知 ==")
    st, js = stu.req("GET", "/api/oa-notices")
    check("普通成员查看 OA 收件箱 403", st == 403, (st, js))
    st, js = acad.req("GET", "/api/oa-notices")
    oa_base = js.get("stats", {}).get("total", 0)
    check("班委可查看 OA 收件箱", st == 200 and "stats" in js, (st, js.get("stats")))
    st, js = stu.req("POST", "/api/integrations/hhu_oa/sync", {"items": []})
    check("普通成员同步 OA 通知 403", st == 403, (st, js))
    st, js = acad.req("POST", "/api/integrations/hhu_oa/sync", {"items": [
        {"source_id": "test-oa-6001-" + SFX, "title": "【自动化测试】关于提交学期总结的通知", "doc_no": "测试〔2026〕1 号", "publisher": "测试部门", "category": "学习考试", "body": "请各班提交学期总结。"},
        {"source_id": "test-oa-6002-" + SFX, "title": "【自动化测试】关于生活服务的通知", "category": "生活后勤", "body": "生活类测试。"},
        {"source_id": "test-oa-6003-" + SFX, "title": "【自动化测试】可忽略的通知", "category": "班级通知", "body": "忽略测试。"}]})
    check("班委手工导入 3 条 OA 通知", st == 200 and js.get("added") == 3 and js.get("failed") == 0, (st, js))
    st, js = acad.req("POST", "/api/integrations/hhu_oa/sync", {"items": [{"source_id": "test-oa-6001-" + SFX, "title": "【自动化测试】关于提交学期总结的通知"}]})
    check("重复 source_id 的 OA 通知跳过", st == 200 and js.get("added") == 0 and js.get("skipped") == 1, (st, js))
    st, js = acad.req("GET", "/api/oa-notices")
    check("OA 收件箱总数增加 3", st == 200 and js.get("stats", {}).get("total") == oa_base + 3, (oa_base, js.get("stats")))
    oa_map = {x["source_id"]: x for x in js.get("items", [])}
    oa1 = oa_map.get("test-oa-6001-" + SFX); oa2 = oa_map.get("test-oa-6002-" + SFX); oa3 = oa_map.get("test-oa-6003-" + SFX)
    check("新 OA 通知待处理且带建议归口", oa1 and oa1["state"] == "待处理" and oa1.get("suggest_owner") == "academic", oa1)
    st, js = pub.req("POST", f"/api/oa-notices/{oa2['id']}/convert", {"category": "生活后勤"})
    check("宣传委员将生活类 OA 转入非本人归口 403", st == 403, (st, js))
    st, js = acad.req("POST", f"/api/oa-notices/{oa1['id']}/convert", {"category": "学习考试", "owner_code": "academic"})
    check("学习委员将学习类 OA 转为班级通知草稿", st == 200 and js.get("status") == "draft" and js.get("notice_id"), (st, js))
    draft_id = js["notice_id"]
    st, js = acad.req("GET", f"/api/notices/{draft_id}")
    check("OA 生成的通知保留来源与文号", js.get("source_system") == "hhu_portal" and js.get("source_doc_no") == "测试〔2026〕1 号" and js.get("status") == "draft", (js.get("source_system"), js.get("source_doc_no"), js.get("status")))
    st, js = acad.req("POST", f"/api/notices/{draft_id}/publish", {})
    check("归口班委发布 OA 转来的普通通知", st == 200 and js.get("status") == "published", (st, js))
    st, js = acad.req("POST", f"/api/oa-notices/{oa1['id']}/convert", {})
    check("已转通知的 OA 再转 409", st == 409, (st, js))
    st, js = acad.req("POST", f"/api/oa-notices/{oa3['id']}/ignore", {})
    check("忽略待处理 OA 通知", st == 200, (st, js))
    st, js = acad.req("POST", f"/api/oa-notices/{oa3['id']}/convert", {})
    check("已忽略 OA 转通知 409", st == 409, (st, js))
    st, js = pres.req("POST", f"/api/oa-notices/{oa2['id']}/convert", {"category": "生活后勤", "owner_code": "life"})
    check("班长代生活委员转 OA 通知", st == 200 and js.get("owner_code") == "life", (st, js))
    st, js = teacher.req("GET", "/api/oa-notices")
    check("督导可查看 OA 收件箱", st == 200 and js.get("stats", {}).get("total", 0) >= oa_base + 3, (st, js.get("stats")))

    print("== 8. 通知闭环（审核 / 回执 / 导出 / 变更） ==")
    st, js = acad.req("POST", "/api/notices", {
        "title": "【自动化测试】四六级准考证打印提醒", "category": "学习考试", "urgency": "重要",
        "body": "请同学们自行打印准考证。", "due_at": "2026-12-31T18:00:00",
        "receipt_config": {"read": True, "confirm": True}, "publish": True})
    check("学委创建重要通知 → 待班长审核", st == 200 and js.get("id"), (st, js))
    nid = js["id"]
    st, js = acad.req("GET", f"/api/notices/{nid}")
    check("待审核通知状态 pending_review 且无回执", js["status"] == "pending_review" and js["stats"]["total"] == 0, js.get("stats"))
    st, dt = stu.req("GET", f"/api/notices/{nid}")
    check("普通成员看不到待审核通知 404", st == 404, (st, dt))
    st, js = acad.req("POST", f"/api/notices/{nid}/review", {"approve": True})
    check("学委自行审核 403", st == 403, (st, js))
    st, js = pres.req("POST", f"/api/notices/{nid}/review", {"approve": True})
    check("班长审核通过 → 发布并生成 27 条回执", st == 200 and js.get("status") == "published" and js.get("receipts") == 27, (st, js))
    st, d = stu.req("GET", f"/api/notices/{nid}")
    check("成员可见已发布通知且可确认", st == 200 and d["stats"]["total"] == 27, (st, d.get("stats")))
    check("成员视角回执明细为空（仅本人回执）", d.get("receipts") == [], len(d.get("receipts") or []))
    st, js = stu.req("POST", f"/api/notices/{nid}/receipts/me", {"action": "confirm"})
    check("成员确认收到", st == 200, (st, js))
    st, d = acad.req("GET", f"/api/notices/{nid}")
    check("班委可见回执明细 27 行 + 已确认 1", len(d.get("receipts", [])) == 27 and d["stats"]["confirmed"] == 1, (len(d.get("receipts", [])), d.get("stats")))
    st, ctype, body = stu.req("GET", f"/api/notices/{nid}/export.csv", raw=True)
    check("普通成员导出回执 403", st == 403, st)
    st, ctype, body = acad.req("GET", f"/api/notices/{nid}/export.csv", raw=True)
    check("学委导出 CSV（BOM + 姓名）", st == 200 and body[:3] == b"\xef\xbb\xbf" and "曹亦然".encode("utf-8") in body, (st, len(body)))
    st, js = acad.req("POST", f"/api/notices/{nid}/updates", {"content": "新增：考场安排已发布"})
    check("归口班委追加通知更新", st == 200, (st, js))
    st, js = acad.req("POST", f"/api/notices/{nid}/remind", {"scope": "unconfirmed"})
    check("归口班委催办未确认名单", st == 200 and isinstance(js.get("count"), int) and js["count"] >= 1, (st, js))
    st, js = acad.req("POST", f"/api/notices/{nid}/escalate", {"note": "3 人未确认"})
    check("普通通知不可通报辅导员 409", st == 409, (st, js))
    st, js = pres.req("POST", f"/api/notices/{nid}/close", {})
    check("班长关闭已发布通知", st == 200, (st, js))
    st, js = pres.req("POST", f"/api/notices/{nid}/escalate", {"note": "3 人未确认"})
    check("未过截止时间的通知不能通报辅导员 409", st == 409, (st, js))

    print("== 9. 匿名诉求回执码闭环 ==")
    st, js = stu.req("POST", "/api/appeals", {"category": "生活后勤", "title": "【自动化测试】匿名诉求", "content": "宿舍水龙头漏水", "anonymous": True})
    check("提交匿名诉求并返回回执码", st == 200 and len(js.get("code", "")) == 6, js)
    code = js["code"]; aid = js["id"]
    st, js = stu.req("GET", f"/api/appeals/by-code?code={code}")
    check("凭回执码查询诉求进度", st == 200 and js.get("appeal", {}).get("id", aid) == aid, js)
    st, js = pres.req("GET", "/api/appeals?view=desk")
    hit = next((a for a in js.get("appeals", []) if a["id"] == aid), None)
    check("班长工作台可见匿名诉求且不暴露提交人", st == 200 and hit is not None and hit.get("submitter_name") == "匿名" and not hit.get("submitter_id"), hit)
    st, js = pres.req("POST", f"/api/appeals/{aid}/accept", {})
    check("班长受理并按归口分派生活委员", st == 200 and js.get("handler_code") == "life", (st, js))
    st, js = pres.req("POST", f"/api/appeals/{aid}/messages", {"content": "已联系后勤维修师傅。"})
    check("办理方回复 → 已反馈", st == 200, (st, js))
    st, js = stu.req("GET", f"/api/appeals/{aid}")
    check("匿名诉求不能按编号访问", st == 404, (st, js))
    st, js = stu.req("POST", "/api/appeals/by-code/messages", {"code": "000000", "content": "x"})
    check("错误回执码留言 404", st == 404, (st, js))
    st, js = stu.req("POST", "/api/appeals/by-code/messages", {"code": code, "content": "已修好，谢谢。"})
    check("匿名提交人凭回执码追加留言", st == 200, (st, js))
    st, js = stu.req("POST", "/api/appeals/by-code/close", {"code": code, "satisfaction": "已解决"})
    check("匿名提交人凭回执码评价并关闭诉求", st == 200, (st, js))
    st, js = stu.req("POST", "/api/appeals/by-code/messages", {"code": code, "content": "归档后再留言"})
    check("已归档匿名诉求不能再留言 409", st == 409, (st, js))

    print("== 10. 课表 / 日程 ==")
    st, js = pres.req("GET", "/api/timetable")
    check("课表 23 条课程 + 4 条备注", st == 200 and js.get("stats", {}).get("total_entries", 0) == 23 and len(js.get("notes", [])) == 4, (st, js.get("stats"), len(js.get("notes", []))))
    check("课表接口不返回任何来源字段", all(k not in js for k in ("owner", "owner_name", "source", "scope_note", "term_code", "timetable_owner_no")) and all(all(k not in e for k in ("student_no", "term", "owner_name", "source")) for e in js.get("entries", [])), [k for k in ("owner", "owner_name", "source", "scope_note", "term_code", "timetable_owner_no") if k in js])
    check("课表返回周次与 5 个大节", js.get("total_weeks", 0) >= 18 and js.get("week", 0) >= 1 and len(js.get("slots", [])) == 5, (js.get("week"), js.get("total_weeks")))
    st, js = pres.req("GET", "/api/dashboard")
    tt_home = js.get("timetable") or {}
    check("首页今日课表不含来源字段", st == 200 and tt_home.get("configured") is True and all(k not in tt_home for k in ("owner", "owner_name", "source", "scope_note")), sorted(tt_home.keys()))
    check("首页看板返回今日日期、相伴天数与通知列表", st == 200 and isinstance(js.get("today"), str) and len(js.get("today", "")) == 10 and isinstance(js.get("together_days"), int) and js.get("together_days", -1) >= 0 and isinstance(js.get("notices"), list), (js.get("today"), js.get("together_days")))
    st, js = pres.req("GET", "/api/calendar")
    check("班级日历默认返回当前月事件", st == 200 and re.match(r"^\d{4}-\d{2}$", js.get("month", "")) and isinstance(js.get("days"), dict) and isinstance(js.get("events"), list), (st, js.get("month"), len(js.get("days", {}))))
    st, js = pres.req("GET", "/api/calendar?month=2026-11")
    check("班级日历可按月份查询", st == 200 and js.get("month") == "2026-11", (st, js.get("month")))
    st, js = pres.req("GET", "/api/calendar?month=bad")
    check("班级日历非法月份回退当前月", st == 200 and re.match(r"^\d{4}-\d{2}$", js.get("month", "")), (st, js.get("month")))
    st, js = stu.req("GET", "/api/calendar")
    check("普通成员可读取班级日历", st == 200 and isinstance(js.get("days"), dict), st)
    st, js = pres.req("GET", "/api/workbench/academic")
    wbtxt = json.dumps(js, ensure_ascii=False)
    check("学习委员工作台课表模块文案不含来源字样", st == 200 and not any(w in wbtxt for w in ("课表来源", "课表基线", "个人课表", "原表", "教务")), [w for w in ("课表来源", "课表基线", "个人课表", "原表", "教务") if w in wbtxt])
    xls_path = os.path.join(BASE, "data", "imports", "timetable_2688020226.xls")
    xls_b64 = base64.b64encode(open(xls_path, "rb").read()).decode("ascii")
    st, js = pub.req("POST", "/api/timetable/import", {"data": "data:application/vnd.ms-excel;base64," + xls_b64, "student_no": "2688020226"})
    check("宣传委员导入课表 403", st == 403, (st, js))
    st, js = acad.req("POST", "/api/timetable/import", {"data": xls_b64})
    check("学习委员重新导入 .xls 课表成功（无需填写学号，响应无来源字段）", st == 200 and js.get("entries") == 23 and js.get("notes") == 4 and "owner_name" not in js and "term" not in js, (st, js))
    st, js = acad.req("POST", "/api/timetable/import", {"data": base64.b64encode(b"not-xls").decode("ascii"), "student_no": "2688020226"})
    check("非法课表文件被拒 422", st == 422, (st, js))
    st, js = pres.req("GET", "/api/schedule")
    check("班级日程 7 天且含课程计数", st == 200 and len(js.get("days", [])) == 7 and js.get("configured") and js.get("counts", {}).get("课程", 0) > 0, (st, js.get("counts")))
    st, js = stu.req("GET", "/api/timetable")
    check("普通成员可查看课表（只读）", st == 200 and js.get("perms", {}).get("can_import") is False, js.get("perms"))

    print("== 11. 对接平台配置（非演示，令牌脱敏） ==")
    st, js = stu.req("GET", "/api/integrations")
    check("普通成员查看对接平台 403", st == 403, (st, js))
    st, js = pres.req("GET", "/api/integrations")
    codes = [i["code"] for i in js.get("integrations", [])]
    check("班长可见 4 个对接平台且无 demo 模式", st == 200 and set(codes) == {"qq_group_album", "zhihui_tuandjian", "pu_pocket", "hhu_oa"} and all("demo" not in (i.get("modes") or []) for i in js["integrations"]), (codes, [i.get("modes") for i in js.get("integrations", [])]))
    check("对接平台模式标签为手工导入/本地清单/HTTP 中转接口", js.get("modes", {}).get("manual") == "手工导入" and js.get("modes", {}).get("manifest") == "本地清单" and js.get("modes", {}).get("http_api") == "HTTP 中转接口" and "demo" not in js.get("modes", {}), js.get("modes"))
    st, js = pres.req("PUT", "/api/integrations/qq_group_album", {"mode": "demo"})
    check("保存 demo 接入方式被拒 422", st == 422, (st, js))
    st, js = acad.req("PUT", "/api/integrations/hhu_oa", {"mode": "manual"})
    check("非归口班委修改 OA 对接 403", st == 403, (st, js))
    st, js = pres.req("PUT", "/api/integrations/qq_group_album", {"mode": "http_api", "config": {"endpoint": "https://relay.example.com/qq", "token": "smoke-secret-123"}})
    integ = js.get("integration", {})
    check("班长保存对接配置且令牌不回显", st == 200 and integ.get("mode") == "http_api" and integ.get("secrets", {}).get("token") is True and "smoke-secret-123" not in json.dumps(js, ensure_ascii=False) and "token" not in (integ.get("config") or {}), (st, integ.get("secrets"), integ.get("config")))
    st, js = pres.req("PUT", "/api/integrations/qq_group_album", {"mode": "manual", "config": {"endpoint": "", "clear_secret": True}})
    integ = js.get("integration", {})
    check("清空已保存令牌并恢复手工导入", st == 200 and integ.get("secrets", {}).get("token") is False and integ.get("mode") == "manual", (st, integ.get("secrets"), integ.get("mode")))
    st, js = sec.req("POST", "/api/integrations/zhihui_tuandjian/test", {})
    check("团支书测试智慧团建连接（本机网关返回 HTTP 200）", st == 200 and js.get("ok") is True and "HTTP 200" in js.get("message", ""), (st, js))

    print("== 11b. 本机 HTTP 中转接口网关：四平台连接与同步 ==")
    gw_port = os.environ.get("CLASSTRACE_GATEWAY_PORT", "8770")
    gw_token = os.environ.get("CLASSTRACE_GATEWAY_TOKEN", "classtrace-local-gateway-token")
    gw = f"http://127.0.0.1:{gw_port}"
    st, js = pres.req("PUT", "/api/integrations/qq_group_album", {"mode": "http_api", "config": {"endpoint": gw + "/api/qq-album", "token": gw_token, "group_name": "26级软工2班通知群", "source_dir": "data/imports/qq_album"}})
    check("班长为 QQ 群相册恢复本机网关接口配置", st == 200 and (js.get("integration") or {}).get("mode") == "http_api" and (js.get("integration") or {}).get("config", {}).get("endpoint") == gw + "/api/qq-album" and (js.get("integration") or {}).get("secrets", {}).get("token") is True and gw_token not in json.dumps(js, ensure_ascii=False), (st, (js.get("integration") or {}).get("secrets")))
    st, js = pub.req("POST", "/api/integrations/qq_group_album/test", {})
    check("QQ 群相册经本机网关测试连接成功", st == 200 and js.get("ok") is True and "HTTP 200" in js.get("message", ""), (st, js))
    st, js = pub.req("POST", "/api/integrations/qq_group_album/scan", {})
    check("QQ 群相册经本机网关同步 7 张待导入", st == 200 and js.get("added") == 7 and js.get("failed") == 0, (st, js))
    st, js = pub.req("POST", "/api/integrations/qq_group_album/scan", {})
    check("QQ 群相册重复扫描不重复添加", st == 200 and js.get("added") == 0 and js.get("skipped") == 7, (st, js))
    st, js = pub.req("GET", "/api/qq-album/items")
    qmap = {x["qq_photo_id"]: x for x in js.get("items", [])}
    check("群相册条目按标题匹配到归档活动", all((qmap.get(k) or {}).get("matched_activity_id") for k in ("qq-20261123-001", "qq-20261120-004", "qq-20261028-006")) and "长征精神接力行" in (qmap.get("qq-20261123-001") or {}).get("matched_activity_title", "") and "光影铸魂" in (qmap.get("qq-20261028-006") or {}).get("matched_activity_title", ""), [(k, (qmap.get(k) or {}).get("matched_activity_title")) for k in ("qq-20261123-001", "qq-20261028-006")])
    check("群相册未入库活动不误配", "qq-20261112-005" in qmap and "qq-20261025-007" in qmap and (qmap.get("qq-20261112-005") or {}).get("matched_activity_id") is None and (qmap.get("qq-20261025-007") or {}).get("matched_activity_id") is None, [(k, (qmap.get(k) or {}).get("matched_activity_id")) for k in ("qq-20261112-005", "qq-20261025-007")])
    st, js = pres.req("GET", "/api/oa-notices")
    oa_n0 = js.get("stats", {}).get("total", 0)
    st, js = pres.req("POST", "/api/integrations/hhu_oa/sync", {})
    check("OA 通知经本机网关同步 6 条", st == 200 and js.get("added") == 6 and js.get("failed") == 0, (st, js))
    st, js = pres.req("POST", "/api/integrations/hhu_oa/sync", {})
    check("OA 通知重复同步跳过", st == 200 and js.get("added") == 0 and js.get("skipped") == 6, (st, js))
    st, js = pres.req("GET", "/api/oa-notices")
    check("OA 收件箱总数 +6 且保留文号", st == 200 and js.get("stats", {}).get("total") == oa_n0 + 6 and any(x.get("doc_no") == "河海教〔2026〕118号" for x in js.get("items", [])), (oa_n0, js.get("stats")))
    st, js = sec.req("GET", "/api/league-records")
    lg_n0 = len(js.get("records", []))
    st, js = sec.req("POST", "/api/integrations/zhihui_tuandjian/sync", {})
    check("智慧团建经本机网关同步 5 条", st == 200 and js.get("added") == 5, (st, js))
    st, js = sec.req("POST", "/api/integrations/zhihui_tuandjian/sync", {})
    check("智慧团建重复同步跳过", st == 200 and js.get("added") == 0 and js.get("skipped") == 5, (st, js))
    st, js = sec.req("GET", "/api/league-records")
    check("团务台账 +5 条", st == 200 and len(js.get("records", [])) == lg_n0 + 5, (lg_n0, len(js.get("records", []))))
    st, js = org.req("GET", "/api/pu-records")
    pu_n0 = js.get("stats", {}).get("total", 0)
    st, js = org.req("POST", "/api/integrations/pu_pocket/sync", {})
    check("PU 口袋校园经本机网关同步 6 条", st == 200 and js.get("added") == 6, (st, js))
    st, js = org.req("POST", "/api/integrations/pu_pocket/sync", {})
    check("PU 重复同步按外部编号更新不新增", st == 200 and js.get("added") == 0 and js.get("updated") == 6, (st, js))
    st, js = org.req("GET", "/api/pu-records")
    check("PU 台账 +6 条且含 1 条已申报", st == 200 and js.get("stats", {}).get("total") == pu_n0 + 6 and js.get("stats", {}).get("submitted", 0) >= 1 and js.get("stats", {}).get("registered", 0) >= 5, (pu_n0, js.get("stats")))
    st, js = pres.req("GET", "/api/integrations")
    stat = {i["code"]: i for i in js.get("integrations", [])}
    check("同步后四平台状态与最近同步时间", (stat.get("qq_group_album") or {}).get("status") == "已同步" and (stat.get("zhihui_tuandjian") or {}).get("status") == "已连接" and (stat.get("pu_pocket") or {}).get("status") == "已连接" and (stat.get("hhu_oa") or {}).get("status") == "已导入" and all((stat.get(c) or {}).get("last_sync_at") for c in ("qq_group_album", "zhihui_tuandjian", "pu_pocket", "hhu_oa")), {k: (v.get("status"), v.get("last_sync_at")) for k, v in stat.items()})

    print("== 12. PU 申报与团务台账 ==")
    st, js = acad.req("GET", "/api/pu-records")
    check("非组织委员查看 PU 台账 403", st == 403, (st, js))
    st, js = org.req("GET", "/api/pu-records")
    check("组织委员查看 PU 台账", st == 200 and "stats" in js, (st, js.get("stats")))
    st, js = acad.req("POST", "/api/pu-records", {"item_name": "不应成功"})
    check("非组织委员登记 PU 申报 403", st == 403, (st, js))
    st, js = org.req("POST", "/api/pu-records", {"item_name": "【自动化测试】PU 申报项目", "category": "志愿服务", "note": "自动化测试"})
    check("组织委员登记 PU 申报", st == 200 and js.get("id"), (st, js))
    pu_id = js["id"]
    st, js = org.req("PATCH", f"/api/pu-records/{pu_id}", {"state": "已申报"})
    check("PU 申报状态更新为已申报", st == 200, (st, js))
    st, js = org.req("GET", "/api/pu-records")
    pu_row = next((r for r in js.get("records", []) if r["id"] == pu_id), None)
    check("PU 记录写入申报时间", pu_row and pu_row["state"] == "已申报" and pu_row.get("submitted_at"), pu_row)
    st, js = pub.req("POST", "/api/integrations/pu_pocket/sync", {"items": [{"item_name": "x"}]})
    check("非组织委员同步 PU 403", st == 403, (st, js))
    st, js = org.req("POST", "/api/integrations/pu_pocket/sync", {"items": [{"item_name": "【自动化测试】PU 导入项目", "external_no": "PU-TEST-" + SFX, "category": "社会实践", "state": "已登记"}]})
    check("组织委员同步 PU 数据新增", st == 200 and js.get("added") == 1, (st, js))
    st, js = org.req("POST", "/api/integrations/pu_pocket/sync", {"items": [{"item_name": "【自动化测试】PU 导入项目", "external_no": "PU-TEST-" + SFX, "category": "社会实践", "state": "已登记"}]})
    check("PU 同步按 external_no 去重更新", st == 200 and js.get("added") == 0 and js.get("updated") == 1, (st, js))
    st, js = acad.req("GET", "/api/league-records")
    check("班委可查看团务台账（含初始推优记录）", st == 200 and len(js.get("records", [])) >= 1 and js.get("perms", {}).get("can_manage") is False, (st, len(js.get("records", [])), js.get("perms")))
    st, js = acad.req("POST", "/api/league-records", {"type": "主题团日", "title": "不应成功"})
    check("非团支书登记团务 403", st == 403, (st, js))
    st, js = sec.req("POST", "/api/league-records", {"type": "主题团日", "title": "【自动化测试】12 月主题团日", "place": "致高楼 A508", "note": "自动化测试"})
    check("团支书登记团务记录", st == 200 and js.get("id"), (st, js))
    lg_id = js["id"]
    st, js = sec.req("PATCH", f"/api/league-records/{lg_id}", {"state": "已完成"})
    check("团务记录状态更新", st == 200, (st, js))
    st, js = org.req("POST", "/api/integrations/zhihui_tuandjian/sync", {"items": [{"title": "x"}]})
    check("非团支书同步智慧团建 403", st == 403, (st, js))
    st, js = sec.req("POST", "/api/integrations/zhihui_tuandjian/sync", {"items": [{"type": "青年大学习", "title": "【自动化测试】青年大学习记录-" + SFX, "state": "已完成"}]})
    check("团支书同步智慧团建数据", st == 200 and js.get("added") == 1, (st, js))
    st, js = sec.req("POST", "/api/integrations/zhihui_tuandjian/sync", {"items": [{"type": "青年大学习", "title": "【自动化测试】青年大学习记录-" + SFX}]})
    check("智慧团建重复记录跳过", st == 200 and js.get("added") == 0 and js.get("skipped") == 1, (st, js))

    print("== 13. 分岗位工作台与权限 ==")
    st, js = pres.req("GET", "/api/workbench")
    check("工作台返回岗位标识列表", st == 200 and "president" in js.get("committee_codes", []), (st, js.get("committee_codes")))
    wb_ok = True
    for cd in ("president", "secretary", "academic", "organizer", "publicity", "life", "psych", "arts", "sports"):
        st, js = pres.req("GET", f"/api/workbench/{cd}")
        if not (st == 200 and js.get("code") == cd and isinstance(js.get("sections"), list) and js.get("metrics")):
            wb_ok = False
            break
    check("班长可读取 9 个岗位工作台", wb_ok, (st, js.get("code") if isinstance(js, dict) else js))
    st, js = sec.req("GET", "/api/workbench/academic")
    check("团支书读取学习委员工作台 403", st == 403, (st, js))
    st, js = sec.req("GET", "/api/workbench/secretary")
    check("团支书读取本岗位工作台且接入智慧团建", st == 200 and js.get("perms", {}).get("holds") is True and (js.get("integration") or {}).get("code") == "zhihui_tuandjian", (st, (js.get("integration") or {}).get("code")))
    st, js = org.req("GET", "/api/workbench/organizer")
    check("组织委员工作台接入 PU 口袋校园", st == 200 and (js.get("integration") or {}).get("code") == "pu_pocket" and any(s.get("kind") == "pu" for s in js.get("sections", [])), (st, (js.get("integration") or {}).get("code")))
    st, js = pub.req("GET", "/api/workbench/publicity")
    check("宣传委员工作台接入 QQ 群相册", st == 200 and (js.get("integration") or {}).get("code") == "qq_group_album", (st, (js.get("integration") or {}).get("code")))
    st, js = acad.req("GET", "/api/workbench/academic")
    check("学习委员工作台含今日课程与课表入口", st == 200 and any(s.get("key") == "today_classes" for s in js.get("sections", [])) and any(s.get("key") == "timetable_link" for s in js.get("sections", [])), st)
    st, js = stu.req("GET", "/api/workbench/academic")
    check("普通成员读取岗位工作台 403", st == 403, (st, js))
    st, js = mentor.req("GET", "/api/workbench/psych")
    check("助学导师只读查看心理委员工作台", st == 200 and js.get("perms", {}).get("readonly") is True and js.get("perms", {}).get("can_act") is False, (st, js.get("perms")))
    st, js = sec.req("POST", "/api/workbench/secretary/tasks", {"title": "【自动化测试】团支书岗位待办"})
    check("团支书登记本岗位待办", st == 200 and js.get("id"), (st, js))
    tid = js["id"]
    st, js = acad.req("PATCH", f"/api/workbench/tasks/{tid}", {"state": "已完成"})
    check("非本岗位班委修改待办 403", st == 403, (st, js))
    st, js = sec.req("PATCH", f"/api/workbench/tasks/{tid}", {"state": "已完成"})
    check("团支书完成本岗位待办", st == 200, (st, js))
    st, js = pres.req("POST", "/api/workbench/arts/tasks", {"title": "【自动化测试】班长代登记文艺委员待办"})
    check("班长代任意岗位登记待办", st == 200 and js.get("id"), (st, js))

    print("== 14. 督导权限边界 ==")
    for acc, label in (("李老师", "辅导员"), ("周老师", "班导师"), ("陈明学长", "助学导师"), ("林悦学姐", "助学导师")):
        try:
            cl = Client(); mm = cl.login(acc)
            st, dash = cl.req("GET", "/api/dashboard")
            check(f"{label} {acc} 可登录并读取首页", st == 200 and abs(dash.get("counts", {}).get("students", 0) - 27) <= 2 and mm.get("is_supervisor") is True, (st, mm.get("post_label")))
        except AssertionError as e:
            check(f"{label} {acc} 登录", False, e)
    st, js = teacher.req("GET", "/api/documents")
    check("辅导员可查看全部资料（含班委可见）", st == 200 and any(d["id"] == psych_doc_id for d in js.get("documents", [])), len(js.get("documents", [])))
    st, js = teacher.req("POST", "/api/notices", {"title": "x", "due_at": "2026-12-31T18:00:00"})
    check("督导不能发通知 403", st == 403, (st, js))
    st, js = teacher.req("POST", "/api/activities", {"title": "x"})
    check("督导不能建活动 403", st == 403, (st, js))
    st, js = teacher.req("PUT", "/api/admin/profile", {"class_name": "督导改"})
    check("督导不能修改班级信息 403", st == 403, (st, js))
    st, js = mentor.req("GET", "/api/qq-album/items")
    check("助学导师查看群相册条目（只读）", st == 200 and js.get("perms", {}).get("can_manage") is False, (st, js.get("perms")))
    st, js = mentor.req("POST", "/api/integrations/qq_group_album/scan", {})
    check("助学导师扫描群相册 403", st == 403, (st, js))

    print("== 14b. 资料库活动按类别归档与策划书挂接 ==")
    from urllib.parse import quote as _quote
    st, js = stu.req("GET", "/api/activities")
    acts = js.get("activities", [])
    tcc = js.get("type_counts") or {}
    types = js.get("types", [])
    check("活动接口按 10 个类别归档并返回类别计数", st == 200 and len(types) == 10 and set(tcc.keys()) == set(types) and sum(tcc.values()) == len(acts) and len(acts) >= 37 and all(a.get("type") in types for a in acts), (st, len(acts), tcc))
    check("归档类别分布与资料库一致（主题团日 6 / 学科竞赛 9 等）", tcc.get("主题团日", 0) >= 6 and tcc.get("学科竞赛与学业互助", 0) >= 9 and tcc.get("联合活动", 0) >= 5 and tcc.get("参观实践", 0) >= 3 and tcc.get("文体赛事", 0) >= 4 and tcc.get("心理健康活动", 0) >= 3 and tcc.get("主题班会", 0) >= 2 and tcc.get("志愿服务", 0) >= 2 and tcc.get("班级团建", 0) >= 2 and tcc.get("其他", 0) >= 1, tcc)
    act_arch = next((a for a in acts if "长征精神接力行" in a.get("title", "")), None)
    check("归档活动带状态、负责人与策划书计数", bool(act_arch) and act_arch.get("status") == "archived" and act_arch.get("doc_count", 0) >= 1 and act_arch.get("lead_name"), act_arch and (act_arch.get("status"), act_arch.get("doc_count"), act_arch.get("lead_name")))
    check("活动接口支持只见类别计数与草稿/归档状态", any(a.get("status") == "draft" for a in acts) and sum(1 for a in acts if a.get("status") == "archived") >= 29, {s: sum(1 for a in acts if a.get("status") == s) for s in set(a.get("status") for a in acts)})
    st, js2 = stu.req("GET", "/api/activities?type=" + _quote("主题团日"))
    check("活动接口按类别筛选", st == 200 and js2.get("type") == "主题团日" and len(js2.get("activities", [])) >= 6 and all(a["type"] == "主题团日" for a in js2.get("activities", [])), (st, len(js2.get("activities", []))))
    st, js2 = stu.req("GET", f"/api/activities/{act_arch['id']}")
    adocs = js2.get("documents", [])
    check("活动详情返回关联策划书（含下载 / 预览地址）", st == 200 and len(adocs) == act_arch.get("doc_count") and js2.get("doc_count") == act_arch.get("doc_count") and all({"id", "title", "category", "file_name", "download_url", "activity_id"} <= set(d.keys()) and d["activity_id"] == act_arch["id"] for d in adocs), (st, len(adocs)))
    st, ctype, blob = stu.req("GET", adocs[0]["download_url"], raw=True)
    check("归档策划书原件可由同学下载", st == 200 and len(blob) > 1024 and ("pdf" in ctype or "word" in ctype or "octet" in ctype), (st, ctype, len(blob)))
    st, js = stu.req("GET", "/api/documents")
    ds = js.get("stats", {})
    check("资料库含 40 份已挂接活动的策划书附件", st == 200 and ds.get("linked_activity", 0) >= 40 and any(d.get("activity_id") == act_arch["id"] for d in js.get("documents", [])), ds)
    st, js = stu.req("GET", f"/api/documents?activity_id={act_arch['id']}")
    dlist = js.get("documents", [])
    check("资料文件接口支持按活动筛选", st == 200 and len(dlist) == act_arch.get("doc_count") and str(js.get("activity_id")) == str(act_arch["id"]) and all(d.get("activity_title") == act_arch["title"] for d in dlist), (st, len(dlist), js.get("activity_id")))
    st, js = acad.multipart("POST", "/api/documents", fields={"title": "【自动化测试】活动策划书挂接测试", "category": "学业资料", "activity_id": str(act_arch["id"])}, files=[("file", "plan.txt", "text/plain", b"plan v1")])
    link_doc_id = (js.get("document") or {}).get("id")
    check("上传资料时可关联活动", st == 200 and link_doc_id and (js.get("document") or {}).get("activity_id") == act_arch["id"] and (js.get("document") or {}).get("activity_title") == act_arch["title"], (st, (js.get("document") or {}).get("activity_id")))
    st, js = acad.req("PATCH", f"/api/documents/{link_doc_id}", {"activity_id": ""})
    check("编辑资料可取消关联活动", st == 200 and js.get("document", {}).get("activity_id") is None, (st, js.get("document", {}).get("activity_id")))
    st, js = acad.req("POST", "/api/documents", {"title": "【自动化测试】不存在的活动", "category": "学业资料", "filename": "x.txt", "data": base64.b64encode(b"x").decode(), "activity_id": 999999})
    check("关联不存在的活动 404", st == 404, (st, js))
    st, js = acad.req("DELETE", f"/api/documents/{link_doc_id}")
    check("清理挂接测试资料", st == 200, (st, js))

    print("== 15. 审计日志 ==")
    actions = {r["action"] for r in db_rows("SELECT DISTINCT action FROM audit_logs")}
    need = {"login", "document.upload", "document.update", "document.delete", "link.create", "link.update", "link.delete",
            "album.update", "album.delete", "photo.delete", "qq_album.upload", "qq_album.import", "photo.review_approve",
            "admin.member_create", "admin.member_update", "admin.member_delete", "admin.assignment_create", "admin.assignment_delete",
            "admin.profile", "admin.password_reset", "notice.create", "notice.review_approve", "oa.sync", "integration.update"}
    missing = sorted(need - actions)
    check("关键动作均已写入审计日志", not missing, missing)
    appeal_row = db_rows("SELECT submitter_id, anonymous FROM appeals WHERE id=?", (aid,))
    check("匿名诉求不落提交人", appeal_row and appeal_row[0]["submitter_id"] is None and appeal_row[0]["anonymous"] == 1, appeal_row)

    print("\n结果：%d 通过，%d 失败" % (len(PASS), len(FAIL)))
    if FAIL:
        print("失败项：" + "、".join(FAIL))
        sys.exit(1)


if __name__ == "__main__":
    main()
