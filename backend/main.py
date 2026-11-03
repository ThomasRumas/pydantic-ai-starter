"""Launch the FastAPI application."""

import uvicorn
from src.bootstrap import app

__all__ = ["app", "main"]


def main() -> None:
    """Run the application with Uvicorn."""
    uvicorn.run("src.bootstrap:app")


if __name__ == "__main__":
    main()
