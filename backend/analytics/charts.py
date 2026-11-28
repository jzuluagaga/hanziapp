"""
Gráficos SVG del tablero (HU-E14-01), dibujados en el servidor.

Sin JavaScript ni librerías externas: las métricas no salen del servidor (D-41). El
resaltado y la ayuda emergente de cada barra son CSS puro (:hover y :focus), de modo que
también se ven con el teclado. Todo texto que viene de los datos (cohortes) se escapa.

Los colores no están aquí: cada marca lleva una clase (`f-…`) y la plantilla del tablero las
define con variables CSS para claro y oscuro (paleta validada en `dashboard.html`).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

BAR_W, GAP = 24, 2          # barra de 24 px como máximo; 2 px de separación entre barras vecinas
PLOT_H, TOP, BOTTOM, LEFT = 220, 30, 56, 46
TICKS = (0, 25, 50, 75, 100)  # todas las métricas del tablero son porcentajes de 0 a 100
LABEL_MAX = 14

SKILL_LABELS = {"recognition": "Lectura", "listening": "Escucha", "writing": "Escritura"}
INTERVAL_LABELS = {"1": "1 día", "2-6": "2–6 días", "7-20": "7–20 días", "21+": "21 días o más"}


@dataclass
class Series:
    key: str            # sufijo de la clase de color: f-<key>
    label: str
    cells: list         # un dict {"num", "den", "pct"} por categoría (pct puede ser None)


@dataclass
class RefLine:
    value: float
    label: str
    tone: str           # "good", "critical" o "neutral"


@dataclass
class Category:
    label: str
    note: str = ""      # segunda línea bajo la etiqueta, p. ej. "n = 12"


@dataclass
class Chart:
    chart_id: str
    description: str
    categories: list
    series: list
    ref_lines: list = field(default_factory=list)
    value_labels: bool = False


def _short(text: str) -> str:
    return text if len(text) <= LABEL_MAX else text[: LABEL_MAX - 1] + "…"


def pct_text(value) -> str:
    """35 → «35 %», 56.25 → «56,2 %»: coma decimal, como en la documentación."""
    return f"{round(value, 1):g}".replace(".", ",") + " %"


def _bar_path(x: float, base: float, w: float, h: float) -> str:
    """Barra apoyada en la línea base (esquinas cuadradas) con el extremo de datos redondeado a 4 px."""
    r = min(4.0, h, w / 2)
    top = base - h
    return (f"M{x:.1f},{base:.1f}V{top + r:.1f}a{r:.1f},{r:.1f} 0 0 1 {r:.1f},{-r:.1f}"
            f"H{x + w - r:.1f}a{r:.1f},{r:.1f} 0 0 1 {r:.1f},{r:.1f}V{base:.1f}Z")


def render(chart: Chart) -> SafeString:
    """Devuelve la leyenda (si hay dos o más series) y el SVG."""
    if not chart.categories or not chart.series:
        return mark_safe("")
    n_series = len(chart.series)
    inner = n_series * BAR_W + (n_series - 1) * GAP
    slot = max(inner + 44, 104)
    right = 128 if chart.ref_lines else 16
    width = LEFT + slot * len(chart.categories) + right
    height = TOP + PLOT_H + BOTTOM
    base = TOP + PLOT_H
    cid = escape(chart.chart_id)

    def y_of(value: float) -> float:
        return TOP + PLOT_H * (1 - value / 100)

    out = [f'<svg class="ch-svg" viewBox="0 0 {width} {height}" width="{width}" role="group" '
           f'aria-label="{escape(chart.description)}" style="max-width:{width}px">']

    for t in TICKS:  # rejilla y eje: hairlines continuas
        y = y_of(t)
        out.append(f'<line class="{"ch-axis" if t == 0 else "ch-grid"}" x1="{LEFT}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}"/>'
                   f'<text class="ch-tick" x="{LEFT - 8}" y="{y + 4:.1f}" text-anchor="end">{t} %</text>')

    marks, tips, rules = [], [], []
    for i, cat in enumerate(chart.categories):
        cx_slot = LEFT + slot * i + slot / 2
        out.append(f'<text class="ch-cat" x="{cx_slot:.1f}" y="{base + 20}" text-anchor="middle">{escape(_short(cat.label))}</text>')
        if cat.note:
            out.append(f'<text class="ch-note" x="{cx_slot:.1f}" y="{base + 37}" text-anchor="middle">{escape(cat.note)}</text>')
        for j, s in enumerate(chart.series):
            cell = s.cells[i]
            pct = cell["pct"]
            x = LEFT + slot * i + (slot - inner) / 2 + j * (BAR_W + GAP)
            mid = f"{cid}-{i}-{j}"
            who = cat.label + (f" · {s.label}" if n_series > 1 else "")
            headline = "sin datos" if pct is None else f"{pct_text(pct)} ({cell['num']} de {cell['den']})"
            h = 0 if pct is None else PLOT_H * pct / 100
            parts = [f'<g class="mk" id="{mid}" tabindex="0" role="img" aria-label="{escape(who)}: {escape(headline)}">',
                     f'<rect class="hit" x="{x - GAP / 2:.1f}" y="{TOP}" width="{BAR_W + GAP}" height="{PLOT_H}"/>']
            if h > 0:
                parts.append(f'<path class="bar f-{escape(s.key)}" d="{_bar_path(x, base, BAR_W, h)}"/>')
            if chart.value_labels and pct is not None:
                parts.append(f'<text class="ch-val" x="{x + BAR_W / 2:.1f}" y="{base - h - 6:.1f}" text-anchor="middle">{escape(pct_text(pct))}</text>')
            parts.append("</g>")
            marks.append("".join(parts))

            l1, l2 = headline, who
            tw = min(max(len(l1) * 7.4, len(l2) * 6.3) + 22, 300)
            tx = min(max(x + BAR_W / 2 - tw / 2, 4), width - tw - 4)
            ty = max(4, base - h - 54 - (16 if chart.value_labels else 0))  # sin tapar el valor de la barra
            tips.append(f'<g class="tip" id="{mid}-t" aria-hidden="true"><rect x="{tx:.1f}" y="{ty:.1f}" width="{tw:.1f}" height="42" rx="4"/>'
                        f'<text class="tip-v" x="{tx + 11:.1f}" y="{ty + 17:.1f}">{escape(l1)}</text>'
                        f'<text class="tip-l" x="{tx + 11:.1f}" y="{ty + 33:.1f}">{escape(l2)}</text></g>')

    for line in chart.ref_lines:
        y = y_of(line.value)
        rules.append(f'<line class="ref ref-{escape(line.tone)}" x1="{LEFT}" x2="{width - right + 6}" y1="{y:.1f}" y2="{y:.1f}"/>'
                     f'<text class="ref-label" x="{width - right + 12}" y="{y + 4:.1f}">{escape(line.label)}</text>')

    out.extend(marks)
    out.extend(rules)
    out.extend(tips)
    # La ayuda de cada barra sale con :hover y :focus; va después de todas las marcas para quedar por encima.
    css = "".join(f"#{cid}-{i}-{j}:hover~#{cid}-{i}-{j}-t,#{cid}-{i}-{j}:focus~#{cid}-{i}-{j}-t{{opacity:1}}"
                  for i in range(len(chart.categories)) for j in range(n_series))
    out.append(f"<style>{css}</style></svg>")

    legend = ""
    if n_series > 1:
        legend = ('<ul class="ch-legend">' + "".join(
            f'<li><span class="sw f-{escape(s.key)}"></span>{escape(s.label)}</li>' for s in chart.series) + "</ul>")
    return mark_safe(legend + "".join(out))


# ───────────────────────────── Los tres gráficos del tablero

def _cohort_categories(cohorts: dict) -> list:
    return [Category(name, f"n = {row['den']}") for name, row in cohorts.items()]


def week4_chart(week4: dict) -> SafeString:
    """M-02: barras por cohorte con las líneas de la compuerta V1 → V2 (35 % seguir, 15 % parar)."""
    return render(Chart(
        "m02", "Retención en la semana 4 por cohorte",
        _cohort_categories(week4),
        [Series("one", "Retención en la semana 4", list(week4.values()))],
        ref_lines=[RefLine(35, "✓ 35 %: seguir", "good"), RefLine(15, "✗ 15 %: parar", "critical")],
        value_labels=True,
    ))


def retention_chart(retention: dict) -> SafeString:
    """M-03: por cohorte, la retención en el día 1, 7 y 28 (rampa ordinal de un solo tono)."""
    days = sorted({d for row in retention.values() for d in row})
    return render(Chart(
        "m03", "Retención a 1, 7 y 28 días por cohorte",
        [Category(name, f"n = {next(iter(row.values()))['den']}") for name, row in retention.items()],
        [Series(f"day{d}", f"Día {d}", [row[d] for row in retention.values()]) for d in days],
    ))


def accuracy_chart(accuracy: dict, buckets: list, target_pct: float) -> SafeString:
    """M-04: aciertos por tramo de intervalo programado y habilidad, con la línea de retención objetivo."""
    skills = [s for s in SKILL_LABELS if s in accuracy] + sorted((s for s in accuracy if s not in SKILL_LABELS), key=str)
    categories = [Category(INTERVAL_LABELS.get(b, b), f"n = {sum(accuracy[s][b]['den'] for s in skills)}") for b in buckets]
    return render(Chart(
        "m04", "Aciertos por intervalo programado y habilidad",
        categories,
        [Series(s if s in SKILL_LABELS else "other", SKILL_LABELS.get(s, s), [accuracy[s][b] for b in buckets]) for s in skills],
        ref_lines=[RefLine(target_pct, f"Objetivo {pct_text(target_pct)}", "neutral")],
    ))
