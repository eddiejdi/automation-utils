"""Login via botão "Continuar com Google" com suporte a popup OAuth.

Uso:
    from browser_utils import GoogleOAuthLogin

    oauth = GoogleOAuthLogin(email="user@gmail.com", password="senha_google")
    success = oauth.login(page, google_button_selector='button:has-text("Continuar com o Google")')

    if success:
        print("Login Google concluído!")
"""

from __future__ import annotations

import time
from typing import Any, Callable


class GoogleOAuthLogin:
    """Automatiza login via botão do Google em qualquer site.

    Lida com:
    - Detecção de popup OAuth do Google
    - Preenchimento de email/senha no popup
    - Seleção de conta (se múltiplas contas)
    - Aguardo de redirecionamento de volta ao site original
    """

    def __init__(
        self,
        email: str,
        password: str | None = None,
        timeout_ms: int = 120_000,
        headless: bool = False,
    ) -> None:
        self.email = email
        self.password = password
        self.timeout_ms = timeout_ms
        self.headless = headless
        self._log_prefix = "[google-oauth]"

    def _log(self, msg: str) -> None:
        print(f"{self._log_prefix} {msg}", flush=True)

    def login(
        self,
        page: Any,
        google_button_selector: str | None = None,
        success_url_patterns: list[str] | None = None,
        on_success: Callable[[Any], bool] | None = None,
    ) -> bool:
        """Executa login via botão do Google.

        Args:
            page: Página Playwright onde está o botão do Google
            google_button_selector: Seletor CSS do botão (default: detecta automaticamente)
            success_url_patterns: Lista de padrões de URL que indicam sucesso (ex: ["dashboard", "home"])
            on_success: Callback customizado para verificar sucesso (recebe page, retorna bool)

        Returns:
            True se login bem-sucedido, False caso contrário
        """
        if success_url_patterns is None:
            success_url_patterns = ["dashboard", "home", "profile", "account"]

        # Seletor padrão para botão do Google (múltiplos idiomas e variações)
        if google_button_selector is None:
            google_button_selector = (
                'button:has-text("Continuar com o Google"), '
                'button:has-text("Continue with Google"), '
                'button:has-text("Sign in with Google"), '
                'button:has-text("Entrar com Google"), '
                '[data-testid="google-login"], '
                '[data-provider="google"], '
                'button:has(img[alt*="Google"]), '
                'button:has(svg[data-icon="google"]), '
                'a:has-text("Google")'
            )

        try:
            # Aguarda e clica no botão do Google
            google_btn = page.wait_for_selector(google_button_selector, timeout=15_000)
            if not google_btn:
                self._log("Botão do Google não encontrado")
                return False

            self._log("Clicando no botão do Google...")

            # Prepara para capturar popup OAuth
            context = page.context
            google_popup = None

            def handle_popup(popup_page):
                nonlocal google_popup
                if "accounts.google.com" in popup_page.url or "google.com" in popup_page.url:
                    google_popup = popup_page
                    self._log(f"Popup OAuth detectado: {popup_page.url[:60]}...")

            context.on("page", handle_popup)
            google_btn.click()

            # Aguarda popup abrir (até 90 segundos - Google pode demorar)
            for i in range(45):
                # Verifica variável capturada pelo handler
                if google_popup:
                    break
                # Verifica também as páginas do contexto (mais confiável)
                for ctx_page in context.pages:
                    if "accounts.google.com" in ctx_page.url:
                        google_popup = ctx_page
                        self._log(f"Popup encontrado via context.pages: {ctx_page.url[:50]}...")
                        break
                if google_popup:
                    break
                time.sleep(2)

            if not google_popup:
                # Pode ter redirecionado na mesma página em vez de popup
                if "accounts.google.com" in page.url:
                    google_popup = page
                else:
                    self._log("Popup do Google não abriu após 90s")
                    try:
                        page.screenshot(path="/tmp/google_popup_timeout.png")
                    except Exception:
                        pass
                    return False

            # Executa login no popup do Google
            self._complete_google_login(google_popup)

            # Aguarda popup fechar ou redirecionar de volta
            start = time.time()
            while (time.time() - start) * 1000 < self.timeout_ms:
                try:
                    if google_popup != page and google_popup.is_closed():
                        self._log("Popup fechado")
                        break

                    # Verifica sucesso na página principal
                    if self._check_success(page, success_url_patterns, on_success):
                        self._log("Login bem-sucedido!")
                        return True

                    time.sleep(2)
                except Exception:
                    break

            # Verificação final
            return self._check_success(page, success_url_patterns, on_success)

        except Exception as exc:
            self._log(f"Erro no login Google: {exc}")
            return False

    def _complete_google_login(self, popup: Any) -> None:
        """Preenche email e senha no popup do Google OAuth."""
        try:
            # Etapa 1: Email
            email_selectors = [
                'input[type="email"]',
                'input[name="identifier"]',
                '#identifierId',
                'input[autocomplete="username"]',
            ]

            email_filled = False
            for sel in email_selectors:
                try:
                    email_input = popup.wait_for_selector(sel, timeout=10_000)
                    if email_input and email_input.is_visible():
                        self._log("Preenchendo email no Google...")
                        email_input.fill(self.email)
                        email_filled = True
                        break
                except Exception:
                    continue

            if email_filled:
                # Clica em "Próxima" / "Next"
                next_btn_selectors = [
                    'button:has-text("Próxima")',
                    'button:has-text("Next")',
                    '#identifierNext',
                    'button[type="submit"]',
                ]
                for sel in next_btn_selectors:
                    try:
                        next_btn = popup.query_selector(sel)
                        if next_btn and next_btn.is_visible():
                            next_btn.click()
                            break
                    except Exception:
                        continue

                popup.wait_for_timeout(3000)

            # Etapa 2: Senha (se fornecida)
            if self.password:
                password_selectors = [
                    'input[type="password"]',
                    'input[name="password"]',
                    '#password input',
                    'input[autocomplete="current-password"]',
                ]

                for sel in password_selectors:
                    try:
                        pass_input = popup.wait_for_selector(sel, timeout=15_000)
                        if pass_input and pass_input.is_visible():
                            self._log("Preenchendo senha no Google...")
                            pass_input.fill(self.password)

                            # Clica em "Próxima" / "Next"
                            for next_sel in ['#passwordNext', 'button:has-text("Próxima")', 'button:has-text("Next")', 'button[type="submit"]']:
                                try:
                                    next_btn = popup.query_selector(next_sel)
                                    if next_btn and next_btn.is_visible():
                                        next_btn.click()
                                        break
                                except Exception:
                                    continue
                            break
                    except Exception:
                        continue

            # Etapa 3: Seleção de conta (se aparecer lista de contas)
            popup.wait_for_timeout(2000)
            account_selector = popup.query_selector(
                f'[data-email="{self.email}"], [data-identifier="{self.email}"]'
            )
            if account_selector:
                self._log(f"Selecionando conta {self.email}...")
                account_selector.click()
                popup.wait_for_timeout(2000)

            # Etapa 4: Autorização de permissões (se aparecer)
            allow_selectors = [
                'button:has-text("Permitir")',
                'button:has-text("Allow")',
                'button:has-text("Continuar")',
                'button:has-text("Continue")',
                '#submit_approve_access',
            ]
            for sel in allow_selectors:
                try:
                    allow_btn = popup.query_selector(sel)
                    if allow_btn and allow_btn.is_visible():
                        self._log("Autorizando permissões...")
                        allow_btn.click()
                        break
                except Exception:
                    continue

        except Exception as exc:
            self._log(f"Erro ao completar login Google: {exc}")

    def _check_success(
        self,
        page: Any,
        success_url_patterns: list[str],
        on_success: Callable[[Any], bool] | None,
    ) -> bool:
        """Verifica se o login foi bem-sucedido."""
        try:
            # Callback customizado tem prioridade
            if on_success:
                return on_success(page)

            # Verifica padrões de URL
            current_url = page.url.lower()
            for pattern in success_url_patterns:
                if pattern.lower() in current_url:
                    return True

            # Verifica se não está mais na página de login
            if "accounts.google.com" in current_url or "auth." in current_url or "login" in current_url:
                return False

            return False
        except Exception:
            return False
