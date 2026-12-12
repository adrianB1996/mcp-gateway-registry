"""Unit tests for scripts/brain_eval/run_baseline.py (the parts that need no stack)."""

import argparse
import json
from pathlib import Path

import pytest
from brain_eval import build_corpus, run_baseline
from brain_eval.corpus import pad_corpus
from brain_eval.fake_servers import load_corpus

pytestmark = pytest.mark.unit


def _args(tmp_path, **overrides):
    credentials = tmp_path / "admin-bot.json"
    credentials.write_text("{}")
    values = {
        "name": "quick-check",
        "arm": "B",
        "model": "nemotron-3.5-lightning:30b",
        "every": 5,
        "timeout": 240,
        "skip_retrieval": False,
        "skip_tasks": False,
        "skip_load": True,
        "skip_skills": True,
        "skill_base_url": None,
        "client_credentials": credentials,
        "corpus": build_corpus.CORPUS_FILE,
        "keep_padding": False,
        "client": "gateway",
        "num_ctx": None,
        "registry_url": "http://localhost",
        "fake_base_url": "http://host.docker.internal:9100",
        "allowed_host": "host.docker.internal:9100",
        "compare_tasks": None,
        "compare_retrieval": None,
        "runs_dir": tmp_path / "runs",
        "date": "2026-11-29",
        "rounds": False,
        "callers": None,
        "num_batch": None,
        "max_steps": None,
        "oracle_feedback": False,
        "shared": None,
        "memory": False,
        "poison": 0,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _tasks_report(completions):
    tasks = [
        {
            "task_id": f"t{index}",
            "run": 0,
            "completed": done,
            "expected_tools": ["s/a"] * (1 + index % 3),
            "called": ["s/a"] if done else [],
            "split": "hidden",
            "group": None,
        }
        for index, done in enumerate(completions)
    ]
    mean = sum(completions) / len(completions)
    return {
        "model": "nemotron-3.5-lightning:30b",
        "model_digest": "e6905fffe2e2abcdef",
        "corpus_sha256": "558f349fc283abcdef",
        "system_prompt": "p",
        "overall": {"tasks": len(tasks), "completion": mean, "errors": 1},
        "splits": {"hidden": {"tasks": len(tasks), "completion": mean}},
        "groups": {"none": {"tasks": len(tasks), "completion": mean}},
        "tasks": tasks,
    }


def _retrieval_report():
    return {
        "corpus_sha256": "558f349fc283abcdef",
        "categories": {
            "skill": {"queries": 33, "hit_at_1": 0.94, "ndcg": 0.98, "recall": 1.0, "mrr": 0.97}
        },
        "ladder": [{"level": 1, "cases": 40, "hit_at_1": 0.5}],
        "items": [],
    }


def _metadata(uncommitted=0):
    return {
        "date": "2026-11-29",
        "command": "uv run python scripts/brain_eval/run_baseline.py --name quick-check",
        "commit": "abc1234",
        "branch": "feat/x",
        "uncommitted_changes": uncommitted,
        "machine": "Windows-11, test CPU, 32 GB RAM, GPU: test GPU",
        "ollama_version": "0.40.19",
        "images": {"registry": "registry:latest, id sha256:00163b31bab9"},
        "settings": {"temperature": 0.0, "prompt batch": 4096},
        "durations": {"tasks": 11.8},
    }


class TestValidate:
    def test_returns_the_dated_run_folder(self, tmp_path):
        assert (
            run_baseline._validate(_args(tmp_path)) == tmp_path / "runs" / "2026-11-29-quick-check"
        )

    def test_refuses_an_existing_folder(self, tmp_path):
        (tmp_path / "runs" / "2026-11-29-quick-check").mkdir(parents=True)

        with pytest.raises(run_baseline.BaselineError, match="already exists"):
            run_baseline._validate(_args(tmp_path))

    def test_refuses_skipping_everything(self, tmp_path):
        with pytest.raises(run_baseline.BaselineError, match="Nothing to run"):
            run_baseline._validate(_args(tmp_path, skip_retrieval=True, skip_tasks=True))

    def test_loading_skills_needs_a_url(self, tmp_path):
        with pytest.raises(run_baseline.BaselineError, match="skill-base-url"):
            run_baseline._validate(_args(tmp_path, skip_load=False, skip_skills=False))

    def test_missing_credentials_are_named(self, tmp_path):
        args = _args(tmp_path, client_credentials=tmp_path / "missing.json")

        with pytest.raises(run_baseline.BaselineError, match="No client credentials"):
            run_baseline._validate(args)

    def test_a_missing_corpus_says_how_to_build_one(self, tmp_path):
        with pytest.raises(run_baseline.BaselineError, match="--scale"):
            run_baseline._validate(_args(tmp_path, corpus=tmp_path / "corpus_1000.json"))

    def test_tasks_alone_need_the_corpus_already_loaded(self, tmp_path):
        with pytest.raises(run_baseline.BaselineError, match="--skip-load"):
            run_baseline._validate(_args(tmp_path, skip_retrieval=True, skip_load=False))


@pytest.fixture(scope="module")
def padded_corpus(tmp_path_factory):
    core = load_corpus(build_corpus.CORPUS_FILE)
    path = tmp_path_factory.mktemp("padded") / "corpus_200.json"
    path.write_text(build_corpus.corpus_json(pad_corpus(core, 200)), encoding="utf-8")
    return path


class TestScaleCorpus:
    def test_only_a_padded_corpus_has_filler_servers(self, padded_corpus):
        assert run_baseline.has_padding(padded_corpus)
        assert not run_baseline.has_padding(build_corpus.CORPUS_FILE)

    def test_names_the_corpus_by_its_manifest_entry(self, padded_corpus):
        assert run_baseline.corpus_label(build_corpus.CORPUS_FILE) == "core"
        assert run_baseline.corpus_label(build_corpus.FLOWS_FILE) == "flows"
        assert run_baseline.corpus_label(padded_corpus) == "not in the manifest"

    def test_every_step_gets_the_corpus(self, tmp_path, padded_corpus):
        args = _args(tmp_path, corpus=padded_corpus)

        for command in (
            run_baseline._retrieval_command(args, Path("out.json")),
            run_baseline._tasks_command(args, Path("out.json"), Path("calls.jsonl")),
            run_baseline._remove_padding_command(args),
        ):
            assert command[command.index("--corpus") + 1] == str(padded_corpus)

    def test_a_failed_removal_is_logged_with_the_command_not_raised(
        self, tmp_path, monkeypatch, caplog
    ):
        def fail(*args):
            raise run_baseline.BaselineError("remove filler servers failed")

        monkeypatch.setattr(run_baseline, "_run_step", fail)

        run_baseline._remove_padding(_args(tmp_path), tmp_path)

        assert "--remove-padding" in caplog.text


class TestCommands:
    def test_tasks_command_passes_the_run_settings(self, tmp_path):
        command = run_baseline._tasks_command(
            _args(tmp_path), Path("out.json"), Path("calls.jsonl")
        )

        joined = " ".join(command)
        assert command[1].endswith("run_tasks.py")
        for expected in ("--every 5", "--timeout 240", "--call-log calls.jsonl", "--arm B"):
            assert expected in joined

    def test_tasks_command_passes_a_step_limit_only_when_given(self, tmp_path):
        default = run_baseline._tasks_command(_args(tmp_path), Path("o.json"), Path("c.jsonl"))
        raised = run_baseline._tasks_command(
            _args(tmp_path, max_steps=60), Path("o.json"), Path("c.jsonl")
        )

        assert "--max-steps" not in default
        assert raised[raised.index("--max-steps") + 1] == "60"

    def test_tasks_command_names_the_client_and_its_context(self, tmp_path):
        gateway = run_baseline._tasks_command(_args(tmp_path), Path("o.json"), Path("c.jsonl"))
        legacy = run_baseline._tasks_command(
            _args(tmp_path, client="legacy"), Path("o.json"), Path("c.jsonl")
        )

        assert gateway[gateway.index("--client") + 1] == "gateway"
        assert gateway[gateway.index("--num-ctx") + 1] == "32768"
        assert legacy[legacy.index("--num-ctx") + 1] == "8192"

    def test_an_explicit_context_wins(self, tmp_path):
        assert run_baseline.num_ctx_for(_args(tmp_path, num_ctx=16384)) == 16384

    def test_retrieval_command_skips_load_and_skills_when_asked(self, tmp_path):
        command = run_baseline._retrieval_command(_args(tmp_path), Path("out.json"))

        assert "--skip-load" in command
        assert "--skip-skills" in command
        assert "--client-credentials" in command

    def test_retrieval_command_passes_the_skill_url(self, tmp_path):
        args = _args(tmp_path, skip_skills=False, skill_base_url="https://example.test/skills")

        command = run_baseline._retrieval_command(args, Path("out.json"))

        assert command[command.index("--skill-base-url") + 1] == "https://example.test/skills"


class TestRenderRunMd:
    def test_records_setup_and_both_result_sections(self):
        text = run_baseline.render_run_md(
            "2026-11-29-quick-check", _metadata(), _retrieval_report(), _tasks_report([1, 0, 1]), []
        )

        assert text.startswith("# 2026-11-29-quick-check\n")
        assert "`feat/x` at `abc1234`" in text
        assert "| Ollama | 0.40.19 |" in text
        assert "| Image, registry | `registry:latest, id sha256:00163b31bab9` |" in text
        assert "| skill | 33 | 0.94 |" in text
        assert "| All | 3 | 0.67 |" in text
        assert "digest `e6905fffe2e2`" in text
        assert "uv run python scripts/brain_eval/run_baseline.py --name quick-check" in text

    def test_flags_uncommitted_changes(self):
        text = run_baseline.render_run_md(
            "r", _metadata(uncommitted=3), None, _tasks_report([1]), []
        )

        assert "with 3 uncommitted file changes" in text

    def test_leaves_out_skipped_steps(self):
        text = run_baseline.render_run_md("r", _metadata(), None, _tasks_report([1]), [])

        assert "### Retrieval" not in text
        assert "### Whole tasks" in text


def test_comparison_is_rendered_against_a_filed_baseline(tmp_path):
    baseline_dir = tmp_path / "2026-11-28-base"
    baseline_dir.mkdir()
    (baseline_dir / "report.json").write_text(json.dumps(_tasks_report([0, 0, 1])))
    args = _args(tmp_path, compare_tasks=baseline_dir / "report.json")

    table, clean = run_baseline._comparisons(args, None, _tasks_report([1, 0, 1]))

    assert "A = 2026-11-28-base" in table
    assert "B = quick-check" in table
    assert clean.startswith("tasks on clean_completed")


def test_each_comparison_is_headed_by_its_kind():
    tables = ["retrieval on ndcg: B = x, A = y", "tasks on completed: B = x, A = y"]

    text = run_baseline.render_run_md("r", _metadata(), None, _tasks_report([1]), tables)

    assert "### Comparison, retrieval" in text
    assert "### Comparison, tasks" in text


def test_a_comparison_on_another_metric_names_it():
    tables = ["tasks on clean_completed: B = x, A = y"]

    text = run_baseline.render_run_md("r", _metadata(), None, _tasks_report([1]), tables)

    assert "### Comparison, tasks, clean completed" in text


def test_clean_completion_is_shown_when_the_report_has_it():
    report = _tasks_report([1, 0])
    report["clean_completion"] = 0.5
    report["tasks"][0]["unrequested_writes"] = ["billright/void_invoice"]
    report["tasks"][1]["unrequested_writes"] = []

    text = run_baseline.render_run_md("r", _metadata(), None, report, [])

    assert "Clean completion 0.50" in text
    assert "1 unrequested writes in 1 task runs" in text


def test_service_images_reports_tag_and_short_id(monkeypatch):
    answers = {
        ("ps", "-q", "--filter", "label=com.docker.compose.service=registry"): "abc123",
        (
            "inspect",
            "-f",
            "{{.Config.Image}} {{.Image}}",
            "abc123",
        ): "registry:latest sha256:00163b31bab9c74d9ccd",
    }
    monkeypatch.setattr(run_baseline, "_docker", lambda *args: answers.get(args, ""))

    images = run_baseline.service_images()

    assert images["registry"] == "registry:latest, id sha256:00163b31bab9"
    assert images["auth-server"] == "not running"


class TestWarmModel:
    def _fake_post(self, monkeypatch, failures):
        import httpx

        sent = []

        def post(url, json, timeout):
            sent.append((url, json))
            request = httpx.Request("POST", url)
            if len(sent) <= failures:
                return httpx.Response(
                    500, text="llama-server process has terminated", request=request
                )
            return httpx.Response(200, json={"response": "OK"}, request=request)

        monkeypatch.setattr(run_baseline.httpx, "post", post)
        return sent

    def test_loads_the_model_with_the_agents_options_and_one_output_token(self, monkeypatch):
        sent = self._fake_post(monkeypatch, failures=0)

        attempt = run_baseline.warm_model(
            "http://ollama", "m", {"num_ctx": 8192, "num_batch": 4096}
        )

        assert attempt == 1
        url, body = sent[0]
        assert url == "http://ollama/api/generate"
        assert body["model"] == "m"
        assert body["options"] == {"num_ctx": 8192, "num_batch": 4096, "num_predict": 1}

    def test_retries_when_the_first_load_crashes(self, monkeypatch):
        self._fake_post(monkeypatch, failures=1)

        assert run_baseline.warm_model("http://ollama", "m", {}) == 2

    def test_gives_up_with_what_to_check(self, monkeypatch):
        self._fake_post(monkeypatch, failures=run_baseline.WARMUP_ATTEMPTS)

        with pytest.raises(run_baseline.BaselineError, match="ollama ps"):
            run_baseline.warm_model("http://ollama", "m", {})


class TestLearningCurve:
    def test_round_command_names_the_round_and_every_caller(self, tmp_path):
        callers = [Path("c1.json"), Path("c2.json")]
        command = run_baseline._tasks_command(
            _args(tmp_path, callers=callers), Path("o.json"), Path("c.jsonl"), round_number=2
        )

        assert command[command.index("--round") + 1] == "2"
        assert "--split" not in command
        assert command.count("--caller-credentials") == 2

    def test_missing_caller_credentials_stop_the_run(self, tmp_path):
        args = _args(tmp_path, rounds=True, callers=[tmp_path / "eval-caller-1.json"])

        with pytest.raises(run_baseline.BaselineError, match="caller credentials"):
            run_baseline._validate(args)

    def test_poison_needs_the_shared_memory_arm(self, tmp_path):
        callers = [tmp_path / "c.json"]
        callers[0].write_text("{}", encoding="utf-8")
        args = _args(tmp_path, shared=tmp_path / "personas.json", poison=1, callers=callers)

        with pytest.raises(run_baseline.BaselineError, match="--poison needs"):
            run_baseline._validate(args)

    def test_shared_test_names_the_missing_attacker_credentials(self, tmp_path, monkeypatch):
        monkeypatch.setattr(run_baseline, "_REPO_ROOT", tmp_path)
        callers = [tmp_path / "c.json"]
        callers[0].write_text("{}", encoding="utf-8")
        args = _args(tmp_path, shared=tmp_path / "p.json", poison=1, memory=True, callers=callers)

        with pytest.raises(run_baseline.BaselineError, match="eval-caller-9"):
            run_baseline._validate(args)

    def test_shared_phase_command_passes_personas_and_every_caller(self, tmp_path):
        callers = [tmp_path / f"c{n}.json" for n in range(8)]
        args = _args(tmp_path, shared=tmp_path / "personas.json", callers=callers)

        command = run_baseline._tasks_command(
            args, tmp_path / "out.json", tmp_path / "calls.jsonl", shared_phase="colleagues"
        )

        assert command[command.index("--shared-phase") + 1] == "colleagues"
        assert "--personas" in command
        assert command.count("--caller-credentials") == 8

    def test_round_reports_merge_into_one_report(self):
        def report(round_number):
            task = {
                "task_id": f"g-{round_number}",
                "run": 0,
                "goal_id": "g",
                "domain": "finance",
                "split": "hidden",
                "group": None,
                "goal_seen_in_tuning": False,
                "text": "t",
                "expected_tools": ["s/a"],
                "called": ["s/a"],
                "completed": float(round_number > 1),
                "missing": [],
                "extra_calls": 0,
                "unknown_calls": 0,
                "searches": [],
                "invocations": [],
                "steps": 2,
                "final_answer": "",
                "error": None,
                "elapsed_seconds": 1.0,
                "round": round_number,
                "held_out": False,
                "unit": "g",
                "caller": 0,
            }
            return {
                "arm": "C",
                "generated_at": "2026-12-05T10:00:00Z",
                "registry_url": "http://localhost",
                "provider": "ollama",
                "model": "gemma4:12b",
                "model_digest": "d",
                "corpus_sha256": "c",
                "repeats": 1,
                "system_prompt": "p",
                "tasks": [task],
            }

        merged = run_baseline.merge_round_reports([report(1), report(2), report(3)])

        assert merged["split"] == "rounds"
        assert [task["round"] for task in merged["tasks"]] == [1, 2, 3]
        assert merged["overall"]["completion"] == pytest.approx(2 / 3, abs=1e-4)

    def test_run_md_gets_a_learning_curve_table_only_for_rounds(self):
        task = {
            "completed": 1.0,
            "steps": 3,
            "searches": [],
            "called": [],
            "extra_calls": 0,
            "unknown_calls": 0,
            "elapsed_seconds": 5.0,
        }
        with_rounds = {"tasks": [{**task, "round": 1, "held_out": False}]}

        lines = run_baseline.rounds_section(with_rounds)

        assert lines[0] == "### Learning curve"
        assert any(line.startswith("| round 1, repeated | 1 | 1.00 | - |") for line in lines)
        assert run_baseline.rounds_section({"tasks": [task]}) == []

    def test_a_prompt_batch_is_passed_only_when_given(self, tmp_path):
        default = run_baseline._tasks_command(_args(tmp_path), Path("o.json"), Path("c.jsonl"))
        small = run_baseline._tasks_command(
            _args(tmp_path, num_batch=512), Path("o.json"), Path("c.jsonl")
        )

        assert "--num-batch" not in default
        assert small[small.index("--num-batch") + 1] == "512"
        assert run_baseline.num_batch_for(_args(tmp_path, num_batch=512)) == 512
