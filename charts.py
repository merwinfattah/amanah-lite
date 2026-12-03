"""Plotly charts for the dashboard. Pure presentation: figures are built from
statement dicts and metric results already calculated in financial_service.

Colors: a colorblind-checked categorical palette, assigned in a fixed order
(revenue = slot 1, costs = slot 2, profit = slot 3) so a series keeps its color
everywhere in the app. Separate light/dark values.
"""
import plotly.graph_objects as go

from services import financial_service as fs

PALETTE = {
    "light": {"series": ["#257de0", "#f47230", "#00b894"], "text": "#191919",
              "muted": "#666666", "grid": "#e6e6e6", "ref": "#999999"},
    "dark": {"series": ["#338ced", "#e76624", "#00a888"], "text": "#efefef",
             "muted": "#9c9c9c", "grid": "#333333", "ref": "#777777"},
}
MILLION = 1_000_000


def _idr(v) -> str:
    return "Rp " + f"{int(v):,}".replace(",", ".")


def _layout(fig, mode, title, y_title, height=340):
    p = PALETTE[mode]
    fig.update_layout(
        title=dict(text=title, font=dict(size=16, color=p["text"]), x=0, xanchor="left"),
        height=height, margin=dict(l=10, r=10, t=60, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=p["muted"], size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1,
                    font=dict(color=p["muted"])),
        hoverlabel=dict(font_size=13),
        barcornerradius=4,
    )
    fig.update_xaxes(type="category", showgrid=False, linecolor=p["grid"], tickfont=dict(color=p["muted"]))
    fig.update_yaxes(title=dict(text=y_title, font=dict(color=p["muted"])), gridcolor=p["grid"],
                     zerolinecolor=p["muted"], tickfont=dict(color=p["muted"]))
    return fig


def revenue_cost_profit_chart(statements: list[dict], mode: str = "light") -> go.Figure:
    """Grouped bars per year: revenue, total costs, net profit (one shared IDR axis)."""
    p = PALETTE[mode]
    ordered = sorted(statements, key=lambda s: s["year"])
    years = [str(s["year"]) for s in ordered]

    def costs(s):
        if s.get("cogs") is None and s.get("operating_expenses") is None:
            return None
        return (s.get("cogs") or 0) + (s.get("operating_expenses") or 0)

    series = [
        ("Revenue", [s["revenue"] for s in ordered]),
        ("Total costs (COGS + operating)", [costs(s) for s in ordered]),
        ("Net profit", [s["net_profit"] for s in ordered]),
    ]
    fig = go.Figure()
    for (name, values), color in zip(series, p["series"]):
        fig.add_bar(
            name=name, x=years,
            y=[None if v is None else v / MILLION for v in values],
            marker=dict(color=color, line=dict(width=0)),
            customdata=[_idr(v) if v is not None else "not reported" for v in values],
            hovertemplate=f"<b>{name}</b><br>%{{x}}: %{{customdata}}<extra></extra>",
        )
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.06)
    fig = _layout(fig, mode, "Revenue, costs and net profit", "IDR million")
    fig.update_yaxes(tickformat=",")
    return fig


def ratio_trend_chart(statements: list[dict], metric_key: str, mode: str = "light",
                      reference: float | None = None, reference_label: str = "") -> go.Figure:
    """Single-series line for one ratio over the years. Missing years leave a gap."""
    p = PALETTE[mode]
    info = fs.METRIC_INFO[metric_key]
    is_pct = metric_key in ("net_profit_margin", "roa", "revenue_growth")
    rows = fs.calculate_metrics(statements)
    years = [str(r["year"]) for r in rows]
    results = [r["metrics"][metric_key] for r in rows]
    values = [None if not m.available else (m.value * 100 if is_pct else m.value) for m in results]
    hover = [m.note if not m.available else (f"{m.value:.1%}" if is_pct else f"{m.value:.2f}x")
             for m in results]

    fig = go.Figure()
    fig.add_scatter(
        x=years, y=values, mode="lines+markers", name=info["label"],
        line=dict(color=p["series"][0], width=2),
        marker=dict(size=9, color=p["series"][0], line=dict(width=2, color="white" if mode == "light" else "#191919")),
        customdata=hover, connectgaps=False,
        hovertemplate=f"<b>{info['label']}</b><br>%{{x}}: %{{customdata}}<extra></extra>",
    )
    if reference is not None:
        fig.add_hline(y=reference, line=dict(color=p["ref"], width=1, dash="dot"),
                      annotation_text=reference_label, annotation_position="bottom right",
                      annotation_font=dict(color=p["muted"], size=11))
    fig = _layout(fig, mode, info["label"], "%" if is_pct else "times (x)", height=280)
    fig.update_layout(showlegend=False)
    fig.update_yaxes(rangemode="tozero")  # start at zero so small changes aren't exaggerated
    return fig


SCENARIO_STYLE = {   # fixed order: actual = slot 1, then one slot per scenario
    "actual": (0, "solid"), "optimistic": (1, "dash"), "base": (2, "dash"), "pessimistic": (3, "dot"),
}
PALETTE["light"]["series"].append("#f2a600")
PALETTE["dark"]["series"].append("#d28e05")


def scenario_profit_chart(statements: list[dict], scenarios: dict, labels: dict,
                          obligation: float | None = None, mode: str = "light") -> go.Figure:
    """Net profit: actual history, then one line per scenario branching from the last actual year.
    A dotted reference line shows the estimated annual obligation to the bank."""
    p = PALETTE[mode]
    actual = sorted(statements, key=lambda s: s["year"])
    fig = go.Figure()

    def add(name, label, years, values):
        slot, dash = SCENARIO_STYLE[name]
        color = p["series"][slot]
        fig.add_scatter(
            x=years, y=[v / MILLION for v in values], name=label, mode="lines+markers+text",
            line=dict(color=color, width=2, dash=dash),
            marker=dict(size=8, color=color),
            # Direct label on the last point only, so identity doesn't depend on color.
            text=([label] + [""] * (len(years) - 1)) if name == "actual"
                 else ([""] * (len(years) - 1) + [label.split(" — ")[0]]),
            textposition="top center" if name == "actual" else "middle right",
            cliponaxis=False,
            textfont=dict(color=p["text"], size=11),
            customdata=[_idr(v) for v in values],
            hovertemplate=f"<b>{label}</b><br>%{{x}}: %{{customdata}}<extra></extra>",
        )

    if actual:
        add("actual", "Actual", [s["year"] for s in actual], [s["net_profit"] for s in actual])
    for name, rows in scenarios.items():
        years = [r["year"] for r in rows]
        values = [r["net_profit"] for r in rows]
        if actual:  # start each scenario at the last actual point so the lines branch off history
            years = [actual[-1]["year"]] + years
            values = [actual[-1]["net_profit"]] + values
        add(name, labels[name], years, values)

    if obligation:
        fig.add_hline(y=obligation / MILLION, line=dict(color=p["ref"], width=1, dash="dot"),
                      annotation_text=f"Annual obligation {_idr(obligation)}",
                      annotation_position="bottom right", annotation_font=dict(color=p["muted"], size=11))
    fig = _layout(fig, mode, "Net profit: actual and projected scenarios", "IDR million", height=380)
    all_years = [s["year"] for s in actual] + [r["year"] for rows in scenarios.values() for r in rows]
    if all_years:  # extra room on the right for the line-end labels
        fig.update_xaxes(range=[min(all_years) - 0.3, max(all_years) + 0.7])
    fig.update_xaxes(type="linear", dtick=1, tickformat="d")
    fig.update_yaxes(tickformat=",", rangemode="tozero")
    return fig


def contract_return_chart(result: dict, scenario_labels: dict, mode: str = "light") -> go.Figure:
    """Grouped bars: the bank's annual return under each scenario, one bar per contract.
    Flat bars = fixed return (customer carries the projection risk); varying bars = the bank does."""
    p = PALETTE[mode]
    names = [n for n in ("optimistic", "base", "pessimistic", "actual") if n in result["scenarios"]]
    x = [scenario_labels[n] for n in names]
    fig = go.Figure()
    for i, (akad, c) in enumerate(result["contracts"].items()):   # fixed order -> fixed color per contract
        values = [c["scenarios"][n]["bank_return"] for n in names]
        fig.add_bar(name=akad, x=x, y=[v / MILLION for v in values],
                    marker=dict(color=p["series"][i], line=dict(width=0)),
                    customdata=[_idr(v) for v in values],
                    hovertemplate=f"<b>{akad}</b><br>%{{x}}: %{{customdata}} per year<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.06)
    fig = _layout(fig, mode, "Bank's annual return under each scenario", "IDR million", height=360)
    fig.update_yaxes(tickformat=",", rangemode="tozero")
    return fig
