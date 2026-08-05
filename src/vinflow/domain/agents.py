from typing import Any, Dict, Protocol, Type, TypeVar
from pydantic import BaseModel
from vinflow.domain.case import CaseInput
from vinflow.domain.handoffs import DeliveryHandoff, OrderProductHandoff
from vinflow.domain.repository import RepositoryProtocol

T = TypeVar("T", bound=BaseModel)


class LLMClientProtocol(Protocol):
    async def parse(
        self,
        agent_name: str,
        system_prompt: str,
        payload: Dict[str, Any],
        response_model: Type[T],
    ) -> T:
        ...


class OrderProductAgentProtocol(Protocol):
    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: LLMClientProtocol,
    ) -> OrderProductHandoff:
        ...


class DeliveryAgentProtocol(Protocol):
    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: LLMClientProtocol,
    ) -> DeliveryHandoff:
        ...
