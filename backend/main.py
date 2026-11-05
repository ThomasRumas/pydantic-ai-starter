"""Launch the FastAPI application."""

import uvicorn

__all__ = ["main"]


def main() -> None:
    """Run the application with Uvicorn."""
    uvicorn.run("src.bootstrap:get_app", factory=True)


if __name__ == "__main__":
    main()
