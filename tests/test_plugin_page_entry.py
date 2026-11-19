"""Keep the original default entry when adding independently managed pages."""
import asyncio
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import pytest

from astrbot.dashboard.services.plugin_page_service import PluginPageService


def test_actual_page_discovery_keeps_original_wardrobe_first():
    root = Path(__file__).resolve().parents[1]
    service = object.__new__(PluginPageService)

    async def pages_root(_plugin):
        return root / 'pages'

    service.resolve_plugin_pages_root = pages_root
    pages = asyncio.run(service.discover_plugin_pages(object()))
    names = [page.name for page in pages]
    # Both sidebar and plugin-list quick entry use pages[0]. Keep the existing
    # wardrobe dashboard accessible there while the detail page lists both.
    assert names[0] == 'wardrobe'
    assert {'wardrobe_toolbox', 'wardrobe_artists'} <= set(names)


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.items = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.items.append((tag, dict(attrs)))


@pytest.mark.parametrize("section", ["toolbox", "artists"])
def test_compat_entry_roundtrip_preserves_real_path_token(section):
    root = Path(__file__).resolve().parents[1]
    service = object.__new__(PluginPageService)

    base = service.build_plugin_page_view_content_path(
        'astrbot_plugin_anima_master', 'wardrobe', 'test-page-ticket',
    )

    def rendered(path):
        return Links(service.process_plugin_page_html(
            (root/'pages/wardrobe'/path).read_text(encoding='utf-8'),
            theme=None, extra_query_params={'asset_token':'test-page-ticket'},
        )).items

    entry = next(attrs['href'] for _, attrs in rendered('index.html') if attrs.get('id') == f'{section}-entry')
    back = next(attrs['href'] for _, attrs in rendered(f'{section}/index.html') if attrs.get('id') == 'return-wardrobe')
    entry_url = urljoin(base, entry)
    back_url = urljoin(entry_url, back)
    assert entry_url == base + f'{section}/index.html'
    assert back_url == base + 'index.html'
    assets = [attrs.get('src', attrs.get('href', '')) for tag, attrs in rendered(f'{section}/index.html') if tag in {'script','link'}]
    for name in ('app.js', 'style.css'):
        url = next(x for x in assets if urlsplit(x).path.endswith('/'+name))
        assert urljoin(entry_url, url) == base + f'{section}/' + name
    bridge = next(attrs['src'] for tag, attrs in rendered(f'{section}/index.html')
                  if tag == 'script' and '/bridge-sdk.js' in attrs.get('src', ''))
    assert parse_qs(urlsplit(bridge).query)['asset_token'] == ['test-page-ticket']


def test_compatibility_bundle_stays_in_sync_with_standalone_editor():
    from scripts.toolbox_compat_entry import render_entry
    root = Path(__file__).resolve().parents[1]
    source = root/'pages/wardrobe_toolbox'
    target = root/'pages/wardrobe/toolbox'
    assert (target/'index.html').read_text(encoding='utf-8') == render_entry((source/'index.html').read_text(encoding='utf-8'))
    for name in ('app.js', 'style.css'):
        assert (target/name).read_bytes() == (source/name).read_bytes()


def test_artist_compatibility_bundle_stays_in_sync():
    from scripts.artist_compat_entry import sync

    sync(Path(__file__).resolve().parents[1], check=True)
