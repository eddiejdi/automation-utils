# Browser Automation Utils

Utilitários reutilizáveis para automação de browser com Playwright.

## Módulos

| Módulo | Descrição |
|--------|-----------|
| `GoogleOAuthLogin` | Login via botão "Continuar com Google" com popup handling |
| `CaptchaSolver` | Resolução de captchas via 2captcha (reCAPTCHA, hCaptcha, Turnstile) |
| `CloudflareChallenge` | Detecção e resolução de Cloudflare challenge |
| `VaultSecrets` | Busca de secrets do Authentik vault via Secrets Agent |

## Instalação

```bash
pip install browser-automation-utils
# ou direto do GitHub
pip install git+https://github.com/eddiejdi/browser-automation-utils.git
```

### Dependências

```bash
pip install playwright httpx
playwright install chromium
```

## Uso Rápido

### Login via Google OAuth

```python
from playwright.sync_api import sync_playwright
from browser_utils import GoogleOAuthLogin

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()

    # Navega para o site com login Google
    page.goto("https://example.com/login")

    # Executa login
    oauth = GoogleOAuthLogin(
        email="user@gmail.com",
        password="senha_google"  # opcional se já logado
    )

    success = oauth.login(
        page,
        success_url_patterns=["dashboard", "home"]
    )

    if success:
        print("Login concluído!")
```

### Resolução de Captcha

```python
from browser_utils import CaptchaSolver

solver = CaptchaSolver(api_key="sua_chave_2captcha")

# Detecta e resolve automaticamente
solution = solver.detect_and_solve(page)

if solution and solution.success:
    print("Captcha resolvido!")

# Ou resolve manualmente
code = solver.client.solve_recaptcha_v2(
    sitekey="6Le...",
    page_url=page.url
)
```

### Cloudflare Challenge

```python
from browser_utils import CloudflareChallenge, CaptchaSolver

cf = CloudflareChallenge()
solver = CaptchaSolver()

# Verifica e resolve se presente
if cf.handle_if_present(page, captcha_solver=solver):
    print("Página pronta!")
```

### Vault Secrets (Authentik)

```python
from browser_utils import VaultSecrets

vault = VaultSecrets()  # usa SECRETS_AGENT_API_KEY do ambiente

# Busca secrets
email = vault.get("authentik/uber/email")
password = vault.get("authentik/uber/password")

# Com fallback para variável de ambiente
api_key = vault.get_or_env("authentik/2captcha/api_key", "CAPTCHA2_API_KEY")

# Armazena novo secret
vault.store("authentik/meu_app/token", "valor_secreto", notes="Token do app")
```

## Exemplo Completo: Login Uber com Google

```python
from playwright.sync_api import sync_playwright
from browser_utils import GoogleOAuthLogin, CaptchaSolver, CloudflareChallenge, VaultSecrets

# Carrega credenciais do vault
vault = VaultSecrets()
email = vault.get("authentik/uber/email")
google_password = vault.get("authentik/google/password")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context(locale="pt-BR")
    page = context.new_page()

    # Vai para login
    page.goto("https://auth.uber.com/v2/?next_url=https://drivers.uber.com/login")
    page.wait_for_timeout(5000)

    # Resolve Cloudflare se presente
    cf = CloudflareChallenge()
    solver = CaptchaSolver(api_key=vault.get("authentik/2captcha/api_key"))
    cf.handle_if_present(page, captcha_solver=solver)

    # Preenche email na Uber
    page.fill('input[type="email"]', email)
    page.click('button:has-text("Continuar")')
    page.wait_for_timeout(3000)

    # Login via Google
    oauth = GoogleOAuthLogin(email=email, password=google_password)
    if oauth.login(page, success_url_patterns=["drivers.uber.com"]):
        print("Login concluído!")
        # Agora pode navegar para earnings, etc.
```

## Variáveis de Ambiente

| Variável | Descrição |
|----------|-----------|
| `SECRETS_AGENT_API_KEY` | Chave da API do Secrets Agent |
| `SECRETS_AGENT_URL` | URL do Secrets Agent (default: http://192.168.15.2:8088) |
| `CAPTCHA2_API_KEY` | Chave da API 2captcha (fallback se não usar vault) |

## Estrutura do Projeto

```
browser-automation-utils/
├── src/
│   └── browser_utils/
│       ├── __init__.py
│       ├── google_oauth.py      # Login Google OAuth
│       ├── captcha_solver.py    # 2captcha integration
│       ├── cloudflare.py        # Cloudflare challenge
│       └── vault_secrets.py     # Authentik vault
├── examples/
│   └── uber_login.py            # Exemplo completo
├── pyproject.toml
├── requirements.txt
└── README.md
```

## Licença

MIT
