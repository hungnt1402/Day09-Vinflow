from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class CustomerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: str = "vi"
    message: str
    claimed_order_id: str


class InvestigationScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_customer_history: bool = True
    include_product_context: bool = True


class CaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    customer_request: CustomerRequest
    investigation_scope: InvestigationScope
    policy_version: str = Field(default="EC_POLICY_V2")
