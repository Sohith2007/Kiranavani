"""Build the KiranaVani pitch deck HTML and PDF-ready assets.

Run from the repository root:
    .venv\\Scripts\\python.exe scripts\\build_deck.py

The script crops the verified UI screenshots in docs/assets, embeds them as
data URIs, and writes docs/deck.html. Print that file to PDF with Chrome or
Edge (see the command in README.md).
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
from string import Template

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"
OUT = ROOT / "docs" / "deck.html"


def crop(name: str, box: tuple[int, int, int, int], max_width: int = 1200) -> str:
    """Crop a screenshot, resize it, and return a data URI."""
    src = ASSETS / name
    image = Image.open(src).convert("RGB")
    image = image.crop(box)
    if image.width > max_width:
        ratio = max_width / image.width
        image = image.resize((max_width, round(image.height * ratio)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


IMAGES = {
    "confirm": crop("sell-confirm.jpg", (193, 283, 1564, 1210)),
    "sell": crop("sell-hero.jpg", (202, 700, 1552, 1506)),
    "khata": crop("khata.jpg", (202, 700, 1552, 1506)),
    "inventory": crop("inventory.jpg", (202, 700, 1552, 1506)),
    "today": crop("today.jpg", (202, 350, 1552, 1156)),
}

TEMPLATE = Template(
    """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>KiranaVani — pitch deck</title>
<style>
  @page { size: 13.333in 7.5in; margin: 0; }
  :root {
    --ink: #173b31;
    --green: #1f4d3f;
    --deep: #102b23;
    --sage: #a9c2b2;
    --cream: #f4efe2;
    --paper: #fbf9f2;
    --gold: #c9a24b;
    --rust: #c36b46;
    --muted: #5d7469;
    --line: #d8ddcf;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: #fff; }
  body {
    font-family: "Segoe UI", "Nirmala UI", sans-serif;
    color: var(--ink);
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .indic { font-family: "Nirmala UI", "Segoe UI", sans-serif; }
  .slide {
    width: 1280px;
    height: 720px;
    position: relative;
    overflow: hidden;
    background: var(--paper);
    page-break-after: always;
    break-after: page;
  }
  .slide:last-child { page-break-after: auto; break-after: auto; }
  .pad { position: absolute; inset: 0; padding: 58px 72px 48px; }
  .topbar {
    position: absolute; top: 30px; left: 72px; right: 72px;
    display: flex; align-items: center; justify-content: space-between;
    font-size: 11px; letter-spacing: .16em; text-transform: uppercase;
    color: var(--muted);
  }
  .logo { display: flex; align-items: center; gap: 9px; font-size: 15px; letter-spacing: .02em; text-transform: none; font-weight: 700; color: var(--green); }
  .logo-mark {
    width: 28px; height: 28px; border-radius: 8px; background: var(--green);
    color: var(--cream); display: grid; place-items: center;
    font-size: 14px; font-weight: 700;
  }
  .page {
    position: absolute; right: 72px; bottom: 28px;
    font-size: 10px; letter-spacing: .18em; color: #8a9b91;
  }
  .kicker {
    font-size: 11px; letter-spacing: .2em; text-transform: uppercase;
    color: var(--rust); font-weight: 700; margin-bottom: 14px;
  }
  h2 {
    margin: 0; font-size: 54px; line-height: 1.04; letter-spacing: -.035em;
    font-weight: 700; color: var(--ink);
  }
  h2 em { font-style: normal; color: var(--green); }
  h3 { margin: 0 0 8px; font-size: 19px; letter-spacing: -.01em; }
  p { margin: 0; font-size: 15px; line-height: 1.5; color: var(--muted); }
  .fine { font-size: 11px; color: #7c8d83; line-height: 1.5; }

  /* ---------- title ---------- */
  .title-slide { background: var(--deep); color: var(--cream); }
  .title-slide .glow {
    position: absolute; border-radius: 50%; filter: blur(2px); opacity: .55;
  }
  .g1 { width: 620px; height: 620px; right: -190px; top: -210px; background: radial-gradient(circle, #2c6654 0%, #173f33 62%, transparent 70%); }
  .g2 { width: 460px; height: 460px; left: -190px; bottom: -230px; background: radial-gradient(circle, #274f41 0%, #17362c 66%, transparent 72%); }
  .grain {
    position: absolute; inset: 0; opacity: .18;
    background-image: radial-gradient(#d6e2d4 0.7px, transparent 0.7px);
    background-size: 5px 5px;
  }
  .title-grid {
    position: absolute; inset: 0; padding: 66px 72px;
    display: grid; grid-template-columns: 690px 1fr; gap: 42px;
  }
  .title-copy { position: relative; z-index: 2; }
  .title-eyebrow { font-size: 11px; letter-spacing: .24em; color: #b8cbbd; margin-bottom: 34px; }
  .title-copy h1 {
    margin: 0 0 4px; font-size: 86px; line-height: .96; letter-spacing: -.055em;
    font-weight: 700; color: #fbf7eb;
  }
  .title-copy h1 span { color: var(--gold); }
  .tagline { font-size: 38px; line-height: 1.08; letter-spacing: -.035em; color: #e8dfc9; margin: 18px 0 22px; }
  .title-lede { max-width: 540px; font-size: 16px; line-height: 1.55; color: #b9cbbd; }
  .chips { display: flex; gap: 10px; margin-top: 28px; }
  .chip {
    padding: 8px 14px; border: 1px solid #4f7564; border-radius: 999px;
    font-size: 13px; color: #e9e1cd; background: rgba(255,255,255,.04);
  }
  .title-foot {
    position: absolute; left: 72px; bottom: 38px; z-index: 2;
    font-size: 12px; letter-spacing: .06em; color: #9db6a7;
  }
  .title-foot b { color: #e9e1cd; font-weight: 600; }
  .receipt-wrap { position: relative; z-index: 2; display: flex; flex-direction: column; justify-content: center; }
  .receipt {
    position: relative; width: 100%; max-width: 388px; margin-left: 8px;
    background: #fbf7ea; color: #213f35; padding: 30px 28px 24px;
    border-radius: 4px; transform: rotate(1.6deg);
    box-shadow: 0 28px 60px rgba(0,0,0,.28);
  }
  .receipt-head {
    display: flex; justify-content: space-between; gap: 12px;
    font-size: 10px; letter-spacing: .12em; color: #718278; margin-bottom: 22px;
  }
  .receipt-line { display: flex; justify-content: space-between; gap: 14px; font-size: 13px; padding: 7px 0; border-bottom: 1px dashed #d7d1bd; }
  .receipt-line b { font-weight: 600; white-space: nowrap; }
  .receipt-rule { border-top: 2px solid #2d5143; margin: 18px 0 12px; }
  .receipt-total { display: flex; justify-content: space-between; align-items: baseline; font-size: 14px; }
  .receipt-total b { font-size: 30px; letter-spacing: -.03em; }
  .receipt-meta { margin-top: 8px; display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 10px; letter-spacing: .14em; color: #4f6b5e; }
  .receipt-badge {
    border: 1.5px solid var(--rust); color: var(--rust); border-radius: 3px;
    padding: 3px 6px; font-size: 8px; letter-spacing: .12em; font-weight: 700;
    transform: rotate(-4deg); white-space: nowrap;
  }
  .receipt-foot { margin-top: 20px; font-size: 10px; line-height: 1.6; color: #7c8b80; border-top: 1px solid #e2dcc9; padding-top: 12px; }
  .receipt-note { margin: 34px 0 0 8px; font-size: 11px; line-height: 1.6; color: #9db6a7; max-width: 360px; }

  /* ---------- problem ---------- */
  .problem-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-top: 34px; }
  .problem-card {
    background: #fff; border: 1px solid var(--line); border-radius: 16px;
    padding: 22px 22px 20px; min-height: 170px;
  }
  .problem-card .num { font-size: 11px; letter-spacing: .18em; color: var(--rust); font-weight: 700; margin-bottom: 16px; }
  .problem-card h3 { font-size: 18px; }
  .problem-card p { font-size: 13px; line-height: 1.5; }
  .quote {
    margin-top: 28px; padding: 20px 24px; border-left: 4px solid var(--gold);
    background: #f1ecdd; border-radius: 0 12px 12px 0;
    font-size: 22px; line-height: 1.35; letter-spacing: -.015em; color: #2c4b3e;
  }
  .quote span { display: block; margin-top: 6px; font-size: 12px; letter-spacing: .02em; color: #7c8d83; }
  .fine-row { display: flex; justify-content: space-between; align-items: flex-end; margin-top: 22px; }

  /* ---------- solution ---------- */
  .solution-grid { display: grid; grid-template-columns: 1fr 470px; gap: 34px; margin-top: 30px; }
  .step { display: grid; grid-template-columns: 38px 1fr; gap: 14px; padding: 16px 0; border-bottom: 1px solid var(--line); }
  .step:last-child { border-bottom: 0; }
  .step-n {
    width: 34px; height: 34px; border-radius: 50%; background: var(--green); color: var(--cream);
    display: grid; place-items: center; font-size: 13px; font-weight: 700;
  }
  .step h3 { font-size: 18px; margin-bottom: 4px; }
  .step p { font-size: 13px; line-height: 1.45; }
  .mini-chips { display: flex; gap: 6px; margin-top: 9px; flex-wrap: wrap; }
  .mini-chips span { font-size: 11px; padding: 4px 8px; border-radius: 999px; background: #edf0e6; color: #4d6658; }
  .shot-card {
    background: #fff; border: 1px solid var(--line); border-radius: 18px; overflow: hidden;
    box-shadow: 0 14px 34px rgba(31,77,63,.08);
  }
  .shot-card img { display: block; width: 100%; height: 316px; object-fit: cover; object-position: top left; }
  .shot-cap { padding: 10px 14px; font-size: 10px; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); border-top: 1px solid var(--line); }
  .band {
    margin-top: 22px; background: var(--green); color: #e9e1cd; border-radius: 12px;
    padding: 14px 18px; font-size: 12px; letter-spacing: .01em;
  }
  .band b { color: #fff; }

  /* ---------- surfaces ---------- */
  .surface-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 26px; }
  .surface {
    display: grid; grid-template-columns: 250px 1fr; gap: 16px; align-items: center;
    background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 12px;
    min-height: 196px;
  }
  .surface img { width: 250px; height: 149px; object-fit: cover; object-position: top left; border-radius: 9px; border: 1px solid #e3e5da; }
  .surface h3 { font-size: 18px; margin-bottom: 5px; }
  .surface p { font-size: 12px; line-height: 1.45; }
  .surface .tag { display: inline-block; margin-top: 10px; font-size: 9px; letter-spacing: .12em; text-transform: uppercase; color: var(--rust); }

  /* ---------- proof ---------- */
  .proof-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 28px; }
  .metric { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 18px; }
  .metric b { display: block; font-size: 38px; line-height: 1; letter-spacing: -.04em; color: var(--green); margin-bottom: 7px; }
  .metric span { font-size: 11px; line-height: 1.35; color: var(--muted); display: block; }
  .proof-bottom { display: grid; grid-template-columns: 1.05fr .95fr; gap: 30px; margin-top: 24px; align-items: start; }
  .bill-table { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: 18px 20px; }
  .bill-table .row { display: flex; justify-content: space-between; gap: 12px; font-size: 13px; padding: 7px 0; border-bottom: 1px dashed #e3e3d6; }
  .bill-table .row:last-of-type { border-bottom: 0; }
  .bill-table .total { border-top: 2px solid var(--green); margin-top: 6px; padding-top: 10px; font-weight: 700; font-size: 16px; }
  .bill-table .total b { font-size: 20px; }
  .proof-note { font-size: 13px; line-height: 1.55; color: var(--muted); }
  .proof-note b { color: var(--ink); }
  .proof-note .fine { margin-top: 14px; }
  .coverage { margin-top: 22px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
  .coverage div { border-top: 2px solid var(--line); padding-top: 9px; font-size: 11px; line-height: 1.4; color: var(--muted); }
  .coverage b { display: block; color: var(--ink); font-size: 12px; margin-bottom: 2px; }

  /* ---------- architecture ---------- */
  .arch { margin-top: 30px; }
  .arch-row { display: flex; align-items: stretch; gap: 8px; }
  .node {
    flex: 1; background: #fff; border: 1px solid var(--line); border-radius: 12px;
    padding: 14px 12px; text-align: center; font-size: 12px; font-weight: 600; color: #2e4d40;
    display: flex; flex-direction: column; justify-content: center; gap: 4px; min-height: 74px;
  }
  .node small { font-size: 9px; font-weight: 400; color: var(--muted); line-height: 1.3; }
  .node.dark { background: var(--green); color: #f5efdf; border-color: var(--green); }
  .node.dark small { color: #b9cbbd; }
  .arrow { display: grid; place-items: center; color: #9aab9f; font-size: 16px; width: 18px; }
  .guarantees { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px 20px; margin-top: 26px; }
  .guarantee { display: flex; gap: 9px; font-size: 12px; line-height: 1.4; color: #3d5a4d; }
  .guarantee::before { content: "✓"; color: var(--green); font-weight: 700; }
  .stack { margin-top: 20px; display: flex; gap: 8px; flex-wrap: wrap; }
  .stack span { font-size: 10px; letter-spacing: .08em; text-transform: uppercase; padding: 6px 10px; border-radius: 999px; background: #edf0e6; color: #4d6658; }
  .commit { margin-top: 22px; background: var(--deep); color: #e9e1cd; border-radius: 12px; padding: 13px 16px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .commit .label { font-size: 9px; letter-spacing: .16em; color: #a9c2b2; margin-right: 4px; }
  .commit .op { font-family: Consolas, "Courier New", monospace; font-size: 10px; padding: 5px 8px; border: 1px solid #3f6655; border-radius: 6px; color: #f5efdf; }
  .commit .arrow { color: #7f9c8c; width: auto; font-size: 12px; }
  .commit .note { margin-left: auto; font-size: 10px; color: #a9c2b2; }
  .failure-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 16px; }
  .failure-grid div { background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; }
  .failure-grid b { display: block; font-size: 11px; margin-bottom: 2px; color: var(--ink); }
  .failure-grid span { font-size: 9px; line-height: 1.35; color: var(--muted); }

  /* ---------- market ---------- */
  .market-grid { display: grid; grid-template-columns: 390px 1fr; gap: 34px; margin-top: 28px; }
  .market-card { background: var(--green); color: #f2ead7; border-radius: 18px; padding: 26px; }
  .market-card .label { font-size: 9px; letter-spacing: .16em; color: #a9c2b2; margin-bottom: 4px; }
  .market-card .big { font-size: 52px; line-height: 1; letter-spacing: -.05em; color: #fff; }
  .market-card .big.small { font-size: 34px; }
  .market-card .big span { display: block; margin-top: 5px; font-size: 11px; letter-spacing: .02em; color: #b9cbbd; }
  .market-card .divider { height: 1px; background: #3f6655; margin: 20px 0; }
  .gtm h3 { font-size: 22px; margin-bottom: 14px; }
  .gtm ol { margin: 0; padding-left: 22px; }
  .gtm li { font-size: 14px; line-height: 1.5; color: var(--muted); margin-bottom: 12px; padding-left: 4px; }
  .gtm li b { color: var(--ink); }
  .not-claimed { margin-top: 18px; padding: 12px 14px; border-radius: 10px; background: #f1ecdd; font-size: 11px; line-height: 1.45; color: #6d7d72; }
  .scorecard { margin-top: 22px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  .scorecard div { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 11px 13px; }
  .scorecard .label { font-size: 9px; letter-spacing: .14em; color: var(--rust); }
  .scorecard b { display: block; margin-top: 3px; font-size: 13px; color: var(--ink); }
  .scorecard span { font-size: 10px; color: var(--muted); }

  /* ---------- closing ---------- */
  .closing { background: var(--green); color: #f2ead7; }
  .closing .kicker { color: var(--gold); }
  .closing h2 { color: #fbf7eb; }
  .closing h2 em { color: var(--gold); }
  .next-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 30px; }
  .next-card { border: 1px solid #4f7564; border-radius: 14px; padding: 18px; background: rgba(255,255,255,.035); }
  .next-card .n { font-size: 10px; letter-spacing: .18em; color: #a9c2b2; margin-bottom: 12px; }
  .next-card h3 { color: #f5efdf; font-size: 16px; margin-bottom: 6px; }
  .next-card p { color: #b9cbbd; font-size: 12px; line-height: 1.5; }
  .cta {
    margin-top: 30px; display: flex; justify-content: space-between; align-items: center; gap: 30px;
    background: #fbf7ea; color: var(--ink); border-radius: 16px; padding: 20px 24px;
  }
  .cta-kicker { font-size: 9px; letter-spacing: .18em; color: var(--rust); font-weight: 700; margin-bottom: 6px; }
  .cmd { font-family: Consolas, "Courier New", monospace; font-size: 24px; letter-spacing: -.02em; color: var(--green); }
  .cta-sub { margin-top: 6px; font-size: 11px; color: #718278; }
  .cta-right { font-size: 11px; line-height: 1.7; color: #5d7469; text-align: right; }
  .closing .fine { margin-top: 20px; color: #9db6a7; }
  .closing-foot { position: absolute; left: 72px; right: 72px; bottom: 40px; display: flex; justify-content: space-between; align-items: flex-end; border-top: 1px solid #3f6655; padding-top: 12px; }
  .closing-foot .thanks { font-size: 21px; letter-spacing: -.02em; color: #f5efdf; }
  .closing-foot .meta { font-size: 9px; letter-spacing: .14em; color: #9db6a7; text-transform: uppercase; text-align: right; line-height: 1.6; }
</style>
</head>
<body>

<!-- 1. TITLE -->
<section class="slide title-slide">
  <div class="grain"></div><div class="glow g1"></div><div class="glow g2"></div>
  <div class="title-grid">
    <div class="title-copy">
      <div class="title-eyebrow">ROUND 2 PROTOTYPE · NOVEMBER 2026</div>
      <h1>Kirana<span>Vani</span></h1>
      <div class="tagline">Your shop,<br>in your words.</div>
      <p class="title-lede">Voice-first billing, khata and inventory for the neighbourhood kirana counter. Speak in Hindi, Telugu or English. Review the draft. Confirm the ledger.</p>
      <div class="chips">
        <span class="chip indic">हिन्दी</span>
        <span class="chip indic">తెలుగు</span>
        <span class="chip">English</span>
        <span class="chip">Wispr Flow ready</span>
      </div>
      <div class="title-foot"><b>Single-shop prototype</b> · FastAPI + React + SQLite · runs locally with no API keys</div>
    </div>
    <div class="receipt-wrap">
      <div class="receipt">
        <div class="receipt-head"><span>SHARMA KIRANA STORE</span><span>#001</span></div>
        <div class="receipt-line"><span>2 kg Sona Masoori Rice</span><b>₹124.00</b></div>
        <div class="receipt-line"><span>1 Amul Taaza Milk 500 ml</span><b>₹28.00</b></div>
        <div class="receipt-rule"></div>
        <div class="receipt-total"><span>Total</span><b>₹152.00</b></div>
        <div class="receipt-meta"><span>PAID IN FULL · CASH</span><span class="receipt-badge">CONFIRMED</span></div>
        <div class="receipt-foot">Stock −2 kg rice · −1 milk<br>Ramesh Kumar's khata unchanged</div>
      </div>
      <div class="receipt-note">Every price, total and balance is calculated by the backend.<br>Nothing is saved until the shopkeeper confirms.</div>
    </div>
  </div>
</section>

<!-- 2. PROBLEM -->
<section class="slide">
  <div class="pad">
    <div class="topbar"><div class="logo"><span class="logo-mark">K</span>KiranaVani</div><div>The problem</div></div>
    <div class="kicker">The counter today</div>
    <h2>The counter stops<br>when the <em>typing</em> starts.</h2>
    <div class="problem-grid">
      <div class="problem-card">
        <div class="num">01</div>
        <h3>Khata lives on paper</h3>
        <p>Credit sales and later collections are remembered across a notebook, a phone and the shopkeeper's head.</p>
      </div>
      <div class="problem-card">
        <div class="num">02</div>
        <h3>Product names are messy</h3>
        <p>“Sona masoori”, “Amul doodh”, half-kilo, packet, piece. A useful system has to understand the shop's words.</p>
      </div>
      <div class="problem-card">
        <div class="num">03</div>
        <h3>Numbers under pressure</h3>
        <p>Typing line items, packs and part-payments interrupts the sale — and invites arithmetic mistakes.</p>
      </div>
    </div>
    <div class="quote">“Do kilo sona masoori, ek Amul doodh — Ramesh ke khate mein.”<span>Natural to say. Awkward to type while a customer waits.</span></div>
    <div class="fine-row">
      <div class="fine">Problem hypothesis from the brief. Field interviews are planned; no customer validation is claimed yet.</div>
      <div class="fine">02 / 08</div>
    </div>
  </div>
</section>

<!-- 3. SOLUTION -->
<section class="slide">
  <div class="pad">
    <div class="topbar"><div class="logo"><span class="logo-mark">K</span>KiranaVani</div><div>The solution</div></div>
    <div class="kicker">Say it. Review it. Bill it.</div>
    <h2>Speak naturally.<br>The ledger stays <em>exact</em>.</h2>
    <div class="solution-grid">
      <div class="steps">
        <div class="step">
          <div class="step-n">1</div>
          <div>
            <h3>Say or dictate the sale</h3>
            <p>Use Wispr Flow in the command box, type, or enable the optional Sarvam microphone.</p>
            <div class="mini-chips"><span class="indic">दो किलो सोना मसूरी और एक अमूल दूध</span><span class="indic">రెండు కిలోల బియ్యం, ఒక పాలు</span><span>2 kg rice + 1 milk</span></div>
          </div>
        </div>
        <div class="step">
          <div class="step-n">2</div>
          <div>
            <h3>Review a structured draft</h3>
            <p>The interpreter extracts intent and entities. Product aliases, packs and ambiguous names are resolved before a proposal appears.</p>
          </div>
        </div>
        <div class="step">
          <div class="step-n">3</div>
          <div>
            <h3>Confirm once, commit atomically</h3>
            <p>Stock, sale and khata move together. The proposal version is rechecked, and a repeated confirmation cannot bill twice.</p>
          </div>
        </div>
      </div>
      <div class="shot-card">
        <img src="$img_confirm" alt="Review before saving">
        <div class="shot-cap">Review before saving · nothing changes until confirm</div>
      </div>
    </div>
    <div class="band"><b>The model interprets. The backend calculates.</b> Prices, arithmetic, stock and balances never depend on generated text.</div>
    <div class="page">03 / 08</div>
  </div>
</section>

<!-- 4. SURFACES -->
<section class="slide">
  <div class="pad">
    <div class="topbar"><div class="logo"><span class="logo-mark">K</span>KiranaVani</div><div>Product</div></div>
    <div class="kicker">One counter, four surfaces</div>
    <h2>Everything the shop<br>already does — <em>joined up</em>.</h2>
    <div class="surface-grid">
      <div class="surface">
        <img src="$img_sell" alt="Sell screen">
        <div><h3>Sell</h3><p>Voice or text commands, quick-add, customer selection, cash/UPI/credit, review and receipt.</p><span class="tag">Primary flow</span></div>
      </div>
      <div class="surface">
        <img src="$img_khata" alt="Khata screen">
        <div><h3>Khata</h3><p>Customer balances, full ledger history and auditable collections. Not a payment transfer.</p><span class="tag">Credit ledger</span></div>
      </div>
      <div class="surface">
        <img src="$img_inventory" alt="Inventory screen">
        <div><h3>Inventory</h3><p>Products, aliases, packs, prices, stock receipts, counted stock and movement history.</p><span class="tag">Stock truth</span></div>
      </div>
      <div class="surface">
        <img src="$img_today" alt="Today screen">
        <div><h3>Today</h3><p>Sales, collections, credit given, seven-day history, low-stock alerts and CSV export.</p><span class="tag">Daily close</span></div>
      </div>
    </div>
    <div class="page">04 / 08</div>
  </div>
</section>

<!-- 5. PROOF -->
<section class="slide">
  <div class="pad">
    <div class="topbar"><div class="logo"><span class="logo-mark">K</span>KiranaVani</div><div>Working proof</div></div>
    <div class="kicker">Acceptance and accounting</div>
    <h2>A working ledger,<br>not a <em>mock</em>.</h2>
    <div class="proof-grid">
      <div class="metric"><b>45/45</b><span>fixed multilingual scenarios passed</span></div>
      <div class="metric"><b>100%</b><span>intent &amp; entity accuracy, each language</span></div>
      <div class="metric"><b>34</b><span>backend tests passing</span></div>
      <div class="metric"><b>4</b><span>UI workflow tests passing</span></div>
    </div>
    <div class="proof-bottom">
      <div class="bill-table">
        <div class="row"><span>2 kg Sona Masoori Rice @ ₹62.00/kg</span><b>₹124.00</b></div>
        <div class="row"><span>1 Amul Taaza Milk 500 ml @ ₹28.00</span><b>₹28.00</b></div>
        <div class="row total"><span>Total · paid cash</span><b>₹152.00</b></div>
        <div class="row"><span>Stock after confirm</span><b>−2 kg rice · −1 milk</b></div>
      </div>
      <div class="proof-note">
        <b>15 scenarios each in Hindi, Telugu and English.</b> The gate exercises fixed text commands, not noisy-store speech recognition. The live Sarvam and LLM adapters are optional and tested with mocks.
        <div class="fine">Report: samples/acceptance_report.json · scenarios: samples/acceptance_scenarios.json</div>
      </div>
    </div>
    <div class="coverage">
      <div><b>Billing &amp; stock</b>Atomic sale, stock revalidation, oversell rejection.</div>
      <div><b>Khata &amp; payments</b>Balances, collections, idempotent confirmation.</div>
      <div><b>Language</b>45 fixed commands, alias matching, clarification.</div>
    </div>
    <div class="page">05 / 08</div>
  </div>
</section>

<!-- 6. ARCHITECTURE -->
<section class="slide">
  <div class="pad">
    <div class="topbar"><div class="logo"><span class="logo-mark">K</span>KiranaVani</div><div>Architecture</div></div>
    <div class="kicker">Trust boundaries</div>
    <h2>The model proposes.<br>The backend <em>disposes</em>.</h2>
    <div class="arch">
      <div class="arch-row">
        <div class="node">Voice · Flow · Text<small>Hindi / Telugu / English</small></div>
        <div class="arrow">→</div>
        <div class="node">Interpreter<small>local rules + optional LLM</small></div>
        <div class="arrow">→</div>
        <div class="node">Versioned proposal<small>draft · sale · payment · stock</small></div>
        <div class="arrow">→</div>
        <div class="node">Explicit confirm<small>version + idempotency key</small></div>
        <div class="arrow">→</div>
        <div class="node dark">SQLite ledger<small>one transaction</small></div>
      </div>
      <div class="guarantees">
        <div class="guarantee">Money is integer paise; quantities are integer milli-units.</div>
        <div class="guarantee">Line totals round half-up to the nearest paise.</div>
        <div class="guarantee">Historical charged prices are preserved on the sale.</div>
        <div class="guarantee">Stock is revalidated at confirmation, not just at draft time.</div>
        <div class="guarantee">Stale versions are rejected; corrections supersede proposals.</div>
        <div class="guarantee">Repeated confirms are idempotent — one key, one commit.</div>
      </div>
      <div class="commit">
        <span class="label">COMMIT BOUNDARY</span>
        <span class="op">BEGIN</span><span class="arrow">→</span>
        <span class="op">revalidate version + stock</span><span class="arrow">→</span>
        <span class="op">write sale · items · stock · khata</span><span class="arrow">→</span>
        <span class="op">COMMIT</span>
        <span class="note">Any failure rolls back.</span>
      </div>
      <div class="failure-grid">
        <div><b>Stale confirmation</b><span>409 · version changed; re-review required</span></div>
        <div><b>Duplicate confirmation</b><span>same key returns the original result</span></div>
        <div><b>Insufficient stock</b><span>409 · no sale, no stock movement</span></div>
      </div>
      <div class="stack">
        <span>React + Vite</span><span>FastAPI</span><span>SQLAlchemy</span><span>SQLite</span><span>Alembic</span><span>Sarvam · optional</span><span>OpenAI-compatible · optional</span><span>Docker Compose</span>
      </div>
    </div>
    <div class="page">06 / 08</div>
  </div>
</section>

<!-- 7. MARKET -->
<section class="slide">
  <div class="pad">
    <div class="topbar"><div class="logo"><span class="logo-mark">K</span>KiranaVani</div><div>Market &amp; go-to-market</div></div>
    <div class="kicker">Start with one neighbourhood</div>
    <h2>A narrow wedge,<br>measured <em>honestly</em>.</h2>
    <div class="market-grid">
      <div class="market-card">
        <div class="label">INITIAL COHORT · ASSUMPTION</div>
        <div class="big">100</div>
        <div class="label" style="margin-top:4px">reachable shops</div>
        <div class="divider"></div>
        <div class="label">HYPOTHETICAL PRICE</div>
        <div class="big small">₹300<span>per shop / month</span></div>
        <div class="divider"></div>
        <div class="label">AT FULL ADOPTION</div>
        <div class="big small">₹30,000<span>monthly revenue before costs</span></div>
      </div>
      <div class="gtm">
        <h3>Proposed two-week assisted pilot</h3>
        <ol>
          <li><b>Interview 10 shopkeepers</b> in one neighbourhood. Observe the counter; map how khata and stock are handled today.</li>
          <li><b>Recruit 3 consenting shops.</b> Load their catalogue and aliases, then run the prototype alongside their current process.</li>
          <li><b>Measure what matters:</b> billing time, correction rate, ledger reconciliation and weekly retention.</li>
          <li><b>Decide with evidence</b> whether the voice wedge earns a second pilot — or whether the problem is better solved another way.</li>
        </ol>
        <div class="not-claimed">Not claimed: market size, willingness to pay, traction or field accuracy. The 100-shop cohort and ₹300 price are planning assumptions, not estimates of India's market.</div>
      </div>
    </div>
    <div class="scorecard">
      <div><div class="label">PILOT SCORECARD</div><b>Billing time</b><span>seconds per sale, before vs after</span></div>
      <div><div class="label">QUALITY</div><b>Correction rate</b><span>edits needed before confirmation</span></div>
      <div><div class="label">RETENTION</div><b>Weekly active shops</b><span>did the counter keep using it?</span></div>
    </div>
    <div class="page">07 / 08</div>
  </div>
</section>

<!-- 8. CLOSING -->
<section class="slide closing">
  <div class="pad">
    <div class="topbar"><div class="logo" style="color:#f5efdf"><span class="logo-mark" style="background:#f5efdf;color:#1f4d3f">K</span>KiranaVani</div><div style="color:#a9c2b2">What's next</div></div>
    <div class="kicker">The next bill is spoken</div>
    <h2>Make the counter<br><em>feel effortless</em>.</h2>
    <div class="next-grid">
      <div class="next-card"><div class="n">01 · VALIDATE</div><h3>Noisy-store accuracy</h3><p>Test mixed-language speech, background noise, corrections and unfamiliar aliases with real shopkeepers.</p></div>
      <div class="next-card"><div class="n">02 · HARDEN</div><h3>Auth, backup, operations</h3><p>Add login, shop-level authorization, encrypted backups and a managed database before shared customer data.</p></div>
      <div class="next-card"><div class="n">03 · EXPAND</div><h3>Tax, returns, multi-shop</h3><p>Discover which adjacent workflows matter before extending scope. Keep the ledger rules explicit.</p></div>
    </div>
    <div class="cta">
      <div>
        <div class="cta-kicker">RUN THE PROTOTYPE</div>
        <div class="cmd">docker compose up</div>
        <div class="cta-sub">localhost:8080 · seeded demo · no API keys required</div>
      </div>
      <div class="cta-right">README.md · docs/architecture.md<br>docs/demo-walkthrough.md<br>samples/acceptance_report.json</div>
    </div>
    <div class="fine">Single-shop hackathon prototype. No authentication, tax/GST engine, returns workflow or production backup service. Do not expose real customer data without those controls.</div>
    <div class="closing-foot">
      <div class="thanks indic">धन्यवाद · ధన్యవాదాలు · Thank you</div>
      <div class="meta">KiranaVani · Round 2 prototype<br>November 2026</div>
    </div>
  </div>
</section>

</body>
</html>
"""
)

html = TEMPLATE.substitute({f"img_{key}": value for key, value in IMAGES.items()})
OUT.write_text(html, encoding="utf-8")
print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")
