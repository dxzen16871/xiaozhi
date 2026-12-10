"""小智 MCP 工具：读 GitHub Pages 上的新闻与知识库（AI.html 第 05 节）。

4 个工具：get_news_brief / get_news_item / list_knowledge_topics / search_knowledge。
用 ?v=时间戳破 CDN 缓存；简报 generated_at 超 48 小时提示可能过时。
BASE_URL 默认是占位地址——替换为真实 Pages 地址（或设 NEWS_BASE_URL 环境变量）。
含隐私的知识库改走 KNOWLEDGE_SOURCE=local + KNOWLEDGE_LOCAL_PATH。
"""
import json, os, time, urllib.request
from datetime import datetime, timezone

BASE_URL = os.environ.get("NEWS_BASE_URL", "https://dxzen16871.github.io/xiaozhi")
KNOWLEDGE_SOURCE = os.environ.get("KNOWLEDGE_SOURCE", "pages")
KNOWLEDGE_LOCAL_PATH = os.environ.get("KNOWLEDGE_LOCAL_PATH", "knowledge/index.json")


def _fetch(path):
    url = BASE_URL.rstrip("/") + "/" + path + "?v=" + str(int(time.time()))
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _stale_note(data):
    try:
        gen = datetime.fromisoformat(str(data.get("generated_at", "")).replace("Z", "+00:00"))
        hours = (datetime.now(timezone.utc) - gen).total_seconds() / 3600
        return "（注意：这份简报已超过 48 小时，内容可能过时。）" if hours > 48 else ""
    except Exception:
        return ""


def get_news_brief():
    """返回当天简报：200-300 字可直接朗读的中文 brief + 条目标题。"""
    data = _fetch("news/latest.json")
    titles = "\n".join(f"{i+1}. {it.get('title','')}" for i, it in enumerate(data.get("items", [])))
    return f"{data.get('date','')} 新闻简报：{data.get('brief','')}{_stale_note(data)}\n{titles}"


def get_news_item(index: int):
    """按序号（从 1 开始）返回一条新闻的详情。"""
    data = _fetch("news/latest.json")
    items = data.get("items", [])
    if not 1 <= index <= len(items):
        return f"只有 {len(items)} 条新闻，请说 1 到 {len(items)} 之间的序号。"
    it = items[index - 1]
    return f"{it.get('title','')}\n{it.get('summary','')}\n来源：{it.get('url','')}"


def _knowledge():
    if KNOWLEDGE_SOURCE == "local":
        with open(KNOWLEDGE_LOCAL_PATH, encoding="utf-8") as f:
            return json.load(f)
    return _fetch("knowledge/index.json")


def list_knowledge_topics():
    """列出个人知识库的主题。"""
    data = _knowledge()
    return "\n".join(f"- {t.get('title','')}" for t in data.get("topics", [])) or "知识库暂无条目。"


def search_knowledge(query: str):
    """按关键词在知识库里搜索。"""
    data = _knowledge()
    hits = [t for t in data.get("topics", [])
            if query in t.get("title", "") + t.get("summary", "") + " ".join(t.get("tags", []))]
    if not hits:
        return f"知识库里没有找到与“{query}”相关的内容。"
    return "\n\n".join(f"{t.get('title','')}\n{t.get('summary','')}" for t in hits)


# FastMCP 注册（在 Codespaces 里由 mcp_pipe.py 拉起）；本地直接运行可自测。
try:
    from fastmcp import FastMCP
    mcp = FastMCP("xiaozhi-news")
    mcp.tool()(get_news_brief)
    mcp.tool()(get_news_item)
    mcp.tool()(list_knowledge_topics)
    mcp.tool()(search_knowledge)
except Exception:
    mcp = None

if __name__ == "__main__":
    if mcp is not None:
        mcp.run(transport="stdio")
    else:
        print(get_news_brief())
