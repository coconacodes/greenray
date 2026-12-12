"""PySide6 views: live preview, flagged overlay + side panel, UNREADABLE,
NOTHING FLAGGED, limits, and the always-visible footer.

Readability from 1.5 m: body text 28 pt, numbers 60 pt, footer 20 pt.
Colour-blind safety: every box carries a letter (R red, A amber, ? unreadable)
as well as its colour; RED boxes are solid, unreadable boxes dashed.
"""
from __future__ import annotations

import html
import re

import numpy as np
from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QPainter, QPen, QPixmap)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from . import config

TITLE_PT = 44
OFFLINE_SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               b'stroke="#1b5e20" stroke-width="2.2" stroke-linecap="round">'
               b'<path d="M2 8.5a15 15 0 0 1 20 0"/><path d="M5.5 12a10 10 0 0 1 13 0"/>'
               b'<path d="M9 15.5a5 5 0 0 1 6 0"/><circle cx="12" cy="19" r="1.3" fill="#1b5e20"/>'
               b'<path d="M3 3l18 18" stroke="#c62828"/></svg>')


def make_font(pt: int, bold: bool = False, italic: bool = False) -> QFont:
    f = QFont()
    f.setPointSize(pt)
    f.setBold(bold)
    f.setItalic(italic)
    return f


def label(text: str = "", role: str = "body", pt: int | None = None, bold: bool = False,
          italic: bool = False, wrap: bool = True, color: str | None = None) -> QLabel:
    """QLabel with a font size from its role (tests check every role's size)."""
    size = pt or {"body": config.BODY_PT, "number": config.NUMBER_PT,
                  "footer": config.FOOTER_PT, "title": TITLE_PT}[role]
    lab = QLabel(text)
    lab.setFont(make_font(size, bold, italic))
    lab.setWordWrap(wrap)
    lab.setProperty("role", role)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if color:
        lab.setStyleSheet(f"color: {color};")
    return lab


def button(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setFont(make_font(config.BODY_PT, bold=True))
    b.setProperty("role", "body")
    b.setFocusPolicy(Qt.NoFocus)  # keys stay with the main window
    b.setStyleSheet("QPushButton { padding: 10px 22px; }")
    return b


BLANK_COLOR = "#8d5a00"    # amber dark enough to read on the light panel


def rich_label(bold: bool = False) -> QLabel:
    lab = label(bold=bold)
    lab.setTextFormat(Qt.RichText)
    return lab


def blanks_html(text: str) -> str:
    """A rewrite as rich text: [blanks] in bold amber, the rest escaped."""
    return "".join(f'<span style="color:{BLANK_COLOR}"><b>{html.escape(part)}</b></span>'
                   if part.startswith("[") else html.escape(part)
                   for part in re.split(r"(\[[^\]]*\])", text) if part)


def hint_bar(text: str) -> QLabel:
    """Amber 28 pt bar above the footer (tilt / glare hint)."""
    lab = label(text, "body", bold=True)
    lab.setObjectName("hint")
    lab.setStyleSheet("background: #fff3c4; color: #3e2723; padding: 8px 16px; "
                      "border-top: 3px solid #f9a825;")
    return lab


def note_bar() -> QLabel:
    """Green 28 pt bar above the footer (report saved, etc.)."""
    lab = label("", "body", bold=True)
    lab.setObjectName("note")
    lab.setStyleSheet("background: #e8f5e9; color: #1b5e20; padding: 8px 16px; "
                      "border-top: 3px solid #2e7d32;")
    return lab


def bgr_to_qimage(image: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(image[:, :, ::-1])
    h, w = rgb.shape[:2]
    return QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888).copy()


# ---------------------------------------------------------------------------
class ImageView(QWidget):
    """Draws a BGR image letterboxed into the widget. Base for preview and overlay."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._qimg: QImage | None = None
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, image: np.ndarray | None) -> None:
        self._qimg = bgr_to_qimage(image) if image is not None else None
        self.update()

    def image_rect(self) -> QRectF:
        if self._qimg is None:
            return QRectF()
        iw, ih = self._qimg.width(), self._qimg.height()
        s = min(self.width() / iw, self.height() / ih)
        w, h = iw * s, ih * s
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def to_widget(self, box) -> QRectF:
        r = self.image_rect()
        s = r.width() / self._qimg.width()
        x1, y1, x2, y2 = box
        return QRectF(r.x() + x1 * s, r.y() + y1 * s, (x2 - x1) * s, (y2 - y1) * s)

    def paint_image(self, p: QPainter) -> None:
        p.fillRect(self.rect(), QColor("#202020"))
        if self._qimg is not None:
            p.drawImage(self.image_rect(), self._qimg)


class PreviewView(ImageView):
    """Live camera preview with a guide box and a status line."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.status = "Hold the pack in the box. SPACE scan  ·  L load photo  ·  H tall pack  ·  F11 full screen"

    def set_status(self, text: str) -> None:
        self.status = text
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.paint_image(p)
        r = self.image_rect() if self._qimg is not None else QRectF(self.rect())
        guide = r.adjusted(r.width() * 0.15, r.height() * 0.1, -r.width() * 0.15, -r.height() * 0.1)
        p.setPen(QPen(QColor("#ffffff"), 3, Qt.DashLine))
        p.drawRect(guide)
        p.setFont(make_font(config.BODY_PT, bold=True))
        band = QRectF(0, self.height() - 70, self.width(), 70)
        p.fillRect(band, QColor(0, 0, 0, 170))
        p.setPen(QColor("#ffffff"))
        p.drawText(band, Qt.AlignCenter, self.status)
        p.end()


class FlagOverlay(ImageView):
    """Frozen frame with one box per flag, plus dashed boxes for unreadable text."""

    flagClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.flags: list[dict] = []
        self.unreadable: list[dict] = []
        self.selected = -1
        self.boxes_visible = True     # False in rewrite mode: the strikes replace the boxes

    def set_content(self, image, flags, unreadable_phrases) -> None:
        self.flags = list(flags)
        self.unreadable = list(unreadable_phrases)
        self.selected = 0 if self.flags else -1
        self.set_image(image)

    def select(self, index: int) -> None:
        self.selected = index
        self.update()

    def box_items(self) -> list[dict]:
        """Every box drawn, in widget coordinates, with its letter and tab."""
        if self._qimg is None:
            return []
        fm_h = config.LETTER_PT * 1.9
        entries = [(i, f["severity"], f["box"]) for i, f in enumerate(self.flags)]
        entries += [(-1, "UNREADABLE", p["box"]) for p in self.unreadable]
        rects = [self.to_widget(box) for _, _, box in entries]
        items, tabs = [], []
        for k, (index, sev, _box) in enumerate(entries):
            rect = rects[k]
            letter = config.SEVERITY_LETTER[sev]
            text = f"{letter}{index + 1}" if index >= 0 else letter
            # The letter tab hangs at the box's top-left corner, outside the box, so it
            # never covers claim text. It also steps left past other tabs and boxes
            # (nested flags); with no room left it goes inside the box's corner.
            tab_w = max(fm_h, 30 + 26 * len(text))
            tab = QRectF(rect.x() - tab_w - config.BOX_PX, rect.y(), tab_w, fm_h)
            obstacles = tabs + [r for j, r in enumerate(rects) if j != k]
            for _ in range(len(obstacles) + 1):
                hit = next((o for o in obstacles if tab.intersects(o)), None)
                if hit is None:
                    break
                tab.moveLeft(hit.x() - tab_w - 4)
            if tab.x() < 0:
                tab.moveLeft(rect.x())
            tabs.append(tab)
            items.append({"index": index, "severity": sev, "letter": letter, "text": text,
                          "rect": rect, "tab": tab})
        return items

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.paint_image(p)
        p.setFont(make_font(config.LETTER_PT, bold=True))
        for it in self.box_items():
            if not self.boxes_visible:
                if it["index"] == self.selected and it["index"] >= 0:
                    p.setPen(QPen(QColor("#ffffff"), config.BOX_PX + 2, Qt.DashLine))
                    p.setBrush(Qt.NoBrush)
                    p.drawRect(it["rect"].adjusted(-6, -6, 6, 6))
                continue
            sev = it["severity"]
            if sev == "UNREADABLE":
                pen = QPen(QColor(config.COLOR_GREY), config.BOX_PX, Qt.DashLine)
                fill, ink = QColor("#ffffff"), QColor("#616161")
            elif sev == "RED":
                pen = QPen(QColor(config.COLOR_RED), config.BOX_PX)
                fill, ink = QColor(config.COLOR_RED), QColor("#ffffff")
            else:
                pen = QPen(QColor(config.COLOR_AMBER), config.BOX_PX)
                fill, ink = QColor(config.COLOR_AMBER), QColor("#000000")
            if it["index"] == self.selected and it["index"] >= 0:
                p.setPen(QPen(QColor("#ffffff"), config.BOX_PX + 6))
                p.drawRect(it["rect"].adjusted(-4, -4, 4, 4))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(it["rect"])
            p.fillRect(it["tab"], fill)
            if sev == "UNREADABLE":
                p.setPen(QPen(QColor(config.COLOR_GREY), 2, Qt.DashLine))
                p.drawRect(it["tab"])
            p.setPen(ink)
            p.drawText(it["tab"], Qt.AlignCenter, it["text"])
        p.end()

    def mousePressEvent(self, ev):
        pos = ev.position() if hasattr(ev, "position") else QPointF(ev.pos())
        hits = [it for it in self.box_items() if it["index"] >= 0
                and (it["rect"].contains(pos) or it["tab"].contains(pos))]
        if hits:  # the smallest box under the cursor is the most specific flag
            best = min(hits, key=lambda it: it["rect"].width() * it["rect"].height())
            self.flagClicked.emit(best["index"])


# ---------------------------------------------------------------------------
class SidePanel(QScrollArea):
    """Right-hand panel: counts, then the selected flag's rule, reason, fix and quote."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setStyleSheet(f"background: {config.PANEL_BG}; color: {config.PANEL_FG};")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(10)

        counts = QHBoxLayout()
        self.red_num = label("0", "number", bold=True, wrap=False, color=config.COLOR_RED)
        self.amber_num = label("0", "number", bold=True, wrap=False, color="#8d6e00")
        counts.addWidget(self.red_num)
        counts.addWidget(label("RED", bold=True, wrap=False))
        counts.addSpacing(24)
        counts.addWidget(self.amber_num)
        counts.addWidget(label("AMBER", bold=True, wrap=False))
        counts.addStretch(1)
        lay.addLayout(counts)

        self.position = label(bold=True)
        self.badge = label(bold=True, wrap=False)
        self.matched = label(bold=True)
        self.point = label(bold=True)
        self.reason = label()
        self.context_note = label(italic=True)
        self.conf_note = label(italic=True)
        self.fix = label()
        self.quote = label(italic=True)
        self.source = label(wrap=True)
        self.source_btn = button("Copy source link")
        self.copied = label(italic=True)
        self.keys = label()
        self.source_btn.clicked.connect(self.copy_source)
        self.flag_widgets = [self.matched, self.point, label("Why", bold=True), self.reason,
                             self.context_note, self.conf_note, label("Fix", bold=True), self.fix,
                             label("The rule (verified excerpt)", bold=True), self.quote, self.source,
                             self.source_btn, self.copied]
        # Rewrite mode (R key): print this instead, the evidence the blanks need, the proof
        self.rw_title = label("PRINT THIS INSTEAD", bold=True)
        self.rw_title.setStyleSheet("background: #1b5e20; color: #ffffff; padding: 6px;")
        self.rw_struck = rich_label()
        self.rw_text = rich_label(bold=True)
        self.rw_status = label(italic=True)
        self.rw_ev_title = label("Evidence the blanks need (GreenRay cannot see it)", bold=True)
        self.rw_evidence = rich_label()
        self.chain_title = label("Where this flag comes from", bold=True)
        self.chain = rich_label()
        self.not_checked = label(italic=True)
        self.rewrite_widgets = [self.rw_title, self.rw_struck, self.rw_text, self.rw_status,
                                self.rw_ev_title, self.rw_evidence, self.chain_title, self.chain,
                                self.not_checked]
        for w in [self.position, self.badge, *self.flag_widgets, *self.rewrite_widgets, self.keys]:
            lay.addWidget(w)
        lay.addStretch(1)
        self.setWidget(inner)
        self.current: dict | None = None
        self.rewrite_mode = False
        self.set_mode(False)

    def set_mode(self, rewrite: bool) -> None:
        """Flag details (normal) or Print this instead + evidence chain (R key)."""
        self.rewrite_mode = rewrite
        for w in self.flag_widgets:
            w.setVisible(not rewrite)
        for w in self.rewrite_widgets:
            w.setVisible(rewrite)
        if not rewrite:
            self.context_note.setVisible(bool(self.current and self.current.get("context_note")))
            self.conf_note.setVisible(bool(self.current and self.current.get("conf_class") == "LOW_CONFIDENCE"))

    def set_rewrite(self, flag: dict, index: int, total: int, rw, chain: list, not_checked: str) -> None:
        """Rewrite mode for one flag: its line's rewrite (rw: rewrite.LineRewrite or None)."""
        self.set_flag(flag, index, total)
        self.set_mode(True)
        struck = " / ".join(rw.struck) if rw else flag["matched"]
        self.rw_struck.setText(f'<s style="color:{config.COLOR_RED}">{html.escape(struck)}</s>'
                               + (f"  <span>(line {rw.number})</span>" if rw else ""))
        if rw and rw.text:
            self.rw_text.setText(blanks_html(rw.text))
        else:
            self.rw_text.setText('<span style="color:#555555">(no rewrite shown)</span>')
        self.rw_status.setText(rw.status_line if rw else "")
        ev = rw.evidence if rw else []
        self.rw_ev_title.setVisible(bool(ev))
        self.rw_evidence.setVisible(bool(ev))
        self.rw_evidence.setText("<br>".join(
            f'<span style="color:{BLANK_COLOR}"><b>{html.escape(b)}</b></span> {html.escape(t)}'
            for b, t in ev))
        self.chain.setText("<br>".join(f"<b>{html.escape(k)}:</b> {html.escape(v)}" for k, v in chain))
        self.not_checked.setText(not_checked)
        self.keys.setText(f"Keys: R back to flags  ·  P pack the fix  ·  T type to check  ·  "
                          f"1–{min(total, 9)} switch flag  ·  S save report")

    def set_counts(self, red: int, amber: int) -> None:
        self.red_num.setText(str(red))
        self.amber_num.setText(str(amber))

    def set_flag(self, flag: dict, index: int, total: int) -> None:
        self.current = flag
        sev = flag["severity"]
        self.position.setText(f"Flag {index + 1} of {total}")
        self.badge.setText(f"  {config.SEVERITY_LETTER[sev]}  {config.SEVERITY_BADGE[sev]}  ")
        bg, fg = (config.COLOR_RED, "#ffffff") if sev == "RED" else (config.COLOR_AMBER, "#000000")
        self.badge.setStyleSheet(f"background: {bg}; color: {fg}; padding: 6px;")
        self.matched.setText(f"“{flag['matched']}”")
        self.point.setText(f"Annex I point {flag['annex_point']}  ·  rule {flag['rule_id']}")
        self.reason.setText(flag["reason"])
        self.context_note.setText(flag.get("context_note") or "")
        self.context_note.setVisible(bool(flag.get("context_note")))
        low = flag.get("conf_class") == "LOW_CONFIDENCE"
        self.conf_note.setText(f"Low OCR confidence ({flag['confidence']:.2f}): check the text on the pack."
                               if low else "")
        self.conf_note.setVisible(low)
        self.fix.setText(flag["fix"])
        self.quote.setText(f"“{flag['quote']}”")
        self.source.setText(f"Source: {flag['quote_url']}")
        self.copied.setText("")
        self.keys.setText(f"Keys: 1–{min(total, 9)} switch flag  ·  R print this instead  ·  "
                          "S save report  ·  C compare  ·  T type to check  ·  SPACE new scan")

    def copy_source(self) -> None:
        """Copies the EUR-Lex link; never opens a browser (GreenRay stays offline)."""
        if self.current:
            QGuiApplication.clipboard().setText(self.current["quote_url"])
            self.copied.setText("Link copied. Not opened: GreenRay stays offline.")


# ---------------------------------------------------------------------------
class MessageView(QWidget):
    """Shared layout for UNREADABLE, NOTHING FLAGGED and limits."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {config.PANEL_BG}; color: {config.PANEL_FG};")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 32, 48, 24)
        outer.setSpacing(14)
        self.title = label(title, "title", bold=True)
        self.message = label()
        self.sub = label(italic=True)
        outer.addWidget(self.title)
        outer.addWidget(self.message)
        outer.addWidget(self.sub)
        self.list_title = label(bold=True)
        self.items = label()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.addWidget(self.items)
        bl.addStretch(1)
        scroll.setWidget(box)
        outer.addWidget(self.list_title)
        outer.addWidget(scroll, 1)
        self.buttons = QHBoxLayout()
        outer.addLayout(self.buttons)

    def add_button(self, text: str) -> QPushButton:
        b = button(text)
        self.buttons.addWidget(b)
        return b


class UnreadableView(MessageView):
    tryAgain = Signal()
    loadPhoto = Signal()

    MESSAGE = ("Unreadable. The camera could not read this pack clearly enough. Confidence is "
               "below our threshold. Try moving the pack closer, avoiding glare, or tilting "
               "the pack away from the lamp.")
    REASONS = {
        "no_text": "No text was found in the image (nothing longer than 2 letters or digits).",
        "all_below_threshold": f"Every phrase read below {config.UNREADABLE_BELOW:.2f} confidence.",
        "low_confidence": (f"Nothing reached {config.READABLE_FROM:.2f} confidence, so GreenRay "
                           "will not say 'nothing flagged'."),
        "partly_unreadable": (f"Some lines stayed below {config.READABLE_FROM:.2f} confidence (listed "
                              "below). One of them may be a claim, so GreenRay will not say "
                              "'nothing flagged'. Hold still and move closer."),
        "image_too_small": "The image is too small to hold readable text.",
        "no_words": ("The text read does not look like English or Malay words, so the photo is "
                     "probably blurred or shaken. GreenRay will not say 'nothing flagged'. "
                     "Hold the pack still and scan again."),
    }

    def __init__(self, parent=None):
        super().__init__("Unreadable", parent)
        self.message.setText(self.MESSAGE)
        self.list_title.setText("What the camera read (low confidence):")
        self.add_button("Try again (Space)").clicked.connect(self.tryAgain)
        self.add_button("Load photo (L)").clicked.connect(self.loadPhoto)
        self.buttons.addStretch(1)

    TYPED_REASONS = {
        "no_text": "Nothing to check: type a claim.",
        "no_words": ("The typed text holds no known English or Malay word, so GreenRay will not "
                     "say 'nothing flagged'."),
    }

    def set_result(self, result) -> None:
        if getattr(result, "source", "image") == "typed":
            self.message.setText("Typed text, not a pack photo.")
            self.sub.setText(self.TYPED_REASONS.get(result.unreadable_reason,
                                                    self.REASONS.get(result.unreadable_reason, "")))
            self.items.setText("\n".join(p["text"] for p in result.phrases) or "(nothing typed)")
            return
        self.message.setText(self.MESSAGE)
        self.sub.setText(self.REASONS.get(result.unreadable_reason, ""))
        raw = result.raw or [{"text": p["text"], "confidence": p["confidence"]} for p in result.phrases]
        lines = [f"{r['confidence']:.2f}   {r['text']}" for r in raw]
        self.items.setText("\n".join(lines) if lines else "(no text detected)")


class NothingFlaggedView(MessageView):
    newScan = Signal()
    showLimits = Signal()

    def __init__(self, parent=None):
        super().__init__("Nothing flagged", parent)
        self.list_title.setText("Phrases read and checked:")
        self.add_button("Load a different pack (Space)").clicked.connect(self.newScan)
        self.add_button("See limits").clicked.connect(self.showLimits)
        self.buttons.addStretch(1)

    def set_result(self, result) -> None:
        if getattr(result, "source", "image") == "typed":
            self.message.setText(
                f"Nothing flagged by our {result.rule_count} rules in the typed text. This is not a "
                "compliance certificate. The wording may carry claims our rules do not yet cover.")
            self.sub.setText("Typed text, not a pack photo.")
            self.items.setText("\n".join(p["text"] for p in result.phrases))
            return
        self.message.setText(
            f"Nothing flagged by our {result.rule_count} rules. This is not a compliance "
            "certificate. The pack may carry claims our rules do not yet cover. Only the lines "
            "below were read: if a claim on the pack is missing from them, it was too small or "
            "blurred to read. Move closer and scan again.")
        self.sub.setText("")
        self.items.setText("\n".join(f"{p['confidence']:.2f}   {p['text']}" for p in result.phrases))


class LimitsView(MessageView):
    back = Signal()

    def __init__(self, parent=None):
        super().__init__("Limits", parent)
        self.message.setText("What GreenRay does not do (from docs/DISCLOSURES.md):")
        self.items.setText("\n".join(f"• {line}" for line in load_limits()))
        self.add_button("Back (Space)").clicked.connect(self.back)
        self.buttons.addStretch(1)


def load_limits() -> list[str]:
    """Bullet lines under 'Not built' and 'Out of scope' headings in DISCLOSURES.md."""
    try:
        text = config.DISCLOSURES_PATH.read_text(encoding="utf-8")
    except OSError:
        return ["docs/DISCLOSURES.md is missing."]
    out, take = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            take = bool(re.search(r"not (yet )?built|out of scope|limits", line, re.I))
        elif take and line.startswith("- "):
            out.append(line[2:].strip())
    return out or ["See docs/DISCLOSURES.md"]


# ---------------------------------------------------------------------------
class ComparePack(QWidget):
    """One column of the comparison: name and counts, frozen frame with boxes, flagged wording."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(6)
        self.name = label(role="title", bold=True, wrap=False)
        top = QHBoxLayout()                        # counts on their own row: fits 1366 px screens
        self.red_num = label("0", "number", bold=True, wrap=False, color=config.COLOR_RED)
        self.amber_num = label("0", "number", bold=True, wrap=False, color="#8d6e00")
        top.addWidget(self.red_num)
        top.addWidget(label("RED", bold=True, wrap=False))
        top.addSpacing(20)
        top.addWidget(self.amber_num)
        top.addWidget(label("AMBER", bold=True, wrap=False))
        top.addSpacing(20)
        self.unread_num = label("0", "number", bold=True, wrap=False, color="#616161")
        top.addWidget(self.unread_num)
        top.addWidget(label("UNREADABLE", bold=True, wrap=False))
        top.addStretch(1)
        self.image = FlagOverlay()
        self.image.setMinimumHeight(140)
        self.image.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.headline = label(bold=True)
        self.phrases = label()
        self.phrases.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        scroll = QScrollArea()                     # same height in both columns
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFixedHeight(round(config.BODY_PT * 3.4))
        scroll.setWidget(self.phrases)
        lay.addWidget(self.name)
        lay.addLayout(top)
        lay.addWidget(self.image, 1)
        lay.addWidget(self.headline)
        lay.addWidget(scroll)

    def set_pack(self, pack) -> None:
        r = pack.result
        self.name.setText(pack.name)
        self.image.set_content(r.image, r.flags if r.state == "FLAGGED" else [],
                               r.unreadable_phrases)
        readable = pack.readable
        self.red_num.setText(str(pack.red) if readable else "?")
        self.amber_num.setText(str(pack.amber) if readable else "?")
        self.unread_num.setText(str(pack.unreadable))
        self.unread_num.setToolTip("phrases read below the confidence threshold")
        self.headline.setText(pack.headline())
        self.phrases.setText("\n".join(pack.flagged_phrases))


class CompareView(QWidget):
    """Two packs side by side (C key). Counts wording; never ranks packs."""

    exit = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {config.PANEL_BG}; color: {config.PANEL_FG};")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 20, 32, 16)
        outer.setSpacing(12)
        outer.addWidget(label("Comparison — wording only", "title", bold=True))
        row = QHBoxLayout()
        self.pack_a, self.pack_b = ComparePack(), ComparePack()
        row.addWidget(self.pack_a, 1)
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        row.addWidget(sep)
        row.addWidget(self.pack_b, 1)
        outer.addLayout(row, 1)
        self.summary = label(bold=True)
        outer.addWidget(self.summary)
        buttons = QHBoxLayout()
        b = button("Exit comparison (ESC)")
        b.clicked.connect(self.exit)
        buttons.addWidget(b)
        buttons.addStretch(1)
        outer.addLayout(buttons)
        self.comparison = None

    def set_comparison(self, comparison) -> None:
        self.comparison = comparison
        self.pack_a.set_pack(comparison.a)
        self.pack_b.set_pack(comparison.b)
        self.summary.setText(comparison.summary)


# ---------------------------------------------------------------------------
class TypeBar(QFrame):
    """Type to Check (T key): typed wording, checked by the same rules as a scanned pack."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("typebar")
        self.setStyleSheet("QFrame#typebar { background: #e3f2fd; border-top: 3px solid #1565c0; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 8, 16, 8)
        lay.setSpacing(4)
        row = QHBoxLayout()
        row.addWidget(label("Type to check:", bold=True, wrap=False))
        self.edit = QLineEdit()
        self.edit.setFont(make_font(config.BODY_PT))
        self.edit.setPlaceholderText("type or paste the wording on the pack")
        self.edit.setClearButtonEnabled(True)
        row.addWidget(self.edit, 1)
        lay.addLayout(row)
        self.status = label(italic=True)
        lay.addWidget(self.status)
        self.set_idle()

    def set_idle(self) -> None:
        self.status.setText("Typed text, not a pack photo: checked by the same rules. ESC closes.")

    def set_result(self, result) -> None:
        if result.state == "FLAGGED":
            text = (f"{result.count('RED')} RED · {result.count('AMBER')} AMBER in the typed text "
                    "(not a pack photo). R print this instead · ESC closes.")
        elif result.state == "NOTHING_FLAGGED":
            text = (f"Nothing flagged by our {result.rule_count} rules in the typed text. "
                    "Not a compliance certificate. ESC closes.")
        else:
            text = "No known English or Malay words typed yet. ESC closes."
        self.status.setText(text)


# ---------------------------------------------------------------------------
class Footer(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: #ffffff; color: #111111; border-top: 2px solid #bdbdbd;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 6, 16, 6)
        self.disclaimer = label(config.FOOTER_TEXT, "footer", bold=True, wrap=True)
        self.icon = QLabel()
        self.icon.setFixedSize(40, 40)
        self.net = label("Network guard: not installed", "footer", wrap=False)
        lay.addWidget(self.disclaimer, 1)
        lay.addWidget(self.icon)
        lay.addWidget(self.net)
        self._render_icon()

    def _render_icon(self) -> None:
        from PySide6.QtSvg import QSvgRenderer
        pm = QPixmap(40, 40)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        QSvgRenderer(QByteArray(OFFLINE_SVG)).render(painter)
        painter.end()
        self.icon.setPixmap(pm)

    def set_network_status(self, ok: bool, text: str) -> None:
        self.net.setText(text)
        self.net.setStyleSheet(f"color: {'#1b5e20' if ok else '#c62828'}; border: none;")
