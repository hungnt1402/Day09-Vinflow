"""Case input domain models."""

from pydantic import BaseModel, ConfigDict


class CustomerRequest(BaseModel):
    """Customer request details."""
    model_config = ConfigDict(extra="forbid")

    language: str
    message: str
    claimed_order_id: str


class InvestigationScope(BaseModel):
    """Scope settings for investigation."""
    model_config = ConfigDict(extra="forbid")

    include_customer_history: bool = True
    include_product_context: bool = True


class CaseInput(BaseModel):
    """Input structure for a single dispute case."""
    model_config = ConfigDict(extra="forbid")

    case_id: str
    customer_request: CustomerRequest
    investigation_scope: InvestigationScope
    policy_version: str = "EC_POLICY_V2"
