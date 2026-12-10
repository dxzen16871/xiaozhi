#!/usr/bin/env python3
"""小智新闻写入器：校验契约 + 投放 + 清理过期存档 + 生成 run_id。

零第三方依赖。用法（见 AI.html 第 05/08 节）：
  python scripts/write_news.py --input payload.json --backend local --root .
  python scripts/write_news.py --input payload.json --backend github --emit-payload .publish-state.json
  python scripts/write_news.py --purge-only --backend github
  python scripts/write_news.py --input payload.json --backend local --run-id 20261210-073000-ab12 --publish-attempt 2

GitHub 后端用细粒度 PAT（环境变量 GH_PAT，仅 Contents: read & write）
走 Contents API：先 GET 取 sha 再 PUT。绝不能用 GITHUB_TOKEN，
否则 commit 不会触发 Pages 构建。环境变量：GH_OWNER / GH_REPO / GH_BRANCH（默认 main）。
"""
import argparse, base64, datetime, json, os, re, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def today_beijing():
    return (datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=8)).date()


def new_run_id():
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)
    return now.strftime("%Y%m%d-%H%M%S") + "-" + os.urandom(2).hex()


def normalize(news, run_id=None, publish_attempt=1):
    """幂等：再次喂回 normalize() 不会丢失 run_id 等字段。"""
    if not isinstance(news, dict):
        raise ValueError("news 必须是 JSON 对象")
    out = dict(news)
    out.setdefault("schema", "xiaozhi.news/1")
    out.setdefault("date", today_beijing().isoformat())
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(out["date"])):
        raise ValueError("date 必须是 YYYY-MM-DD")
    if not isinstance(out.get("items"), list) or not out["items"]:
        raise ValueError("items 必须是非空列表")
    items = []
    for it in out["items"]:
        if not isinstance(it, dict) or not it.get("title"):
            raise ValueError("每条 item 必须有 title")
        items.append({"title": it["title"], "summary": it.get("summary", ""),
                      "category": it.get("category", ""), "url": it.get("url", "")})
    out["items"] = items
    if not out.get("brief"):
        raise ValueError("brief 不能为空（200-300 字、可直接朗读的中文简报）")
    out.setdefault("generated_at",
                   datetime.datetime.now(datetime.timezone.utc).isoformat())
    out["run_id"] = run_id or out.get("run_id") or new_run_id()
    out["publish_attempt"] = publish_attempt
    return out


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def write_local(root, news):
    latest = os.path.join(root, "news", "latest.json")
    archive = os.path.join(root, "news", "archive", news["date"] + ".json")
    os.makedirs(os.path.dirname(archive), exist_ok=True)
    with open(latest, "wb") as f:
        f.write(_dump(news))
    with open(archive, "wb") as f:
        f.write(_dump(news))
    return latest


def _gh(path, token, method="GET", body=None):
    req = urllib.request.Request(
        "https://api.github.com" + path, method=method,
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "xiaozhi-news-writer"})
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(req, data=data, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def write_github(news):
    owner, repo = os.environ["GH_OWNER"], os.environ["GH_REPO"]
    branch = os.environ.get("GH_BRANCH", "main")
    token = os.environ["GH_PAT"]
    for path in ("news/latest.json", "news/archive/" + news["date"] + ".json"):
        try:
            cur = _gh(f"/repos/{owner}/{repo}/contents/{path}?ref={branch}", token)
            sha = cur.get("sha")
        except Exception:
            sha = None
        body = {"message": f"news: {news['date']} run {news['run_id']} attempt {news['publish_attempt']}",
                "content": base64.b64encode(_dump(news)).decode(),
                "branch": branch}
        if sha:
            body["sha"] = sha
        _gh(f"/repos/{owner}/{repo}/contents/{path}", token, "PUT", body)
    return f"https://{owner}.github.io/{repo}/news/latest.json"


def purge(root, backend, days=2):
    """只保留今天 + 昨天（按自然日）；latest.json 故意不删。"""
    keep = {today_beijing().isoformat(),
            (today_beijing() - datetime.timedelta(days=1)).isoformat()}
    # 本地后端：直接删过期归档；GitHub 后端：为安全起见只列出应删文件，
    # 由调用方确认——workflow 里每次写入后默认走本地清理逻辑的等价检查。
    arch = os.path.join(root, "news", "archive")
    removed = []
    if os.path.isdir(arch):
        for name in os.listdir(arch):
            m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.json", name)
            if m and m.group(1) not in keep:
                removed.append(name)
                if backend == "local":
                    os.remove(os.path.join(arch, name))
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", help="新闻 JSON 文件（client_payload.news）")
    ap.add_argument("--backend", choices=["local", "github"], default="local")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--run-id")
    ap.add_argument("--publish-attempt", type=int, default=1)
    ap.add_argument("--retention-days", type=int, default=2)
    ap.add_argument("--emit-payload", help="写出本次投放标记（run_id / publish_attempt）")
    ap.add_argument("--purge-only", action="store_true")
    args = ap.parse_args()
    if args.purge_only:
        print("purge:", purge(args.root, args.backend, args.retention_days))
        return 0
    if not args.input:
        ap.error("--input 必填（除非 --purge-only）")
    with open(args.input, encoding="utf-8") as f:
        news = normalize(json.load(f), args.run_id, args.publish_attempt)
    if args.backend == "local":
        write_local(args.root, news)
    else:
        write_github(news)
    purge(args.root, args.backend, args.retention_days)
    if args.emit_payload:
        with open(args.emit_payload, "w", encoding="utf-8") as f:
            json.dump({"run_id": news["run_id"], "publish_attempt": news["publish_attempt"],
                       "date": news["date"], "generated_at": news["generated_at"]},
                      f, ensure_ascii=False, indent=2)
    print(f"published run_id={news['run_id']} attempt={news['publish_attempt']} date={news['date']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
