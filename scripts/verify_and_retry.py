#!/usr/bin/env python3
"""5 分钟校对 + 只重投一次 + 看门狗（AI.html 第 04 节）。

投放成功 = Pages 上 news/latest.json 的 run_id 等于本次投放标记。
  python scripts/verify_and_retry.py --base-url https://<user>.github.io/<repo> --run-id <id>
  python scripts/verify_and_retry.py --base-url ... --run-id <id> --wait 0            # 即时测试
  python scripts/verify_and_retry.py --base-url ... --run-id <id> --dry-run           # 预演不重投
  python scripts/verify_and_retry.py --base-url ... --watchdog                        # 每天 08:00 兜底

重投时复用 write_news.py（同一 run_id，publish_attempt+1，generated_at 更新），
只重投一次；仍失败退出码 1，并向 NOTIFY_WEBHOOK 发告警。
"""
import argparse, datetime, json, os, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def fetch_json(base_url):
    url = base_url.rstrip("/") + "/news/latest.json?v=" + str(int(time.time()))
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def poll(base_url, run_id, attempts=3, interval=60):
    for i in range(attempts):
        try:
            data = fetch_json(base_url)
            if data.get("run_id") == run_id:
                return True
            print(f"poll {i+1}/{attempts}: run_id={data.get('run_id')} != {run_id}")
        except Exception as e:
            print(f"poll {i+1}/{attempts}: fetch failed: {e}")
        if i < attempts - 1:
            time.sleep(interval)
    return False


def notify(msg):
    url = os.environ.get("NOTIFY_WEBHOOK")
    if not url:
        return
    try:
        req = urllib.request.Request(url, data=msg.encode(), method="POST")
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:
        print("notify failed:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--run-id")
    ap.add_argument("--wait", type=int, default=300)
    ap.add_argument("--poll", type=int, default=3)
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--retry-wait", type=int, default=180)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--watchdog", action="store_true")
    ap.add_argument("--payload", help="本次投放的 news JSON（重投用）")
    ap.add_argument("--state", default=".publish-state.json")
    args = ap.parse_args()

    if args.watchdog:
        today = (datetime.datetime.now(datetime.timezone.utc)
                 + datetime.timedelta(hours=8)).date().isoformat()
        try:
            data = fetch_json(args.base_url)
        except Exception as e:
            print("watchdog: fetch failed:", e); notify("watchdog: fetch failed"); return 1
        ok = data.get("date") == today
        print(f"watchdog: latest date={data.get('date')} today={today} ok={ok}")
        if not ok:
            notify(f"watchdog: 今日简报未生效 latest={data.get('date')}")
        return 0 if ok else 1

    run_id = args.run_id
    if not run_id and os.path.exists(args.state):
        run_id = json.load(open(args.state, encoding="utf-8")).get("run_id")
    if not run_id:
        ap.error("--run-id 必填（或由 --state 提供）")
    if args.wait:
        print(f"waiting {args.wait}s for Pages build...")
        time.sleep(args.wait)
    if poll(args.base_url, run_id, args.poll, args.interval):
        print("verify: PASS"); return 0
    print("verify: FAIL, retry once")
    if args.dry_run:
        print("dry-run: 不重投"); return 1
    if not args.payload:
        print("no --payload, cannot retry"); notify(f"verify failed run_id={run_id}"); return 1
    # 只重投一次：同一 run_id，publish_attempt+1
    attempt = 1
    if os.path.exists(args.state):
        attempt = json.load(open(args.state, encoding="utf-8")).get("publish_attempt", 1)
    subprocess.run([sys.executable, os.path.join(HERE, "write_news.py"),
                    "--input", args.payload, "--backend", "github",
                    "--run-id", run_id, "--publish-attempt", str(attempt + 1),
                    "--emit-payload", args.state], check=False)
    time.sleep(args.retry_wait)
    if poll(args.base_url, run_id, args.poll, args.interval):
        print("verify after retry: PASS"); return 0
    print("verify after retry: FAIL"); notify(f"verify failed after retry run_id={run_id}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
