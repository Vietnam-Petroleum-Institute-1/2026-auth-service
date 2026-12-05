import time

from src.core.exceptions import UnprocessableError
from src.models.access import IdentityModel
from src.modules.directory.repository import DirectoryRepository
from src.modules.directory.schemas import DirectoryAccount, ImportResult

# A near-empty export usually means the HRM query failed, not that everyone left.
MIN_ACTIVE_ACCOUNTS = 1


class DirectoryService:
    def __init__(self, repository: DirectoryRepository) -> None:
        self._repository = repository

    async def import_accounts(self, accounts: list[DirectoryAccount]) -> ImportResult:
        """Mirror the HRM snapshot: add or refresh accounts, disable those it no longer lists."""
        active = sum(account.active for account in accounts)
        if active < MIN_ACTIVE_ACCOUNTS:
            raise UnprocessableError("The HRM export has no active account.", "EMPTY_DIRECTORY")
        now = time.time()
        by_id = {str(account.object_id): account for account in accounts}
        existing = await self._repository.identities(list(by_id))
        added = updated = 0
        for user_id, account in by_id.items():
            identity = existing.get(user_id)
            if identity is None:
                identity = IdentityModel(id=user_id)
                self._repository.add(identity)
                added += 1
            else:
                updated += 1
            identity.display_name = account.display_name or account.email or "Microsoft user"
            identity.email = account.email
            identity.enabled = account.active
            identity.source = "hrm"
            identity.synced_at = now
        removed = 0
        for identity in await self._repository.enabled_directory_identities():
            if identity.id not in by_id:
                identity.enabled = False
                identity.synced_at = now
                removed += 1
        await self._repository.commit()
        return ImportResult(added=added, updated=updated, removed=removed, active=active)
