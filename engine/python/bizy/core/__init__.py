from .config import BizyConfig, load_config
from .gemini import GeminiClient
from .openrouter import APIError, BudgetExceeded, OpenRouter


def create_client(cfg: BizyConfig) -> GeminiClient | OpenRouter:
    """Create the configured AI client (defaults to direct Google Gemini API)."""
    provider = (cfg.provider or "auto").lower()
    if provider == "openrouter":
        return OpenRouter(cfg.openrouter_api_key, cfg.max_cost)
    if provider == "gemini" or (provider == "auto" and cfg.google_api_key):
        return GeminiClient(cfg.google_api_key, cfg.max_cost)
    if cfg.openrouter_api_key:
        return OpenRouter(cfg.openrouter_api_key, cfg.max_cost)
    raise RuntimeError("Missing API key: set GOOGLE_API_KEY (recommended) or OPENROUTER_API_KEY in .env")


__all__ = [
    "APIError",
    "BizyConfig",
    "BudgetExceeded",
    "GeminiClient",
    "OpenRouter",
    "create_client",
    "load_config",
]
