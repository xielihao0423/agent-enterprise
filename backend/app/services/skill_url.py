"""Download a third-party SKILL.md from an allow-listed HTTPS host."""
from __future__ import annotations

from urllib.parse import urlparse

import httpx

from app.config import settings


class SkillUrlError(Exception):
    pass


def _allowed_domains() -> set[str]:
    return {d.strip() for d in settings.SKILL_URL_ALLOWED_DOMAINS.split(",") if d.strip()}


def validate_skill_url(url: str) -> str:
    allowed = _allowed_domains()
    if not allowed:
        raise SkillUrlError("URL 安装未启用（未配置白名单域名）")
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise SkillUrlError("只允许 https")
    if parsed.port not in (None, 443):
        raise SkillUrlError("只允许 443 端口")
    if parsed.username or parsed.password:
        raise SkillUrlError("URL 不允许包含用户名/密码")
    if parsed.query or parsed.fragment:
        raise SkillUrlError("URL 不允许包含 query/fragment")
    if parsed.hostname not in allowed:
        raise SkillUrlError("域名不在白名单")
    if parsed.path.rsplit("/", 1)[-1] != "SKILL.md":
        raise SkillUrlError("路径必须以 SKILL.md 结尾")
    return url


def fetch_skill_md(url: str) -> dict:
    validate_skill_url(url)
    with httpx.Client(timeout=settings.SKILL_URL_TIMEOUT_SECONDS, follow_redirects=False) as client:
        resp = client.get(url)
        if resp.status_code >= 400:
            raise SkillUrlError(f"下载失败：HTTP {resp.status_code}")
        if len(resp.content) > settings.SKILL_URL_MAX_BYTES:
            raise SkillUrlError("文件过大")
        text = resp.content.decode("utf-8")
    if "\x00" in text:
        raise SkillUrlError("内容含非法字符")
    from app.services.external_skills import _parse_frontmatter
    meta = _parse_frontmatter(text)
    if not meta.get("name") or not meta.get("description"):
        raise SkillUrlError("frontmatter 缺少 name/description")
    body = text.split("\n---", 1)[-1].strip()
    if not body:
        raise SkillUrlError("正文为空")
    for bad in ("scripts", "script", "entrypoint", "executable", "exec", "command"):
        if bad in meta:
            raise SkillUrlError("frontmatter 不允许声明脚本")
    return {"name": meta["name"], "description": meta["description"], "body": body,
            "host": urlparse(url).hostname or ""}
