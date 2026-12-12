import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
from simulate import erlang_c  # noqa: E402


def test_erlang_c_known_value():
    # 10 Erlangs offered to 12 agents: about 45% of calls wait
    assert abs(erlang_c(10, 12) - 0.449) < 0.01


def test_erlang_c_overloaded():
    assert erlang_c(10, 10) == 1.0


def test_published_kpis_are_sane():
    tm = json.loads((ROOT / "site" / "data" / "team_month.json").read_text())
    assert len(tm) > 0
    for r in tm:
        assert 0 < r["conversion"] < 1
        assert 0 <= r["abandoned"] <= r["offered"]
        assert 0.5 < r["fcr"] <= 1
