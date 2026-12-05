"""PlannerProvider interface + factory. Swapping AI is configuration: PLANNER_PROVIDER=<mode>.

Every provider returns the same typed PlannerResult; the agent service validates its plans with
the same QueryPlanValidator regardless of where they came from.
"""

from typing import Protocol

from src.core.exceptions import DomainError
from src.modules.apps.schemas import SemanticCatalog
from src.modules.planner.disabled_providers import (
    NotebookHttpProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
)
from src.modules.planner.mock_provider import MockPlannerProvider
from src.modules.planner.schemas import ConversationContext, PlannerResult


class PlannerProvider(Protocol):
    mode: str

    async def plan(
        self,
        prompt: str,
        request_id: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
    ) -> PlannerResult: ...


class UnknownProviderError(DomainError):
    status_code = 500
    title = "Planner Misconfigured"


_PROVIDERS: dict[str, type[PlannerProvider]] = {
    "mock": MockPlannerProvider,
    "ollama": OllamaProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "notebook_http": NotebookHttpProvider,
}


def get_planner_provider(mode: str) -> PlannerProvider:
    provider = _PROVIDERS.get(mode)
    if provider is None:
        raise UnknownProviderError(f"Unknown planner provider '{mode}'.", "UNKNOWN_PROVIDER")
    return provider()
