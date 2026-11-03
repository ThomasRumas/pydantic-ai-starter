from __future__ import annotations

from unittest.mock import patch

import main
from src.bootstrap import app


def test_main_reexports_fastapi_app() -> None:
    assert main.app is app
    assert main.__all__ == ["app", "main"]
    assert not hasattr(main, "run_tui")


def test_main_launches_uvicorn() -> None:
    with patch.object(main.uvicorn, "run") as run:
        main.main()

    run.assert_called_once_with("src.bootstrap:app")
