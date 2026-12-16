"""Resolução de captchas via 2captcha API.

Suporta:
- reCAPTCHA v2/v3
- hCaptcha
- Cloudflare Turnstile
- Image captchas

Uso:
    from browser_utils import CaptchaSolver

    solver = CaptchaSolver(api_key="sua_chave_2captcha")

    # Detecta e resolve automaticamente
    if solver.detect_and_solve(page):
        print("Captcha resolvido!")

    # Ou resolve manualmente
    solution = solver.solve_recaptcha_v2(sitekey="...", page_url="...")
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class CaptchaSolution:
    """Resultado de uma tentativa de resolução de captcha."""
    success: bool
    code: str | None = None
    error: str | None = None


class TwoCaptchaClient:
    """Cliente HTTP para a API 2captcha."""

    BASE_URL = "https://2captcha.com"

    def __init__(self, api_key: str, timeout: int = 120) -> None:
        self.api_key = api_key
        self.timeout = timeout
        self._session = None

    def _get_session(self):
        if self._session is None:
            import httpx
            self._session = httpx.Client(timeout=30)
        return self._session

    def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        session = self._get_session()
        url = f"{self.BASE_URL}/{endpoint}"
        params = kwargs.get("params", {})
        params["key"] = self.api_key
        params["json"] = 1
        kwargs["params"] = params

        resp = session.request(method, url, **kwargs)
        data = resp.json()

        if data.get("status") == 0:
            raise RuntimeError(f"2captcha error: {data.get('error_text', data)}")

        return data

    def _submit_and_wait(self, params: dict) -> str:
        """Submete captcha e aguarda solução."""
        # Submete
        result = self._request("POST", "in.php", data=params)
        captcha_id = result.get("request")
        if not captcha_id:
            raise RuntimeError(f"Falha ao submeter captcha: {result}")

        # Aguarda solução (polling)
        start = time.time()
        while time.time() - start < self.timeout:
            time.sleep(5)
            check = self._request("GET", "res.php", params={"action": "get", "id": captcha_id})
            if check.get("status") == 1:
                return check.get("request", "")
            if "CAPCHA_NOT_READY" not in str(check):
                raise RuntimeError(f"Erro ao obter solução: {check}")

        raise TimeoutError("Timeout aguardando solução do captcha")

    def solve_recaptcha_v2(self, sitekey: str, page_url: str) -> str:
        """Resolve reCAPTCHA v2."""
        return self._submit_and_wait({
            "method": "userrecaptcha",
            "googlekey": sitekey,
            "pageurl": page_url,
        })

    def solve_recaptcha_v3(self, sitekey: str, page_url: str, action: str = "verify", min_score: float = 0.3) -> str:
        """Resolve reCAPTCHA v3."""
        return self._submit_and_wait({
            "method": "userrecaptcha",
            "version": "v3",
            "googlekey": sitekey,
            "pageurl": page_url,
            "action": action,
            "min_score": min_score,
        })

    def solve_hcaptcha(self, sitekey: str, page_url: str) -> str:
        """Resolve hCaptcha."""
        return self._submit_and_wait({
            "method": "hcaptcha",
            "sitekey": sitekey,
            "pageurl": page_url,
        })

    def solve_turnstile(self, sitekey: str, page_url: str) -> str:
        """Resolve Cloudflare Turnstile."""
        return self._submit_and_wait({
            "method": "turnstile",
            "sitekey": sitekey,
            "pageurl": page_url,
        })

    def solve_image(self, image_base64: str) -> str:
        """Resolve captcha de imagem (texto)."""
        return self._submit_and_wait({
            "method": "base64",
            "body": image_base64,
        })

    def get_balance(self) -> float:
        """Retorna saldo da conta 2captcha."""
        result = self._request("GET", "res.php", params={"action": "getbalance"})
        return float(result.get("request", 0))

    def close(self) -> None:
        if self._session:
            self._session.close()
            self._session = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


# Seletores para detecção de captchas
CAPTCHA_SELECTORS = {
    "recaptcha": [
        'iframe[src*="recaptcha"]',
        'div.g-recaptcha[data-sitekey]',
        '[data-sitekey]',
    ],
    "hcaptcha": [
        'iframe[src*="hcaptcha"]',
        'div.h-captcha[data-sitekey]',
    ],
    "turnstile": [
        'iframe[src*="challenges.cloudflare.com"]',
        'div.cf-turnstile[data-sitekey]',
    ],
}


class CaptchaSolver:
    """Detector e resolvedor automático de captchas em páginas Playwright."""

    def __init__(
        self,
        api_key: str | None = None,
        auto_solve: bool = True,
    ) -> None:
        self.api_key = api_key or os.getenv("CAPTCHA2_API_KEY") or os.getenv("TWOCAPTCHA_API_KEY")
        self.auto_solve = auto_solve
        self._client: TwoCaptchaClient | None = None

    @property
    def client(self) -> TwoCaptchaClient:
        if self._client is None:
            if not self.api_key:
                raise RuntimeError(
                    "Chave 2captcha não configurada. "
                    "Defina CAPTCHA2_API_KEY ou passe api_key no construtor."
                )
            self._client = TwoCaptchaClient(self.api_key)
        return self._client

    def detect(self, page: Any) -> tuple[str, str] | None:
        """Detecta tipo de captcha na página.

        Returns:
            Tupla (tipo, sitekey) ou None se não detectado
        """
        for captcha_type, selectors in CAPTCHA_SELECTORS.items():
            for selector in selectors:
                try:
                    element = page.query_selector(selector)
                    if element:
                        sitekey = element.get_attribute("data-sitekey")
                        if sitekey:
                            return (captcha_type, sitekey)
                        # Tenta extrair do src do iframe
                        src = element.get_attribute("src") or ""
                        match = re.search(r"[?&]k=([^&]+)", src)
                        if match:
                            return (captcha_type, match.group(1))
                        match = re.search(r"[?&]sitekey=([^&]+)", src)
                        if match:
                            return (captcha_type, match.group(1))
                except Exception:
                    continue
        return None

    def solve(self, captcha_type: str, sitekey: str, page_url: str) -> CaptchaSolution:
        """Resolve um captcha específico."""
        try:
            if captcha_type == "recaptcha":
                code = self.client.solve_recaptcha_v2(sitekey, page_url)
            elif captcha_type == "hcaptcha":
                code = self.client.solve_hcaptcha(sitekey, page_url)
            elif captcha_type == "turnstile":
                code = self.client.solve_turnstile(sitekey, page_url)
            else:
                return CaptchaSolution(success=False, error=f"Tipo não suportado: {captcha_type}")

            return CaptchaSolution(success=True, code=code)
        except Exception as exc:
            return CaptchaSolution(success=False, error=str(exc))

    def inject(self, page: Any, captcha_type: str, token: str) -> None:
        """Injeta token de solução na página."""
        if captcha_type == "recaptcha":
            page.evaluate(f"""
                document.getElementById('g-recaptcha-response').innerHTML = '{token}';
                if (typeof ___grecaptcha_cfg !== 'undefined') {{
                    Object.values(___grecaptcha_cfg.clients).forEach(client => {{
                        if (client.callback) client.callback('{token}');
                    }});
                }}
            """)
        elif captcha_type == "hcaptcha":
            page.evaluate(f"""
                document.querySelector('[name="h-captcha-response"]').innerHTML = '{token}';
                if (typeof hcaptcha !== 'undefined') {{
                    hcaptcha.execute();
                }}
            """)
        elif captcha_type == "turnstile":
            page.evaluate(f"""
                const input = document.querySelector('input[name="cf-turnstile-response"]');
                if (input) input.value = '{token}';
                if (window.turnstile) {{
                    window.turnstile.getResponse = () => '{token}';
                }}
            """)

    def detect_and_solve(self, page: Any, inject: bool = True) -> CaptchaSolution | None:
        """Detecta e resolve captcha automaticamente.

        Args:
            page: Página Playwright
            inject: Se True, injeta o token na página após resolver

        Returns:
            CaptchaSolution ou None se nenhum captcha detectado
        """
        detected = self.detect(page)
        if not detected:
            return None

        captcha_type, sitekey = detected
        print(f"[captcha] Detectado {captcha_type}, resolvendo...", flush=True)

        solution = self.solve(captcha_type, sitekey, page.url)

        if solution.success and inject and solution.code:
            self.inject(page, captcha_type, solution.code)
            print(f"[captcha] Resolvido e injetado!", flush=True)
        elif not solution.success:
            print(f"[captcha] Falha: {solution.error}", flush=True)

        return solution

    def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None
