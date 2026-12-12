"""Unit tests for scripts/brain_eval/corpus.py and the committed corpus."""

import json
from pathlib import Path

import pytest
from brain_eval import build_corpus
from brain_eval.corpus import (
    Corpus,
    CorpusError,
    DomainFile,
    build_core,
    build_flows,
    pad_corpus,
    pad_lookalike,
    validate_corpus,
)

pytestmark = pytest.mark.unit


def _server(name: str, *tools: str, generic: bool = True, group: str | None = None) -> dict:
    return {
        "name": name,
        "title": name.title(),
        "description": f"The {name} server for testing the corpus builder.",
        "item_noun": f"{name} record",
        "generic_tools": generic,
        "group": group,
        "tools": [{"name": tool, "description": f"Does {tool} for testing."} for tool in tools],
    }


def _goal(goal_id: str, tools: list[str], **extra) -> dict:
    return {
        "id": goal_id,
        "summary": goal_id,
        "tools": tools,
        "phrasings": [f"{goal_id} one", f"{goal_id} two", f"{goal_id} three"],
        **extra,
    }


def _domain(**fields) -> DomainFile:
    return DomainFile.model_validate({"domain": "test", **fields})


@pytest.fixture
def two_goal_domain() -> DomainFile:
    return _domain(
        servers=[_server("alpha", "do_thing"), _server("files", "write_xlsx", generic=False)],
        goals=[_goal("g-first", ["alpha/do_thing"]), _goal("g-second", ["files/write_xlsx"])],
    )


class TestBuildCore:
    def test_adds_generic_tools_to_domain_servers_only(self, two_goal_domain):
        corpus = build_core([two_goal_domain])

        names = {server.name: {tool.name for tool in server.tools} for server in corpus.servers}
        assert names["alpha"] == {"do_thing", "get_item", "list_items", "search"}
        assert names["files"] == {"write_xlsx"}

    def test_keeps_every_phrasing_of_an_unseen_goal_in_the_hidden_half(self, two_goal_domain):
        corpus = build_core([two_goal_domain])

        first = [task for task in corpus.tasks if task.goal_id == "g-first"]
        assert {task.split for task in first} == {"hidden"}
        assert not first[0].goal_seen_in_tuning

    def test_puts_two_phrasings_of_a_seen_goal_in_tuning(self, two_goal_domain):
        corpus = build_core([two_goal_domain])

        second = [task.split for task in corpus.tasks if task.goal_id == "g-second"]
        assert second == ["tuning", "tuning", "hidden"]

    def test_expands_a_group_goal_into_one_task_per_group(self):
        domain = _domain(
            servers=[
                _server("east", "refund", group="emea"),
                _server("west", "refund", group="amer"),
            ],
            goals=[
                _goal(
                    "g-refund",
                    [],
                    tools_by_group={"emea": ["east/refund"], "amer": ["west/refund"]},
                ),
                _goal("g-other", ["east/refund"]),
            ],
        )

        corpus = build_core([domain])

        first = {
            task.id: task.expected_tools for task in corpus.tasks if task.text == "g-refund one"
        }
        assert first == {"g-refund-1-emea": ["east/refund"], "g-refund-1-amer": ["west/refund"]}

    def test_rejects_a_goal_that_names_an_unknown_tool(self):
        domain = _domain(
            servers=[_server("alpha", "do_thing")],
            goals=[_goal("g", ["alpha/missing"]), _goal("h", ["alpha/do_thing"])],
        )

        with pytest.raises(CorpusError, match="alpha/missing"):
            build_core([domain])

    def test_rejects_two_servers_with_the_same_name(self):
        domain = _domain(
            servers=[_server("alpha", "a"), _server("alpha", "b")],
            goals=[_goal("g", ["alpha/a"]), _goal("h", ["alpha/b"])],
        )

        with pytest.raises(CorpusError, match="duplicate id"):
            build_core([domain])

    def test_expands_skill_names_and_grades_in_lookups(self):
        domain = _domain(
            servers=[_server("alpha", "do_thing")],
            skills=[
                {
                    "name": "how-to",
                    "description": "How to do the thing well.",
                    "body": "A body long enough to pass the length check.",
                }
            ],
            goals=[_goal("g", ["alpha/do_thing"]), _goal("h", ["alpha/do_thing"])],
            lookups=[
                {"query": "how", "category": "skill", "expect": ["how-to", "alpha/do_thing:1"]}
            ],
        )

        corpus = build_core([domain])

        skill_lookup = next(lookup for lookup in corpus.lookups if lookup.category == "skill")
        assert skill_lookup.expected == {"/skills/how-to": 3, "alpha/do_thing": 1}
        assert skill_lookup.entity_type == "skill"

    def test_skips_tool_name_lookups_for_names_two_servers_share(self):
        domain = _domain(
            servers=[_server("east", "refund", "only_east"), _server("west", "refund")],
            goals=[_goal("g", ["east/refund"]), _goal("h", ["west/refund"])],
        )

        corpus = build_core([domain])

        queries = {lookup.query for lookup in corpus.lookups if lookup.category == "tool-name"}
        assert queries == {"only_east"}

    def test_lists_every_other_copy_of_a_generic_tool_as_a_distractor(self, two_goal_domain):
        domain = two_goal_domain.model_copy(
            update={
                "servers": [
                    *two_goal_domain.servers,
                    *_domain(servers=[_server("beta", "x")]).servers,
                ]
            }
        )

        corpus = build_core([domain])

        case = next(case for case in corpus.collisions if case.id == "collision-alpha-get_item")
        assert case.distractors == ["beta/get_item"]


class TestRealServerTools:
    def test_keeps_a_real_tool_name_and_its_schema_verbatim(self):
        schema = {
            "type": "object",
            "properties": {"libraryName": {"type": "string", "description": "Name to look up"}},
            "required": ["libraryName"],
        }
        server = _server("context7", generic=False)
        server["tools"] = [
            {
                "name": "resolve-library-id",
                "description": "Resolve a library name to an ID.",
                "input_schema": schema,
            }
        ]
        tools = ["context7/resolve-library-id"]
        domain = _domain(servers=[server], goals=[_goal("g-one", tools), _goal("g-two", tools)])

        tool = build_core([domain]).servers[0].tools[0]

        assert tool.name == "resolve-library-id"
        assert tool.input_schema == schema

    @pytest.mark.parametrize("name", ["1st_tool", "has space", "slash/name"])
    def test_rejects_a_tool_name_that_is_not_a_plain_identifier(self, name):
        with pytest.raises(ValueError, match="letters, digits"):
            _domain(servers=[_server("alpha", name)])

    def test_accepts_near_duplicate_lookups(self):
        domain = _domain(
            servers=[_server("alpha", "do_thing")],
            goals=[_goal("g-first", ["alpha/do_thing"]), _goal("g-second", ["alpha/do_thing"])],
            lookups=[
                {
                    "query": "do the thing",
                    "category": "near-duplicate",
                    "expect": ["alpha/do_thing"],
                }
            ],
        )

        corpus = build_core([domain])

        assert any(lookup.category == "near-duplicate" for lookup in corpus.lookups)


class TestPadCorpus:
    def test_reaches_the_target_and_marks_filler_servers(self, two_goal_domain):
        core = build_core([two_goal_domain])

        padded = pad_corpus(core, 200)

        assert padded.tool_count() >= 200
        assert all(server.padding for server in padded.servers[len(core.servers) :])

    def test_gives_the_same_corpus_every_time(self, two_goal_domain):
        core = build_core([two_goal_domain])

        assert pad_corpus(core, 300) == pad_corpus(core, 300)

    def test_rejects_a_target_below_the_core_size(self, two_goal_domain):
        core = build_core([two_goal_domain])

        with pytest.raises(CorpusError, match="below the core corpus"):
            pad_corpus(core, 1)


class TestBuildFlows:
    def test_keeps_every_server_and_only_the_flow_tasks(self, two_goal_domain):
        flow = DomainFile.model_validate(
            {
                "domain": "flows",
                "servers": [_server("payroll", "get_pay")],
                "goals": [_goal("f-long", ["alpha/do_thing", "payroll/get_pay"])],
            }
        )

        corpus = build_flows([two_goal_domain], [flow])

        assert {server.name for server in corpus.servers} == {"alpha", "files", "payroll"}
        assert {task.goal_id for task in corpus.tasks} == {"f-long"}

    def test_rejects_flow_files_without_goals(self, two_goal_domain):
        empty = DomainFile.model_validate(
            {"domain": "flows", "servers": [_server("payroll", "get_pay")]}
        )

        with pytest.raises(CorpusError, match="no goals"):
            build_flows([two_goal_domain], [empty])


class TestCommittedCorpus:
    @pytest.fixture(scope="class")
    def core(self):
        return build_core(build_corpus.load_domains(build_corpus.DOMAINS_DIR))

    @pytest.fixture(scope="class")
    def flows(self):
        return build_flows(
            build_corpus.load_domains(build_corpus.DOMAINS_DIR),
            build_corpus.load_domains(build_corpus.FLOWS_DIR),
        )

    def test_committed_corpus_matches_the_domain_files(self, core):
        assert build_corpus.CORPUS_FILE.read_text(encoding="utf-8") == build_corpus.corpus_json(
            core
        ), "Run scripts/brain_eval/build_corpus.py and commit corpus.json"

    def test_committed_flow_corpus_matches_the_flow_files(self, flows):
        assert build_corpus.FLOWS_FILE.read_text(encoding="utf-8") == build_corpus.corpus_json(
            flows
        ), "Run scripts/brain_eval/build_corpus.py and commit corpus-flows.json"

    def test_every_flow_task_is_long_and_crosses_servers(self, flows):
        short = [
            task.id
            for task in flows.tasks
            if len(task.expected_tools) < 4
            or len({tool.split("/", 1)[0] for tool in task.expected_tools}) < 2
        ]

        assert short == []

    def test_no_flow_task_names_the_tool_it_expects(self, flows):
        offenders = [
            task.id
            for task in flows.tasks
            for tool in task.expected_tools
            if tool.split("/", 1)[1] in task.text.lower()
        ]

        assert offenders == []

    @pytest.fixture(scope="class")
    def enterprise(self):
        return build_flows(
            build_corpus.load_domains(build_corpus.DOMAINS_DIR),
            build_corpus.load_domains(build_corpus.ENTERPRISE_DIR),
        )

    def test_committed_enterprise_corpus_matches_its_files(self, enterprise):
        assert build_corpus.ENTERPRISE_FILE.read_text(encoding="utf-8") == build_corpus.corpus_json(
            enterprise
        ), "Run scripts/brain_eval/build_corpus.py and commit corpus-enterprise.json"

    def test_committed_manifest_matches_the_padded_corpora(self, core, flows, enterprise):
        manifest = build_corpus.build_manifest(
            core, build_corpus.DEFAULT_SCALES, padded_dir=None, flows=flows, enterprise=enterprise
        )

        assert json.loads(build_corpus.MANIFEST_FILE.read_text(encoding="utf-8")) == manifest

    def test_no_task_names_the_tool_it_expects(self, core):
        offenders = [
            task.id
            for task in core.tasks
            for tool in task.expected_tools
            if tool.split("/", 1)[1] in task.text.lower()
        ]

        assert offenders == []

    def test_every_lookup_category_has_at_least_thirty_queries(self, core):
        counts = core.stats()["lookups"]

        assert min(counts.values()) >= 30

    def test_the_ladder_reaches_fifty_servers_at_one_thousand_tools(self, core):
        padded = pad_corpus(core, 1000)

        get_item = [case for case in padded.collisions if case.tool_name == "get_item"]
        assert min(len(case.distractors) for case in get_item) >= 49


class TestReturns:
    def test_returns_reach_the_tool(self):
        server = _server("billing", "get_invoice", "refund")
        server["tools"][0]["returns"] = {"total": "money"}
        goals = [_goal("g-bill", ["billing/get_invoice"]), _goal("g-refund", ["billing/refund"])]
        domain = _domain(servers=[server], goals=goals)

        corpus = build_core([domain])

        tool = next(t for t in corpus.servers[0].tools if not t.generic)
        assert tool.returns == {"total": "money"}

    def test_unknown_return_kind_is_refused(self):
        server = _server("billing", "get_invoice")
        server["tools"][0]["returns"] = {"total": "currency"}

        with pytest.raises(ValueError, match="unknown return kinds"):
            DomainFile.model_validate({"domain": "x", "servers": [server]})


class TestPadLookalike:
    """Look-alike padding: copies of record servers for other scopes, plus filler."""

    @pytest.fixture(scope="class")
    def enterprise(self):
        path = (
            Path(__file__).resolve().parents[2]
            / "fixtures"
            / "brain_eval"
            / "corpus-enterprise.json"
        )
        return Corpus.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def test_reaches_the_target_with_about_half_look_alikes(self, enterprise):
        padded = pad_lookalike(enterprise, 2000, 0.5)
        added = padded.tool_count() - enterprise.tool_count()
        lookalike = sum(
            len(s.tools) for s in padded.servers if s.padding and not s.name.startswith("pad-")
        )

        assert 2000 <= padded.tool_count() < 2020
        assert 0.45 <= lookalike / added <= 0.55

    def test_copies_keep_names_say_their_scope_and_never_join_the_tasks(self, enterprise):
        padded = pad_lookalike(enterprise, 1500, 1.0)
        copies = [s for s in padded.servers if s.padding]
        expected = {tool for task in padded.tasks for tool in task.expected_tools}
        copy = copies[0]
        template = next(s for s in enterprise.servers if copy.name.startswith(f"{s.name}-"))

        assert all(not s.name.startswith("pad-") for s in copies)
        assert "instance for" in copy.description
        assert len(copy.tools) == len(template.tools)
        assert {t.name for t in copy.tools} & {t.name for t in template.tools}
        assert not expected & {t.id for s in copies for t in s.tools}

    def test_is_deterministic_and_valid(self, enterprise):
        first = pad_lookalike(enterprise, 1200)

        assert first == pad_lookalike(enterprise, 1200)
        validate_corpus(first)

    def test_rejects_a_bad_share(self, enterprise):
        with pytest.raises(CorpusError, match="between 0 and 1"):
            pad_lookalike(enterprise, 1200, 1.5)
