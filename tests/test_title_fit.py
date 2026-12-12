"""Chart titles are never cut off (owner ruling, 2026-12-12).

Plotly draws a title as one SVG line and clips what runs past the chart's edge.
assets/fit_titles.js wraps a title that does not fit; these tests pin that the
app loads it.
"""

from pathlib import Path

ASSET = Path(__file__).resolve().parent.parent / "assets" / "fit_titles.js"


def test_title_fit_asset_ships():
    src = ASSET.read_text(encoding="utf-8")
    assert "plotly_afterplot" in src
    assert "<br>" in src  # wraps onto more lines
    assert '"margin.t"' in src  # and grows the top margin to hold them


def test_app_serves_title_fit_asset():
    """Dash loads every .js in its assets folder unless assets_ignore excludes it."""
    import re

    from app.app import app

    assert Path(app.config.assets_folder).resolve() == ASSET.parent
    ignore = app.config.assets_ignore
    assert not (ignore and re.search(ignore, ASSET.name))
