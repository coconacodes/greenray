"""Offline HTML report (Module 11, S key).

One self-contained file: the frozen frame with the R/A boxes drawn on it is
embedded as base64, the styles are inline, and there are no scripts, fonts,
links or images from anywhere else. Source URLs are printed as text, not
links, so opening the report makes no network request.

Each report records what is needed to reproduce it: the SHA-256 of the frozen
frame, the rulebook version and the SHA-256 of rules.yaml and quotes.json,
the GreenRay version, the time, and the network guard line.

Cards (Rewrite and Prove): after the summary, one printable card per flag, each
on its own page: a crop of the frozen frame (the flag's box plus 8 px) with the
crop's own SHA-256, what to print instead and its re-check status, the evidence
the blanks need, the six-line evidence chain, and the lines GreenRay could not
check. A lawyer or supplier can check one claim from one page.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
from pathlib import Path

import numpy as np
from jinja2 import Environment
from markupsafe import Markup, escape

from . import __version__, config

# BGR colours for the drawn boxes (same as the UI).
_BGR = {"RED": (47, 47, 211), "AMBER": (37, 168, 249), "UNREADABLE": (158, 158, 158)}
_INK = {"RED": (255, 255, 255), "AMBER": (0, 0, 0), "UNREADABLE": (60, 60, 60)}

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GreenRay report {{ stamp }}</title>
<style>
  body { font-family: "Segoe UI", "DejaVu Sans", Arial, sans-serif; margin: 24px auto;
         max-width: 1100px; color: #111; background: #fff; font-size: 17px; line-height: 1.45; }
  h1 { font-size: 30px; margin: 0 0 4px; }
  h2 { font-size: 24px; margin: 28px 0 8px; border-bottom: 2px solid #ddd; }
  .banner { background: #fff3c4; border-left: 6px solid #f9a825; padding: 10px 14px; font-weight: 600; }
  .counts { font-size: 22px; font-weight: 700; margin: 8px 0; }
  .red { color: #d32f2f; } .amber { color: #8d6e00; }
  img { max-width: 100%; border: 1px solid #bbb; }
  table { border-collapse: collapse; width: 100%; margin: 8px 0; }
  th, td { border: 1px solid #ccc; padding: 6px 8px; text-align: left; vertical-align: top; }
  th { background: #f2f2f2; }
  .badge { display: inline-block; padding: 2px 8px; font-weight: 700; }
  .b-RED { background: #d32f2f; color: #fff; } .b-AMBER { background: #f9a825; color: #000; }
  blockquote { margin: 6px 0; padding: 4px 12px; border-left: 4px solid #999; font-style: italic; }
  .mono { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 14px; word-break: break-all; }
  .muted { color: #555; }
  .summary { font-size: 20px; font-weight: 700; background: #eef; padding: 10px 14px; }
  footer { margin-top: 32px; border-top: 2px solid #bbb; padding-top: 10px; }
  .card { break-before: page; page-break-before: always; border: 2px solid #333; padding: 14px 18px;
          margin: 28px 0; }
  .card h3 { font-size: 22px; margin: 0 0 8px; }
  .card h4 { font-size: 18px; margin: 14px 0 4px; }
  .card img.crop { max-height: 220px; }
  .rewrite { font-size: 22px; font-weight: 700; }
  .blank { color: #8d5a00; }
  s.struck { color: #d32f2f; }
  .chain th { width: 110px; }
  @media print { .card { border: none; margin: 0; } details { display: none; } }
</style>
</head>
<body>
<h1>GreenRay report</h1>
<p class="muted">{{ when }} · GreenRay v{{ version }} · prototype</p>
<p class="banner">{{ disclaimer }}</p>
{% if comparison %}
<h2>Comparison (wording only)</h2>
<p class="summary">{{ comparison.summary }}</p>
{% endif %}
{% for pack in packs %}
<h2>{{ pack.name }}: {{ pack.state_text }}</h2>
{% if pack.state == "FLAGGED" %}
<p class="counts"><span class="red">{{ pack.red }} RED</span> · <span class="amber">{{ pack.amber }} AMBER</span></p>
{% elif pack.state == "NOTHING_FLAGGED" %}
<p class="counts">Nothing flagged by our {{ rule_count }} rules. This is not a compliance certificate.
The pack may carry claims our rules do not yet cover.</p>
{% else %}
<p class="counts">Unreadable: {{ pack.unreadable_reason }}</p>
<p>The camera could not read this pack clearly enough, so GreenRay gives no result for it.</p>
{% endif %}
<p><img alt="Frozen frame of {{ pack.name }} with the flagged wording boxed" src="data:image/png;base64,{{ pack.image_b64 }}"></p>
<p class="muted">Boxes: R = RED (restricted wording), A = AMBER (check the evidence), ? = unreadable text.
Frozen frame SHA-256: <span class="mono">{{ pack.sha256 or "none: typed text, not a pack photo" }}</span></p>
{% if pack.flags %}
<table>
<tr><th>#</th><th>Severity</th><th>Wording</th><th>Annex I point · rule</th><th>Why, and what to change</th></tr>
{% for f in pack.flags %}
<tr>
<td>{{ loop.index }}</td>
<td><span class="badge b-{{ f.severity }}">{{ f.letter }} {{ f.badge }}</span></td>
<td><b>“{{ f.matched }}”</b><br><span class="muted">read: “{{ f.phrase }}” (OCR {{ "%.2f"|format(f.confidence) }}{% if f.conf_class == "LOW_CONFIDENCE" %}, low: check the pack{% endif %})</span></td>
<td>Annex I point {{ f.annex_point }}<br><span class="mono">{{ f.rule_id }}</span></td>
<td>{{ f.reason }}
{% if f.context_note %}<br><i>{{ f.context_note }}</i>{% endif %}
<br><b>Fix:</b> {{ f.fix }}
<blockquote>“{{ f.quote }}”</blockquote>
<span class="muted">Source (copy into a browser; not a link): <span class="mono">{{ f.quote_url }}</span></span></td>
</tr>
{% endfor %}
</table>
{% endif %}
<details{% if pack.state != "FLAGGED" %} open{% endif %}><summary>All phrases read ({{ pack.phrases|length }})</summary>
<table>
<tr><th>Confidence</th><th>Class</th><th>Text</th></tr>
{% for p in pack.phrases %}<tr><td>{{ "%.2f"|format(p.confidence) }}</td><td>{{ p.conf_class }}</td><td>{{ p.text }}</td></tr>
{% endfor %}
</table>
</details>
<p class="muted">Frames used: {{ pack.frames_used }}{% if pack.ocr_retry %} · OCR retry: {{ pack.ocr_retry }}{% endif %}
 · OCR {{ "%.2f"|format(pack.ocr_s) }} s · total {{ "%.2f"|format(pack.total_s) }} s</p>
{% endfor %}
{% for pack in packs %}{% for c in pack.cards %}
<section class="card">
<h3>Card {{ loop.index }} of {{ pack.cards|length }} · {{ pack.name }} · <span class="badge b-{{ c.severity }}">{{ c.letter }} {{ c.badge }}</span> “{{ c.matched }}”</h3>
{% if c.crop_b64 %}
<p><img class="crop" alt="Crop of the frozen frame around “{{ c.matched }}”" src="data:image/png;base64,{{ c.crop_b64 }}"></p>
<p class="muted">Crop of the frozen frame: the flag's box plus 8 px. Crop PNG SHA-256: <span class="mono">{{ c.crop_sha }}</span></p>
{% else %}
<p class="muted">No photo: typed text, not a pack photo.</p>
{% endif %}
<h4>Print this instead</h4>
<p class="rewrite"><s class="struck">{{ c.struck }}</s> → {{ c.rewrite }}</p>
<p><i>{{ c.status }}</i></p>
{% if c.evidence %}
<table>
<tr><th>Blank</th><th>Evidence it needs (GreenRay cannot see it)</th></tr>
{% for b, t in c.evidence %}<tr><td class="blank"><b>{{ b }}</b></td><td>{{ t }}</td></tr>
{% endfor %}
</table>
{% endif %}
<h4>Where this flag comes from</h4>
<table class="chain">
{% for k, v in c.chain %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>
{% endfor %}
</table>
<h4>{{ c.not_checked_line }}</h4>
{% if c.not_checked %}<ul>{% for p in c.not_checked %}<li>{{ "%.2f"|format(p.confidence) }} “{{ p.text }}”</li>{% endfor %}</ul>{% endif %}
<p class="muted">{{ disclaimer }}</p>
</section>
{% endfor %}{% endfor %}
<footer>
<p><b>{{ disclaimer }}</b></p>
<table>
<tr><th>Generated</th><td>{{ when }}</td></tr>
<tr><th>GreenRay version</th><td>{{ version }}</td></tr>
<tr><th>Rulebook</th><td>version {{ rulebook_version }} · {{ rule_count }} rules</td></tr>
<tr><th>rules.yaml SHA-256</th><td class="mono">{{ rules_sha }}</td></tr>
<tr><th>quotes.json SHA-256</th><td class="mono">{{ quotes_sha }}</td></tr>
<tr><th>Network</th><td>{{ network }}</td></tr>
</table>
<p class="muted">This file is self-contained: no scripts, fonts or images are loaded from anywhere
else. Legal source: Directive (EU) 2024/825, Annex I, as quoted above.</p>
</footer>
</body>
</html>
"""

STATE_TEXT = {"FLAGGED": "flagged wording", "NOTHING_FLAGGED": "nothing flagged",
              "UNREADABLE": "unreadable"}
REASON_TEXT = {"no_text": "no text was found (nothing longer than 2 letters or digits)",
               "all_below_threshold": f"every phrase read below {config.UNREADABLE_BELOW:.2f} confidence",
               "low_confidence": f"nothing reached {config.READABLE_FROM:.2f} confidence",
               "partly_unreadable": (f"some lines stayed below {config.READABLE_FROM:.2f} confidence, "
                                     "so GreenRay will not say nothing was flagged"),
               "image_too_small": "the image is too small to hold readable text",
               "no_words": ("the text read does not look like English or Malay words "
                            "(probably a blurred or shaken photo)")}


def file_sha256(path: Path) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return "(missing)"


def annotate(image: np.ndarray, flags: list[dict], unreadable: list[dict]) -> np.ndarray:
    """Copy of the frame with R/A boxes and letter tabs drawn (grey ? for unreadable text)."""
    import cv2
    out = image.copy()
    h, w = out.shape[:2]
    thick = max(2, round(w / 400))
    scale = max(0.5, w / 1600)
    entries = [(f"{config.SEVERITY_LETTER[f['severity']]}{i}", f["severity"], f["box"])
               for i, f in enumerate(flags, 1)]
    entries += [("?", "UNREADABLE", p["box"]) for p in unreadable]
    for text, sev, box in entries:
        x1, y1, x2, y2 = (int(round(v)) for v in box)
        cv2.rectangle(out, (x1, y1), (x2, y2), _BGR[sev], thick)
        (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
        tx = max(0, x1 - tw - 10 - thick)
        ty = max(0, y1)
        cv2.rectangle(out, (tx, ty), (tx + tw + 10, ty + th + base + 8), _BGR[sev], -1)
        cv2.putText(out, text, (tx + 5, ty + th + 4), cv2.FONT_HERSHEY_SIMPLEX, scale,
                    _INK[sev], thick, cv2.LINE_AA)
    return out


def _png_b64(image: np.ndarray) -> str:
    import cv2
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("could not encode the frame as PNG")
    return base64.b64encode(buf.tobytes()).decode("ascii")


CROP_PAD_PX = 8


def crop_png(image: np.ndarray, box, pad: int = CROP_PAD_PX) -> tuple[bytes, str]:
    """PNG bytes of the frame around a box (plus pad px), and their SHA-256."""
    import cv2
    h, w = image.shape[:2]
    x1, y1, x2, y2 = box
    x1, y1 = max(0, int(np.floor(x1)) - pad), max(0, int(np.floor(y1)) - pad)
    x2, y2 = min(w, int(np.ceil(x2)) + pad), min(h, int(np.ceil(y2)) + pad)
    if x2 <= x1 or y2 <= y1:
        x1, y1, x2, y2 = 0, 0, w, h
    ok, buf = cv2.imencode(".png", image[y1:y2, x1:x2])
    data = buf.tobytes() if ok else b""
    return data, hashlib.sha256(data).hexdigest()


def rewrite_markup(text: str | None) -> Markup:
    """The rewrite with its [blanks] in amber; everything escaped."""
    import re
    if not text:
        return Markup("<i>(no rewrite shown)</i>")
    return Markup("").join(Markup('<b class="blank">{}</b>').format(part) if part.startswith("[")
                           else escape(part) for part in re.split(r"(\[[^\]]*\])", text) if part)


def cards(result, rules_sha: str) -> list[dict]:
    """One printable card per flag (Rewrite and Prove)."""
    from .rewrite import evidence_chain, for_flag, not_checked, not_checked_line
    if not config.REWRITE_ENABLED or result.state != "FLAGGED":
        return []
    out = []
    missed = not_checked(result)
    for i, f in enumerate(result.flags):
        rw = for_flag(result.rewrites, i)
        crop_b64 = crop_sha = ""
        if getattr(result, "source", "image") != "typed":
            data, crop_sha = crop_png(result.image, f["box"])
            crop_b64 = base64.b64encode(data).decode("ascii")
        out.append({"severity": f["severity"], "letter": config.SEVERITY_LETTER[f["severity"]],
                    "badge": config.SEVERITY_BADGE[f["severity"]], "matched": f["matched"],
                    "crop_b64": crop_b64, "crop_sha": crop_sha,
                    "struck": " / ".join(rw.struck) if rw else f["matched"],
                    "rewrite": rewrite_markup(rw.text if rw else None),
                    "rewrite_text": rw.text if rw else None,
                    "status": rw.status_line if rw else "", "evidence": rw.evidence if rw else [],
                    "chain": evidence_chain(f, result, rules_sha),
                    "not_checked_line": not_checked_line(result), "not_checked": missed})
    return out


def _pack(result, name: str, rules_sha: str = "") -> dict:
    flagged = result.state == "FLAGGED"
    flags = []
    for f in result.flags if flagged else []:
        flags.append({**f, "letter": config.SEVERITY_LETTER[f["severity"]],
                      "badge": config.SEVERITY_BADGE[f["severity"]]})
    return {
        "cards": cards(result, rules_sha or file_sha256(config.RULES_PATH)),
        "name": name, "state": result.state, "state_text": STATE_TEXT.get(result.state, result.state),
        "red": result.count("RED"), "amber": result.count("AMBER"),
        "unreadable_reason": REASON_TEXT.get(result.unreadable_reason, result.unreadable_reason),
        "image_b64": _png_b64(annotate(result.image, result.flags if flagged else [],
                                       result.unreadable_phrases)),
        "sha256": result.image_sha256, "flags": flags, "phrases": result.phrases,
        "frames_used": result.frames_used, "ocr_retry": ", ".join(result.ocr_retry),
        "ocr_s": result.seconds.get("ocr", 0.0), "total_s": result.seconds.get("total", 0.0),
    }


def render(results, comparison=None, now: dt.datetime | None = None) -> str:
    """HTML for one result, or for the two results of a comparison."""
    from . import network_guard
    if not isinstance(results, (list, tuple)):
        results = [results]
    now = now or dt.datetime.now()
    names = ["Pack A", "Pack B"] if len(results) == 2 else [
        "Typed text" if getattr(results[0], "source", "image") == "typed" else "Pack"]
    first = results[0]
    rules_sha = file_sha256(config.RULES_PATH)
    env = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
    html = env.from_string(TEMPLATE).render(
        stamp=now.strftime("%Y-%m-%d %H:%M:%S"), when=now.strftime("%Y-%m-%d %H:%M:%S"),
        version=__version__, disclaimer=config.FOOTER_TEXT, comparison=comparison,
        packs=[_pack(r, n, rules_sha) for r, n in zip(results, names)],
        rulebook_version=first.rulebook_version, rule_count=first.rule_count,
        rules_sha=rules_sha, quotes_sha=file_sha256(config.QUOTES_PATH),
        network=network_guard.summary_line())
    check_forbidden(html)
    return html


def check_forbidden(text: str) -> None:
    low = text.lower()
    bad = [w for w in config.FORBIDDEN_VERDICT_WORDS if w in low]
    if bad:
        raise ValueError(f"report would contain forbidden wording: {bad}")


def report_path(out_dir: Path | None = None, now: dt.datetime | None = None) -> Path:
    out_dir = Path(out_dir or config.REPORTS_DIR)
    now = now or dt.datetime.now()
    base = now.strftime("%Y-%m-%d_%H-%M-%S")
    path = out_dir / f"{base}.html"
    k = 2
    while path.exists():                       # two saves in the same second
        path = out_dir / f"{base}_{k}.html"
        k += 1
    return path


def save_report(results, comparison=None, out_dir: Path | None = None,
                now: dt.datetime | None = None) -> Path:
    """Write the report to reports/YYYY-MM-DD_HH-MM-SS.html and return its path."""
    now = now or dt.datetime.now()
    html = render(results, comparison, now)
    path = report_path(out_dir, now)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
