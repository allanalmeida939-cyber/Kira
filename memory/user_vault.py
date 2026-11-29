"""Adaptador do cofre isolado de informações do usuário."""

from services.sensitive_vault import DEFAULT_DB_PATH, get_sensitive_vault, get_sensitive_vault_status

__all__ = ["DEFAULT_DB_PATH", "get_sensitive_vault", "get_sensitive_vault_status"]
