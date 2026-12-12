"""Token use of every whole-task eval run, from the filed run records (no LLM calls)."""
import json
import sys
from collections import defaultdict
from pathlib import Path

RUNS = Path("evaluations/knowledge-graph-search/runs")
SKIP_NAMES = ("vectors", "result", "retrieval", "manifest")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")


def _task_files(folder: Path) -> list[Path]:
    main = folder / "tasks.json"
    if main.exists():
        return [main]
    files = []
    for f in sorted(folder.glob("*.json")):
        if any(s in f.name for s in SKIP_NAMES) or f.name.startswith("tasks-round"):
            continue
        files.append(f)
    return files


def _records(path: Path) -> tuple[dict, list[dict]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}, []
    tasks = data.get("tasks") if isinstance(data, dict) else None
    if not isinstance(tasks, list):
        return {}, []
    return data, [t for t in tasks if isinstance(t, dict) and "task_id" in t and "steps" in t]


def _output_estimate(task: dict) -> float:
    """Tokens the model wrote: tool-call arguments, search text and the final answer, at 4 chars a token, plus 30 a call."""
    chars = len(task.get("final_answer") or "")
    calls = 0
    for inv in task.get("invocations") or []:
        if isinstance(inv, dict):
            chars += len(json.dumps(inv.get("arguments") or inv.get("args") or {}, default=str))
        else:
            chars += len(str(inv))
        calls += 1
    for s in task.get("search_details") or []:
        if isinstance(s, dict):
            chars += len(s.get("query") or "") + len(s.get("use_case") or "")
        calls += 1
    return chars / 4 + 30 * calls



def main() -> None:
    rows = []
    for folder in sorted(p for p in RUNS.iterdir() if p.is_dir()):
        for f in _task_files(folder):
            meta, tasks = _records(f)
            if not tasks:
                continue
            rec = [t for t in tasks if isinstance(t.get("prompt_tokens"), int) and t["prompt_tokens"] > 0]
            rows.append({
                "run": folder.name, "file": f.name, "model": meta.get("model"), "provider": meta.get("provider"),
                "tasks": len(tasks), "with_tokens": len(rec),
                "prompt": sum(t["prompt_tokens"] for t in rec),
                "final_prompt": sum(t.get("max_prompt_tokens") or 0 for t in rec),
                "steps": sum(t.get("steps") or 0 for t in tasks),
                "out_est": sum(_output_estimate(t) for t in tasks),
                "out_est_rec": sum(_output_estimate(t) for t in rec),
                "seconds": sum(t.get("elapsed_seconds") or 0 for t in tasks),
            })
    (OUT / "token_use.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    tot = defaultdict(float)
    for r in rows:
        for k in ("tasks", "with_tokens", "prompt", "final_prompt", "steps", "out_est", "out_est_rec", "seconds"):
            tot[k] += r[k]
    print(f"run files with task records: {len(rows)} in {len({r['run'] for r in rows})} folders")
    print(f"task runs: {tot['tasks']:.0f}; with token counts: {tot['with_tokens']:.0f}; model steps: {tot['steps']:.0f}; agent time {tot['seconds']/3600:.1f} h")
    print(f"prompt tokens (recorded): {tot['prompt']/1e6:.1f} M; final prompts (each task's largest): {tot['final_prompt']/1e6:.2f} M")
    print(f"output estimate: all tasks {tot['out_est']/1e6:.2f} M; tasks with token counts {tot['out_est_rec']/1e6:.2f} M")
    by_model = defaultdict(lambda: [0, 0, 0.0])
    for r in rows:
        m = by_model[r["model"]]; m[0] += r["tasks"]; m[1] += r["with_tokens"]; m[2] += r["prompt"]
    print("by model (task runs, with tokens, prompt M):")
    for k, v in sorted(by_model.items(), key=lambda kv: -kv[1][0]):
        print(f"  {k}: {v[0]}, {v[1]}, {v[2]/1e6:.1f}")


if __name__ == "__main__":
    main()
