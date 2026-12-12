"""Chart titles are never cut off (owner ruling, 2026-12-12).

Plotly draws a title as one SVG line and clips what runs past the chart's edge.
assets/fit_text.js wraps a title that does not fit; these tests pin that the
app loads it.
"""

from pathlib import Path

ASSET = Path(__file__).resolve().parent.parent / "assets" / "fit_text.js"


def test_title_fit_asset_ships():
    src = ASSET.read_text(encoding="utf-8")
    assert "plotly_afterplot" in src
    assert "<br>" in src  # wraps onto more lines
    assert '"margin.t"' in src  # and grows the top margin to hold them
    assert '"xaxis.tickangle"' in src  # crowded tilted x labels stand upright


def test_app_serves_title_fit_asset():
    """Dash loads every .js in its assets folder unless assets_ignore excludes it."""
    import re

    from app.app import app

    assert Path(app.config.assets_folder).resolve() == ASSET.parent
    ignore = app.config.assets_ignore
    assert not (ignore and re.search(ignore, ASSET.name))


def test_period_lines_do_not_run_through_labels():
    """The A/B tags sit above their dashed lines, the lines draw below the trace,
    and the two value labels on those lines carry a canvas halo (ruling 2026-12-12)."""
    import pandas as pd

    from app.views.penetration import _build_penetration_trend

    q = ["2024-Q3", "2024-Q4", "2025-Q1"]
    metrics = pd.DataFrame({"quarter_label": q, "penetration": [0.44, 0.45, 0.43],
                            "is_analysis": [True, True, True]})
    fig = _build_penetration_trend(metrics, "2024-Q4", "2025-Q1")
    assert all(s.layer == "below" for s in fig.layout.shapes)
    for ann in fig.layout.annotations:
        assert ann.yanchor == "bottom" and ann.y >= 1.0
    shadow = list(fig.data[0].textfont.shadow)
    assert shadow[0] == "none"
    assert shadow[1] != "none" and shadow[2] != "none"
