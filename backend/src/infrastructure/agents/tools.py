"""Project tools exposed to Pydantic AI."""

from src.domain.greetings import greet


def hello_world(name: str) -> str:
    """Greet a person by name."""
    return greet(name)
