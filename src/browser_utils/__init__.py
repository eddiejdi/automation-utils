"""Browser Automation Utils - Utilitários reutilizáveis para automação de browser.

Módulos:
    - google_oauth: Login via botão "Continuar com Google" com popup handling
    - captcha_solver: Resolução de captchas via 2captcha (reCAPTCHA, hCaptcha, Turnstile)
    - cloudflare: Detecção e resolução de Cloudflare challenge
    - vault_secrets: Busca de secrets do Authentik vault via Secrets Agent
"""

from .google_oauth import GoogleOAuthLogin
from .captcha_solver import CaptchaSolver, TwoCaptchaClient
from .cloudflare import CloudflareChallenge
from .vault_secrets import VaultSecrets

__version__ = "0.1.0"
__all__ = [
    "GoogleOAuthLogin",
    "CaptchaSolver",
    "TwoCaptchaClient",
    "CloudflareChallenge",
    "VaultSecrets",
]
