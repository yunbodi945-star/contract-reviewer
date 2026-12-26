# -*- coding: utf-8 -*-
"""模型层：DeepSeek 调用，复用故障问答助手的打法（零第三方依赖）。

两条调用路径，按顺序选：
1. 环境变量 / .env 里有 DEEPSEEK_API_KEY → 直连 api.deepseek.com（用户自己电脑上跑这条）；
2. 没有 Key 但保险库 helper 存在 → 走 helper 子进程（助手环境里跑这条，Key 不出保险库）。

Key 只从环境变量/.env 读，代码里绝不出现 Key 字符串；.env 已被 .gitignore 忽略。
超时/429/5xx/网络错误重试 1 次；401/402 不重试，直接给人话提示。
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HELPER_PATH = os.path.expanduser(
    "~/workspace/custom-connectors/custom.deepseek/bin/chat.py"
)


def _load_dotenv():
    """极简 .env 解析（同故障助手）：环境变量优先，.env 只补没有的。"""
    path = os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_dotenv()

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "").strip()
BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip()
TIMEOUT_SECONDS = int(os.environ.get("DEEPSEEK_TIMEOUT", "90"))
MAX_TOKENS = int(os.environ.get("REVIEW_MAX_TOKENS", "3000"))


class LLMError(Exception):
    def __init__(self, message, retryable=False):
        super().__init__(message)
        self.message = message
        self.retryable = retryable


def _chat_direct(messages):
    url = BASE_URL + "/chat/completions"
    payload = {"model": MODEL, "messages": messages,
               "max_tokens": MAX_TOKENS, "stream": False}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + API_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise _translate_http_error(e.code)
    except (TimeoutError, urllib.error.URLError):
        raise LLMError("连不上 DeepSeek 或响应超时，请检查网络后重试。",
                       retryable=True)
    try:
        data = json.loads(body)
        text = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage", {}) or {}
    except (ValueError, KeyError, IndexError, AttributeError):
        raise LLMError("模型返回格式异常，请稍后重试。", retryable=True)
    if not text:
        raise LLMError("模型返回为空，请稍后重试。", retryable=True)
    return text, usage


def _chat_via_helper(messages):
    payload = json.dumps(
        {"messages": messages, "model": MODEL, "max_tokens": MAX_TOKENS}
    )
    try:
        proc = subprocess.run(
            ["python3", HELPER_PATH],
            input=payload, capture_output=True, text=True,
            timeout=TIMEOUT_SECONDS + 30,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise LLMError("调用模型超时或失败，请稍后重试。", retryable=True)
    if proc.returncode != 0:
        # 不回显子进程 stderr（可能含内部路径/凭据线索），只给人话
        raise LLMError("调用模型失败，请稍后重试。", retryable=True)
    try:
        data = json.loads(proc.stdout)
        return data["text"].strip(), data.get("usage", {}) or {}
    except (ValueError, KeyError, AttributeError):
        raise LLMError("模型返回格式异常，请稍后重试。", retryable=True)


def _translate_http_error(code):
    if code == 401:
        return LLMError("API Key 无效或未设置，请检查 .env 里的 DEEPSEEK_API_KEY。")
    if code == 402:
        return LLMError("DeepSeek 账户余额不足，请到 platform.deepseek.com 充值后重试。")
    if code == 429:
        return LLMError("请求太频繁被限流，稍等几秒再试。", retryable=True)
    if 500 <= code < 600:
        return LLMError("DeepSeek 服务暂时不可用，稍后再试。", retryable=True)
    return LLMError("调用模型失败（HTTP %d），请稍后重试。" % code, retryable=True)


def _chat_once(messages):
    if API_KEY:
        return _chat_direct(messages)
    if os.path.isfile(HELPER_PATH):
        return _chat_via_helper(messages)
    raise LLMError(
        "未检测到 DEEPSEEK_API_KEY。请把 Key 填进本目录的 .env 文件"
        "（格式 DEEPSEEK_API_KEY=你的Key），或设置系统环境变量后重新运行。"
    )


# ---------------- 全局日预算（防刷额度，锁内预扣） ----------------
# 每次真实调用（含重试）在发起前预扣 1 次，计数在锁内完成，
# 并发请求无法绕过；按本地日期重置。DAILY_LLM_LIMIT 可配（默认 1000）。
_budget_lock = threading.Lock()
_budget_date = None
_budget_count = 0


def _daily_llm_limit():
    try:
        return max(0, int(os.environ.get("DAILY_LLM_LIMIT", "1000")))
    except ValueError:
        return 1000


def try_consume_llm_budget():
    """预扣一次全局日 LLM 调用额度；超限返回 False。"""
    global _budget_date, _budget_count
    import datetime
    today = datetime.date.today().isoformat()
    with _budget_lock:
        if today != _budget_date:
            _budget_date, _budget_count = today, 0
        if _budget_count >= _daily_llm_limit():
            return False
        _budget_count += 1
        return True


def llm_budget_status():
    with _budget_lock:
        return {"date": _budget_date, "used": _budget_count,
                "limit": _daily_llm_limit()}


def _reset_llm_budget_for_test():
    global _budget_date, _budget_count
    with _budget_lock:
        _budget_date, _budget_count = None, 0


_XML_ILLEGAL_RE = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff]")


def strip_xml_illegal(text):
    """剥离 XML 1.0 非法字符（控制字符等），防导出 docx 损坏/注入。"""
    return _XML_ILLEGAL_RE.sub("", text or "")


def chat(messages, sleep_fn=time.sleep):
    """调用模型，带重试策略。返回 (回答文本, usage字典)。

    每次尝试（含重试）先预扣全局日预算，超限直接报错不发起调用。
    """
    if not try_consume_llm_budget():
        raise LLMError("今日模型调用次数已达全局上限（%d 次/天），"
                       "为控制额度成本请明天再来。" % _daily_llm_limit())
    try:
        text, usage = _chat_once(messages)
        return strip_xml_illegal(text), usage
    except LLMError as first:
        if not first.retryable:
            raise
        sleep_fn(5 if "限流" in first.message else 2)
        if not try_consume_llm_budget():
            raise LLMError("今日模型调用次数已达全局上限（%d 次/天），"
                           "为控制额度成本请明天再来。" % _daily_llm_limit())
        text, usage = _chat_once(messages)
        return strip_xml_illegal(text), usage
