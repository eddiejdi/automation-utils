"""Busca de secrets do Authentik vault via Secrets Agent.

Uso:
    from browser_utils import VaultSecrets

    vault = VaultSecrets()  # usa SECRETS_AGENT_API_KEY do ambiente

    email = vault.get("authentik/uber/email")
    password = vault.get("authentik/uber/password")

    # Ou com fallback para variável de ambiente
    api_key = vault.get_or_env("authentik/2captcha/api_key", "CAPTCHA2_API_KEY")
"""

from __future__ import annotations

import os
from typing import Any


class VaultSecrets:
    """Cliente para buscar secrets do Authentik vault."""

    DEFAULT_BASE_URL = "http://192.168.15.2:8088"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: int = 10,
    ) -> None:
        self.api_key = api_key or os.getenv("SECRETS_AGENT_API_KEY")
        self.base_url = (base_url or os.getenv("SECRETS_AGENT_URL") or self.DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self._session = None
        self._cache: dict[str, str] = {}

    def _get_session(self):
        if self._session is None:
            import httpx
            self._session = httpx.Client(timeout=self.timeout)
        return self._session

    def get(self, name: str, field: str = "password", use_cache: bool = True) -> str:
        """Busca um secret do vault.

        Args:
            name: Nome do secret (ex: "authentik/uber/email")
            field: Campo do secret (default: "password")
            use_cache: Se True, usa cache em memória

        Returns:
            Valor do secret ou string vazia se não encontrado
        """
        cache_key = f"{name}:{field}"
        if use_cache and cache_key in self._cache:
            return self._cache[cache_key]

        if not self.api_key:
            return ""

        try:
            session = self._get_session()
            resp = session.get(
                f"{self.base_url}/secrets/local/{name}",
                params={"field": field},
                headers={"X-API-Key": self.api_key},
            )
            if resp.status_code == 200:
                value = resp.json().get("value", "")
                self._cache[cache_key] = value
                return value
        except Exception:
            pass

        return ""

    def get_or_env(self, name: str, env_var: str, field: str = "password") -> str:
        """Busca secret do vault com fallback para variável de ambiente.

        Ordem: variável de ambiente > vault
        """
        env_value = os.getenv(env_var)
        if env_value:
            return env_value
        return self.get(name, field)

    def get_required(self, name: str, field: str = "password") -> str:
        """Busca secret e lança erro se não encontrado."""
        value = self.get(name, field)
        if not value:
            raise RuntimeError(f"Secret '{name}' não encontrado no vault")
        return value

    def store(self, name: str, value: str, field: str = "password", notes: str | None = None) -> bool:
        """Armazena um secret no vault.

        Args:
            name: Nome do secret
            value: Valor do secret
            field: Campo (default: "password")
            notes: Notas opcionais

        Returns:
            True se armazenado com sucesso
        """
        if not self.api_key:
            raise RuntimeError("SECRETS_AGENT_API_KEY não configurada")

        try:
            session = self._get_session()
            payload = {"name": name, "value": value, "field": field}
            if notes:
                payload["notes"] = notes

            resp = session.post(
                f"{self.base_url}/secrets",
                json=payload,
                headers={"X-API-Key": self.api_key},
            )
            if resp.status_code == 200:
                # Atualiza cache
                self._cache[f"{name}:{field}"] = value
                return True
        except Exception:
            pass

        return False

    def clear_cache(self) -> None:
        """Limpa o cache de secrets."""
        self._cache.clear()

    def close(self) -> None:
        if self._session:
            self._session.close()
            self._session = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
