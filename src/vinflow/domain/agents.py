"""Agent protocols and LLM client interface."""

from typing import Any, Optional, Protocol, Type, TypeVar
from pydantic import BaseModel

from vinflow.domain.case import CaseInput
from vinflow.domain.handoffs import CustomerHandoff, PaymentHandoff
from vinflow.domain.repository import RepositoryProtocol

T = TypeVar("T", bound=BaseModel)


class LLMClientProtocol(Protocol):
    """Protocol for LLM interactions with structured JSON parsing."""

    async def parse(
        self,
        agent_name: str,
        system_prompt: str,
        payload: dict,
        response_model: Type[T],
    ) -> T:
        ...


class CustomerAgentProtocol(Protocol):
    """Protocol for Customer Investigation Agent."""

    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: Optional[LLMClientProtocol] = None,
    ) -> CustomerHandoff:
        ...


class PaymentAgentProtocol(Protocol):
    """Protocol for Payment Reconciliation Agent."""

    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: Optional[LLMClientProtocol] = None,
    ) -> PaymentHandoff:
        ...
