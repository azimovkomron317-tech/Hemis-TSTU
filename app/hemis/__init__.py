from app.config import Settings, get_settings
from app.hemis.base import HemisSource


def get_source(settings: Settings | None = None) -> HemisSource:
    """HEMIS_MODE ga qarab mock yoki haqiqiy API manbasini qaytaradi."""
    settings = settings or get_settings()
    if settings.hemis_mode == "api":
        from app.hemis.client import HemisApiSource

        return HemisApiSource(settings)
    from app.hemis.mock import MockHemisSource

    return MockHemisSource()
