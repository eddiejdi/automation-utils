#!/usr/bin/env python3
"""Exemplo: Login no portal do motorista Uber via Google OAuth.

Pré-requisitos:
    pip install playwright httpx
    playwright install chromium

Variáveis de ambiente:
    SECRETS_AGENT_API_KEY - chave do Secrets Agent (para buscar credenciais no vault)

Uso:
    python examples/uber_login.py
"""

import sys
from pathlib import Path

# Adiciona src ao path para desenvolvimento local
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from playwright.sync_api import sync_playwright
from browser_utils import GoogleOAuthLogin, CaptchaSolver, CloudflareChallenge, VaultSecrets


def main():
    # Carrega credenciais do vault
    vault = VaultSecrets()
    email = vault.get("authentik/uber/email")
    google_password = vault.get("authentik/google/password")
    captcha_key = vault.get("authentik/2captcha/api_key")

    if not email:
        print("Erro: authentik/uber/email não encontrado no vault")
        print("Configure com: vault.store('authentik/uber/email', 'seu@email.com')")
        return 1

    print(f"Email carregado: {email[:5]}...")

    with sync_playwright() as p:
        # Modo visível para Cloudflare resolver automaticamente
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
        )
        page = context.new_page()

        try:
            # Vai para login da Uber
            print("Navegando para auth.uber.com...")
            page.goto(
                "https://auth.uber.com/v2/?next_url=https%3A%2F%2Fdrivers.uber.com%2Flogin",
                wait_until="domcontentloaded",
                timeout=60_000,
            )
            page.wait_for_timeout(5000)

            # Resolve Cloudflare se presente
            cf = CloudflareChallenge()
            solver = CaptchaSolver(api_key=captcha_key) if captcha_key else None
            if cf.is_challenge(page):
                print("Cloudflare detectado, resolvendo...")
                cf.wait_and_solve(page, captcha_solver=solver)

            # Preenche email na Uber
            print("Preenchendo email...")
            email_sel = 'input[type="email"], input[name="email"], input[autocomplete="email"]'
            page.wait_for_selector(email_sel, timeout=30_000)
            page.fill(email_sel, email)
            page.click('button:has-text("Continuar"), button[type="submit"]')
            page.wait_for_timeout(3000)

            # Login via Google
            print("Iniciando login via Google...")
            oauth = GoogleOAuthLogin(email=email, password=google_password)

            if oauth.login(page, success_url_patterns=["drivers.uber.com"]):
                print("✅ Login concluído!")
                print(f"URL: {page.url}")

                # Navega para earnings
                page.goto("https://drivers.uber.com/earnings/activities", wait_until="domcontentloaded")
                page.wait_for_timeout(5000)
                print(f"Página de earnings: {page.url}")

                # Mantém aberto para inspeção
                input("Pressione Enter para fechar...")
            else:
                print("❌ Login não completou")
                page.screenshot(path="/tmp/uber_login_failed.png")
                print("Screenshot salvo em /tmp/uber_login_failed.png")

        finally:
            browser.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
