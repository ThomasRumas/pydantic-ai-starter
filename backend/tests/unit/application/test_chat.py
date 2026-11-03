from src.application.chat import PrepareChat
from src.domain.agents import (
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)


def test_prepare_chat_resolves_all_agent_roles() -> None:
    defaults = AgentSettings("key", "https://api.example/v1", "default")
    search = AgentSettingsOverride(model="search")
    plan = PrepareChat(AgentConfiguration(defaults, {AgentRole.WEB_SEARCH: search})).execute()
    assert plan.orchestrator == defaults
    assert plan.web_search.model == "search"
    assert plan.web_search.api_key == defaults.api_key
    assert plan.custom_tools == defaults
