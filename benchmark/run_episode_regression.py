# -*- coding: utf-8 -*-
"""10 条共同经历回归：未来计划/单方经历/已发生共享事件。

除了“有没有 episode”，还自动标两类质量问题：
1. facts 跟 episode 说同一件事（按文本重叠或相同 scene）；
2. 不同用例复用了同一个 scene 标签。

用法：
    python benchmark/run_episode_regression.py --dry-run
    python benchmark/run_episode_regression.py --json benchmark/results/episode.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
CASES = ROOT / "benchmark" / "episode_cases.json"
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    wanted = {x.strip() for x in args.only.split(",") if x.strip()}
    if wanted:
        cases = [c for c in cases if c["id"] in wanted]
    if args.dry_run:
        for case in cases:
            print(f"{case['id']} expect={case['expect_episode']} {case['why']}: {case['user']}")
        print(f"共 {len(cases)} 条；未调用模型")
        return 0

    os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="episode-bench-")
    os.environ.setdefault("WB_LOG_SOURCE", "bench")
    from app import config
    from app.models.memory_write import _event_overlap
    from app.services.chat_service import ChatService

    if not config.keys_ready():
        print("需要有效的 WB_API_KEY / WB_EMBED_API_KEY；先用 --dry-run 看用例。")
        return 2

    service = None
    results = []
    scene_owner: dict[str, str] = {}
    try:
        service = ChatService()
        for case in cases:
            facts, _world, _cons, _drops, _selfs, _slots = service.store._extract(
                case["user"], case["assistant"])
            failed = facts is None
            episodes = list(getattr(service.store, "_episodes", []) or [])
            fact_dups = []
            for fact in facts or []:
                text = fact.get("text", "")
                if any(_event_overlap(text, ep.get("text", "")) >= 0.45
                       for ep in episodes):
                    fact_dups.append(text)
                    continue
                group = str(fact.get("event_group") or "")
                if group.startswith("scene:"):
                    scene = group.split(":", 2)[1]
                    if any(scene == ep.get("scene") for ep in episodes):
                        fact_dups.append(text + "（同 scene）")
            scene_reuse = []
            for ep in episodes:
                scene = str(ep.get("scene") or "")
                if not scene:
                    continue
                owner = scene_owner.get(scene)
                if owner and owner != case["id"]:
                    scene_reuse.append(f"{scene}: {owner} -> {case['id']}")
                else:
                    scene_owner[scene] = case["id"]
            passed = (bool(episodes) == bool(case["expect_episode"])) and not failed
            results.append({
                "id": case["id"], "why": case["why"],
                "expect_episode": case["expect_episode"],
                "episodes": episodes, "facts": facts or [],
                "failed": failed, "passed": passed,
                "fact_dups": fact_dups, "scene_reuse": scene_reuse,
            })
            print(f"{case['id']} expect={case['expect_episode']} "
                  f"episodes={len(episodes)} facts={len(facts or [])} "
                  f"dup={len(fact_dups)} scene_reuse={len(scene_reuse)} "
                  f"pass={passed}")
    finally:
        if service is not None:
            try:
                service.close()
            except Exception:
                pass

    valid = sum(1 for r in results if not r["failed"])
    passed = sum(1 for r in results if r["passed"])
    print(f"\n有效样本：{valid}/{len(results)}；期望匹配：{passed}/{valid or 1}")
    if any(r["fact_dups"] for r in results):
        print("facts 双写警告：")
        for r in results:
            for text in r["fact_dups"]:
                print(f"  {r['id']}: {text}")
    if any(r["scene_reuse"] for r in results):
        print("scene 复用警告：")
        for r in results:
            for text in r["scene_reuse"]:
                print(f"  {r['id']}: {text}")
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入 {out}")
    return 2 if not valid else 0


if __name__ == "__main__":
    raise SystemExit(main())
