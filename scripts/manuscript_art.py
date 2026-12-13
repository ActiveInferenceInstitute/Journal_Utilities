"""Generate or stage the audited manuscript illustrations using the pinned renderer."""

import argparse
import json
import re
import shutil
from hashlib import sha256
from pathlib import Path

import yaml
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Rectangle

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "docs/manuscript"
ART = PAPER
INK, RED, GRAY = "#171717", "#ac1717", "#454545"
MILK, WHITE, PINK = "#ededed", "#ffffff", "#ff8181"


class Plate:
    """Draw in typographic units with the origin at top left."""

    def __init__(self, tag: str, title: str, note: str, dark: bool = False) -> None:
        height = 612 if dark else 802
        self.ink = WHITE if dark else INK
        self.muted = "#cecece" if dark else GRAY
        self.red = PINK if dark else RED
        self.background = INK if dark else WHITE
        self.fig = Figure(figsize=(7, height / 100), dpi=300, facecolor=self.background)
        FigureCanvasAgg(self.fig)
        self.ax = self.fig.add_axes([0, 0, 1, 1], xlim=(0, 700), ylim=(height, 0))
        self.ax.set_axis_off()
        self.text(32, 36, tag, 10.5, self.red, True)
        self.line(32, 60, 668, 60, self.red)
        self.text(32, 100, title, 21, bold=True)
        self.text(32, 142, note, 12, self.muted)

    def text(
        self,
        x: float,
        y: float,
        label: str | int,
        size: float = 12,
        color: str | None = None,
        bold: bool = False,
        anchor: str = "left",
    ) -> None:
        self.ax.text(
            x,
            y,
            str(label),
            color=color or self.ink,
            fontsize=size,
            va="center",
            ha=anchor,
            weight="bold" if bold else "normal",
            family="DejaVu Sans",
        )

    def line(
        self,
        x: float,
        y: float,
        end: float,
        bottom: float,
        color: str | None = None,
        width: float = 1,
    ) -> None:
        self.ax.plot([x, end], [y, bottom], lw=width, color=color or self.muted, zorder=0)

    def bar(self, x: float, y: float, width: float, height: float, color: str) -> None:
        self.ax.add_patch(Rectangle((x, y - height / 2), width, height, color=color, lw=0))

    def dot(self, x: float, y: float, radius: float, color: str) -> None:
        self.ax.add_patch(Circle((x, y), radius, color=color, lw=0))

    def save(self, path: Path) -> None:
        self.fig.canvas.draw()
        renderer = self.fig.canvas.get_renderer()
        for t in self.ax.texts:
            bb = t.get_window_extent(renderer)
            if not (self.fig.bbox.contains(bb.x0, bb.y0) and self.fig.bbox.contains(bb.x1, bb.y1)):
                raise ValueError(f"Off-page text in {path.name}: {t.get_text()}")
        self.fig.savefig(path, metadata={"Software": "Matplotlib"})


SOURCES = (Path(__file__).resolve(), PAPER / "references.bib", PAPER / "02_methods.md")


def illustrations() -> dict[str, Plate]:
    source = "123df152de4ceac54f233a2df8b507741cb3f2ca"
    if source not in SOURCES[1].read_text():
        raise ValueError("The validator example needs a new source review")
    cover = Plate(
        "JOURNAL UTILITIES   /   SOURCE  123df152de",
        "A record and its checks",
        "Producer scripts update the journal in a defined order.",
        True,
    )
    steps = (("Enrich", "metadata"), ("Repair", "split transcripts"), ("Index", "public records"))
    for i, (verb, noun) in enumerate(steps):
        x = 116 + i * 234
        if i < 2:
            cover.line(x, 215, x + 234, 215, WHITE, 1.5)
            cover.text(x + 117, 214, "›", 28, WHITE, True, "center")
        cover.dot(x, 215, 24, WHITE)
        cover.text(x, 215, i + 1, 14, INK, True, "center")
        cover.text(x, 274, verb, 16, WHITE, True, "center")
        cover.text(x, 304, noun, 11.5, cover.muted, False, "center")
    cover.line(32, 356, 668, 356, PINK)
    cover.text(32, 389, "READ-ONLY VALIDATION", 11, PINK, True)
    cover.text(32, 442, "Journal snapshot  +  channel manifest", 17, WHITE, True)
    cover.text(32, 490, "Compare canonical IDs, sessions and index entries.", 12.5, WHITE)
    cover.text(32, 552, "A clean report leaves transcript accuracy unmeasured.", 12, cover.muted)
    # A minimal synthetic fixture distinguishes the two set differences.
    manifest = {"A", "B", "C"}
    parts, sessions = {"A", "D"}, {"B", "E"}
    missing, extras = manifest - parts - sessions, parts - manifest
    if missing != {"C"} or extras != {"D"}:
        raise ValueError("Example no longer has one missing and one extra ID")
    coverage = Plate(
        "01   /   WORKED EXAMPLE",
        "Five IDs, two differences",
        "Filled circles mark membership. The labels A–E are synthetic.",
    )
    for x, label in [
        (48, "ID"),
        (163, "Manifest"),
        (295, "Part"),
        (414, "Session"),
        (498, "Outcome"),
    ]:
        coverage.text(x, 209, label, 11, RED, True, "center" if x not in (48, 498) else "left")
    for i, (v, status) in enumerate(
        zip("ABCDE", ["Covered", "Covered", "Missing", "Extra", "Neither"], strict=True)
    ):
        y = 266 + 66 * i
        coverage.line(32, y - 33, 668, y - 33, MILK)
        coverage.text(48, y, v, 14, bold=True)
        for x, group in zip([163, 295, 414], [manifest, parts, sessions], strict=True):
            if v in group:
                coverage.dot(x, y, 10, INK)
            else:
                coverage.line(x - 7, y, x + 7, y, "#bdbdbd", 1.3)
        coverage.text(498, y, status, 14, RED if v in missing | extras else INK, True)
    coverage.line(32, 567, 668, 567, INK)
    coverage.text(32, 612, "Missing   =   Manifest  ∖  (Part  ∪  Session)", 14, bold=True)
    coverage.text(32, 663, "Extra       =   Part  ∖  Manifest", 14, bold=True)
    coverage.text(32, 718, "Only canonical records supply part and session IDs.", 12, GRAY)
    coverage.text(32, 754, "E belongs to a session only. It enters neither report.", 12, GRAY)
    decisions = Plate(
        "02   /   WITH A MANIFEST",
        "How the report changes",
        "Each column assumes every unrelated check passes.",
    )
    for x, label in [(37, "Observed difference"), (400, "Default"), (589, "Strict")]:
        decisions.text(x, 215, label, 12, RED, True, "left" if x == 37 else "center")
    for i, (rubric, a, b) in enumerate(
        [
            ("No difference", "Clear", "Clear"),
            ("Missing ID", "Error", "Error"),
            ("Extra ID only", "Warning", "Error"),
        ]
    ):
        y = 283 + i * 98
        decisions.line(32, y - 49, 668, y - 49, MILK)
        decisions.text(37, y, rubric, 14, bold=True)
        for x, val in [(400, a), (589, b)]:
            if val == "Error":
                decisions.bar(x - 65, y, 130, 48, RED)
            decisions.text(x, y, val, 13, WHITE if val == "Error" else INK, True, "center")
    decisions.line(32, 533, 668, 533, INK)
    decisions.text(32, 588, "What changes for A–E?", 16, bold=True)
    decisions.text(32, 638, "C is missing, so both checks return an error.", 12.7, GRAY)
    decisions.text(32, 688, "Add a canonical part for C. The extra ID D remains.", 12.7, GRAY)
    decisions.text(32, 738, "Default mode warns about D. Strict mode fails.", 12.7, GRAY)
    return {"cover": cover, "coverage": coverage, "decisions": decisions}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def prepare(draw: bool = False) -> None:
    """Bind each staged file to its source, alternative text and stored digest."""
    config = yaml.safe_load((PAPER / "config.yaml").read_text())["paper"]
    figures = ART / "figures"
    records = {}
    if config["cover"]["image"] != "figures/cover.png":
        raise ValueError("Expected the cover image first")
    pages = illustrations()
    if config["frontmatter"] != [f"front_{name}.md" for name in list(pages)[1:]]:
        raise ValueError("Graphic order differs from the manuscript")
    for name, graphic in pages.items():
        path = figures / f"{name}.png"
        if draw:
            figures.mkdir(exist_ok=True)
            graphic.save(path)
        if name == "cover":
            alt = config["cover"]["alt"]
        else:
            md = ART / f"front_{name}.md"
            (alt,) = re.findall(
                r"!\[([^\]]+)\]\(figures/" + name + r"\.png\)\{#fig:" + name + r"\}", md.read_text()
            )
        if not alt.strip():
            raise ValueError(f"Missing alternative text for {name}")
        records[name] = {
            "label": f"fig:{name}",
            "filename": path.name,
            "png_sha256": digest(path),
            "alt_text": alt,
            "generated_by": "scripts/manuscript_art.py",
            "source_sha256": {str(p.relative_to(ROOT)): digest(p) for p in SOURCES},
        }
    registry = {"schema_version": "manuscript_figures_v1", "figures": list(records.values())}
    manifest = figures / "figure_registry.json"
    if draw:
        manifest.write_text(
            json.dumps(registry, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        )
        return
    if json.loads(manifest.read_text()) != registry:
        raise ValueError("Illustration sources, captions or images changed. Review and redraw.")
    output = ROOT / "output/figures"
    output.mkdir(parents=True, exist_ok=True)
    for path in [manifest, *(figures / f"{name}.png" for name in records)]:
        shutil.copyfile(path, output / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--draw", action="store_true", help="Rebuild the original artwork and registry"
    )
    prepare(parser.parse_args().draw)
