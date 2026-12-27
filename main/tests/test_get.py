import logging
import sys
from unittest.mock import Mock

import pytest

from archappl.scripts import get


@pytest.mark.parametrize("options, expected", [
    ([], logging.INFO),
    (["--log-level", "debug"], logging.DEBUG),
    (["--log-level", "Info"], logging.INFO),
    (["--log-level", "WARNING"], logging.WARNING),
    (["--log-level", "error"], logging.ERROR),
    (["--log-level", "critical"], logging.CRITICAL),
])
def test_get_log_level(options, expected, monkeypatch, caplog):
    # caplog restores the original root level at teardown.
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(sys, "argv", ["pyarchappl-get", "--pv", "TST:PV", "-vv", *options])
    fetch = Mock(return_value=None)
    monkeypatch.setattr(get, "get_dataset_with_pvs", fetch)

    with pytest.raises(SystemExit) as exc:
        get.main()

    assert exc.value.code == 1  # No data
    assert logging.getLogger().level == expected
    assert fetch.call_args.kwargs["verbose"] == 2
    assert ("No data to output." in caplog.messages) == (expected <= logging.WARNING)


def test_get_rejects_unknown_log_level(capsys):
    with pytest.raises(SystemExit) as exc:
        get.parser.parse_args(["--log-level", "unknown"])
    assert exc.value.code == 2
    assert "invalid choice" in capsys.readouterr().err
