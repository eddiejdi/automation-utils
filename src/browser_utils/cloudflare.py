"""Detecção e resolução de Cloudflare challenge.

Uso:
    from browser_utils import CloudflareChallenge

    cf = CloudflareChallenge()

    # Verifica se está em challenge
    if cf.is_challenge(page):
        # Aguarda resolução automática ou via captcha solver
        if cf.wait_and_solve(page, captcha_solver=solver):
            print("Cloudflare resolvido!")
"""

from __future__ import annotations

import time
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from .captcha_solver import CaptchaSolver


class CloudflareChallenge:
    """Detector e resolvedor de Cloudflare challenge ('Just a moment...')."""

    def __init__(self, timeout_ms: int = 120_000, check_interval: float = 3.0) -> None:
        self.timeout_ms = timeout_ms
        self.check_interval = check_interval
        self._log_prefix = "[cloudflare]"

    def _log(self, msg: str) -> None:
        print(f"{self._log_prefix} {msg}", flush=True)

    def is_challenge(self, page: Any) -> bool:
        """Detecta se a página está no challenge do Cloudflare.

        Verifica:
        - Título contém 'Just a moment' ou 'moment'
        - URL contém token de challenge (__cf_chl)
        - Elementos típicos do Cloudflare presentes
        """
        try:
            # Verifica título
            title = (page.title() or "").lower()
            if "moment" in title or "just a moment" in title or "um momento" in title:
                return True

            # Verifica URL com token de challenge
            if "__cf_chl" in page.url:
                return True

            # Verifica elementos típicos do Cloudflare
            cf_selectors = [
                "#challenge-form",
                "#cf-challenge",
                ".cf-browser-verification",
                "#cf-wrapper",
                '[data-translate="checking_browser"]',
            ]
            for sel in cf_selectors:
                if page.query_selector(sel):
                    return True

            # Verifica conteúdo da página
            content = page.content().lower()
            if "cloudflare" in content and ("checking" in content or "verify" in content):
                return True

        except Exception:
            pass

        return False

    def wait_and_solve(
        self,
        page: Any,
        captcha_solver: "CaptchaSolver | None" = None,
        timeout_ms: int | None = None,
    ) -> bool:
        """Aguarda o challenge ser resolvido.

        O Cloudflare Turnstile pode resolver automaticamente se o browser
        passar na verificação JavaScript. Em modo headless, geralmente
        precisa de captcha solver ou modo visível.

        Args:
            page: Página Playwright
            captcha_solver: CaptchaSolver opcional para resolver Turnstile
            timeout_ms: Timeout em ms (default: self.timeout_ms)

        Returns:
            True se challenge resolvido, False se timeout
        """
        if timeout_ms is None:
            timeout_ms = self.timeout_ms

        self._log("Challenge detectado, aguardando resolução...")

        start = time.time()
        captcha_attempted = False

        while (time.time() - start) * 1000 < timeout_ms:
            # Verifica se saiu do challenge
            if not self.is_challenge(page):
                self._log("Challenge resolvido!")
                page.wait_for_timeout(2000)  # aguarda página carregar
                return True

            # Tenta resolver via captcha solver (apenas uma vez por challenge)
            if captcha_solver and not captcha_attempted:
                try:
                    solution = captcha_solver.detect_and_solve(page)
                    if solution and solution.success:
                        self._log("Captcha solver aplicado")
                        page.wait_for_timeout(3000)
                        if not self.is_challenge(page):
                            return True
                    captcha_attempted = True
                except Exception as exc:
                    self._log(f"Captcha solver falhou: {exc}")
                    captcha_attempted = True

            time.sleep(self.check_interval)

        self._log("Timeout aguardando challenge")
        return False

    def handle_if_present(
        self,
        page: Any,
        captcha_solver: "CaptchaSolver | None" = None,
    ) -> bool:
        """Verifica e resolve challenge se presente.

        Returns:
            True se não há challenge ou se foi resolvido
            False se há challenge e não foi resolvido
        """
        if not self.is_challenge(page):
            return True
        return self.wait_and_solve(page, captcha_solver)
