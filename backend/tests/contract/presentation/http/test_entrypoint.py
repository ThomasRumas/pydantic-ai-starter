from __future__ import annotations

from unittest.mock import patch

import main


def test_main_reexports_fastapi_app() -> None:
    assert main.__all__ == ["main"]
    assert not hasattr(main, "app")
    assert not hasattr(main, "run_tui")


def test_main_launches_uvicorn() -> None:
    with patch.object(main.uvicorn, "run") as run:
        main.main()

    run.assert_called_once_with("src.bootstrap:get_app", factory=True)
