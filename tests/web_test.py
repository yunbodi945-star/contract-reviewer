# -*- coding: utf-8 -*-
"""阶段 B 网页版端到端测试：mock 模式走通页面 API 全流程，不调真实模型。
运行：python tests/web_test.py（项目根目录）"""
import io
import json
import os
import sys
import threading
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import webapp  # noqa: E402

PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ✅", name)
    else:
        FAIL += 1
        print("  ❌", name, extra)


SAMPLE = open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))),
    "samples/sample_08_应届生劳动合同_虚构.txt"), encoding="utf-8").read()

# 脱敏捕获：记录发给模型的全部消息
sent = []


def capturing_chat(messages):
    sent.append(json.dumps(messages, ensure_ascii=False))
    return webapp.mock_review_chat(messages)


store = webapp.Store(chat_fn=capturing_chat, mock=True,
                     review_limit=3, ask_limit=2,
                     access_code="", daily_review_limit=1000)
server = webapp.make_server("127.0.0.1", 0, store)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % port


def req(path, data=None, token=None, raw=None, ctype="application/json"):
    headers = {"Content-Type": ctype}
    if token:
        headers["X-Session"] = token
    body = raw if raw is not None else (
        json.dumps(data).encode() if data is not None else None)
    r = urllib.request.Request(BASE + path, data=body, headers=headers,
                               method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def jreq(path, data=None, token=None):
    code, body = req(path, data, token)
    return code, json.loads(body.decode())


print("== 首页与会话 ==")
code, body = req("/")
html = body.decode()
check("首页 200 且手机竖屏 viewport", code == 200 and "width=device-width" in html)
check("首页明示隐私数据流向", "第三方大模型" in html and "不落盘" in html)
check("首页文件拖拽第一入口 + 图片支持 + 粘贴次要入口",
      "把合同文件拖到这里" in html and ".png,.jpg" in html
      and "粘贴合同文字" in html)
check("苹果式界面关键元素（大标题/步骤/信任徽章）",
      "陪你改到满意为止" in html and "上传" in html and "整改" in html
      and "劳动合同附法条与案例" in html)
check("Apple 精确参数（画布/正文/次级/唯一强调色/字距）",
      all(x in html for x in ["#FBFBFD", "#F5F5F7", "#1D1D1F", "#515154", "#0071E3",
                              "letter-spacing:-.035em", "line-height:1.08"]))
check("提亮去灰（亮画布/深次级字/玻璃高白度/禁用浅蓝/hero纯白分区）",
      "--canvas:#FBFBFD" in html and "--glass:rgba(251,251,253,.82)" in html
      and "button:disabled{background:#A9CFF5" in html
      and "--hero-bg:#FFFFFF" in html and "--text-card:#333336" in html
      and "--canvas:#FBFBFD" in webapp.GATE_HTML)
check("同心圆角 R28=R20+padding8 + Bento 网格",
      "--r-outer:28px" in html and "--r-inner:20px" in html
      and "--pad:8px" in html and 'class="bento"' in html)
check("液态玻璃 + 镜面内高光 + 光标追光",
      "backdrop-filter:blur(24px) saturate(180%)" in html
      and "--highlight:rgba(255,255,255,.85)" in html
      and "inset 0 1px 0 var(--highlight)" in html
      and "--mx" in html and "pointermove" in html)
check("弹簧动效 + 胶囊滑动 + reduced-motion 降级",
      "cubic-bezier(.34,1.56,.64,1)" in html and "step-pill" in html
      and "prefers-reduced-motion" in html)
check("禁用蓝紫渐变/大黑阴影（仅骨架中性 shimmer 渐变）",
      html.count("linear-gradient") == 1
      and "var(--surface-2) 25%" in html
      and "purple" not in html and "rgba(0,0,0,.3" not in html)
check("设计令牌统一（语义色/间距/字阶/时长）",
      all(x in html for x in ["--surface:", "--surface-2:", "--text-1:",
                              "--text-2:", "--accent-text:", "--space-4:",
                              "--fs-display:", "--fs-title:", "--fs-body:",
                              "--dur-fast:180ms", "--dur-slow:400ms"]))
check("暗色模式完整适配 + 手动切换记忆",
      "prefers-color-scheme:dark" in html
      and ':root[data-theme="dark"]' in html
      and "--canvas:#000000" in html and "--card:#1C1C1E" in html
      and "--accent-text:#2997FF" in html
      and 'id="themeBtn"' in html
      and "localStorage.setItem('theme'" in html
      and "prefers-color-scheme:dark" in webapp.GATE_HTML
      and ':root[data-theme="dark"]' in webapp.GATE_HTML)
check("玻璃二八（玻璃仅顶栏/拖拽/口令，步骤与卡片实色）",
      html.count("backdrop-filter:blur(24px)") == 4  # 顶栏+拖拽，各含 -webkit- 前缀
      and ".steps{position:relative" in html
      and "background:var(--card);border:1px solid var(--line);box-shadow:var(--shadow)}" in html)
check("骨架屏延迟200ms + 进度文案 + 防CLS预留",
      'id="skeleton"' in html and "sk-line" in html and "shimmer" in html
      and "},200)}" in html and "showSkeleton([" in html
      and "#result{min-height:160px}" in html
      and ".skeleton{min-height:340px}" in html)
check("按钮 loading 态防重复点击（审查/迭代/咨询/下载）",
      "button.loading" in html and "setLoading($('reviewBtn'),true" in html
      and "iterate(this)" in html and ",this)" in html
      and "btn.disabled=on" in html)
check("一键试用示例合同（虚构明示+直接审查）",
      "一键试用示例合同" in html and "SAMPLE_TEXT" in html
      and "虚构示例" in html and "trySample" in html)
check("六类场景卡横滚 + 点击预选类型立场",
      html.count('class="scene"') == 6 and "pickScene('劳动合同','乙方'" in html
      and "pickScene('采购','甲方'" in html
      and "scroll-snap-type:x mandatory" in html)
check("成果预览左右分栏 + 静态示意明示不冒充真实结论",
      'class="preview"' in html and "静态示意，非真实审查结论" in html
      and "整改后" in html and "grid-template-columns:1fr 1.15fr" in html)
check("FAQ 折叠四问（隐私/准确性/收费未定/不支持）",
      all(x in html for x in ["我的合同会被存下来吗", "能替代律师吗",
                              "暂无收费功能", "什么合同审不了"]))
check("数据条如实口径 + 无虚假评价/logo",
      "召回评估" in html and "数字偏乐观，盲测待做" in html
      and "12 个官方来源相似案例" in html and "其余五类" in html
      and "暂无法条/案例库" in html
      and "用户评价" not in html and "客户案例" not in html)
check("网页层无 emoji 图标（色点承担层级）",
      all(x not in html for x in ["🔴", "🟠", "🟡", "🟢"])
      and webapp.LEVEL_LABEL["高"] == "必须改")
check("口令页液态玻璃与同心圆角",
      "backdrop-filter:blur(24px) saturate(180%)" in webapp.GATE_HTML
      and "border-radius:28px" in webapp.GATE_HTML
      and "border-radius:20px" in webapp.GATE_HTML
      and "prefers-reduced-motion" in webapp.GATE_HTML)
code, sess = jreq("/api/session", {})
token = sess["token"]
import readers as _readers
check("会话 token 随机且 OCR 状态如实声明",
      len(token) >= 32 and sess["ocr_supported"] is _readers.ocr_available())
code, _ = jreq("/api/state", token="fake-token")
check("伪造 token 被拒（会话隔离）", code == 401)
code, sess2 = jreq("/api/session", {})
code, st2 = jreq("/api/state", token=sess2["token"])
check("另一会话看不到本会话数据", st2.get("ready") is False)

print("== 上传与识别 ==")
boundary = "----testboundary"
mp = ("--%s\r\nContent-Disposition: form-data; name=\"file\"; "
      "filename=\"合同.txt\"\r\nContent-Type: text/plain\r\n\r\n"
      % boundary).encode() + SAMPLE.encode() + \
     ("\r\n--%s--\r\n" % boundary).encode()
code, body = req("/api/upload", token=token, raw=mp,
                 ctype="multipart/form-data; boundary=%s" % boundary)
up = json.loads(body.decode())
check("txt 上传解析出合同文本", code == 200 and "试用期" in up["text"])
mp_bad = mp.replace("合同.txt".encode(), "合同.exe".encode())
code, body = req("/api/upload", token=token, raw=mp_bad,
                 ctype="multipart/form-data; boundary=%s" % boundary)
check("exe 上传被拒", code == 400)
# 图片上传：本地无 OCR 引擎时优雅降级明示；mock 引擎时走通识别
_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
mp_img = ("--%s\r\nContent-Disposition: form-data; name=\"file\"; "
          "filename=\"合同照片.png\"\r\nContent-Type: image/png\r\n\r\n"
          % boundary).encode() + _png + \
         ("\r\n--%s--\r\n" % boundary).encode()
if not _readers.ocr_available():
    code, body = req("/api/upload", token=token, raw=mp_img,
                     ctype="multipart/form-data; boundary=%s" % boundary)
    check("无 OCR 引擎时图片上传明示降级", code == 400
          and "OCR" in body.decode())
_orig_ocr, _orig_avail = _readers.ocr_image_bytes, _readers.ocr_available
_readers.ocr_available = lambda: True
_readers.ocr_image_bytes = lambda data: "劳动合同 试用期六个月 工资八千 社会保险 条款识别文本足够长"
try:
    code, body = req("/api/upload", token=token, raw=mp_img,
                     ctype="multipart/form-data; boundary=%s" % boundary)
    up_img = json.loads(body.decode())
    check("图片上传 OCR 识别进审查流程",
          code == 200 and up_img["ocr_used"] and "试用期" in up_img["text"]
          and up_img["kind"] == "png" and up_img["size"] > 0)
    mp_fake = mp_img.replace(b"\x89PNG", b"NOTP")
    code, _ = req("/api/upload", token=token, raw=mp_fake,
                  ctype="multipart/form-data; boundary=%s" % boundary)
    check("伪造图片（魔数不符）被拒", code == 400)
finally:
    _readers.ocr_image_bytes, _readers.ocr_available = _orig_ocr, _orig_avail
code, det = jreq("/api/detect", {"text": SAMPLE}, token)
check("自动识别劳动合同+建议乙方立场",
      det["contract_type"] == "劳动合同" and det["stance"] == "乙方", det)
code, det2 = jreq("/api/detect", {"text": "房屋租赁合同 承租人 出租人 押金 租金"}, token)
check("自动识别租赁", det2["contract_type"] == "租赁")
code, det3 = jreq("/api/detect", {"text": "劳务派遣合同 派遣单位 用工单位 被派遣劳动者 派遣期限 同工同酬 劳动合同 社会保险"}, token)
check("自动识别劳务派遣优先于劳动合同", det3["contract_type"] == "劳务派遣" and det3["stance"] == "乙方", det3)
code, det4 = jreq("/api/detect", {"text": "货物买卖合同 出卖人 买受人 标的物 定金 交付 检验"}, token)
check("自动识别普通采购", det4["contract_type"] == "普通采购" and det4["stance"] == "甲方", det4)
code, det5 = jreq("/api/detect", {"text": "设备采购合同 供方 需方 安装调试 质保期 设备型号 交货验收"}, token)
check("设备采购不误识别为普通采购", det5["contract_type"] == "采购", det5)

print("== 脱敏 ==")
masked, mapping = webapp.desensitize(
    "甲方星野云科技有限公司，月工资8000元，手机13812345678，"
    "身份证110101199001011234")
check("公司/金额/手机/身份证全替换",
      all(x not in masked for x in
          ["星野云科技有限公司", "8000元", "13812345678", "110101199001011234"]),
      masked)
check("脱敏可本地还原",
      "星野云科技有限公司" in webapp.restore_text(masked, mapping))

print("== 审查（mock + 脱敏） ==")
code, state = jreq("/api/review", {
    "text": SAMPLE + "\n联系人手机13812345678", "stance": "乙方",
    "contract_type": "劳动合同", "desensitize": True,
    "source_name": "sample_08"}, token)
check("审查返回 ready 状态", code == 200 and state["ready"], state.get("error"))
check("一页纸结论存在", "一页纸结论" in state["one_page"])
check("深度标注 ★★★", "★★★" in state["depth"])
check("问题清单按严重程度分组", bool(state["groups"]))
check("大白话类别存在", all(c["plain_category"] for c in state["cards"]))
check("网页卡片案例栏有真实案例或暂无明示",
      all(c["case_text"] for c in state["cards"])
      and any("court.gov.cn" in c["case_text"] or "gov.cn" in c["case_text"]
              for c in state["cards"]))
check("网页卡片法条依据呈现",
      any(c.get("basis_text") for c in state["cards"]))
check("逐条对照原文/改后齐全",
      all(c["current"] and (c["original"] or c["status"] == "added")
          for c in state["cards"]))
joined = "".join(sent)
check("发送给模型的内容不含真实公司名/手机号/金额",
      "星野云科技有限公司" not in joined and "13812345678" not in joined
      and "8000 元" not in joined)
check("结果本地还原公司名",
      "星野云科技有限公司" in json.dumps(state, ensure_ascii=False))
check("占位符待填清单非空且清洁版不可导出",
      bool(state["placeholders"]) and state["clean_exportable"] is False)

print("== 导出拦截与迭代 ==")
code, body = req("/api/export?kind=clean", token=token)
check("占位符未填清洁版导出被拦截 409", code == 409)
code, body = req("/api/export?kind=tracked", token=token)
check("修订痕迹版可下载且含 w:ins",
      code == 200 and b"w:ins" in zipfile.ZipFile(
          io.BytesIO(body)).read("word/document.xml"))
decisions = {str(c["index"]): {"action": "accept", "comment": ""}
             for c in state["cards"]}
first = state["cards"][0]["index"]
second = state["cards"][1]["index"]
decisions[str(first)] = {"action": "reject", "comment": ""}
decisions[str(second)] = {"action": "comment", "comment": "缓一点"}
fills = {p["placeholder"]: "双方书面确认的事项" for p in state["placeholders"]}
code, state2 = jreq("/api/iterate", {
    "decisions": decisions, "fills": fills,
    "acknowledge_swap": True, "acknowledge_unresolved": True}, token)
check("迭代生成 v2", code == 200 and state2["version"] == 2, state2.get("error"))
check("拒绝条保留原文",
      next(c for c in state2["cards"] if c["index"] == first)["status"] == "rejected")
check("提意见条已重改（mock 标注）",
      "mock" in next(c for c in state2["cards"]
                     if c["index"] == second)["current"])
check("版本历史留痕", len(state2["history"]) >= 2)
code, body = req("/api/export?kind=clean", token=token)
if state2["clean_exportable"]:
    check("填完占位符清洁版可下载 docx",
          code == 200 and body[:2] == b"PK")
else:
    check("仍有拦截项时清洁版继续拦截并如实呈现",
          code == 409 and bool(state2["blockers"] or state2["placeholders"]),
          state2["blockers"])

print("== 咨询问答与限流 ==")
code, ans = jreq("/api/ask", {"index": first, "question": "不改会怎样？"}, token)
check("锚定条款问答返回", code == 200 and "mock" in ans["answer"])
jreq("/api/ask", {"index": first, "question": "再问"}, token)
code, _ = jreq("/api/ask", {"index": first, "question": "超限"}, token)
check("问答次数上限生效", code == 429)
for _ in range(3):
    code, _ = jreq("/api/review", {"text": SAMPLE, "stance": "乙方",
                                   "contract_type": "劳动合同"}, token)
check("审查次数上限生效", code == 429)
code, _ = jreq("/api/delete", {}, token)
code, _ = jreq("/api/state", token=token)
check("主动删除会话后不可访问", code == 401)

print("== 部署：端口解析 / 访问口令 / 全局日上限 ==")
check("无 PORT 时默认 127.0.0.1:8765",
      webapp.resolve_bind(None, None, {}) == ("127.0.0.1", 8765))
check("有 PORT 时监听 0.0.0.0:PORT",
      webapp.resolve_bind(None, None, {"PORT": "8080"}) == ("0.0.0.0", 8080))
check("--port/--host 优先于 PORT",
      webapp.resolve_bind("127.0.0.1", 9999, {"PORT": "8080"})
      == ("127.0.0.1", 9999))
os.environ["ACCESS_CODE"] = "env-code"
os.environ["DAILY_REVIEW_LIMIT"] = "7"
_env_store = webapp.Store(mock=True)
check("Store 默认读 ACCESS_CODE / DAILY_REVIEW_LIMIT 环境变量",
      _env_store.access_code == "env-code"
      and _env_store.daily_review_limit == 7)
del os.environ["ACCESS_CODE"], os.environ["DAILY_REVIEW_LIMIT"]

store2 = webapp.Store(mock=True, access_code="test-code-123",
                      daily_review_limit=2, review_limit=10)
server2 = webapp.make_server("127.0.0.1", 0, store2)
threading.Thread(target=server2.serve_forever, daemon=True).start()
BASE2 = "http://127.0.0.1:%d" % server2.server_address[1]


def req2(path, data=None, token=None, code=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Session"] = token
    if code is not None:
        headers["X-Access-Code"] = code
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(BASE2 + path, data=body, headers=headers,
                               method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


code, body = req2("/healthz")
check("healthz 免口令 200 ok", code == 200 and body.strip() == b"ok")
code, body = req2("/")
check("无口令访问页面 401 且给口令输入框",
      code == 401 and 'type="password"' in body.decode())
code, _ = req2("/", code="wrong-code")
check("错口令访问页面 401", code == 401)
code, body = req2("/", code="test-code-123")
check("对口令访问页面 200", code == 200 and "合同风险审查助手" in body.decode())
code, _ = req2("/api/session", {})
check("无口令调 API 401", code == 401)
code, _ = req2("/api/session", {}, code="wrong-code")
check("错口令调 API 401", code == 401)
code, body = req2("/api/session", {}, code="test-code-123")
tok_a = json.loads(body.decode())["token"]
check("对口令调 API 200 拿到会话", code == 200 and bool(tok_a))
code, _ = req2("/api/state", token=tok_a)
check("有会话无口令仍 401（所有 API 都要口令）", code == 401)

_review = {"text": SAMPLE, "stance": "乙方", "contract_type": "劳动合同"}
code, _ = req2("/api/review", _review, token=tok_a, code="test-code-123")
check("日上限内第 1 次审查通过", code == 200)
_, body = req2("/api/session", {}, code="test-code-123")
tok_b = json.loads(body.decode())["token"]
code, _ = req2("/api/review", _review, token=tok_b, code="test-code-123")
check("跨会话计数第 2 次审查通过", code == 200)
_, body = req2("/api/session", {}, code="test-code-123")
tok_c = json.loads(body.decode())["token"]
code, body = req2("/api/review", _review, token=tok_c, code="test-code-123")
check("超全局日上限 429 且明确提示",
      code == 429 and "今日全站审查次数已达上限" in body.decode())
_orig_today = webapp._today_str
webapp._today_str = lambda: "2099-01-01"
try:
    code, _ = req2("/api/review", _review, token=tok_c, code="test-code-123")
    check("日期变化后日上限重置", code == 200)
finally:
    webapp._today_str = _orig_today

print("== 最终审查必须修：安全/界面回归 ==")
import socket as _socket

# 脱敏扩围 + 随机后缀 + 跨消息共享 mapping
_src = ("星野云科技有限公司，金额¥1,200,000，另付5万元与伍万元，"
        "手机138-1234-5678，邮箱a@b.com，银行卡6222 0212 3456 7890，"
        "信用代码91110108MA01ABCD2X，身份证110101199001011234")
_masked, _mp = webapp.desensitize(_src)
check("脱敏扩围万/¥/银行卡/邮箱/信用代码/分隔手机号",
      all(x not in _masked for x in
          ["1,200,000", "5万元", "伍万元", "138-1234", "a@b.com",
           "6222", "91110108", "1101011990"])
      and "·" in _masked, _masked)
check("脱敏还原完整", webapp.restore_text(_masked, _mp) == _src)
_masked2, _ = webapp.desensitize("再次提到5万元", _mp)
check("跨消息共享mapping同实体同占位符",
      [p for p, o in _mp.items() if o == "5万元"][0] in _masked2)

# 前端：未决定/无障碍/触控/移动端/结果前移/状态显式
check("前端默认未决定+aria+焦点管理",
      'value="undecided" checked' in html and "aria-live" in html
      and "aria-pressed" in html and 'tabindex="0" role="button"' in html
      and "resultTitle" in html)
check("触控≥44px+输入16px防iOS缩放",
      "min-height:44px" in html and "font-size:16px;min-height:44px" in html)
check("移动端上传提前+Bento两列",
      ".upload-card{order:3}" in html
      and ".bento{grid-template-columns:1fr 1fr}" in html)
check("骨架/结果在上传卡下方（预览之前）",
      html.index('id="uploadCard"') < html.index('id="skeleton"')
      < html.index('id="result"') < html.index("审完长这样"))
check("mock/OCR状态显式+信任文案改实",
      'id="modeBadge"' in html and "服务器内存中还原" in html
      and "可能漏检" in html and "绝不编造" not in html
      and "收费设想" not in html and "本地还原" not in html)
check("示例防连点/覆盖确认/init竞态",
      "_sampleRunning" in html and "覆盖它" in html
      and "初始化失败" in html and 'id="reviewBtn" onclick="doReview()" disabled' in html)

def _serve(store_obj):
    srv = webapp.make_server("127.0.0.1", 0, store_obj)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]

def _req(base, path, data=None, token=None, code=None, raw=None,
         ctype="application/json"):
    headers = {"Content-Type": ctype}
    if token:
        headers["X-Session"] = token
    if code is not None:
        headers["X-Access-Code"] = code
    body = raw if raw is not None else (
        json.dumps(data).encode() if data is not None else None)
    r = urllib.request.Request(base + path, data=body, headers=headers,
                               method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()

# 全局日 LLM 预算：review/iterate/ask 全计
_store_b = webapp.Store(mock=True, access_code="", daily_review_limit=100,
                        daily_llm_limit=3)
_srv_b, _base_b = _serve(_store_b)
_code, _body = _req(_base_b, "/api/session", {})
_tok_b = json.loads(_body)["token"]
_code, _body = _req(_base_b, "/api/review",
                    {"text": SAMPLE, "stance": "乙方",
                     "contract_type": "劳动合同", "desensitize": False},
                    token=_tok_b)
_state_b = json.loads(_body)
check("预算内审查通过（3次调用内）", _code == 200, _code)
_code, _body = _req(_base_b, "/api/ask",
                    {"index": 1, "question": "不改会怎样"}, token=_tok_b)
# mock ask 不调模型；用 iterate comment 触发模型调用耗预算
_dec_b = {str(c["index"]): {"action": "comment", "comment": "改一下"}
          for c in _state_b["cards"][:5]}
_code, _body = _req(_base_b, "/api/iterate",
                    {"decisions": _dec_b, "fills": {}}, token=_tok_b)
check("全局日LLM预算超限429（iterate计入）",
      _code == 429 and "上限" in _body.decode(), (_code, _body[:200]))
_srv_b.shutdown()

# iterate 单会话上限 + 会话总数上限 + 导出 md
_store_c = webapp.Store(mock=True, access_code="", daily_review_limit=100,
                        daily_llm_limit=10000, iterate_limit=1,
                        max_sessions=2)
_srv_c, _base_c = _serve(_store_c)
_toks = []
for _i in range(3):
    _code, _body = _req(_base_c, "/api/session", {})
    _toks.append((_code, json.loads(_body).get("token")))
check("会话总数上限", _toks[0][0] == 200 and _toks[2][0] == 429, _toks)
_tok_c = _toks[0][1]
_code, _body = _req(_base_c, "/api/review",
                    {"text": SAMPLE, "stance": "乙方",
                     "contract_type": "劳动合同", "desensitize": False},
                    token=_tok_c)
for _kind, _name in [("report", "审查报告"), ("onepage", "一页纸"),
                     ("decisions", "决策留痕")]:
    _code, _body = _req(_base_c, "/api/export?kind=" + _kind, token=_tok_c)
    check("网页导出%s md" % _name,
          _code == 200 and _name.encode() in _body, _code)
_code, _ = _req(_base_c, "/api/iterate",
                {"decisions": {}, "fills": {}}, token=_tok_c)
_code2, _body2 = _req(_base_c, "/api/iterate",
                      {"decisions": {}, "fills": {}}, token=_tok_c)
check("iterate单会话上限", _code == 200 and _code2 == 429,
      (_code, _code2))
# 条款数上限 API 预检
_many_text = "\n".join("第%d条 条款\n内容%d。" % (i, i) for i in range(1, 202))
_code, _body = _req(_base_c, "/api/review",
                    {"text": _many_text, "stance": "中立",
                     "contract_type": "通用"}, token=_tok_c)
check("条款超200 API拒绝413", _code == 413, _code)
_srv_c.shutdown()

# 口令失败限流退避
_store_d = webapp.Store(mock=True, access_code="right-code-123",
                        daily_review_limit=10)
_srv_d, _base_d = _serve(_store_d)
_codes = [_req(_base_d, "/", code="wrong")[0] for _ in range(6)]
check("口令失败5次后退避429", _codes[-1] == 429, _codes)
_code, _ = _req(_base_d, "/", code="right-code-123")
check("退避期间正确口令也限流", _code == 429, _code)
_srv_d.shutdown()

# 非回环无口令拒绝启动
_saved_code = os.environ.pop("ACCESS_CODE", None)
try:
    webapp.main(["--host", "0.0.0.0", "--port", "0", "--mock"])
    check("非回环无ACCESS_CODE拒绝启动", False)
except SystemExit as _e:
    check("非回环无ACCESS_CODE拒绝启动", "拒绝启动" in str(_e))
finally:
    if _saved_code is not None:
        os.environ["ACCESS_CODE"] = _saved_code

# Content-Length 校验（原始 socket）
_store_e = webapp.Store(mock=True, access_code="")
_srv_e, _base_e = _serve(_store_e)
_port_e = _srv_e.server_address[1]
def _raw_req(payload):
    with _socket.create_connection(("127.0.0.1", _port_e), timeout=5) as sk:
        sk.sendall(payload)
        return sk.recv(4096).decode("utf-8", "replace")
_resp = _raw_req(b"POST /api/session HTTP/1.1\r\nHost: x\r\n"
                 b"Content-Length: -5\r\n\r\n")
check("负Content-Length拒绝400", " 400 " in _resp.split("\r\n")[0], _resp[:80])
_resp = _raw_req(b"POST /api/session HTTP/1.1\r\nHost: x\r\n"
                 b"Content-Length: abc\r\n\r\n")
check("非法Content-Length拒绝400", " 400 " in _resp.split("\r\n")[0], _resp[:80])
_resp = _raw_req(b"POST /api/session HTTP/1.1\r\nHost: x\r\n"
                 b"Content-Length: 99999999\r\n\r\n")
check("超限Content-Length拒绝413", " 413 " in _resp.split("\r\n")[0], _resp[:80])
_srv_e.shutdown()

# 内部异常不回显
def _boom_chat(messages):
    raise RuntimeError("secret-internal-detail-xyz")
_store_f = webapp.Store(chat_fn=_boom_chat, mock=False, access_code="",
                        daily_review_limit=10, daily_llm_limit=100)
_srv_f, _base_f = _serve(_store_f)
_code, _body = _req(_base_f, "/api/session", {})
_tok_f = json.loads(_body)["token"]
_code, _body = _req(_base_f, "/api/review",
                    {"text": SAMPLE, "stance": "乙方",
                     "contract_type": "劳动合同"}, token=_tok_f)
check("内部异常不回显细节",
      _code == 500 and b"secret-internal" not in _body, (_code, _body[:200]))
_srv_f.shutdown()


server2.shutdown()

server.shutdown()
print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
