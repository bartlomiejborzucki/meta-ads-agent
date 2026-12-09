"""The Claude Code approval hook (ADR-011).

Every test runs the hook the way Claude Code does - a separate `python -I`
process, the call as JSON on stdin, the answer on stdout - because the
interesting failures are in that boundary: an import the stdlib lacks, a
crash that prints nothing, output Claude Code cannot parse.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
HOOK = REPO / "hooks" / "approval_gate.py"
SERVER = "mcp__meta-ads__"
# The hook runs on whatever python3 the user has - macOS ships 3.9 - so CI
# also runs this file with META_ADS_HOOK_PYTHON pointing at Python 3.8.
PYTHON = os.environ.get("META_ADS_HOOK_PYTHON") or sys.executable
# What Claude Code gives a hook process; the hook asks only when it sees it.
# run_hook gives it unless told otherwise, and hook_env drops it from the
# environment the suite inherits (a Claude Code shell has CLAUDECODE=1).
CLAUDE_CODE = {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(REPO)}
# What Codex gives one (its hooks documentation), and none of the above.
CODEX = {
    "PLUGIN_ROOT": str(REPO),
    "PLUGIN_DATA": str(REPO),
    "CLAUDE_PLUGIN_ROOT": str(REPO),
    "CLAUDE_PLUGIN_DATA": str(REPO),
}


def hook_env(host: dict[str, str], extra: dict[str, str] | None = None) -> dict[str, str]:
    base = {k: v for k, v in os.environ.items() if k not in CLAUDE_CODE}
    return {**base, **host, **(extra or {})}


def run_hook(
    tool: str,
    tool_input: Any = None,
    *,
    raw: str | None = None,
    env: dict[str, str] | None = None,
    host: dict[str, str] | None = None,
    args: tuple[str, ...] = (),
) -> dict[str, Any] | None:
    payload = (
        raw
        if raw is not None
        else json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": tool if tool.startswith("mcp__") else SERVER + tool,
                "tool_input": tool_input or {},
            }
        )
    )
    result = subprocess.run(  # noqa: S603
        [PYTHON, "-I", str(HOOK), *args],
        input=payload,
        capture_output=True,
        text=True,
        check=False,
        env=hook_env(CLAUDE_CODE if host is None else host, env),
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    return json.loads(result.stdout) if result.stdout else None


def decision(answer: dict[str, Any] | None) -> str | None:
    if answer is None:
        return None
    out = answer["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    assert out["permissionDecisionReason"].startswith("meta-ads-agent: ")
    return str(out["permissionDecision"])


def reason(answer: dict[str, Any] | None) -> str:
    assert answer is not None
    return str(answer["hookSpecificOutput"]["permissionDecisionReason"])


class TestReadsAndPausedWork:
    @pytest.mark.parametrize(
        "tool",
        ["ads_get_ad_accounts", "ads_get_ad_entities", "ads_get_ad_images", "ads_library_search"],
    )
    def test_reads_are_left_to_the_users_settings(self, tool: str) -> None:
        assert run_hook(tool) is None

    def test_a_paused_campaign_is_left_alone(self) -> None:
        assert run_hook("ads_create_campaign", {"name": "x", "status": "PAUSED"}) is None

    def test_a_create_without_a_status_is_left_alone(self) -> None:
        # Meta's MCP documents its creates as PAUSED.
        assert run_hook("ads_create_ad_set", {"name": "x"}) is None

    def test_a_creative_is_not_delivery(self) -> None:
        assert run_hook("ads_create_creative", {"status": "ACTIVE"}) is None

    def test_it_never_answers_allow(self) -> None:
        for tool in ("ads_get_ad_accounts", "ads_create_campaign", "ads_activate_entity"):
            assert decision(run_hook(tool)) != "allow"


class TestDeny:
    @pytest.mark.parametrize("tool", ["ads_create_campaign", "ads_create_ad_set", "ads_create_ad"])
    def test_creating_a_live_object_is_refused(self, tool: str) -> None:
        answer = run_hook(tool, {"name": "x", "status": "ACTIVE"})
        assert decision(answer) == "deny"
        assert "created PAUSED" in reason(answer)

    @pytest.mark.parametrize("status", [["ACTIVE"], " active ", "ARCHIVED"])
    def test_other_spellings_of_not_paused_are_refused(self, status: Any) -> None:
        assert decision(run_hook("ads_create_campaign", {"status": status})) == "deny"

    def test_a_status_inside_a_json_string_is_found(self) -> None:
        answer = run_hook(
            "ads_create_ad", {"creative": json.dumps({"configured_status": "active"})}
        )
        assert decision(answer) == "deny"


class TestDraftsDeletesAndBoosts:
    """Draft mode, MCP deletion and the one-call boost (ADR-012)."""

    def test_publishing_a_draft_asks_and_says_so(self) -> None:
        answer = run_hook("ads_activate_entity", {"object_ids": ["1"], "entity_id": "1"})
        assert decision(answer) == "ask"
        assert "publishes staged drafts" in reason(answer)

    def test_a_delete_by_status_says_it_is_permanent(self) -> None:
        answer = run_hook("ads_update_entity", {"fields": '{"status":"DELETED"}'})
        assert decision(answer) == "ask"
        assert "DELETED, which is permanent" in reason(answer)

    def test_discarding_drafts_asks(self) -> None:
        answer = run_hook("ads_update_entity", {"discard_draft_changes": True})
        assert decision(answer) == "ask"
        assert "discards staged draft changes" in reason(answer)

    def test_a_boost_plan_is_silent(self) -> None:
        assert run_hook("ads_boost_ig_post", {"confirmed": False}) is None
        assert run_hook("ads_boost_ig_post", {}) is None

    @pytest.mark.parametrize("confirmed", [True, "true"])
    def test_a_confirmed_boost_asks(self, confirmed: object) -> None:
        answer = run_hook("ads_boost_ig_post", {"confirmed": confirmed})
        assert decision(answer) == "ask"
        assert "US targeting" in reason(answer)

    @pytest.mark.parametrize(
        "tool",
        ["ads_creative_upload_media", "ads_create_creative", "ads_creative_update"],
    )
    def test_building_blocks_stay_silent(self, tool: str) -> None:
        assert run_hook(tool) is None


class TestAsk:
    @pytest.mark.parametrize(
        ("tool", "word"),
        [
            ("ads_activate_entity", "`activate`"),
            ("ads_delete_custom_audience", "`delete`"),
            ("ads_update_custom_audience_users", "`pii_upload`"),
            ("ads_catalog_update_product_set", "`update_active`"),
            ("ads_experiment_abtest_create_test", "`update_active`"),
            ("ads_pixel_event_delete", "`delete`"),
            ("ads_creative_delete", "`delete`"),
            ("ads_delete_local_ad_image", "`delete`"),
        ],
    )
    def test_approval_classes_ask(self, tool: str, word: str) -> None:
        answer = run_hook(tool)
        assert decision(answer) == "ask"
        assert word in reason(answer)

    def test_an_entity_update_always_asks(self) -> None:
        answer = run_hook("ads_update_entity", {"entity_id": "1", "name": "renamed"})
        assert decision(answer) == "ask"
        assert "specific change" in reason(answer)

    def test_an_activation_through_update_says_so(self) -> None:
        answer = run_hook("ads_update_entity", {"entity_id": "1", "status": "ACTIVE"})
        assert "starts delivery" in reason(answer)

    def test_a_budget_change_shows_the_new_value(self) -> None:
        answer = run_hook("ads_update_entity", {"entity_id": "1", "daily_budget": 9000})
        assert "daily_budget=9000" in reason(answer)
        assert "minor units" in reason(answer)

    def test_an_unknown_write_tool_asks(self) -> None:
        answer = run_hook("ads_duplicate_campaign", {"id": "1"})
        assert decision(answer) == "ask"
        assert "not in meta-ads-agent's capability map" in reason(answer)

    def test_an_unknown_read_tool_is_left_alone(self) -> None:
        assert run_hook("ads_get_something_new") is None

    @pytest.mark.parametrize(
        "tool",
        [
            "ads_insights_apply_recommendation",
            "ads_library_import_creative",
            "ads_get_and_launch_campaign",
            "ads_check_and_enable_ad",
            "ads_list_archive_campaigns",
            "ads_insights_send_report",
        ],
    )
    def test_a_read_word_does_not_excuse_an_unknown_write(self, tool: str) -> None:
        assert decision(run_hook(tool)) == "ask"

    def test_any_server_name_is_covered(self) -> None:
        answer = run_hook("mcp__plugin_x_meta__ads_activate_entity")
        assert decision(answer) == "ask"


class TestFailure:
    @pytest.mark.parametrize("raw", ["{not json", "", "[]", '"a string"', "null"])
    def test_input_it_cannot_read_is_refused(self, raw: str) -> None:
        # Not `ask`: with no readable input the host is unknown, and a host
        # that cannot ask (Codex) runs the call when a hook answers `ask`.
        answer = run_hook("", raw=raw)
        assert decision(answer) == "deny"
        assert "could not read" in reason(answer)

    def test_unreadable_input_is_still_let_through_when_the_hook_is_off(self) -> None:
        assert run_hook("", raw="{not json", env={"META_ADS_AGENT_HOOKS": "0"}) is None

    def test_a_tool_that_is_not_meta_is_ignored(self) -> None:
        assert run_hook("mcp__github__create_issue") is None

    def test_it_can_be_turned_off(self) -> None:
        off = run_hook("ads_activate_entity", env={"META_ADS_AGENT_HOOKS": "0"})
        assert off is None

    def test_strict_mode_turns_ask_into_deny(self) -> None:
        # Codex parses "ask" but runs the call anyway; only deny holds there.
        answer = run_hook("ads_activate_entity", env={"META_ADS_AGENT_HOOKS": "strict"})
        assert decision(answer) == "deny"
        assert "strict mode" in reason(answer)
        assert "`activate`" in reason(answer)

    def test_codex_gets_strict_mode_without_asking_for_it(self) -> None:
        codex = json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "turn_id": "t1",
                "model": "gpt-5-codex",
                "tool_name": SERVER + "ads_delete_custom_audience",
                "tool_input": {},
            }
        )
        assert decision(run_hook("", raw=codex)) == "deny"

    def test_claude_code_input_still_asks(self) -> None:
        claude = json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "permission_mode": "default",
                "tool_name": SERVER + "ads_delete_custom_audience",
                "tool_input": {},
            }
        )
        assert decision(run_hook("", raw=claude)) == "ask"

    def test_strict_mode_leaves_reads_and_paused_creates_alone(self) -> None:
        strict = {"META_ADS_AGENT_HOOKS": "strict"}
        assert run_hook("ads_get_ad_accounts", env=strict) is None
        assert run_hook("ads_create_campaign", {"status": "PAUSED"}, env=strict) is None

    def test_a_missing_class_table_fails_towards_asking(self, tmp_path: Path) -> None:
        copy = tmp_path / "approval_gate.py"
        copy.write_text(HOOK.read_text(encoding="utf-8"), encoding="utf-8")
        result = subprocess.run(  # noqa: S603
            [PYTHON, "-I", str(copy)],
            input=json.dumps({"tool_name": SERVER + "ads_create_campaign", "tool_input": {}}),
            capture_output=True,
            text=True,
            check=True,
            env=hook_env(CLAUDE_CODE),
        )
        assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"


# Codex's PreToolUse input, as its hooks documentation lists the fields:
# it carries permission_mode as well as turn_id and model.
CODEX_INPUT = {
    "session_id": "s1",
    "turn_id": "t1",
    "transcript_path": None,
    "cwd": "/work",
    "hook_event_name": "PreToolUse",
    "model": "gpt-5-codex",
    "permission_mode": "default",
    "tool_name": SERVER + "ads_activate_entity",
    "tool_use_id": "call_1",
    "tool_input": {"entity_id": "12", "object_ids": ["12"]},
}
# The same call without Codex's own fields: Claude Code's shape, which any
# other host can send as well.
PLAIN_INPUT = {k: v for k, v in CODEX_INPUT.items() if k not in {"turn_id", "model"}}


class TestHostThatCannotAsk:
    """`ask` only for Claude Code; a host that cannot ask runs a call it is asked about."""

    def test_codex_runs_its_own_hooks_file_with_strict(self) -> None:
        codex = json.loads((REPO / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert codex["hooks"] == "./hooks/codex-hooks.json"
        config = json.loads((REPO / codex["hooks"][2:]).read_text(encoding="utf-8"))
        claude = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        (entry,) = config["hooks"]["PreToolUse"]
        assert entry["matcher"] == claude["hooks"]["PreToolUse"][0]["matcher"]
        (hook,) = entry["hooks"]
        assert hook["command"].split()[-1] == "--strict"
        assert "/hooks/approval_gate.py" in hook["command"]
        assert " -I " in hook["command"]

    def test_claude_code_does_not_load_the_codex_file(self) -> None:
        claude = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert "hooks" not in claude
        assert "--strict" not in (REPO / "hooks" / "hooks.json").read_text(encoding="utf-8")

    @pytest.mark.parametrize("host", [CODEX, CLAUDE_CODE, {}])
    def test_the_codex_command_refuses_on_any_input(self, host: dict[str, str]) -> None:
        # Codex is known by the command it runs, not by what its input carries.
        for payload in (CODEX_INPUT, PLAIN_INPUT):
            answer = run_hook("", raw=json.dumps(payload), host=host, args=("--strict",))
            assert decision(answer) == "deny"
            assert "exactly 1 object(s)" in reason(answer)

    def test_the_codex_command_can_still_be_turned_off(self) -> None:
        off = {"META_ADS_AGENT_HOOKS": "0"}
        assert run_hook("ads_activate_entity", host=CODEX, env=off, args=("--strict",)) is None

    @pytest.mark.parametrize(
        "host",
        [
            CODEX,
            {**CODEX, "CLAUDECODE": "1"},
            {"CLAUDECODE": "1"},
            {"CLAUDE_PROJECT_DIR": str(REPO)},
            {"CLAUDECODE": "0", "CLAUDE_PROJECT_DIR": str(REPO)},
            {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": ""},
            {},
        ],
    )
    def test_a_host_not_known_as_claude_code_is_refused(self, host: dict[str, str]) -> None:
        # Codex input with permission_mode, and input with no host field at
        # all, from a host started from a Claude Code shell (CLAUDECODE=1
        # inherited, no CLAUDE_PROJECT_DIR) or from anywhere else.
        for payload in (CODEX_INPUT, PLAIN_INPUT):
            answer = run_hook("", raw=json.dumps(payload), host=host)
            assert decision(answer) == "deny", (host, payload)
            assert "strict mode" in reason(answer)

    def test_codex_input_is_refused_even_with_claude_codes_environment(self) -> None:
        answer = run_hook("", raw=json.dumps(CODEX_INPUT), host=CLAUDE_CODE)
        assert decision(answer) == "deny"

    def test_claude_code_asks(self) -> None:
        assert decision(run_hook("", raw=json.dumps(PLAIN_INPUT), host=CLAUDE_CODE)) == "ask"

    def test_a_refusal_says_how_to_make_the_change(self) -> None:
        answer = run_hook("ads_activate_entity", host=CODEX, args=("--strict",))
        assert "Ads Manager" in reason(answer)
        assert "META_ADS_AGENT_HOOKS=0" in reason(answer)

    def test_a_deny_is_never_softened(self) -> None:
        live = {"name": "x", "status": "ACTIVE"}
        for host in (CLAUDE_CODE, CODEX, {}):
            assert decision(run_hook("ads_create_campaign", live, host=host)) == "deny"

    def test_silence_stays_silent(self) -> None:
        for host in (CODEX, {}):
            assert run_hook("ads_get_ad_accounts", host=host) is None
            assert run_hook("ads_create_campaign", {"status": "PAUSED"}, host=host) is None

    @pytest.mark.parametrize(
        ("host", "expected"), [(CLAUDE_CODE, "ask"), (CODEX, "deny"), ({}, "deny")]
    )
    def test_a_hook_that_fails_asks_only_in_claude_code(
        self, tmp_path: Path, host: dict[str, str], expected: str
    ) -> None:
        # A class table of the wrong shape makes decide() raise; the fallback
        # `ask` must not reach a host that runs the call when asked.
        copy = tmp_path / "approval_gate.py"
        copy.write_text(HOOK.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / "tool-classes.json").write_text('{"tools": []}', encoding="utf-8")
        result = subprocess.run(  # noqa: S603
            [PYTHON, "-I", str(copy)],
            input=json.dumps({**PLAIN_INPUT, "tool_name": SERVER + "ads_delete_custom_audience"}),
            capture_output=True,
            text=True,
            check=True,
            env=hook_env(host),
        )
        assert result.stderr == ""
        answer = json.loads(result.stdout)
        assert decision(answer) == expected
        assert "could not check this call" in reason(answer)


class TestPackaging:
    def test_the_class_table_matches_capabilities(self) -> None:
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(REPO / "scripts" / "build_hook_tool_classes.py"), "--check"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    def test_hooks_json_runs_this_script_on_meta_tools(self) -> None:
        config = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        (entry,) = config["hooks"]["PreToolUse"]
        assert entry["matcher"] == "mcp__.*__ads_.*"
        (hook,) = entry["hooks"]
        assert "${CLAUDE_PLUGIN_ROOT}/hooks/approval_gate.py" in hook["command"]
        assert " -I " in hook["command"]

    def test_the_hook_imports_only_the_standard_library(self) -> None:
        text = HOOK.read_text(encoding="utf-8")
        imported = {
            line.split()[1].split(".")[0]
            for line in text.splitlines()
            if line.startswith(("import ", "from "))
        }
        assert imported <= {"__future__", "json", "os", "re", "sys", "pathlib", "typing"}


class TestActivationReason:
    """ads_activate_entity's question says what this call would publish."""

    def test_without_object_ids_it_warns_about_the_whole_subtree(self) -> None:
        answer = run_hook("ads_activate_entity", {"entity_id": "12", "entity_type": "campaign"})
        assert decision(answer) == "ask"
        text = reason(answer)
        assert "campaign 12 with no object_ids" in text
        assert "whole subtree" in text
        assert "list it in object_ids" in text

    def test_with_object_ids_it_names_them(self) -> None:
        answer = run_hook(
            "ads_activate_entity",
            {"entity_id": "12", "entity_type": "campaign", "object_ids": ["12", "13", "14"]},
        )
        assert decision(answer) == "ask"
        assert "exactly 3 object(s): 12, 13, 14" in reason(answer)
        assert "whole subtree" not in reason(answer)

    def test_object_ids_as_a_json_string_are_read(self) -> None:
        answer = run_hook("ads_activate_entity", {"entity_id": "12", "object_ids": '["12","13"]'})
        assert "exactly 2 object(s): 12, 13" in reason(answer)

    def test_an_empty_list_is_no_list(self) -> None:
        answer = run_hook("ads_activate_entity", {"entity_id": "12", "object_ids": []})
        assert "with no object_ids" in reason(answer)

    def test_a_long_list_is_shortened(self) -> None:
        ids = [str(n) for n in range(15)]
        answer = run_hook("ads_activate_entity", {"entity_id": "0", "object_ids": ids})
        assert "exactly 15 object(s)" in reason(answer)
        assert "and 5 more" in reason(answer)

    @pytest.mark.parametrize(
        ("flag", "said"),
        [
            ("publish_as_active", "goes live"),
            ("allow_partial_publish", "allow_partial_publish is set"),
            ("ignore_validation_errors", "ignore_validation_errors is set"),
        ],
    )
    def test_risky_flags_are_named(self, flag: str, said: str) -> None:
        answer = run_hook(
            "ads_activate_entity", {"entity_id": "1", "object_ids": ["1"], flag: True}
        )
        assert said in reason(answer)

    def test_strict_mode_still_denies_it(self) -> None:
        answer = run_hook(
            "ads_activate_entity",
            {"entity_id": "12", "object_ids": ["12"]},
            env={"META_ADS_AGENT_HOOKS": "strict"},
        )
        assert decision(answer) == "deny"
        assert "exactly 1 object(s)" in reason(answer)
