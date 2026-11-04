# -*- coding: utf-8 -*-
"""20 条显式硬约束的提炼专项：确认 0 约束是数据问题还是提炼问题。

这是**真实模型**评测，需要有效 Key；不要把结果当成离线测试。
    python benchmark/run_constraints.py --dry-run
    python benchmark/run_constraints.py
    python benchmark/run_constraints.py --json benchmark/results/constraints.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
CASES = ROOT / "benchmark" / "constraint_cases.json"
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def load_cases() -> list[dict]:
    data = json.loads(CASES.read_text(encoding="utf-8"))
    return [item for item in data if item.get("user") and item.get("assistant")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只列用例，不调模型")
    ap.add_argument("--only", default="", help="逗号分隔的用例 id")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    cases = load_cases()
    wanted = {x.strip() for x in args.only.split(",") if x.strip()}
    if wanted:
        cases = [c for c in cases if c.get("id") in wanted]
    if args.dry_run:
        for case in cases:
            print(f"{case['id']}: {case['user']}")
        print(f"共 {len(cases)} 条；未调用模型")
        return 0

    # DATA_DIR 必须在 import app 之前确定；日志来源也标成 bench。
    os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="constraint-bench-")
    os.environ.setdefault("WB_LOG_SOURCE", "bench")
    from app import config
    from app.services.chat_service import ChatService

    if not config.keys_ready():
        print("需要有效的 WB_API_KEY / WB_EMBED_API_KEY；先用 --dry-run 看用例。")
        return 2

    service = None
    results = []
    try:
        service = ChatService()
        for case in cases:
            facts, worlds, cons, drops, selfs, slots = service.store._extract(
                case["user"], case["assistant"])
            ok = facts is not None
            results.append({
                "id": case["id"], "ok": ok,
                "constraints": len(cons or []),
                "facts": len(facts or []),
                "world": len(worlds or []),
                "dropped": len(drops or []),
                "self": len(selfs or []),
                "slots": len(slots or []),
                "constraint_text": cons or [],
            })
            print(f"{case['id']}: constraints={len(cons or [])} facts={len(facts or [])}"
                  f" world={len(worlds or [])} ok={ok}")
    finally:
        if service is not None:
            try:
                service.close()
            except Exception:
                pass

    failed = sum(1 for r in results if not r["ok"])
    valid = len(results) - failed
    print(f"\n有效提取：{valid}/{len(results)}；调用失败：{failed}")
    if valid:
        passed = sum(1 for r in results if r["ok"] and r["constraints"] > 0)
        print(f"有效样本里命中约束：{passed}/{valid}")
    else:
        print("全部调用失败，本次结果不能用来判断提炼质量。")
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入 {out}")
    return 2 if not valid else 0


if __name__ == "__main__":
    raise SystemExit(main())
