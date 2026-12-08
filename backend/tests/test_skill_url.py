import pytest

from app.services.skill_url import SkillUrlError, validate_skill_url


def test_disabled_by_default(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "SKILL_URL_ALLOWED_DOMAINS", "")
    with pytest.raises(SkillUrlError):
        validate_skill_url("https://example.com/SKILL.md")


def test_valid(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "SKILL_URL_ALLOWED_DOMAINS", "example.com")
    assert validate_skill_url("https://example.com/path/SKILL.md")


@pytest.mark.parametrize("url", [
    "http://example.com/SKILL.md",          # not https
    "https://evil.com/SKILL.md",            # not allowlisted
    "https://example.com/README.md",        # wrong file
    "https://example.com/SKILL.md?x=1",     # query
    "https://example.com:8443/SKILL.md",    # non-443
])
def test_reject(monkeypatch, url):
    from app.config import settings
    monkeypatch.setattr(settings, "SKILL_URL_ALLOWED_DOMAINS", "example.com")
    with pytest.raises(SkillUrlError):
        validate_skill_url(url)
