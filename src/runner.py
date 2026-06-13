"""Orchestrator: model × server × mode × task × rep evaluation loop.

Usage:
  python -m src.runner [options]

Key options:
  --config path              config file (default: config.yaml)
  --tasks path               task file (.json, .jsonl, .md, or .yaml)
  --mcp binary [args]        ad-hoc MCP server (replaces servers: from config)
  --models m1 m2 ...         filter/override models
  --modes full toggle act    filter modes (default: auto-detect per server)
  --tasks-filter id ...      run subset of tasks by id
  --reps N                   override repetitions
  --base-url URL             LLM API base URL (default: https://openrouter.ai/api/v1)
  --api-key-env VAR          env var name holding the API key (default: OPENROUTER_API_KEY)
  --debug                    dump full message transcripts
  --resume                   skip run_ids already in results.jsonl
  --yes                      skip cost confirmation
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.llm import DEFAULT_API_KEY_ENV, DEFAULT_BASE_URL, chat, parse_tool_calls, tools_to_openai
from src.mcp_client import MCPClient
from src.metrics import extract_answer, score_answer, score_tools
from src.modes import (
    ModeInstrumentation,
    ServerCaps,
    auto_detect_modes,
    discover_capabilities,
    get_mode,
)
from src.tasks import Task, load_tasks

try:
    from rich.console import Console

    console = Console()
except ImportError:
    console = None  # type: ignore[assignment]


def _log(msg: str) -> None:
    if console:
        console.print(msg)
    else:
        print(msg, flush=True)


def _load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def _load_existing_run_ids(jsonl_path: Path) -> set[str]:
    ids: set[str] = set()
    if not jsonl_path.exists():
        return ids
    with open(jsonl_path) as f:
        for line in f:
            try:
                ids.add(json.loads(line)["run_id"])
            except Exception:
                pass
    return ids


def _write_result(fh, record: dict) -> None:
    fh.write(json.dumps(record) + "\n")
    fh.flush()


def _save_transcript(results_dir: Path, run_id: str, messages: list[dict]) -> None:
    trans_dir = results_dir / "transcripts"
    trans_dir.mkdir(parents=True, exist_ok=True)
    path = trans_dir / f"{run_id}.json"
    path.write_text(json.dumps(messages, indent=2))


def _probe_server_modes(
    server_cfg: dict,
    requested_modes: list[str] | None,
) -> tuple[list[str], ServerCaps]:
    """Start a short-lived MCP client to discover caps, then close it.

    Returns (modes_to_run, caps). Raises if a requested mode is unsupported.
    """
    binary = server_cfg["binary"]
    args = server_cfg.get("args", [])
    with MCPClient(binary, args) as client:
        client.initialize()
        caps = discover_capabilities(client, server_cfg)

    available = auto_detect_modes(caps)

    if requested_modes:
        for m in requested_modes:
            if m == "full":
                continue  # always available
            if m not in available:
                raise ValueError(
                    f"Mode '{m}' is not supported by server '{server_cfg['name']}' "
                    f"(available: {available}). See docs/GATING.md."
                )
        modes = requested_modes
    else:
        modes = server_cfg.get("modes") or available

    return modes, caps


def _make_run_id(model: str, server_name: str, mode_name: str, task_id: str, rep: int) -> str:
    """Deterministic run id so --resume can skip already-completed runs."""
    return f"{model.replace('/', '_')}_{server_name}_{mode_name}_{task_id}_r{rep}"


def _run_single(
    *,
    model: str,
    server_cfg: dict,
    mode_name: str,
    task: Task,
    rep: int,
    max_turns: int,
    max_tool_calls: int,
    max_completion_tokens: int,
    debug: bool,
    results_dir: Path,
    api_key: str,
    base_url: str,
) -> dict:
    run_id = _make_run_id(model, server_cfg["name"], mode_name, task.id, rep)
    start = time.monotonic()

    binary = server_cfg["binary"]
    args = server_cfg.get("args", [])
    extra_system = server_cfg.get("system_prompt", "")

    tools_called: list[str] = []
    n_llm_turns = 0
    n_tool_calls = 0
    prompt_tokens = 0
    completion_tokens = 0
    final_answer_text = ""
    outcome = "error"
    error_msg = None
    messages: list[dict] = []

    instr = ModeInstrumentation()

    try:
        with MCPClient(binary, args) as client:
            client.initialize()
            caps = discover_capabilities(client, server_cfg)
            strategy = get_mode(mode_name, caps)
            system_prompt, llm_tools = strategy.setup(client, caps, extra_system)

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": task.prompt},
            ]

            openai_tools = tools_to_openai(llm_tools)

            for _turn in range(max_turns):
                n_llm_turns += 1
                resp = chat(
                    model=model,
                    messages=messages,
                    tools=openai_tools or None,
                    api_key=api_key,
                    base_url=base_url,
                    max_tokens=max_completion_tokens,
                )

                usage = resp.get("usage") or {}
                prompt_tokens += usage.get("prompt_tokens", 0)
                completion_tokens += usage.get("completion_tokens", 0)

                choice = resp["choices"][0]
                msg = choice["message"]
                messages.append(msg)

                finish_reason = choice.get("finish_reason", "")
                has_tool_calls = bool(msg.get("tool_calls"))

                if not has_tool_calls or finish_reason == "stop":
                    final_answer_text = msg.get("content") or ""
                    outcome = "ok"
                    break

                parsed = parse_tool_calls(msg)
                tool_results: list[dict] = []

                for tc in parsed:
                    if n_tool_calls >= max_tool_calls:
                        outcome = "max_turns"
                        break

                    name = tc["name"]
                    arguments = tc["arguments"]

                    if "_parse_error" in arguments:
                        result_text = (
                            f"ERROR: malformed tool arguments: {arguments['_parse_error']}"
                        )
                        effective_name = name
                    else:
                        effective_name, result_text = strategy.execute(
                            client, name, arguments, llm_tools, instr, caps
                        )

                    tools_called.append(effective_name)
                    n_tool_calls += 1

                    tool_results.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": result_text,
                        }
                    )

                    llm_tools = strategy.post_call_tools(client, llm_tools, caps)
                    openai_tools = tools_to_openai(llm_tools)

                if outcome == "max_turns":
                    break

                messages.extend(tool_results)
            else:
                outcome = "max_turns"

    except Exception as e:
        outcome = "error"
        error_msg = str(e)

    if debug:
        _save_transcript(results_dir, run_id, messages)

    wall_time = time.monotonic() - start
    total_tokens = prompt_tokens + completion_tokens

    extracted = extract_answer(final_answer_text)
    correct_answer = (
        score_answer(extracted, task.expected_answer, task.tolerance)
        if task.expected_answer is not None
        else None
    )
    correct_tool_val = (
        score_tools(tools_called, task.expected_tools, task.multi_step)
        if task.expected_tools
        else None
    )

    if outcome == "ok" and correct_answer is False:
        outcome = "wrong_answer"
    elif outcome == "ok" and correct_tool_val is False:
        outcome = "wrong_tool"

    return {
        "run_id": run_id,
        "model": model,
        "mode": mode_name,
        "server": server_cfg["name"],
        "task_id": task.id,
        "rep": rep,
        "outcome": outcome,
        "tools_called": tools_called,
        "correct_tool": correct_tool_val,
        "correct_answer": correct_answer,
        "n_llm_turns": n_llm_turns,
        "n_tool_calls": n_tool_calls,
        "n_toggle_calls": instr.n_toggle_calls,
        "toggled_all": instr.toggled_all,
        "toggle_targets": instr.toggle_targets,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "wall_time_s": round(wall_time, 3),
        "final_answer_text": final_answer_text,
        "error": error_msg,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP gating evaluation harness")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--tasks", dest="tasks_file")
    parser.add_argument("--mcp", nargs="+", metavar=("binary", "arg"), help="ad-hoc MCP server")
    parser.add_argument("--models", nargs="+")
    parser.add_argument("--modes", nargs="+", choices=["full", "toggle", "act"])
    parser.add_argument("--tasks-filter", nargs="+", dest="tasks_filter")
    parser.add_argument("--reps", type=int)
    parser.add_argument("--base-url", dest="base_url")
    parser.add_argument("--api-key-env", dest="api_key_env")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()

    cfg = _load_config(args.config)

    # Provider config
    provider_cfg = cfg.get("provider", {})
    base_url: str = args.base_url or provider_cfg.get("base_url", DEFAULT_BASE_URL)
    api_key_env: str = args.api_key_env or provider_cfg.get("api_key_env", DEFAULT_API_KEY_ENV)
    api_key = os.environ.get(api_key_env, "")
    if not api_key:
        _log(f"[red]Environment variable {api_key_env!r} is not set.[/red]")
        sys.exit(1)

    tasks_file = args.tasks_file or cfg.get("tasks_file", "examples/calculator/tests.json")
    tasks = load_tasks(tasks_file)
    if args.tasks_filter:
        tasks = [t for t in tasks if t.id in args.tasks_filter]
    if not tasks:
        _log("[red]No tasks to run.[/red]")
        return

    models: list[str] = args.models or cfg.get("models", [])
    repetitions: int = args.reps or cfg.get("repetitions", 1)
    max_turns: int = cfg.get("max_turns", 10)
    max_tool_calls: int = cfg.get("max_tool_calls", 25)
    max_completion_tokens: int = cfg.get("max_completion_tokens", 8192)
    results_dir = Path(cfg.get("results_dir", "results"))
    results_dir.mkdir(exist_ok=True)

    # Build server list
    if args.mcp:
        binary = args.mcp[0]
        mcp_args = args.mcp[1:]
        servers = [{"name": Path(binary).name, "binary": binary, "args": mcp_args}]
    else:
        servers = cfg.get("servers", [])

    # Probe each server for capabilities (fail fast before LLM calls)
    _log("\n[bold]Probing server capabilities...[/bold]")
    server_modes: dict[str, tuple[list[str], ServerCaps]] = {}
    for server_cfg in servers:
        try:
            modes, caps = _probe_server_modes(server_cfg, args.modes)
            server_modes[server_cfg["name"]] = (modes, caps)
            _log(
                f"  {server_cfg['name']}: modes={modes} "
                f"toggle={caps.toggle_tool} act={caps.act_tool} "
                f"guide={'yes' if caps.guide_text else 'no'}"
            )
        except Exception as e:
            _log(f"[red]  {server_cfg['name']}: probe failed — {e}[/red]")
            sys.exit(1)

    # Build run plan
    runs: list[tuple[str, dict, str, Task, int]] = []
    for model in models:
        for server_cfg in servers:
            modes, _ = server_modes[server_cfg["name"]]
            for mode_name in modes:
                for task in tasks:
                    for rep in range(1, repetitions + 1):
                        runs.append((model, server_cfg, mode_name, task, rep))

    total = len(runs)
    _log(
        f"\n[bold]Evaluation plan:[/bold] {total} total runs "
        f"({len(models)} model(s) × {len(servers)} server(s) × modes × "
        f"{len(tasks)} tasks × {repetitions} reps)"
    )
    _log(f"  Endpoint: {base_url}  Key env: {api_key_env}")

    if not args.yes:
        try:
            confirm = input("Proceed? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            confirm = "n"
        if confirm != "y":
            _log("Aborted.")
            return

    jsonl_path = results_dir / "results.jsonl"
    existing_ids = _load_existing_run_ids(jsonl_path) if args.resume else set()

    completed = 0
    errors = 0

    with open(jsonl_path, "a") as fh:
        for i, (model, server_cfg, mode_name, task, rep) in enumerate(runs, 1):
            _log(
                f"[{i}/{total}] {model} | {server_cfg['name']} | {mode_name} | "
                f"{task.id} | rep={rep}"
            )

            run_id = _make_run_id(model, server_cfg["name"], mode_name, task.id, rep)
            if args.resume and run_id in existing_ids:
                _log("  [dim]skipped (already in results)[/dim]")
                continue

            record = _run_single(
                model=model,
                server_cfg=server_cfg,
                mode_name=mode_name,
                task=task,
                rep=rep,
                max_turns=max_turns,
                max_tool_calls=max_tool_calls,
                max_completion_tokens=max_completion_tokens,
                debug=args.debug,
                results_dir=results_dir,
                api_key=api_key,
                base_url=base_url,
            )

            _write_result(fh, record)
            completed += 1
            if record["outcome"] == "error":
                errors += 1
                _log(f"  [red]error:[/red] {record['error']}")
            else:
                ans = record.get("final_answer_text", "")[:60]
                _log(
                    f"  outcome={record['outcome']} correct_answer={record['correct_answer']} "
                    f"turns={record['n_llm_turns']} tokens={record['total_tokens']} "
                    f"answer={ans!r}"
                )

    _log(
        f"\n[bold green]Done.[/bold green] {completed} runs written to {jsonl_path}. "
        f"Errors: {errors}"
    )


if __name__ == "__main__":
    main()
