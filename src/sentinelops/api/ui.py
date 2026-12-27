"""Multi-page, structured operator web UI for SentinelIOps."""

from pathlib import Path
from typing import Literal
from urllib.parse import quote

PageName = Literal["overview", "approvals", "diagnostics", "history"]

_STATIC_DIR = Path(__file__).parent / "static"

_NAV_ICONS: dict[PageName, str] = {
    "overview": (
        '<svg viewBox="0 0 24 24" aria-hidden="true">'
        '<rect x="3" y="3" width="7" height="9" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="5" rx="1.5"/>'
        '<rect x="14" y="12" width="7" height="9" rx="1.5"/>'
        '<rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>'
    ),
    "approvals": (
        '<svg viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M9 12l2 2 4-4"/>'
        '<path d="M12 3l7 4v5c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V7l7-4z"/></svg>'
    ),
    "diagnostics": (
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>'
    ),
    "history": (
        '<svg viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/>'
        '<path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg>'
    ),
}

_NAV_ITEMS: tuple[tuple[PageName, str, str], ...] = (
    ("overview", "/", "Overview"),
    ("approvals", "/approvals", "Incidents"),
    ("diagnostics", "/diagnostics", "Diagnostics"),
    ("history", "/history", "History"),
)


def _read_static(name: str) -> str:
    return (_STATIC_DIR / name).read_text(encoding="utf-8")


_LOGO = _read_static("logo.svg")

_HTML_TEMPLATE = (
    _read_static("console.html")
    .replace("__FAVICON__", "data:image/svg+xml," + quote(_LOGO))
    .replace("__LOGO__", _LOGO)
    .replace("__CSS__", _read_static("console.css"))
    .replace("__JS__", _read_static("console.js"))
)


def render_page(active_page: PageName = "overview") -> str:
    """Render one focused page of the SentinelIOps operator console."""

    pending_badge = '<span id="nav-pending-badge" class="nav-count" hidden>0</span>'
    nav_links = "\n".join(
        f'        <a class="nav-link{" active" if key == active_page else ""}" '
        f'data-nav="{key}" href="{href}"'
        f"{' aria-current="page"' if key == active_page else ''}>"
        f"{_NAV_ICONS[key]}<span>{label}</span>"
        f"{pending_badge if key == 'approvals' else ''}"
        f"</a>"
        for key, href, label in _NAV_ITEMS
    )

    return _HTML_TEMPLATE.replace("__NAV_LINKS__", nav_links).replace(
        "__ACTIVE_PAGE__",
        active_page,
    )
