#!/usr/bin/env python3
"""Render index.md (structured HTML blocks) into a standalone index.html project page.

index.md stays the single source of truth for the example cards (ordering, prompts,
captions, judge notes). This script wraps them in a project-page layout: hero, teaser,
abstract, dataset figure, method figure, then one tabbed player per results section.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "index.md"
OUT = ROOT / "index.html"

TITLE = "AVIO"
SUBTITLE = "Learning to Add and Remove Sounding Objects in Audiovisual Scenes"
ARXIV_URL = "https://arxiv.org/abs/2609.36503"
DATASET_URL = "https://huggingface.co/datasets/WitneyWW/AVIOBench"
CKPT_URL = "https://huggingface.co/WitneyWW/javisdit-0904-fpsfix-ckpts"
REPO_URL = "https://github.com/wx83/AVIO-Object-Level-Addition-and-Removal-for-Audiovisual-Scenes"

AUTHORS = [
    ("Weihan Xu", "1,2"), ("Kan Jen Cheng", "3"), ("Koichi Saito", "5"), ("Jingyu Shi", "6"), ("Tingle Li", "4"),
    ("Yisi Liu", "4"), ("Liming Wang", "2"), ("Masato Ishii", "5"), ("Takashi Shibuya", "5"),
    ("Gopala Anumanchipalli", "4"), ("Paul Pu Liang", "2"),
]
AFFILIATIONS = [
    "University of Washington", "Massachusetts Institute of Technology", "University of Maryland, College Park",
    "University of California, Berkeley", "Sony Research", "Independent Researcher",
]

ABSTRACT = [
    "Adding or removing a sounding object requires coordinated changes to visual content and sound while "
    "preserving the surrounding scene, yet paired supervision for such edits is scarce. We introduce "
    "<strong>AVIOBench</strong>, 37.9 hours of paired audiovisual examples spanning 1,878 target-object names, "
    "built by an automated pipeline that links each object's visual presence and sound through a shared identity "
    "and mask. On it we train <strong>AVIO</strong>, which adapts a pretrained text-to-audiovisual generator "
    "through source-conditioned feature modulation to add and remove objects from an object name, with an "
    "optional reference frame for appearance and placement control.",
]

TEASER_CAPTION = (
    "<strong>AVIO</strong> adds a donkey with its braying (a) and removes a lion with its roaring (b), "
    "while the rest of the scene and soundtrack are preserved."
)
DATASET_CAPTION = (
    "<strong>AVIOBench pipeline.</strong> The sounding object is segmented and inpainted out (SAM 3, EffectErase) "
    "and its sound separated out (SAM-Audio, best of several prompts and seeds). Automatic filters drop unreliable "
    "candidates and the pair is jointly refined."
)
METHOD_LEAD = (
    "A pretrained text-to-audiovisual DiT (JavisDiT++) is conditioned on the source clip through "
    "<strong>source-conditioned feature modulation</strong>; one model learns both addition and removal."
)
METHOD_CAPTION = (
    "<strong>Overview of AVIO.</strong> A reference-guided curriculum increases first-frame dropout during "
    "training, so the same model serves text-only and first-frame-conditioned editing."
)

EVAL_HTML = """
<p class="lead">A judge that sees only the edited clip cannot tell editing from destruction. Ours sees the <strong>source and
the edit</strong>, answers the same questions as the human raters, and was frozen before any human label existed.</p>

<div class="three">
  <div class="box"><h4>Inputs</h4><p>Source clip, edited clip, object name; the reference frame for addition. 8 fps with audio,
    Gemini at temperature 0, evidence first, fixed JSON.</p></div>
  <div class="box"><h4>Questions</h4><p>Visual edit, acoustic edit, visual and audio preservation, artifact severity; then
    <em>is there a checkable event?</em> and only if so <em>is it synchronised?</em></p></div>
  <div class="box"><h4>Core success</h4><p>All four edit and preservation questions pass and no artifact is Major.
    Synchronisation is reported only on top of core success.</p></div>
</div>

<h3>Judge verdicts on sampled outputs</h3>
<p class="muted note">Each example shows the human majority, the source-aware judge, and the synchronisation verdict of
the submission's single-clip judge. Click an example to play it.</p>
{{JUDGE_EXAMPLES}}

<h3>Why the single-clip judge was not enough</h3>
<table class="tbl">
  <thead><tr><th>Finding</th><th>Single-clip judge</th><th>Source-aware judge</th></tr></thead>
  <tbody>
    <tr><td><strong>Destroyed outputs scored as success</strong> (cross-attention ablation).</td>
        <td>Above the main model: removal VES 68 vs 40, sync 90 vs 86.</td>
        <td>Preservation 1 %, Major artifact 100 %, core 0 %.</td></tr>
    <tr><td><strong>Sync passed by default</strong> when nothing can be checked.</td>
        <td>55–82 % of "synchronised" verdicts; test–retest κ 0.34.</td>
        <td>Checkable event reported separately.</td></tr>
    <tr><td><strong>Unchanged clips look consistent.</strong></td>
        <td>A baseline that edits 9 % of clips has the highest sync rate.</td>
        <td>Sync counted only with core success.</td></tr>
  </tbody>
</table>

<h3>Agreement with blinded human raters</h3>
<p class="muted note">86 outputs, 10 raters blind to system identity, strict majority. κ and agreement, removal / addition.</p>
<table class="tbl num">
  <thead><tr><th class="l">Question</th><th>κ</th><th>Agreement %</th><th>Judge passes, raters fail %</th></tr></thead>
  <tbody>
    <tr><td>Visual edit</td><td>0.60 / 0.29</td><td>80 / 74</td><td>18 / 0</td></tr>
    <tr><td>Acoustic edit</td><td>0.52 / 0.32</td><td>82 / 74</td><td>10 / 33</td></tr>
    <tr><td>Visual preservation</td><td>0.70 / 0.27</td><td>85 / 82</td><td>7 / 50</td></tr>
    <tr><td>Major visual artifact</td><td>0.80 / 0.27</td><td>90 / 80</td><td>0 / 33</td></tr>
    <tr><td><strong>Core success</strong></td><td><strong>0.63 / 0.42</strong></td><td><strong>93 / 70</strong></td><td><strong>3 / 12</strong></td></tr>
  </tbody>
</table>
<p class="muted note">Good agreement on removal; stricter than the raters on addition, so its errors are mostly missed
successes. Audio-artifact ratings do not agree even between raters, so audio quality is reported with FAD / KL / LSD.</p>

<h3>Full test set</h3>
<p class="muted note">1,425 clips. Pseudo-targets bound what any model trained on them can reach; removal targets usually keep
the object's sound, a limit of current audio separation.</p>
<table class="tbl num">
  <thead><tr><th class="l">Task</th><th class="l">System</th><th>Core success %</th><th>Checkable event %</th><th>Synchronised, among checkable %</th><th>Verified consistency %</th></tr></thead>
  <tbody>
    <tr><td class="l"><strong>Removal</strong></td><td class="l">Pseudo-target</td><td>4.8</td><td>69.1</td><td>11.0</td><td>0.7</td></tr>
    <tr><td></td><td class="l">AVIO</td><td>0.9</td><td>71.7</td><td>19.7</td><td>0.0</td></tr>
    <tr><td></td><td class="l">InstructAV2AV</td><td>1.1</td><td>82.9</td><td>30.6</td><td>0.1</td></tr>
    <tr><td class="l"><strong>Addition</strong></td><td class="l">Pseudo-target</td><td>43.6</td><td>95.9</td><td>89.5</td><td>41.4</td></tr>
    <tr><td></td><td class="l">AVIO</td><td>5.5</td><td>87.7</td><td>35.4</td><td>5.0</td></tr>
    <tr><td></td><td class="l">InstructAV2AV</td><td>2.4</td><td>89.5</td><td>17.7</td><td>1.8</td></tr>
  </tbody>
</table>
"""

AGENT_EXAMPLES = [
    # suite, clip id, instruction, {system: (object, sound, scene, other, core_votes)}
    ("remove", "rD6Nmmy_uR8", "Remove the dog.",
     {"avio": "✓✓✗✓|0", "tool_harness": "✓✓✓✓|3", "pure_code": "✓✓✓✓|3"}),
    ("remove", "eEVeGx7Gzuo_000104", "Remove the birds.",
     {"avio": "✓✗✓✓|0", "tool_harness": "✓✓✓✓|3", "pure_code": "✓✗✓✓|1"}),
    ("add", "QDqBJwoQcNY_000080", "Add the guinea fowl.",
     {"avio": "✗✓✓✗|0", "tool_harness": "✓✓✓✓|3", "pure_code": "✓✓✓✓|3"}),
    ("add", "faFZzzkn5Qs_000030", "Add the birds.",
     {"avio": "✗✓✗✗|0", "tool_harness": "✓✓✓✓|2", "pure_code": "✓✓✓✓|3"}),
]
HARD_EXAMPLES = [
    ("hard", "two_dogs_occlusion", "Remove the dog that barks and its barking.", "barking dog of two",
     {"avio": "✗✓✗✓|0", "tool_harness": "✓✓✓✓|3", "pure_code": "✗✓✓✓|0"}),
    ("hard", "dogs_both_bark", "Remove the dog on the left and its barking.", "left dog, both bark",
     {"avio": "✗✗✗✗|0", "tool_harness": "✓✓✓✗|0", "pure_code": "✓✗✓✓|0"}),
    ("hard", "two_clappers", "Remove the person on the left and the sound of his clapping.", "left clapper",
     {"avio": "✗✓✗✗|0", "tool_harness": "✓✗✓✓|0", "pure_code": "✓✓✓✗|0"}),
    ("hard", "two_basketballs", "Remove the basketball on the right and the sound of its bounces.", "right basketball",
     {"avio": "✓✓✗✗|0", "tool_harness": "✓✗✓✓|0", "pure_code": "✓✗✓✓|0"}),
    ("hard", "two_guitars", "Remove the guitarist on the left together with his guitar and the sound of his guitar.", "left guitarist",
     {"avio": "✗✓✓✓|0", "tool_harness": "✓✓✗✓|0", "pure_code": "✓✗✓✓|0"}),
    ("hard", "two_scooters", "Remove the scooter that rides away, with its rider and its engine sound.", "scooter riding away",
     {"avio": "✗✗✓✓|0", "tool_harness": "✓✗✓✓|0", "pure_code": "✓✓✓✓|3"}),
    ("hard", "gravel_walker", "Remove the person and the sounds the person makes.", "walker on gravel",
     {"avio": "✓✓✗✗|0", "tool_harness": "✓✓✓✓|3", "pure_code": "✓✓✓✓|3"}),
]
AGENT_SYS = [("avio", "AVIO", "ours"), ("tool_harness", "Tool harness", "agent"), ("pure_code", "Pure code", "agent")]
AGENT_SUITE = {"remove": ("R", "Remove"), "add": ("A", "Add"), "hard": ("H", "Hard scene")}


def render_agent_examples(examples):
    btns, cards = [], []
    for i, ex in enumerate(examples):
        suite, vid, instr, verd = ex[0], ex[1], ex[2], ex[-1]
        tag, _ = AGENT_SUITE[suite]
        short = ex[3] if len(ex) == 5 else instr.rstrip(".").replace("Remove the ", "").replace("Add the ", "")
        btns.append(f'<button type="button" class="tab" role="tab" aria-selected="{"true" if i == 0 else "false"}" data-i="{i}"><span class="t">{tag}</span>{html.escape(short)}</button>')
        figs = [f'<figure class="fig input"><div class="vwrap"><video playsinline preload="none" data-src="samples/agents/{suite}__{vid}__source.mp4"></video>'
                f'<button class="solo" type="button" title="Hear this clip" aria-label="Hear this clip"></button></div><figcaption><span class="lbl">Input</span></figcaption></figure>']
        if suite == "add":
            figs.append(f'<figure class="fig"><div class="vwrap img"><img src="samples/agents/add__{vid}__reference.jpg" alt="Reference frame" loading="lazy"></div><figcaption><span class="lbl">First frame</span></figcaption></figure>')
        for key, name, role in AGENT_SYS:
            marks, votes = verd[key].split("|")
            labels = ["object", "sound", "scene kept", "other sounds kept"]
            v = " ".join(f'<i class="{"ok" if m == "✓" else "bad"}">{m}</i>{l}' for m, l in zip(marks, labels))
            core = f'<span class="chip {"ok" if int(votes) >= 2 else "bad"}">core {votes}/3</span>'
            figs.append(f'<figure class="fig {role}"><div class="vwrap"><video playsinline preload="none" data-src="samples/agents/{suite}__{vid}__{key}.mp4"></video>'
                        f'<button class="solo" type="button" title="Hear this clip" aria-label="Hear this clip"></button></div>'
                        f'<figcaption><span class="lbl">{name}</span><span class="sub marks">{v}</span>{core}</figcaption></figure>')
        cards.append(f'<article class="card {"add" if suite == "add" else "rm"}"{" hidden" if i else ""}>'
                     f'<header class="card-h"><span class="tag">{tag}</span><h4 class="prompt">{html.escape(instr)}</h4>'
                     f'<button type="button" class="playall" aria-label="Play all clips together">'
                     f'<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor"/></svg><span>Play all</span></button></header>'
                     f'<div class="grid c{len(figs)}">{"".join(figs)}</div></article>')
    return f'<div class="player"><div class="tabs clips" role="tablist">{"".join(btns)}</div><div class="stage">{"".join(cards)}</div></div>'


UPDATE_HTML = """
<div class="upd-head"><span class="pill">Project update · December 2026</span>
<h2>Two agentic alternatives to a trained editor</h2>
<p class="lead">Instead of one network, a language-model agent does the edit. We tried two ways and scored them with the same
source-aware judge as AVIO, on the clips of the human study plus seven generated hard scenes.</p></div>

<div class="two">
  <div class="box flow">
    <h4>1 · Tool harness</h4>
    <p>The agent calls perception and editing tools and cannot see or hear by itself. A video+audio verifier compares each
    candidate with the source; the agent retries within a fixed budget.</p>
    <div class="diagram">
      <span class="nd in">clip + instruction</span><span class="ar">→</span>
      <span class="nd ag">agent</span><span class="ar">⇄</span>
      <span class="nd tl">SAM&nbsp;3 · ROSE · SAM-Audio<br>VACE · MMAudio</span><span class="ar">→</span>
      <span class="nd vf">verifier</span><span class="ar">→</span><span class="nd out">edit</span>
    </div>
  </div>
  <div class="box flow">
    <h4>2 · Pure code</h4>
    <p>The agent has no learned model at all. It writes Python (OpenCV, NumPy, SciPy) in a sandbox: it reconstructs the
    clip as layers and stems, removes or inserts the object layer, and renders the result.</p>
    <div class="diagram">
      <span class="nd in">clip + instruction</span><span class="ar">→</span>
      <span class="nd ag">agent writes code</span><span class="ar">→</span>
      <span class="nd tl">background plate · object layer<br>audio stems</span><span class="ar">→</span>
      <span class="nd out">re-render</span>
    </div>
  </div>
</div>

<h3>Core success, majority of three judgements</h3>
<table class="tbl num">
  <thead><tr><th class="l">System</th><th>Removal (11)</th><th>Addition (11)</th><th>Hard scenes (7)</th><th>Per clip</th></tr></thead>
  <tbody>
    <tr><td class="l">AVIO (256², paper model)</td><td>0</td><td>1</td><td>0</td><td>18 s on one H100</td></tr>
    <tr><td class="l">InstructAV2AV fine-tuned</td><td>0</td><td>4</td><td>–</td><td></td></tr>
    <tr><td class="l">Tool harness</td><td>2</td><td>6</td><td>2</td><td>≈ 11 min, $0.2–0.4</td></tr>
    <tr><td class="l">Pure code</td><td>2</td><td>7</td><td>2</td><td>3–5 min CPU, $1.4–2.5</td></tr>
    <tr><td class="l">Pseudo-target / real clip</td><td>3</td><td>6</td><td>–</td><td></td></tr>
  </tbody>
</table>
<p class="muted note">Both agents remove the object and keep the scene more often than the trained models; on the hard
scenes the tool harness removes the right one of two similar sources in 7 of 7. Sound removal stays weak for every system.
Caveats: pure-code addition is a pasted cut-out that the judge does not penalise, counts are small, one agent run per clip.</p>

<h3>Examples from the human-study clips</h3>
{{AGENT_EXAMPLES}}

<h3>Hard scenes: where the two kinds of system differ</h3>
<p class="muted note">Seven generated clips with two similar sources. The instruction picks one by position or behaviour
(“the dog on the left”, “the scooter that rides away”); the other source and its sound must stay.</p>
<table class="tbl">
  <thead><tr><th></th><th>Native multimodal model (AVIO)</th><th>Agentic systems</th></tr></thead>
  <tbody>
    <tr><td><strong>How the target is found</strong></td><td>Implicitly, from text conditioning learned on object names; “the left one” is outside its training.</td><td>Explicitly: the agent grounds the phrase, segments one instance, and checks the result against the source.</td></tr>
    <tr><td><strong>Audio</strong></td><td>Video and audio are denoised jointly in one pass.</td><td>Separation is a separate tool call; same-class sounds (two barks) are the hard part.</td></tr>
    <tr><td><strong>On the 7 scenes</strong></td><td>Right target removed 2 / 7; major visual artifact in 7 / 7; core 0.</td><td>Right target removed 7 / 7 (tool harness) and 6 / 7 (pure code); scene kept 6–7 / 7; core 2 / 7 each.</td></tr>
    <tr><td><strong>Cost</strong></td><td>18 s, no language-model calls.</td><td>5–11 min and $0.4–2.5 per clip; one failed tool step can sink the clip.</td></tr>
  </tbody>
</table>
{{HARD_EXAMPLES}}
"""

# Page order of the index.md top-level sections, with the static blocks slotted in.
SECTION_ORDER = ["dataset", "best-results", "joint", "unimodal", "more", "failures"]
SECTION_TITLE = {
    "dataset": "AVIOBench Dataset",
    "best-results": "Results",
    "joint": "Comparison with Joint Audiovisual Editing Baselines",
    "unimodal": "Comparison with Unimodal Editing Baselines",
    "more": "More Examples",
    "failures": "Failure Cases",
}
NAV_LABEL = {
    "dataset": "Dataset", "best-results": "Results", "joint": "Joint baselines",
    "unimodal": "Unimodal baselines", "more": "More examples", "failures": "Failures",
}

RE_H = re.compile(r'<h([123]) id="([^"]+)"><span class="num">([^<]*)</span>(.*?)</h\1>')
RE_DESC = re.compile(r'<p class="desc"[^>]*>(.*?)</p>')
RE_EX = re.compile(r'<div class="ex"><span class="tag">([^<]+)</span><p class="prompt">(.*?)</p><div class="row (c\d)">(.*?)</div>(?:<p class="why">(.*?)</p>)?</div>$')
RE_FIG = re.compile(r'<figure( class="[^"]*")?>(.*?)</figure>')
RE_MEDIA = re.compile(r'<(video|audio)([^>]*)src="([^"]+)"[^>]*>')
RE_CAP = re.compile(r'<figcaption><b>([^<]*)</b>(?:<br><span>([^<]*)</span>)?</figcaption>')
RE_PROMPT = re.compile(r'^(.*?)<q>(.*?)</q>$')


def parse(text):
    intro = None
    nodes = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = RE_H.match(line)
        if m:
            nodes.append({"kind": "h", "level": int(m[1]), "id": m[2], "num": m[3].strip(), "title": m[4].strip()})
            continue
        m = RE_DESC.match(line)
        if m:
            if not nodes:
                intro = m[1]
            else:
                nodes.append({"kind": "desc", "html": m[1]})
            continue
        m = RE_EX.match(line)
        if m:
            tag, prompt, cols, figs_html, why = m.groups()
            pm = RE_PROMPT.match(prompt)
            verb, obj = (pm[1].strip(), pm[2]) if pm else (prompt, "")
            figs = []
            for fm in RE_FIG.finditer(figs_html):
                body = fm[2]
                mm = RE_MEDIA.search(body)
                cm = RE_CAP.search(body)
                figs.append({"kind": mm[1], "src": mm[3], "muted": " muted" in mm[2], "label": cm[1], "sub": cm[2] or ""})
            nodes.append({"kind": "ex", "tag": tag, "verb": verb, "obj": obj, "cols": int(cols[1]), "figs": figs, "why": why})
    return intro, nodes


def tree(nodes):
    """Nest the flat node list: each heading owns its descs, examples and sub-headings."""
    root = {"children": [], "desc": [], "ex": []}
    stack = [(0, root)]
    for n in nodes:
        if n["kind"] == "h":
            node = dict(n, children=[], desc=[], ex=[])
            while stack[-1][0] >= n["level"]:
                stack.pop()
            stack[-1][1]["children"].append(node)
            stack.append((n["level"], node))
        elif n["kind"] == "desc":
            stack[-1][1]["desc"].append(n["html"])
        else:
            stack[-1][1]["ex"].append(n)
    return root


ROLE = {"Ours": "ours", "Reference": "ref", "Input": "input", "Original clip": "input", "Edited clip": "ref", "Object mask": "mask"}
TAG_KIND = {"R": "rm", "A": "add", "D": "data", "F": "fail"}


def render_fig(f):
    role = ROLE.get(f["label"], "base")
    sub = f'<span class="sub">{html.escape(f["sub"])}</span>' if f["sub"] else ""
    if f["kind"] == "audio":
        media = f'<audio controls preload="none" data-src="{f["src"]}"></audio>'
    else:
        muted = " muted" if f["muted"] else ""
        media = (f'<div class="vwrap"><video playsinline preload="none"{muted} data-src="{f["src"]}"></video>'
                 f'<button class="solo" type="button" title="Hear this clip" aria-label="Hear this clip"></button>'
                 f'{"<span class=badge>silent</span>" if f["muted"] else ""}</div>')
    return (f'<figure class="fig {role}{" au" if f["kind"] == "audio" else ""}">{media}'
            f'<figcaption><span class="lbl">{html.escape(f["label"])}</span>{sub}</figcaption></figure>')


def render_card(n, hidden):
    kind = TAG_KIND.get(n["tag"][0], "base")
    audio_only = all(f["kind"] == "audio" for f in n["figs"])
    figs = "".join(render_fig(f) for f in n["figs"])
    why = f'<blockquote class="why"><span class="who">Judge</span>{n["why"].replace("<b>Judge:</b> ", "", 1)}</blockquote>' if n["why"] else ""
    return (f'<article class="card {kind}{" audio" if audio_only else ""}"{" hidden" if hidden else ""}>'
            f'<header class="card-h"><span class="tag">{n["tag"]}</span>'
            f'<h4 class="prompt"><span class="verb">{n["verb"]}</span> <q>{n["obj"]}</q></h4>'
            f'<button type="button" class="playall" aria-label="Play all clips together">'
            f'<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor"/></svg><span>Play all</span></button></header>'
            f'<div class="grid c{n["cols"]}">{figs}</div>{why}</article>')


def clip_label(n):
    obj = re.sub(r"<[^>]+>", "", n["obj"])
    return f'<span class="t">{html.escape(n["tag"])}</span>{html.escape(obj)}'


def render_player(exs):
    """One stage with clip buttons: only the selected example is shown (and loaded)."""
    if not exs:
        return ""
    btns = "".join(
        f'<button type="button" class="tab" role="tab" aria-selected="{"true" if i == 0 else "false"}" data-i="{i}">{clip_label(n)}</button>'
        for i, n in enumerate(exs))
    cards = "".join(render_card(n, i > 0) for i, n in enumerate(exs))
    return f'<div class="player"><div class="tabs clips" role="tablist">{btns}</div><div class="stage">{cards}</div></div>'


def render_group(node, depth):
    """Headings below a top-level section become tabs (level 2) and stacked blocks (level 3)."""
    out = []
    kids = node["children"]
    if kids and depth == 1:
        btns = "".join(
            f'<button type="button" class="tab" role="tab" aria-selected="{"true" if i == 0 else "false"}" data-panel="{k["id"]}">{k["title"]}</button>'
            for i, k in enumerate(kids))
        out.append(f'<div class="tabs panels" role="tablist">{btns}</div>')
        for i, k in enumerate(kids):
            out.append(f'<div class="panel" id="{k["id"]}"{"" if i == 0 else " hidden"}>')
            out += [f'<p class="muted note">{d}</p>' for d in k["desc"]]
            out.append(render_player(k["ex"]))
            out.append(render_group(k, depth + 1))
            out.append("</div>")
    else:
        for k in kids:
            out.append(f'<div class="sub" id="{k["id"]}"><h3>{k["title"]}</h3>')
            out += [f'<p class="muted note">{d}</p>' for d in k["desc"]]
            out.append(render_player(k["ex"]))
            out.append(render_group(k, depth + 1))
            out.append("</div>")
    return "".join(out)


JUDGE_FIELDS = [("V", "Visual edit"), ("A", "Acoustic edit"), ("P_visual", "Visual pres."), ("P_audio", "Audio pres."),
                ("artifact_visual", "Vis. artifact"), ("artifact_audio", "Aud. artifact"), ("core", "Core")]


def chip(val, kind):
    """val: human 1/0/None, judge Pass/Fail/Uncertain/NA, artifact None/Minor/Major."""
    if kind == "human":
        txt, cls = {1: ("Pass", "ok"), 0: ("Fail", "bad")}.get(val, ("split", "na"))
    elif kind == "artifact":
        txt, cls = (val, "bad" if val == "Major" else "ok") if val else ("–", "na")
    else:
        txt, cls = {"Pass": ("Pass", "ok"), "Fail": ("Fail", "bad"), "Yes": ("Yes", "ok"), "No": ("No", "bad")}.get(val, (val or "–", "na"))
    return f'<span class="chip {cls}">{txt}</span>'


def render_judge_examples():
    path = ROOT / "judge_examples.json"
    if not path.is_file():
        return ""
    exs = json.loads(path.read_text())
    btns, cards = [], []
    for i, e in enumerate(exs):
        verb = "Remove" if e["task"] == "removal" else "Add"
        btns.append(f'<button type="button" class="tab" role="tab" aria-selected="{"true" if i == 0 else "false"}" data-i="{i}">'
                    f'<span class="t">{"R" if e["task"] == "removal" else "A"}</span>{html.escape(e["text"])}</button>')
        figs = [f'<figure class="fig input"><div class="vwrap"><video playsinline preload="none" data-src="{e["src"]}"></video>'
                f'<button class="solo" type="button" title="Hear this clip" aria-label="Hear this clip"></button></div>'
                f'<figcaption><span class="lbl">Input</span></figcaption></figure>']
        if e.get("ref"):
            figs.append(f'<figure class="fig"><div class="vwrap img"><img src="{e["ref"]}" alt="Reference frame" loading="lazy"></div>'
                        f'<figcaption><span class="lbl">First frame</span></figcaption></figure>')
        role = "ours" if e["method"] == "AVIO" else "base"
        figs.append(f'<figure class="fig {role}"><div class="vwrap"><video playsinline preload="none" data-src="{e["out"]}"></video>'
                    f'<button class="solo" type="button" title="Hear this clip" aria-label="Hear this clip"></button></div>'
                    f'<figcaption><span class="lbl">{html.escape(e["method"])}</span></figcaption></figure>')
        j = e["judge"]
        judge_core = "Pass" if all(j[k] == "Pass" for k in ["V", "A", "P_visual"]) and j["P_audio"] in ("Pass", "NA") \
            and j["artifact_visual"] != "Major" and j["artifact_audio"] != "Major" else "Fail"
        head = "".join(f"<th>{lbl}</th>" for _, lbl in JUDGE_FIELDS)
        hrow = "".join(f"<td>{chip(e['human'][k], 'human')}</td>" for k, _ in JUDGE_FIELDS)
        jrow = "".join(f"<td>{chip(judge_core if k == 'core' else j[k], 'artifact' if k.startswith('artifact') else 'judge')}</td>" for k, _ in JUDGE_FIELDS)
        old = e.get("old") or {}
        sync_j = j["consistency_label"] if j["consistency_verifiable"] == "Yes" else "no checkable event"
        verdicts = (f'<table class="verdicts"><thead><tr><th></th>{head}<th>Synchronised</th></tr></thead><tbody>'
                    f'<tr><th>Raters ({e["n_raters"]})</th>{hrow}<td><span class="chip na">not asked</span></td></tr>'
                    f'<tr><th>Source-aware judge</th>{jrow}<td>{chip(sync_j, "judge")}</td></tr>'
                    f'<tr><th>Single-clip judge</th><td colspan="{len(JUDGE_FIELDS)}" class="dim">not source-aware: no preservation or artifact questions</td>'
                    f'<td>{chip(old.get("q3"), "judge")}</td></tr></tbody></table>')
        notes = []
        if e.get("judge_notes") and e["judge_notes"].lower() != "none":
            notes.append(f'<p class="ev"><b>Judge:</b> {html.escape(e["judge_notes"])}</p>')
        if old.get("q3_reason"):
            notes.append(f'<p class="ev"><b>Single-clip judge on sync:</b> “{html.escape(old["q3_reason"])}”</p>')
        cards.append(f'<article class="card {"rm" if e["task"] == "removal" else "add"}"{" hidden" if i else ""}>'
                     f'<header class="card-h"><span class="tag">{"R" if e["task"] == "removal" else "A"}</span>'
                     f'<h4 class="prompt"><span class="verb">{verb}</span> <q>{html.escape(e["text"])}</q></h4>'
                     f'<button type="button" class="playall" aria-label="Play all clips together">'
                     f'<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor"/></svg><span>Play all</span></button></header>'
                     f'<div class="grid c{len(figs)}">{"".join(figs)}</div>{verdicts}{"".join(notes)}</article>')
    return f'<div class="player"><div class="tabs clips" role="tablist">{"".join(btns)}</div><div class="stage">{"".join(cards)}</div></div>'


def render_section(sec, soft, extra_top=""):
    lead = "".join(f'<p class="lead">{d}</p>' for d in sec["desc"])
    body = render_player(sec["ex"]) + render_group(sec, 1)
    return (f'<section id="{sec["id"]}"{" class=soft" if soft else ""}><div class="wrap">'
            f'<h2>{SECTION_TITLE.get(sec["id"], sec["title"])}</h2>{lead}{extra_top}{body}</div></section>')


def render(intro, nodes):
    root = tree(nodes)
    secs = {s["id"]: s for s in root["children"]}
    missing = [i for i in SECTION_ORDER if i not in secs]
    if missing:
        sys.exit(f"index.md lacks top-level sections: {missing}")

    soft = [False]

    def flip():
        soft[0] = not soft[0]
        return soft[0]

    parts = []
    parts.append(f'<section id="update" class="soft upd"><div class="wrap">{UPDATE_HTML.replace("{{AGENT_EXAMPLES}}", render_agent_examples(AGENT_EXAMPLES)).replace("{{HARD_EXAMPLES}}", render_agent_examples(HARD_EXAMPLES))}</div></section>')
    parts.append(f'''<section id="abstract"><div class="wrap">
<figure class="fig teaser"><img src="static/images/teaser.jpg" alt="Teaser: donkey added with its braying; lion removed with its roaring."><figcaption>{TEASER_CAPTION}</figcaption></figure>
<h2>Abstract</h2>{"".join(f"<p>{p}</p>" for p in ABSTRACT)}
</div></section>''')

    dataset_fig = (f'<figure class="fig"><img src="static/images/dataset.jpg" alt="AVIOBench data construction pipeline." loading="lazy">'
                   f'<figcaption>{DATASET_CAPTION}</figcaption></figure>'
                   f'<h3>Sample pairs</h3>')
    parts.append(render_section(secs["dataset"], flip(), dataset_fig))

    parts.append(f'''<section id="method"{" class=soft" if flip() else ""}><div class="wrap">
<h2>Method</h2><p class="lead">{METHOD_LEAD}</p>
<figure class="fig"><img src="static/images/architecture.jpg" alt="AVIO architecture overview." loading="lazy"><figcaption>{METHOD_CAPTION}</figcaption></figure>
</div></section>''')

    parts.append(f'<section id="evaluation"{" class=soft" if flip() else ""}><div class="wrap"><h2>Evaluation Protocol</h2>{EVAL_HTML.replace("{{JUDGE_EXAMPLES}}", render_judge_examples())}</div></section>')

    for sid in SECTION_ORDER[1:]:
        parts.append(render_section(secs[sid], flip()))

    nav = '<a href="#update">Update</a><a href="#abstract">Abstract</a><a href="#dataset">Dataset</a><a href="#method">Method</a><a href="#evaluation">Evaluation</a>' + "".join(
        f'<a href="#{sid}">{NAV_LABEL[sid]}</a>' for sid in SECTION_ORDER[1:])
    authors = ", ".join(f'{n}<sup>{a}</sup>' for n, a in AUTHORS)
    affils = " &nbsp; ".join(f'<sup>{i + 1}</sup>{a}' for i, a in enumerate(AFFILIATIONS))
    n_ex = sum(1 for n in nodes if n["kind"] == "ex")
    n_clip = sum(len(n["figs"]) for n in nodes if n["kind"] == "ex")
    return (TEMPLATE.replace("{{BODY}}", "\n".join(parts)).replace("{{NAV}}", nav)
            .replace("{{INTRO}}", intro or "").replace("{{AUTHORS}}", authors).replace("{{AFFILS}}", affils)
            .replace("{{TITLE}}", TITLE).replace("{{SUBTITLE}}", SUBTITLE)
            .replace("{{ARXIV}}", ARXIV_URL).replace("{{DATASET}}", DATASET_URL).replace("{{CKPT}}", CKPT_URL).replace("{{REPO}}", REPO_URL)
            .replace("{{N_EX}}", str(n_ex)).replace("{{N_CLIP}}", str(n_clip)))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="AVIO: joint audiovisual object addition and removal. Project page with the AVIOBench dataset, method overview, results, baseline comparisons and failure cases.">
<title>{{TITLE}}: {{SUBTITLE}}</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 16 16%22%3E%3Crect width=%2216%22 height=%2216%22 rx=%224%22 fill=%22%23b5522b%22/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{
  --ink:#1d232b; --muted:#5b6573; --line:#e3e7ec; --bg:#fff; --bg-soft:#f6f7f9;
  --accent:#b5522b; --accent-2:#2f5d8a; --ours:#b5522b; --ref:#2f7d4f;
  --rm:#b5522b; --add:#2f5d8a; --data:#5f4b8b; --fail:#9c2f4a;
  --radius:10px; --max:1080px;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:64px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 Inter,system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent-2)}
img,video{display:block;max-width:100%}
button{font:inherit;color:inherit}
[hidden]{display:none!important}
q{quotes:"\201C" "\201D";font-style:italic}

/* nav */
.nav{position:sticky;top:0;z-index:10;display:flex;align-items:center;gap:24px;padding:10px 16px;background:rgba(255,255,255,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.nav .mark{font-weight:800;letter-spacing:.02em;color:var(--ink);text-decoration:none}
.nav .mark span{color:var(--accent)}
.nav .links{display:flex;gap:18px;overflow-x:auto;scrollbar-width:none}
.nav .links a{color:var(--muted);text-decoration:none;font-size:14px;white-space:nowrap}
.nav .links a:hover,.nav .links a.on{color:var(--ink)}

/* layout */
.wrap{max-width:var(--max);margin:0 auto;padding:0 16px}
section{padding:56px 0}
section.soft{background:var(--bg-soft)}
h1,h2,h3{line-height:1.25;letter-spacing:-.01em}
h2{font-size:28px;margin:0 0 12px}
h2::before{content:"";display:block;width:36px;height:3px;background:var(--accent);margin-bottom:14px;border-radius:2px}
h3{font-size:18px;margin:28px 0 8px}
.muted{color:var(--muted)}
.lead{font-size:17px;color:var(--muted);max-width:820px;margin:0 0 8px}
.note{font-size:15px;margin:4px 0 10px;max-width:820px}
.lead b,.note b{color:var(--ink);font-weight:600}
section p{max-width:820px}

/* hero */
.hero{text-align:center;padding:64px 0 24px}
.hero h1{font-size:clamp(28px,4.4vw,44px);margin:0 auto 16px;max-width:900px}
.hero h1 .acts{color:var(--accent)}
.hero .authors{font-size:16.5px;margin:0 auto;max-width:860px}
.hero .authors sup{font-size:11px;color:var(--muted);margin-left:1px}
.hero .affils{color:var(--muted);font-size:14px;margin:8px auto 22px;max-width:860px}
.hero .affils sup{font-size:10px;margin-right:2px}
.buttons{display:flex;gap:10px;justify-content:center;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;gap:8px;padding:8px 18px;border-radius:999px;background:var(--ink);color:#fff;text-decoration:none;font-size:15px}
.btn:hover{background:#000}
.btn.disabled{background:#c9ced6;color:#fff;cursor:default}
.btn svg{width:16px;height:16px;fill:currentColor}

/* figures */
.fig{margin:24px 0 0}
.fig img{width:100%;border-radius:var(--radius);background:#fff}
.fig figcaption{font-size:14px;color:var(--muted);margin-top:10px;max-width:none}
.fig figcaption strong{color:var(--ink)}
.fig.teaser{margin:0 0 40px}
#abstract h2{margin-top:0}

/* tabs */
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin:20px 0 14px}
.tab{border:1px solid var(--line);background:#fff;color:var(--muted);padding:6px 16px;border-radius:999px;font-size:14px;cursor:pointer;line-height:1.4}
.tab:hover{border-color:#c9ced6;color:var(--ink)}
.tab[aria-selected="true"]{background:var(--accent);border-color:var(--accent);color:#fff}
.tabs.clips{margin:12px 0 12px;gap:4px}
.tabs.clips .tab{padding:3px 11px;font-size:13px}
.tabs.clips .tab .t{font-size:11px;font-weight:700;opacity:.55;margin-right:6px;letter-spacing:.02em}
.tabs.clips .tab[aria-selected="true"]{background:var(--ink);border-color:var(--ink)}
.tabs.clips .tab[aria-selected="true"] .t{opacity:.7}
.panel>.note:first-child{margin-top:0}
.sub{margin-top:8px}

/* stage card */
.card{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px 16px}
section.soft .card{box-shadow:0 1px 2px rgba(16,24,40,.04)}
.card-h{display:flex;align-items:center;gap:12px;margin-bottom:12px;min-height:30px}
.tag{font-size:12px;font-weight:700;letter-spacing:.02em;padding:3px 8px;border-radius:6px;background:var(--bg-soft);color:var(--muted);white-space:nowrap}
.card.rm .tag{background:#f6e7e0;color:var(--rm)}.card.add .tag{background:#e3ecf5;color:var(--add)}.card.data .tag{background:#ece7f5;color:var(--data)}.card.fail .tag{background:#f7e3e8;color:var(--fail)}
.prompt{margin:0;font-size:16px;font-weight:600;flex:1;min-width:0}
.prompt .verb{color:var(--muted);font-weight:500}
.prompt q{color:var(--accent)}
.playall{display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 12px;border-radius:999px;border:1px solid var(--line);background:#fff;cursor:pointer;font-size:13px;font-weight:600;color:var(--muted)}
.playall:hover{color:var(--ink);border-color:#c9ced6}
.card.playing .playall{background:var(--ink);border-color:var(--ink);color:#fff}
.card.audio .playall{display:none}
.grid{display:grid;gap:12px}
.grid.c2{grid-template-columns:repeat(2,minmax(0,1fr));max-width:560px}
.grid.c3{grid-template-columns:repeat(3,minmax(0,1fr));max-width:840px}
.grid.c4{grid-template-columns:repeat(4,minmax(0,1fr))}
.grid.c5{grid-template-columns:repeat(5,minmax(0,1fr))}
.grid.c6{grid-template-columns:repeat(6,minmax(0,1fr))}
.card.audio .grid{max-width:none}
.fig.au,.card .fig{margin:0;min-width:0}
.vwrap{position:relative;aspect-ratio:1/1;background:#000;border-radius:8px;overflow:hidden;border:2px solid transparent}
.vwrap video{width:100%;height:100%;object-fit:cover;cursor:pointer}
.fig.ours .vwrap{border-color:var(--ours)}
.fig.ref .vwrap{border-color:color-mix(in srgb,var(--ref) 60%,transparent)}
.fig.solo .vwrap{box-shadow:0 0 0 3px #f1d9cf}
.fig .solo{position:absolute;right:6px;top:6px;width:24px;height:24px;border-radius:6px;border:0;background:rgba(0,0,0,.55);color:#fff;cursor:pointer;opacity:0;transition:opacity .15s;display:flex;align-items:center;justify-content:center}
.fig .solo::before{content:"";width:12px;height:12px;background:currentColor;-webkit-mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z'/%3E%3C/svg%3E") center/contain no-repeat;mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z'/%3E%3C/svg%3E") center/contain no-repeat}
.card.playing .fig:not(.silent) .solo,.fig:hover .solo{opacity:1}
.fig.solo .solo{background:var(--accent);opacity:1}
.fig .badge{position:absolute;left:6px;top:6px;font-size:9.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:4px 6px;border-radius:5px;background:rgba(0,0,0,.55);color:#ddd;pointer-events:none}
.vwrap .st{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;pointer-events:none;opacity:0;transition:opacity .15s}
.vwrap .st::before{content:"";width:44px;height:44px;border-radius:50%;background:rgba(0,0,0,.5)}
.vwrap .st::after{content:"";position:absolute;width:0;height:0;border-left:14px solid #fff;border-top:9px solid transparent;border-bottom:9px solid transparent;margin-left:4px}
.vwrap:not(.on) .st{opacity:.85}
.vwrap .bar{position:absolute;left:0;right:0;bottom:0;height:3px;background:rgba(255,255,255,.18)}
.vwrap .bar i{display:block;height:100%;width:0;background:var(--accent)}
.card figcaption{margin-top:6px;text-align:center;line-height:1.25}
.card figcaption .lbl{display:block;font-size:13px;font-weight:600}
.fig.ours figcaption .lbl{color:var(--ours)}
.fig.ref figcaption .lbl{color:var(--ref)}
.card figcaption .sub{display:block;font-size:11.5px;color:var(--muted);margin-top:2px}
.fig.au audio{width:100%;height:36px;display:block}
.why{margin:14px 0 0;padding:10px 14px;border-radius:8px;background:#fbf1f3;font-size:14px;line-height:1.5;border-left:3px solid var(--fail);max-width:none}
.why .who{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--fail);margin-right:8px;vertical-align:1px}
.hint{font-size:13.5px;color:var(--muted);margin:0 0 4px}
.hint b{color:var(--ink);font-weight:600}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13.5px;color:var(--muted);margin:10px 0 0}
.legend .tag{padding:1px 7px;font-size:11px}
.legend .rm{background:#f6e7e0;color:var(--rm)}.legend .add{background:#e3ecf5;color:var(--add)}.legend .data{background:#ece7f5;color:var(--data)}.legend .fail{background:#f7e3e8;color:var(--fail)}

/* update */
.upd{border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.upd .pill{display:inline-block;background:var(--accent);color:#fff;border-radius:999px;padding:3px 12px;font-size:12.5px;font-weight:600;letter-spacing:.02em;margin-bottom:12px}
.upd h2::before{display:none}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:20px 0 8px}
.flow p{font-size:14px;color:var(--muted);margin:0 0 12px;max-width:none}
.diagram{display:flex;flex-wrap:wrap;align-items:center;gap:6px;font-size:12px;line-height:1.3}
.nd{display:inline-block;padding:6px 9px;border-radius:7px;border:1px solid var(--line);background:var(--bg-soft);color:var(--ink);text-align:center}
.nd.ag{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.nd.vf{background:#e3ecf5;border-color:#c9d8e8;color:var(--accent-2);font-weight:600}
.nd.out{background:#e3f1e8;border-color:#c5e0cf;color:#2f7d4f;font-weight:600}
.ar{color:var(--muted);font-size:15px}
.fig.agent .vwrap{border-color:color-mix(in srgb,var(--accent-2) 60%,transparent)}
.fig.agent figcaption .lbl{color:var(--accent-2)}
.marks{line-height:1.6}
.marks i{font-style:normal;font-weight:700;margin:0 2px 0 6px}
.marks i.ok{color:#2f7d4f}.marks i.bad{color:#b3261e}
.card figcaption .chip{margin-top:4px}
@media (max-width:720px){.two{grid-template-columns:1fr}}
/* evaluation */
.vwrap.img img{width:100%;height:100%;object-fit:cover}
.verdicts{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:14px}
.verdicts th,.verdicts td{padding:5px 6px;text-align:center;border-top:1px solid var(--line);white-space:nowrap}
.verdicts thead th{border-top:0;color:var(--muted);font-weight:500;font-size:11.5px}
.verdicts tbody th{text-align:left;font-weight:600;color:var(--ink)}
.verdicts td.dim{color:var(--muted);font-style:italic;white-space:normal;text-align:left;font-size:12px}
.chip{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11.5px;font-weight:600}
.chip.ok{background:#e3f1e8;color:#2f7d4f}.chip.bad{background:#f8e1e1;color:#b3261e}.chip.na{background:var(--bg-soft);color:var(--muted);font-weight:500}
.ev{margin:8px 0 0;font-size:13px;color:var(--muted);max-width:none}
.ev b{color:var(--ink);font-weight:600}
@media (max-width:720px){.verdicts{display:block;overflow-x:auto}}
.three{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:20px 0 8px}
.box{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px}
.box h4{margin:0 0 6px;font-size:15px}
.box p{margin:0;font-size:14px;color:var(--muted);max-width:none}
.tbl{width:100%;border-collapse:collapse;font-size:14px;margin:8px 0 4px;background:#fff;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden}
.tbl th,.tbl td{padding:9px 12px;border-top:1px solid var(--line);vertical-align:top;text-align:left}
.tbl thead th{border-top:0;background:var(--bg-soft);font-weight:600;font-size:13px;color:var(--muted)}
.tbl.num td:nth-child(n+2),.tbl.num th:nth-child(n+2){text-align:right;white-space:nowrap}
.tbl.num td.l,.tbl.num th.l{text-align:left}
@media (max-width:720px){.three{grid-template-columns:1fr}.tbl{display:block;overflow-x:auto}}
footer{padding:32px 0 48px;color:var(--muted);font-size:13px;text-align:center;border-top:1px solid var(--line)}
footer a{color:var(--muted)}

@media (max-width:1000px){.grid.c6,.grid.c5{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:720px){section{padding:40px 0}.nav{gap:14px}.grid.c4{grid-template-columns:repeat(2,minmax(0,1fr))}.grid.c6,.grid.c5,.grid.c3{grid-template-columns:repeat(3,minmax(0,1fr))}.card{padding:10px}.playall span{display:none}.playall{padding:0 9px}.prompt{font-size:15px}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
</style>
</head>
<body>

<nav class="nav">
  <a class="mark" href="#top"><span>{{TITLE}}</span></a>
  <div class="links">{{NAV}}</div>
</nav>

<header class="hero" id="top">
  <div class="wrap">
    <h1><span class="acts">{{TITLE}}</span>: {{SUBTITLE}}</h1>
    <p class="authors">{{AUTHORS}}</p>
    <p class="affils">{{AFFILS}}</p>
    <div class="buttons">
      <a class="btn" href="{{ARXIV}}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24"><path d="M6 2h9l5 5v15H6zm8 1.5V8h4.5zM8 11h8v1.5H8zm0 3h8v1.5H8zm0 3h5v1.5H8z"/></svg>Paper</a>
      <a class="btn" href="{{DATASET}}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24"><path d="M12 2C7 2 3 3.6 3 5.5v13C3 20.4 7 22 12 22s9-1.6 9-3.5v-13C21 3.6 17 2 12 2zm0 2c4.4 0 7 1.3 7 1.5S16.4 7 12 7 5 5.7 5 5.5 7.6 4 12 4zm7 14.5c0 .2-2.6 1.5-7 1.5s-7-1.3-7-1.5v-3.2C6.6 16.2 9.2 16.7 12 16.7s5.4-.5 7-1.4zm0-5.8c0 .2-2.6 1.5-7 1.5s-7-1.3-7-1.5V9.5C6.6 10.4 9.2 11 12 11s5.4-.6 7-1.5z"/></svg>AVIOBench</a>
      <a class="btn" href="{{CKPT}}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24"><path d="M12 3l9 4.5v9L12 21l-9-4.5v-9zm0 2.2L5.4 8.5 12 11.8l6.6-3.3zM5 10.1v5.7l6 3v-5.7zm8 3v5.7l6-3v-5.7z"/></svg>Checkpoints</a>
      <a class="btn" href="{{REPO}}" target="_blank" rel="noopener"><svg viewBox="0 0 16 16"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>Demo source</a>
    </div>
  </div>
</header>

{{BODY}}

<footer>
  <div class="wrap">
    <p style="margin:0 auto;max-width:none">All clips are 5 s, 256×256, 16 fps, from the held-out test set. <b>Play all</b> plays a card's clips in sync; the speaker button picks whose audio you hear.</p>
  </div>
</footer>

<script>
(function(){
  "use strict";

  // Lazy media: attach src only when visible (hidden stage cards never load).
  var lazy=[].slice.call(document.querySelectorAll('[data-src]'));
  function load(m){ if(!m.getAttribute('data-src')) return; m.src=m.getAttribute('data-src'); m.preload='metadata'; m.removeAttribute('data-src'); }
  if('IntersectionObserver' in window){
    var io=new IntersectionObserver(function(es){ es.forEach(function(e){ if(e.isIntersecting){ load(e.target); io.unobserve(e.target); } }); },{rootMargin:'600px 0px'});
    lazy.forEach(function(m){ io.observe(m); });
  } else { lazy.forEach(load); }

  var current=null;
  function pauseAll(except){ document.querySelectorAll('video,audio').forEach(function(m){ if(m!==except&&!m.paused) m.pause(); }); }
  function stopCard(card,keepFrame){ if(card&&card._stop) card._stop(keepFrame); }

  document.querySelectorAll('.vwrap').forEach(function(w){
    var v=w.querySelector('video'); var st=document.createElement('div'); st.className='st'; w.appendChild(st);
    var bar=document.createElement('div'); bar.className='bar'; var bi=document.createElement('i'); bar.appendChild(bi); w.appendChild(bar);
    v.addEventListener('play',function(){ w.classList.add('on'); });
    v.addEventListener('pause',function(){ w.classList.remove('on'); });
    v.addEventListener('ended',function(){ w.classList.remove('on'); });
    v.addEventListener('timeupdate',function(){ if(v.duration) bi.style.width=(v.currentTime/v.duration*100)+'%'; });
    v.addEventListener('click',function(){
      var card=v.closest('.card');
      if(card.classList.contains('playing')){ stopCard(card); return; }
      if(v.paused){ pauseAll(v); load(v); v.muted=v.defaultMuted; v.play().catch(function(){}); } else v.pause();
    });
  });
  document.querySelectorAll('video[muted]').forEach(function(v){ v.defaultMuted=true; v.closest('.fig').classList.add('silent'); });

  // Play all with one audible clip (default: Ours).
  document.querySelectorAll('.card').forEach(function(card){
    var vids=[].slice.call(card.querySelectorAll('video')); if(!vids.length) return;
    var btn=card.querySelector('.playall');
    var figs=[].slice.call(card.querySelectorAll('.fig'));
    var solo=card.querySelector('.fig.ours:not(.silent)')||card.querySelector('.fig:not(.silent)');
    function setSolo(f){ figs.forEach(function(x){ x.classList.toggle('solo',x===f); }); solo=f; vids.forEach(function(v){ v.muted=!(v.closest('.fig')===f)||v.defaultMuted; }); }
    if(solo) figs.forEach(function(x){ x.classList.toggle('solo',x===solo); });
    card.querySelectorAll('.solo').forEach(function(b){ b.addEventListener('click',function(e){ e.stopPropagation(); setSolo(b.closest('.fig')); }); });
    card._play=function(){
      if(current&&current!==card) stopCard(current);
      pauseAll(); vids.forEach(load);
      card.classList.add('playing'); current=card;
      var ready=vids.map(function(v){ return new Promise(function(res){ if(v.readyState>=2) return res(); v.addEventListener('loadeddata',res,{once:true}); v.addEventListener('error',res,{once:true}); setTimeout(res,4000); }); });
      Promise.all(ready).then(function(){ if(!card.classList.contains('playing')) return;
        vids.forEach(function(v){ v.currentTime=0; v.muted=!(v.closest('.fig')===solo)||v.defaultMuted; });
        vids.forEach(function(v){ v.play().catch(function(){}); });
      });
      var done=0; vids.forEach(function(v){ v.addEventListener('ended',onEnd); });
      function onEnd(){ if(++done>=vids.length){ vids.forEach(function(v){ v.removeEventListener('ended',onEnd); }); if(card.classList.contains('playing')) stopCard(card,true); } }
    };
    card._stop=function(keepFrame){ vids.forEach(function(v){ if(!v.paused) v.pause(); if(!keepFrame) v.currentTime=0; v.muted=v.defaultMuted||false; }); card.classList.remove('playing'); if(current===card) current=null; };
    btn.addEventListener('click',function(){ if(card.classList.contains('playing')) stopCard(card); else card._play(); });
  });

  // Clip tabs: show one card per player; a click also starts synced playback.
  document.querySelectorAll('.player').forEach(function(p){
    var tabs=[].slice.call(p.querySelectorAll(':scope > .tabs.clips > .tab'));
    var cards=[].slice.call(p.querySelectorAll(':scope > .stage > .card'));
    p._select=function(i,play){
      tabs.forEach(function(t,j){ t.setAttribute('aria-selected',j===i?'true':'false'); });
      cards.forEach(function(c,j){ if(j!==i) stopCard(c); c.hidden=j!==i; });
      var c=cards[i]; c.querySelectorAll('[data-src]').forEach(load);
      if(play&&c._play) c._play();
    };
    tabs.forEach(function(t,i){ t.addEventListener('click',function(){ p._select(i,true); }); });
  });

  // Panel tabs (level-2 headings).
  document.querySelectorAll('.tabs.panels').forEach(function(bar){
    var tabs=[].slice.call(bar.querySelectorAll('.tab'));
    var panels=tabs.map(function(t){ return document.getElementById(t.getAttribute('data-panel')); });
    bar._select=function(i){
      tabs.forEach(function(t,j){ t.setAttribute('aria-selected',j===i?'true':'false'); });
      panels.forEach(function(pn,j){ if(j!==i) pn.querySelectorAll('.card').forEach(function(c){ stopCard(c); }); pn.hidden=j!==i; });
    };
    tabs.forEach(function(t,i){ t.addEventListener('click',function(){ bar._select(i); }); });
  });

  // Deep links: #<panel id> or #<sub id> opens the right tab before scrolling.
  function reveal(){
    var id=location.hash.slice(1); if(!id) return; var el=document.getElementById(id); if(!el) return;
    var panel=el.closest('.panel');
    if(panel){ var bar=panel.parentNode.querySelector(':scope > .tabs.panels'); if(bar){ var tabs=[].slice.call(bar.querySelectorAll('.tab')); var i=tabs.findIndex(function(t){ return t.getAttribute('data-panel')===panel.id; }); if(i>=0) bar._select(i); } }
    setTimeout(function(){ el.scrollIntoView({block:'start'}); },0);
  }
  window.addEventListener('hashchange',reveal); reveal();

  // Scroll spy for the top nav.
  var links=[].slice.call(document.querySelectorAll('.nav .links a'));
  var secs=links.map(function(a){ return document.getElementById(a.getAttribute('href').slice(1)); });
  function spy(){ var y=window.scrollY+80, cur=-1; secs.forEach(function(s,i){ if(s&&s.offsetTop<=y) cur=i; }); links.forEach(function(a,i){ a.classList.toggle('on',i===cur); }); }
  window.addEventListener('scroll',spy,{passive:true}); spy();
})();
</script>
</body>
</html>
"""


def main():
    intro, nodes = parse(SRC.read_text(encoding="utf-8"))
    n_ex = sum(1 for n in nodes if n["kind"] == "ex")
    n_fig = sum(len(n["figs"]) for n in nodes if n["kind"] == "ex")
    missing = [f["src"] for n in nodes if n["kind"] == "ex" for f in n["figs"] if not (ROOT / f["src"]).is_file()]
    for img in ["teaser", "dataset", "architecture"]:
        if not (ROOT / "static/images" / f"{img}.jpg").is_file():
            missing.append(f"static/images/{img}.jpg")
    OUT.write_text(render(intro, nodes), encoding="utf-8")
    print(f"headings={sum(1 for n in nodes if n['kind']=='h')} examples={n_ex} media={n_fig} missing={len(missing)} -> {OUT.name} ({OUT.stat().st_size/1024:.0f} KB)")
    if missing:
        print("\n".join(missing), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
