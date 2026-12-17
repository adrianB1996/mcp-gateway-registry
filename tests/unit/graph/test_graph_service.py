"""Tests for the registry-shaped result split in graph_service.py."""

from graph.graph_service import (
    _distribute,
    _tool_list_limit,
)


class TestDistribute:
    """The graph answer splits its limit like the registry's search."""

    def test_caps_one_type_when_another_waits(self):
        """Five servers above two skills still leave two slots for skills."""
        candidates = [("server", n, 1.0 - n / 10) for n in range(5)]
        candidates += [("skill", 0, 0.3), ("skill", 1, 0.2)]
        picked = _distribute(candidates, 5)
        assert [kind for kind, _, _ in picked].count("server") == 3

    def test_lifts_cap_without_competition(self):
        """With no other type below, one type fills every slot."""
        candidates = [("server", n, 1.0 - n / 10) for n in range(6)]
        assert len(_distribute(candidates, 5)) == 5

    def test_backfills_when_others_run_out(self):
        """Skipped entries fill slots another type could not."""
        candidates = [("server", n, 1.0 - n / 10) for n in range(5)] + [("skill", 0, 0.05)]
        picked = _distribute(candidates, 5)
        assert len(picked) == 5
        assert ("skill", 0, 0.05) in picked

    def test_tool_list_limit(self):
        """The top-level tool list is max(3, ceil(0.6 x limit))."""
        assert (_tool_list_limit(1), _tool_list_limit(5), _tool_list_limit(10)) == (3, 3, 6)
