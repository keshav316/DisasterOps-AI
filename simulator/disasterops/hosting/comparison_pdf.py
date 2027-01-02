from collections import Counter
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

STRATEGIES = {
    "nearest-reachable": ("Nearest reachable", "#526071"),
    "ortools": ("OR-Tools", "#205cd4"),
    "agent-assisted": ("Agent-assisted", "#08746a"),
}
INK = HexColor("#172133")
MUTED = HexColor("#48566a")
LINE = HexColor("#dee5ef")
ACCENT = HexColor("#205cd4")
PAPER = HexColor("#f2f5fa")
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 45
WIDTH = PAGE_WIDTH - 2 * MARGIN


def _text(
    canvas: Canvas,
    x: float,
    y: float,
    value: str,
    size: int = 11,
    *,
    bold: bool = False,
    color=INK,
):
    canvas.setFillColor(color)
    canvas.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    canvas.drawString(x, y, value)


def _paragraph(canvas: Canvas, top: float, text: str, *, size: int = 11) -> float:
    paragraph = Paragraph(
        escape(text),
        ParagraphStyle(
            "Report",
            fontName="Helvetica",
            fontSize=size,
            leading=size + 5,
            alignment=TA_LEFT,
            textColor=INK,
        ),
    )
    _, height = paragraph.wrap(WIDTH, PAGE_HEIGHT)
    paragraph.drawOn(canvas, MARGIN, top - height)
    return top - height


def _section(canvas: Canvas, page: int, title: str, comparison_id: str) -> float:
    _text(
        canvas,
        MARGIN,
        PAGE_HEIGHT - 48,
        "DisasterOps AI | Research simulator",
        11,
        bold=True,
        color=ACCENT,
    )
    _text(canvas, MARGIN, PAGE_HEIGHT - 90, title, 27, bold=True)
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN, 57, PAGE_WIDTH - MARGIN, 57)
    _text(canvas, MARGIN, 40, f"Comparison {comparison_id}", 8, color=MUTED)
    _text(canvas, PAGE_WIDTH - MARGIN - 48, 40, f"Page {page} / 3", 8, color=MUTED)
    return PAGE_HEIGHT - 114


def _minutes(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:g} min"


def _chart(
    canvas: Canvas,
    top: float,
    title: str,
    rows: list[tuple[str, str, float | None]],
    maximum: float,
    unit: str,
) -> float:
    _text(canvas, MARGIN, top, title, 16, bold=True)
    rail = MARGIN + 139
    chart_width = WIDTH - 206
    for index, (label, color, value) in enumerate(rows):
        y = top - 45 - 39 * index
        _text(canvas, MARGIN, y + 4, label, 11)
        canvas.setFillColor(PAPER)
        canvas.roundRect(rail, y, chart_width, 16, 3, stroke=0, fill=1)
        if value is not None and value > 0:
            canvas.setFillColor(HexColor(color))
            canvas.roundRect(
                rail, y, chart_width * value / maximum, 16, 3, stroke=0, fill=1
            )
        value_label = f"{value:g}{unit}" if value is not None else "Unavailable"
        _text(canvas, rail + chart_width + 8, y + 4, value_label, 8, bold=True)
    bottom = top - 45 - 39 * (len(rows) - 1) - 19
    _text(canvas, rail, bottom, "0", 8, color=MUTED)
    _text(canvas, rail + chart_width - 22, bottom, f"{maximum:g}{unit}", 8, color=MUTED)
    return bottom


def comparison_pdf(bundle: dict) -> bytes:
    """Build a reproducible PDF from a completed, stored comparison."""
    scenario = bundle["scenario"]
    comparison_id = bundle["comparison_id"]
    runs = [
        (name, color, bundle["runs"][key])
        for key, (name, color) in STRATEGIES.items()
        if key in bundle["runs"]
    ]
    output = BytesIO()
    canvas = Canvas(output, pagesize=A4, invariant=1, pageCompression=1)
    canvas.setTitle("DisasterOps AI comparison report")

    top = _section(canvas, 1, "Simulation results", comparison_id)
    title = scenario["title"] if scenario["title"].isascii() else scenario["id"]
    top = _paragraph(canvas, top, title, size=17) - 16
    top = (
        _paragraph(
            canvas,
            top,
            f"Seed {scenario['seed']} | Horizon {scenario['horizon_minutes']} simulated minutes",
        )
        - 10
    )
    top = (
        _paragraph(
            canvas,
            top,
            f"{len(scenario['incidents'])} synthetic incidents, {len(scenario['teams'])} teams, "
            f"{len(scenario['facilities'])} facilities and {len(scenario['events'])} timed events.",
        )
        - 40
    )
    _text(canvas, MARGIN, top, "Strategy outcomes", 17, bold=True)
    top -= 38
    columns = (0, 155, 248, 314, 411)
    canvas.setFillColor(PAPER)
    canvas.rect(MARGIN, top - 10, WIDTH, 26, fill=1, stroke=0)
    for x, label in zip(
        columns, ("Strategy", "Demand served", "Unserved", "Median", "P90"), strict=True
    ):
        _text(canvas, MARGIN + x + 7, top, label, 9, bold=True)
    for name, _, run in runs:
        top -= 34
        summary = run["summary"]
        fields = (
            name,
            f"{summary['served_demand']} / {summary['eligible_demand']}",
            str(summary["unserved_incidents"]),
            _minutes(summary["median_response_minutes"]),
            _minutes(summary["p90_response_minutes"]),
        )
        for x, value in zip(columns, fields, strict=True):
            _text(canvas, MARGIN + x + 7, top, value, 10)
        canvas.setStrokeColor(LINE)
        canvas.line(MARGIN, top - 12, PAGE_WIDTH - MARGIN, top - 12)
    top -= 50
    _text(canvas, MARGIN, top, "How to read the results", 15, bold=True)
    top = (
        _paragraph(
            canvas,
            top - 16,
            "Demand served is the number of eligible units that completed service within the horizon. Unserved counts incidents. Median and P90 show simulated time from incident arrival to first contact for served incidents.",
        )
        - 14
    )
    _paragraph(
        canvas,
        top,
        "Every strategy used the same scenario, seed and time horizon. The comparison describes one synthetic run.",
    )
    canvas.showPage()

    top = _section(canvas, 2, "Strategy charts", comparison_id)
    top = (
        _paragraph(
            canvas,
            top,
            "Compare demand coverage first, then compare response timing for the incidents each strategy served.",
        )
        - 42
    )
    coverage = [
        (name, color, run["summary"]["served_demand"]) for name, color, run in runs
    ]
    eligible = max(run["summary"]["eligible_demand"] for _, _, run in runs)
    top = _chart(canvas, top, "Demand served (units)", coverage, max(1, eligible), "")
    top = (
        _paragraph(
            canvas,
            top - 15,
            f"Total eligible demand was {eligible} units. Longer bars show more simulated demand served.",
        )
        - 53
    )
    delays = [
        (name, color, run["summary"]["p90_response_minutes"])
        for name, color, run in runs
    ]
    maximum = max([1, *(value for _, _, value in delays if value is not None)])
    top = _chart(canvas, top, "P90 first response (minutes)", delays, maximum, " min")
    _paragraph(
        canvas,
        top - 15,
        "A lower P90 indicates earlier first contact for most served incidents. Read it alongside coverage because the set of served incidents can differ across strategies.",
    )
    canvas.showPage()

    top = _section(canvas, 3, "What happened", comparison_id)
    most = max(run["summary"]["served_demand"] for _, _, run in runs)
    leaders = [name for name, _, run in runs if run["summary"]["served_demand"] == most]
    finding = (
        f"{leaders[0]} served the most demand in this run ({most} units)."
        if len(leaders) == 1
        else f"{', '.join(leaders)} tied for the highest served demand ({most} units)."
    )
    top = (
        _paragraph(
            canvas,
            top,
            finding
            if len(runs) > 1
            else f"{leaders[0]} served {most} units in this run.",
        )
        - 30
    )
    for name, _, run in runs:
        reasons = Counter(
            incident["reason"] or "unspecified"
            for incident in run["incidents"]
            if incident["status"] == "unserved"
        )
        reason_text = ", ".join(
            f"{reason.replace('_', ' ')} ({count})"
            for reason, count in sorted(
                reasons.items(), key=lambda pair: (-pair[1], pair[0])
            )[:3]
        )
        fallbacks = sum(
            event["type"] == "optimizer_decision"
            and bool(event["details"].get("fallback_reason"))
            for event in run["timeline"]
        )
        interruptions = sum(
            event["type"] == "assignment_interrupted" for event in run["timeline"]
        )
        _text(canvas, MARGIN, top, name, 14, bold=True)
        summary = (
            f"Most frequent unserved reasons: {reason_text}."
            if reasons
            else "All eligible incidents were served."
        )
        top = (
            _paragraph(
                canvas,
                top - 13,
                f"{summary} Recorded interruptions: {interruptions}. Solver fallback decisions: {fallbacks}.",
            )
            - 22
        )
    _text(canvas, MARGIN, top, "Limits and next experiment", 15, bold=True)
    top = (
        _paragraph(
            canvas,
            top - 15,
            "The routes, resources and incidents are synthetic. Results depend on the supplied timings, capacities and strategy settings. Fixture observations can influence agent-assisted priorities. The simulator applies the same feasibility rules to each strategy.",
        )
        - 13
    )
    _paragraph(
        canvas,
        top,
        "Use the saved replay to inspect a specific assignment. Repeat the comparison with another seed or one changed road or capacity event to see which outcomes persist.",
    )
    canvas.showPage()
    canvas.save()
    return output.getvalue()
