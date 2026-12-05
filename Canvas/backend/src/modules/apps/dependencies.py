from src.modules.apps.repository import MemberRepository
from src.modules.apps.service import AppRegistryService


def get_registry() -> AppRegistryService:
    return AppRegistryService(MemberRepository())
