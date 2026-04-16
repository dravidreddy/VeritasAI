"""
Tenant isolation repository and dependencies.
Guarantees all MongoDB queries are scoped to the active tenant (company_id).
"""
from typing import TypeVar, Generic, Type, Any, Optional
from fastapi import Depends
from beanie import Document, PydanticObjectId
from app.models.admin import AdminUser
from app.api.v1.admin_auth import get_current_admin

T = TypeVar("T", bound=Document)

class TenantRepository(Generic[T]):
    """
    Wraps a Beanie Document class to automatically inject multi-tenant 
    `company_id` filters into all queries. Prevents cross-company data leaks.
    """
    def __init__(self, model_class: Type[T], company_id: PydanticObjectId):
        self.model_class = model_class
        self.company_id = company_id
        
    def _enforce_tenant(self, query: dict) -> dict:
        """Inject company_id into any query dict."""
        query["company_id"] = self.company_id
        return query
        
    async def find_one(self, query: dict) -> Optional[T]:
        """Find one document scoped to tenant."""
        return await self.model_class.find_one(self._enforce_tenant(query))
        
    def find(self, query: dict = None) -> Any:
        """Find multiple documents scoped to tenant."""
        q = query or {}
        return self.model_class.find(self._enforce_tenant(q))
        
    async def get(self, document_id: PydanticObjectId) -> Optional[T]:
        """Get document by ID, structurally scoped to tenant."""
        return await self.model_class.find_one(self._enforce_tenant({"_id": document_id}))
    
    async def count(self, query: dict = None) -> int:
        """Count documents scoped to tenant."""
        q = query or {}
        return await self.model_class.find(self._enforce_tenant(q)).count()

def get_tenant_id(admin: AdminUser = Depends(get_current_admin)) -> PydanticObjectId:
    """Dependency that extracts the raw company_id for manual query building."""
    return admin.company_id
