"""Placeholders for future providers. They are intentionally inert: no network calls, no new
dependencies, and they fail loudly instead of silently falling back to the mock planner.

To enable one later, implement `plan()` so it asks the model for QueryPlan JSON matching
`QueryPlan.model_json_schema()` and parse it with `PlannerResult.model_validate` — the agent
service re-validates the plan against the semantic profile either way.
"""

from src.core.exceptions import DomainError
from src.modules.apps.schemas import SemanticCatalog
from src.modules.planner.schemas import ConversationContext, PlannerResult


class ProviderDisabledError(DomainError):
    status_code = 503
    title = "Planner Provider Unavailable"


class _DisabledProvider:
    mode = "disabled"
    requirement = ""

    async def plan(
        self,
        prompt: str,
        request_id: str,
        catalog: SemanticCatalog,
        context: ConversationContext,
    ) -> PlannerResult:
        raise ProviderDisabledError(
            f"The '{self.mode}' planner is not enabled in this demo. {self.requirement}",
            "PROVIDER_DISABLED",
        )


class OllamaProvider(_DisabledProvider):
    mode = "ollama"
    requirement = "Needs an approved machine running Ollama with a small instruct model."


class OpenAICompatibleProvider(_DisabledProvider):
    mode = "openai_compatible"
    requirement = "Needs an approved endpoint and a server-side API key."


class NotebookHttpProvider(_DisabledProvider):
    mode = "notebook_http"
    requirement = "Kaggle/Colab are for offline batch evaluation only, not a live endpoint."
