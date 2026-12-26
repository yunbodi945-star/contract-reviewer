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
      and "法条与真实案例带来源" in html)
check("Apple 精确参数（画布/正文/次级/唯一强调色/字距）",
      all(x in html for x in ["#F5F5F7", "#1D1D1F", "#6E6E73", "#0071E3",
                              "letter-spacing:-.035em", "line-height:1.08"]))
check("同心圆角 R28=R20+padding8 + Bento 网格",
      "--r-outer:28px" in html and "--r-inner:20px" in html
      and "--pad:8px" in html and 'class="bento"' in html)
check("液态玻璃 + 镜面内高光 + 光标追光",
      "backdrop-filter:blur(24px) saturate(180%)" in html
      and "--highlight:rgba(255,255,255,.6)" in html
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
check("FAQ 折叠四问（隐私/准确性/收费设想/不支持）",
      all(x in html for x in ["我的合同会被存下来吗", "能替代律师吗",
                              "收费设想（尚未上线）", "什么合同审不了"]))
check("数据条如实口径 + 无虚假评价/logo",
      "召回评估" in html and "数字偏乐观，盲测待做" in html
      and "12 个" in html and "官方来源逐页核实" in html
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
server2.shutdown()

server.shutdown()
print("\n结果：%d 通过 / %d 失败" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
