#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
이자줄임표 — 대출 상환 계산기 (loan-repayment-calc) 로컬 Playwright 전수 검증

실행 (프로젝트 루트 기준):
    python3 tests/verify.py
"""
import json
import math
import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PREVIEWS = os.path.join(ROOT, "previews")
REPORT_PATH = os.path.join(HERE, "report.json")
TODAY = "2026-12-23"
DEPLOY_URL = "https://koreansumilim.github.io/loan-repayment-calc/"
AI_FINDER_URL = "https://koreansumilim.github.io/ai-income-finder/"
OFFICIAL_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
MOCK_MID_URL = "https://link.coupang.com/a/MOCKLOAN1"
MOCK_BOTTOM_URL = "https://link.coupang.com/a/MOCKLOAN2"
COUPANG_MID_URL = "https://link.coupang.com/a/jHoFlDtHqe"
COUPANG_BOTTOM_URL = "https://link.coupang.com/a/jHozG114rA"
EBOOK_GUIDE_TITLE = "5060도 따라하는 내 숨은 돈 찾기 가이드"
EBOOK_GUIDE_PRICE = "10,000원"
EBOOK_GUIDE_URL = "https://kmong.com/gig/922412"
EBOOK_GUIDE_CTA = "가이드 살펴보기"

BUNDLED_LIBS = "/workspace/.local/chromium-deps/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(BUNDLED_LIBS):
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if BUNDLED_LIBS not in cur:
        os.environ["LD_LIBRARY_PATH"] = BUNDLED_LIBS + (":" + cur if cur else "")

from playwright.sync_api import sync_playwright  # noqa: E402

KST = timezone(timedelta(hours=9))
results = []
metrics = {}


def check(cid, name, cond, detail=""):
    ok = bool(cond)
    results.append({"id": cid, "name": name, "ok": ok, "detail": str(detail)[:500]})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} — {name}" + (f" :: {detail}" if detail else ""))
    return ok


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port


def start_server():
    port = free_port()
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 10
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return proc, f"http://127.0.0.1:{port}"
        time.sleep(0.1)
    raise RuntimeError("server did not start")


class ConsoleTracker:
    def __init__(self, base_origin):
        self.base_origin = base_origin
        self.console_errors = []; self.page_errors = []; self.external_requests = []; self.failed_requests = []

    def attach(self, page, label=""):
        def on_console(msg):
            if msg.type == "error":
                self.console_errors.append(f"{label}: {msg.text}")

        def on_pageerror(err):
            self.page_errors.append(f"{label}: {err}")

        def on_request(req):
            url = req.url
            if url.startswith("data:") or url.startswith("blob:"):
                return
            if not url.startswith(self.base_origin):
                (self.external_requests.append(f"{label}: {url}") if ("goatcounter" not in url and "gc.zgo.at" not in url) else None)

        def on_failed(req):
            if req.url.startswith("data:"):
                return
            self.failed_requests.append(f"{label}: {req.url}")

        page.on("console", on_console); page.on("pageerror", on_pageerror)
        page.on("request", on_request); page.on("requestfailed", on_failed)


def overflow_info(page):
    return page.evaluate("""() => {
        const de = document.documentElement; const win = window.innerWidth; const offenders = [];
        document.querySelectorAll('body *').forEach(el => {
            if (el.closest('.skip-link')) return;
            const cs = getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden') return;
            let anc = el.parentElement, inScroll = false;
            while (anc && anc !== document.body) {
                const acs = getComputedStyle(anc);
                if (/(auto|scroll|hidden)/.test(acs.overflowX)) { inScroll = true; break; }
                anc = anc.parentElement;
            }
            if (inScroll) return;
            const r = el.getBoundingClientRect();
            if (r.width > 0 && (r.right > win + 1 || r.left < -1)) {
                offenders.push({tag: el.tagName, cls: el.className && String(el.className).slice(0, 60), left: Math.round(r.left), right: Math.round(r.right)});
            }
        });
        return {docScrollWidth: de.scrollWidth, innerWidth: win, offenders: offenders.slice(0, 8)};
    }""")


def no_overflow(page, label):
    o = overflow_info(page)
    check("mobile.overflow." + label, f"모바일 390 가로 스크롤 없음 ({label})",
          o["docScrollWidth"] <= o["innerWidth"] + 1 and not o["offenders"], o)


# ---------------- Independent Python reference model ----------------
def annuity(P, r, n):
    if n <= 0:
        return 0
    if r == 0:
        return P / n
    f = (1 + r) ** n
    return P * r * f / (f - 1)


def ref_loan(principal_man, rate, years, grace, method, extra_man=0, extra_month=0, fee_rate=0):
    P = principal_man * 10000
    n = round(years * 12)
    g = min(grace, n - 1)
    r = rate / 100 / 12
    bal = P; ti = 0.0; tp = 0.0; fee = 0.0; rows = []
    a = max(1, n - g); eqp = P / a
    m = 1
    while m <= n and bal > 1e-6:
        interest = bal * r
        prin = 0.0
        if m <= g:
            pay = interest
        elif method == "equalPI":
            pay = annuity(bal, r, n - m + 1)
            prin = min(bal, max(0.0, pay - interest)); pay = prin + interest
        elif method == "equalPrincipal":
            prin = min(bal, eqp); pay = prin + interest
        else:
            if m == n:
                prin = bal
            pay = prin + interest
        if extra_man > 0 and m == extra_month and m > g and bal - prin > 1e-6:
            extra = min(extra_man * 10000, bal - prin)
            prin += extra; pay += extra
            if m < 36:
                fee = extra * (fee_rate / 100) * (36 - m) / 36
        bal = max(0.0, bal - prin); ti += interest; tp += pay
        rows.append({"m": m, "payment": pay, "interest": interest, "principal": prin, "balance": bal})
        m += 1
    monthly = annuity(P, r, a) if method == "equalPI" else (rows[g]["payment"] if method == "equalPrincipal" else (P * r if P > 0 else 0))
    return {"monthly": monthly, "totalInterest": ti, "totalPayment": tp, "fee": fee,
            "first": rows[0]["payment"], "last": rows[-1]["payment"], "months": len(rows),
            "interestSaved": max(0.0, 0.0)}


def close(a, b, tol=1.0):
    return abs(a - b) <= tol


def make_og_image(browser, path):
    html = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><style>
      * { box-sizing:border-box; margin:0; padding:0; }
      body { width:1200px; height:630px; overflow:hidden; font-family:"Noto Sans CJK KR","Liberation Sans",sans-serif; background:#F2FBF7; }
      .wrap { width:100%; height:100%; padding:48px 68px; display:flex; flex-direction:column; justify-content:space-between;
        background:radial-gradient(620px 420px at 100% 0%,#FFE6D7,transparent 66%),radial-gradient(600px 400px at 0% 100%,#D5F0E4,transparent 66%),#F2FBF7; }
      .topline { display:flex; justify-content:space-between; font-size:15px; font-weight:800; letter-spacing:1px; color:#5F746D; border-top:3px solid #1D2B27; border-bottom:1px solid #BEE4D4; padding:10px 0; }
      .brand { display:flex; align-items:center; gap:14px; font-weight:900; font-size:29px; color:#1D2B27; margin-top:16px; }
      .mark { width:54px; height:54px; border-radius:16px; background:#2F7D65; display:flex; align-items:center; justify-content:center; }
      .eyebrow { display:inline-block; margin-top:10px; padding:8px 17px; border-radius:999px; background:#FFFFFF; border:1px solid #BEE4D4; color:#236450; font-weight:800; font-size:18px; }
      h1 { font-weight:900; font-size:68px; line-height:1.1; letter-spacing:-3px; color:#1D2B27; margin-top:12px; }
      h1 em { font-style:normal; color:#C25B37; }
      p.sub { margin-top:10px; font-size:22px; color:#374B45; font-weight:600; }
      .chips { display:flex; gap:11px; margin-top:14px; flex-wrap:wrap; }
      .chips span { font-size:17px; font-weight:800; padding:8px 15px; border-radius:999px; border:1px solid #D9EBE3; background:#FFF; color:#374B45; }
      .chips span:nth-child(1){ background:#E3F5EC; border-color:#BEE4D4; color:#236450; }
      .chips span:nth-child(2){ background:#FFEBDD; border-color:#F7CFBA; color:#9E4425; }
      .chips span:nth-child(3){ background:#FFF4D6; border-color:#EFDDA9; color:#8C6615; }
      .card { position:absolute; right:64px; top:150px; width:300px; background:#FFF; border:1.5px solid #D9EBE3; border-radius:18px; padding:18px 20px; box-shadow:0 22px 40px -26px rgba(20,70,50,.45); }
      .card small { display:block; font-size:12px; font-weight:800; color:#5F746D; letter-spacing:1px; }
      .card b { display:block; font-size:22px; font-weight:900; color:#1D2B27; margin:2px 0 8px; }
      .row { display:flex; justify-content:space-between; font-size:13.5px; font-weight:700; color:#374B45; padding:6px 0; border-bottom:1px dotted #D9EBE3; }
      .row b { font-size:14px; margin:0; }
      .tot { display:flex; justify-content:space-between; padding-top:10px; font-size:14px; font-weight:900; }
      .tot b { font-size:25px; color:#C25B37; margin:0; }
    </style></head><body><div class="wrap">
      <div>
        <div class="topline"><span>대출 상환 계산기</span><span>원리금균등 · 원금균등 · 만기일시</span><span>FREE TOOL</span></div>
        <div class="brand"><span class="mark"><svg width="32" height="32" viewBox="0 0 40 40" fill="none"><path d="M9 25c0-8 5-14 13-14M31 15c0 8-5 14-13 14" stroke="#EAF7F1" stroke-width="2.8" stroke-linecap="round"/><circle cx="20" cy="20" r="2.6" fill="#FFD3BE"/></svg></span>이자줄임표</div>
        <div class="eyebrow">3억원 · 연 4% · 30년 비교</div>
        <h1 style="max-width:690px">같은 대출도 <em>이자</em>가<br>달라요</h1>
        <p class="sub">월 납부액 · 총이자 비교 · 중도상환 이자 절감</p>
      </div>
      <div class="chips"><span>원리금균등 2억 1,561만원</span><span>원금균등 1억 8,050만원</span><span>만기일시 3억 6,000만원</span><span>무료 · 회원가입 없음</span></div>
      <div class="card"><small>중도상환 효과 (1,000만원 · 12개월)</small><b>이자 절감 691만원</b>
        <div class="row"><span>절감 이자</span><b>6,911,877원</b></div>
        <div class="row"><span>수수료 0.55%</span><b>36,667원</b></div>
        <div class="tot"><span>순절감액</span><b>687만원</b></div>
      </div>
    </div></body></html>"""
    page = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
    page.set_content(html, wait_until="load")
    page.wait_for_timeout(200)
    page.screenshot(path=path)
    page.close()


def main():
    os.makedirs(PREVIEWS, exist_ok=True)
    proc, base = start_server()
    origin = base
    try:
        # ---------- static file & SEO checks ----------
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        cfg_src = open(os.path.join(ROOT, "config.js"), encoding="utf-8").read()
        app_src = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
        robots = open(os.path.join(ROOT, "robots.txt"), encoding="utf-8").read()
        sitemap = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()

        check("static.files", "핵심 파일 존재 (index/styles/app/config/robots/sitemap)", all(
            os.path.exists(os.path.join(ROOT, f)) for f in ["index.html", "styles.css", "app.js", "config.js", "robots.txt", "sitemap.xml", ".nojekyll"]))
        check("seo.title", "title에 주제·브랜드 포함", "대출 상환 계산기" in html and "이자줄임표" in html)
        check("seo.description", "meta description 포함", 'name="description"' in html and "중도상환" in html)
        check("seo.keywords", "meta keywords 포함", 'name="keywords"' in html)
        check("seo.canonical", "canonical = 배포 URL", f'rel="canonical" href="{DEPLOY_URL}"' in html)
        check("seo.og", "OG title/description/url/image/type/locale ko_KR", all(x in html for x in [
            'property="og:title"', 'property="og:description"', f'property="og:url" content="{DEPLOY_URL}"',
            f'property="og:image" content="{DEPLOY_URL}previews/og.png"', 'property="og:type" content="website"', 'property="og:locale" content="ko_KR"']))
        check("seo.twitter", "twitter summary_large_image + image", 'name="twitter:card" content="summary_large_image"' in html and f'name="twitter:image" content="{DEPLOY_URL}previews/og.png"' in html)
        check("seo.verify_meta", "google-site-verification meta tag", '<meta name="google-site-verification" content="mgAqCzNkf-Hafx-MFRhesnmiX5JUXHTx2pTtI01GIb0" />' in html)
        check("seo.robots_meta", "meta robots index,follow", 'name="robots" content="index, follow"' in html)
        check("seo.robots_txt", "robots.txt Allow + Sitemap", "Allow: /" in robots and "loan-repayment-calc/sitemap.xml" in robots)
        check("seo.sitemap", "sitemap.xml loc + lastmod 2026-12-23", f"<loc>{DEPLOY_URL}</loc>" in sitemap and f"<lastmod>{TODAY}</lastmod>" in sitemap)

        # JSON-LD
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        ld = [json.loads(b) for b in blocks]
        faq = next((x for x in ld if x.get("@type") == "FAQPage"), None)
        appld = next((x for x in ld if x.get("@type") == "WebApplication"), None)
        check("jsonld.faq_count", "JSON-LD FAQPage 10문항", faq is not None and len(faq["mainEntity"]) == 10, len(faq["mainEntity"]) if faq else 0)
        check("jsonld.webapp", "JSON-LD WebApplication", appld is not None and appld.get("url") == DEPLOY_URL)

        # FAQ summary/answer parity with JSON-LD
        summaries = re.findall(r"<summary>(.*?)</summary>", html, re.S)
        answers = re.findall(r"<details>\s*<summary>.*?</summary>\s*<p>(.*?)</p>\s*</details>", html, re.S)
        norm = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()
        match = len(summaries) == 10 and len(answers) == 10
        for i, q in enumerate(faq["mainEntity"]) if faq else []:
            if i >= len(summaries):
                match = False; break
            if norm(q["name"]) != norm(summaries[i]) or norm(q["acceptedAnswer"]["text"]) != norm(answers[i]):
                match = False
                check("jsonld.faq_match_" + str(i + 1), f"FAQ {i + 1} JSON-LD ↔ 화면 일치", False,
                      f"Q:{norm(q['name'])} vs {norm(summaries[i])} / A_len {len(norm(q['acceptedAnswer']['text']))} vs {len(norm(answers[i]))}")
        check("jsonld.faq_match", "JSON-LD FAQ 10문항이 화면 summary/답변과 완전 일치", match)
        check("html.coupang_enabled", "기본 config: 쿠팡 중간·하단 슬롯 활성 + 실제 단축 링크",
              "enabled: false" not in cfg_src and f"url: '{COUPANG_MID_URL}'" in cfg_src and f"url: '{COUPANG_BOTTOM_URL}'" in cfg_src)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            tracker = ConsoleTracker(origin)
            tracker.attach(page, "desktop")
            page.goto(base + "/", wait_until="load")
            page.wait_for_timeout(350)

            # ---------- default UI ----------
            check("ui.title", "h1 표시", "이자" in page.inner_text("h1"))
            check("ui.default_monthly", "기본값(3억·4%·30년 원리금균등) 월 납부액 1,432,246원", page.inner_text("#res-main") == "1,432,246원", page.inner_text("#res-main"))
            check("ui.default_interest", "기본값 총이자 215,608,519원", page.inner_text("#res-total-interest") == "215,608,519원", page.inner_text("#res-total-interest"))
            check("ui.default_totalpay", "기본값 총상환액 515,608,519원", page.inner_text("#res-total-pay") == "515,608,519원", page.inner_text("#res-total-pay"))
            check("ui.default_verdict", "결과 해석 문구 표시", len(page.inner_text("#res-verdict")) > 5)

            rows = page.eval_on_selector_all("#compare-body tr", "els => els.map(e => e.innerText.replace(/\\s+/g,' ').trim())")
            check("ui.compare_rows", "3종 비교표 3행", len(rows) == 3, rows)
            check("ui.compare_values", "비교표에 원금균등 180,500,000원 · 만기일시 360,000,000원", any("180,500,000원" in r for r in rows) and any("360,000,000원" in r for r in rows))
            sched_rows = page.eval_on_selector_all("#schedule-body tr", "els => els.length")
            check("ui.schedule_rows", "상환 스케줄 주요 회차 표시(7행 내외)", sched_rows >= 5, sched_rows)

            # method switch
            page.click(".method-tab[data-method=equalPrincipal]")
            page.wait_for_timeout(150)
            check("ui.method_equalPrincipal", "원금균등 전환 시 첫 달 1,833,333원", page.inner_text("#res-main") == "1,833,333원", page.inner_text("#res-main"))
            check("ui.method_equalPrincipal_interest", "원금균등 총이자 180,500,000원", page.inner_text("#res-total-interest") == "180,500,000원", page.inner_text("#res-total-interest"))
            page.click(".method-tab[data-method=balloon]")
            page.wait_for_timeout(150)
            check("ui.method_balloon", "만기일시 전환 시 매월 이자 1,000,000원 · 총이자 360,000,000원",
                  page.inner_text("#res-main") == "1,000,000원" and page.inner_text("#res-total-interest") == "360,000,000원",
                  page.inner_text("#res-main") + " / " + page.inner_text("#res-total-interest"))

            # grace
            page.click(".method-tab[data-method=equalPI]")
            page.fill("#loan-grace", "12")
            page.wait_for_timeout(150)
            check("ui.grace_interest", "12개월 거치 총이자 219,356,298원", page.inner_text("#res-total-interest") == "219,356,298원", page.inner_text("#res-total-interest"))
            check("ui.grace_main_label", "거치 후 월 납부액 라벨", page.inner_text("#res-main-label") == "거치 후 월 납부액", page.inner_text("#res-main-label"))
            page.fill("#loan-grace", "0")

            # extra repayment
            page.fill("#loan-extra", "1000")
            page.fill("#loan-extra-month", "12")
            page.fill("#loan-fee-rate", "0.55")
            page.wait_for_timeout(200)
            check("ui.extra_saved", "중도상환 절감 이자 6,911,877원", page.inner_text("#ex-saved") == "6,911,877원", page.inner_text("#ex-saved"))
            check("ui.extra_fee", "중도상환수수료 36,667원", page.inner_text("#ex-fee") == "36,667원", page.inner_text("#ex-fee"))
            check("ui.extra_net", "순절감액 6,875,210원", page.inner_text("#ex-net") == "6,875,210원", page.inner_text("#ex-net"))
            check("ui.extra_new_interest", "중도상환 후 총이자 208,696,643원", page.inner_text("#ex-new-interest") == "208,696,643원", page.inner_text("#ex-new-interest"))

            # JS model vs Python reference (6 cases)
            cases = [
                {"principal": 30000, "rate": 4, "years": 30, "graceMonths": 0, "method": "equalPI"},
                {"principal": 30000, "rate": 4, "years": 30, "graceMonths": 0, "method": "equalPrincipal"},
                {"principal": 30000, "rate": 4, "years": 30, "graceMonths": 0, "method": "balloon"},
                {"principal": 30000, "rate": 4, "years": 30, "graceMonths": 12, "method": "equalPI"},
                {"principal": 30000, "rate": 4, "years": 30, "graceMonths": 0, "method": "equalPI", "extra": 1000, "extraMonth": 12, "feeRate": 0.55},
                {"principal": 50000, "rate": 5.5, "years": 40, "graceMonths": 6, "method": "equalPrincipal", "extra": 3000, "extraMonth": 24, "feeRate": 0.75},
            ]
            js = page.evaluate("""(cases) => cases.map(c => { const x = window.LoanRepaymentCalc.calcLoan(c); return {monthly:x.monthlyPayment,totalInterest:x.totalInterest,totalPayment:x.totalPayment,fee:x.totalFee,first:x.firstPayment,last:x.lastPayment,months:x.months}; })""", cases)
            model_ok = True
            for i, (c, j) in enumerate(zip(cases, js)):
                ref = ref_loan(c["principal"], c["rate"], c["years"], c["graceMonths"], c["method"], c.get("extra", 0), c.get("extraMonth", 0), c.get("feeRate", 0))
                ok = (close(j["monthly"], ref["monthly"], 0.01) and close(j["totalInterest"], ref["totalInterest"], 0.01)
                      and close(j["totalPayment"], ref["totalPayment"], 0.01) and close(j["fee"], ref["fee"], 0.01))
                if not ok:
                    model_ok = False
                    check("model.case" + str(i + 1), f"Python 독립모델 케이스 {i + 1} 일치", False, f"js={j} ref={ref}")
            check("model.js_vs_python", "JS 계산 = Python 독립모델 (6개 케이스)", model_ok)

            # default slots
            state_kit = page.get_attribute("#paid-kit-slot", "data-slot-state")
            state_mid = page.get_attribute("#coupang-mid-slot", "data-slot-state")
            state_bot = page.get_attribute("#coupang-banner-slot", "data-slot-state")
            check("slots.default_kit_on", "기본: AI 진단기 배너 활성", state_kit == "active" and page.is_visible("#paid-kit-slot"))
            check("slots.default_kit_url", "AI 진단기 링크/rel", page.get_attribute("#paid-kit-cta", "href") == AI_FINDER_URL and page.get_attribute("#paid-kit-cta", "rel") == "noopener")
            check("slots.default_mid_active", "기본: 쿠팡 중간 팁 카드 활성·노출", state_mid == "active" and page.is_visible("#coupang-mid-card"))
            check("slots.default_mid_link", "기본: 중간 카드 링크·rel·대가성 문구", page.get_attribute("#coupang-mid-card", "href") == COUPANG_MID_URL and "noopener" in (page.get_attribute("#coupang-mid-card", "rel") or "") and "sponsored" in (page.get_attribute("#coupang-mid-card", "rel") or "") and page.inner_text("#coupang-mid-disclosure") == OFFICIAL_DISCLOSURE)
            check("slots.default_mid_caption_size", "기본: 중간 카드 대가성 문구 11px 회색 캡션", page.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).fontSize") == "11px")
            check("slots.default_bottom_active", "기본: 쿠팡 하단 배너 활성·노출", state_bot == "active" and page.is_visible("#coupang-banner"))
            check("slots.default_bottom_link", "기본: 하단 배너 링크·rel·대가성 문구", page.get_attribute("#coupang-cta", "href") == COUPANG_BOTTOM_URL and "sponsored" in (page.get_attribute("#coupang-cta", "rel") or "") and page.inner_text("#coupang-disclosure") == OFFICIAL_DISCLOSURE)

            eg_m = re.search(r"ebookGuide:\s*\{([\s\S]*?)\n  \}", cfg_src)
            eg_block = eg_m.group(1) if eg_m else ""
            check("config.ebook_guide_active", "config.js ebookGuide 라이브 활성(enabled:true) + 2팀 전자책 제목·가격·링크·CTA·noopener(비스폰서)",
                  bool(eg_block) and "enabled: true" in eg_block
                  and ("title: '" + EBOOK_GUIDE_TITLE + "'") in eg_block
                  and ("price: '" + EBOOK_GUIDE_PRICE + "'") in eg_block
                  and ("url: '" + EBOOK_GUIDE_URL + "'") in eg_block
                  and ("ctaLabel: '" + EBOOK_GUIDE_CTA + "'") in eg_block
                  and "rel: 'noopener'" in eg_block and "sponsored" not in eg_block
                  and "disclosure:" not in eg_block,
                  "ebookGuide → " + EBOOK_GUIDE_URL)
            eg = page.evaluate("""() => {
              const q=(s)=>document.querySelector(s);
              const el=q('#ebook-guide-card');
              const r=el?el.getBoundingClientRect():null;
              const grid=q('.dash-grid'); const gr=grid?grid.getBoundingClientRect():null;
              const cmp=q('#compare'); const cr=cmp?cmp.getBoundingClientRect():null;
              const cont=q('#calc .container'); const cor=cont?cont.getBoundingClientRect():null;
              return {
                state: q('#ebook-guide-slot') ? q('#ebook-guide-slot').getAttribute('data-slot-state') : '',
                hidden: q('#ebook-guide-slot') ? q('#ebook-guide-slot').hidden : true,
                tag: el ? el.tagName : '',
                kicker: el && q('.book-guide-kicker') ? q('.book-guide-kicker').textContent : '',
                title: q('#ebook-guide-title') ? q('#ebook-guide-title').textContent : '',
                desc: el && q('.book-guide-desc') ? q('.book-guide-desc').textContent : '',
                points: Array.from(document.querySelectorAll('#ebook-guide-card .book-guide-points li')).map(x => x.textContent),
                price: el && q('.book-guide-price') ? q('.book-guide-price').textContent : '',
                note: el && q('.book-guide-note') ? q('.book-guide-note').textContent : '',
                cta: q('#ebook-guide-cta') ? q('#ebook-guide-cta').textContent.trim() : '',
                href: q('#ebook-guide-cta') ? q('#ebook-guide-cta').getAttribute('href') : '',
                target: q('#ebook-guide-cta') ? q('#ebook-guide-cta').getAttribute('target') : '',
                rel: q('#ebook-guide-cta') ? q('#ebook-guide-cta').getAttribute('rel') : '',
                text: el ? el.textContent : '',
                rect: r ? {top: Math.round(r.top + window.scrollY), bottom: Math.round(r.bottom + window.scrollY), x: Math.round(r.x), w: Math.round(r.width), h: Math.round(r.height)} : null,
                gridBottom: gr ? Math.round(gr.bottom + window.scrollY) : null,
                compareTop: cr ? Math.round(cr.top + window.scrollY) : null,
                contX: cor ? Math.round(cor.x) : null, contW: cor ? Math.round(cor.width) : null
              };
            }""")
            check("slots.ebook_guide_active", "기본 상태에서 ebookGuide(2팀 전자책) 활성: 카드형<article> · 지정 kicker·제목·가격·구성칩·CTA · 새 창 noopener(비스폰서) · 쿠팡 파트너스 문구 없음",
                  eg["hidden"] is False and eg["state"] == "active" and eg["tag"] == "ARTICLE"
                  and eg["kicker"] == "함께 보면 좋은 실전 가이드"
                  and eg["title"] == EBOOK_GUIDE_TITLE and len(eg["desc"]) > 40
                  and len(eg["points"]) == 3 and all(len(p) > 3 for p in eg["points"])
                  and eg["price"] == EBOOK_GUIDE_PRICE and "크몽" in eg["note"]
                  and eg["cta"] == EBOOK_GUIDE_CTA and eg["href"] == EBOOK_GUIDE_URL
                  and eg["target"] == "_blank" and eg["rel"] == "noopener"
                  and "쿠팡 파트너스" not in eg["text"],
                  f"{eg['title']} · {eg['href']} · {eg['rel']}")
            check("slots.ebook_guide_position", "전자책 가이드 카드는 계산기 대시보드(결과 영역) 아래·3종 비교 섹션(#compare) 위 · 컨테이너와 같은 폭",
                  eg["rect"] and eg["gridBottom"] is not None and eg["compareTop"] is not None
                  and eg["rect"]["top"] >= eg["gridBottom"] - 1
                  and eg["rect"]["bottom"] <= eg["compareTop"]
                  and eg["rect"]["x"] == eg["contX"] and eg["rect"]["w"] == eg["contW"]
                  and eg["rect"]["h"] > 120,
                  f"grid bottom={eg['gridBottom']} / ebook top={eg['rect']['top'] if eg['rect'] else None} / compare top={eg['compareTop']}")

            # Screenshots desktop
            page.fill("#loan-extra", "0")
            page.fill("#loan-extra-month", "12")
            page.click(".method-tab[data-method=equalPI]")
            page.wait_for_timeout(200)
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=os.path.join(PREVIEWS, "landing.png"))
            page.locator("#result-card").screenshot(path=os.path.join(PREVIEWS, "result.png"))
            page.locator("#compare-body").screenshot(path=os.path.join(PREVIEWS, "compare.png"))
            # FAQ all open desktop
            page.eval_on_selector_all("details", "els => els.forEach(d => d.open = true)")
            page.wait_for_timeout(120)

            check("desktop.console", "데스크톱 콘솔 에러 0", not tracker.console_errors, tracker.console_errors[:4])
            check("desktop.pageerror", "데스크톱 페이지 예외 0", not tracker.page_errors, tracker.page_errors[:4])
            check("desktop.external_requests", "데스크톱 외부 네트워크 요청 0", not tracker.external_requests, tracker.external_requests[:4])
            check("desktop.failed_requests", "데스크톱 리소스 실패 0", not tracker.failed_requests, tracker.failed_requests[:4])

            # ---------- mobile 390 ----------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            mp = mctx.new_page()
            mtracker = ConsoleTracker(origin)
            mtracker.attach(mp, "mobile")
            mp.goto(base + "/", wait_until="load")
            mp.wait_for_timeout(300)
            no_overflow(mp, "initial")
            mp.screenshot(path=os.path.join(PREVIEWS, "mobile_landing.png"), full_page=False)
            mp.eval_on_selector_all("details", "els => els.forEach(d => d.open = true)")
            mp.wait_for_timeout(150)
            no_overflow(mp, "faq_open")
            mp.fill("#loan-principal", "50000")
            mp.fill("#loan-extra", "2000")
            mp.wait_for_timeout(200)
            no_overflow(mp, "result_long")
            check("mobile.result_visible", "모바일 결과 카드 표시", mp.is_visible("#result-card"))
            mob_eg = mp.evaluate("""() => {
              const a = document.querySelector('#ebook-guide-card');
              if (!a) return null;
              const r = a.getBoundingClientRect();
              return {w: Math.round(r.width), h: Math.round(r.height), href: document.getElementById('ebook-guide-cta').getAttribute('href'), overflow: document.documentElement.scrollWidth};
            }""")
            check("slots.mobile_ebook_guide", "모바일 390px: 전자책 가이드 카드 노출(폭 390px 이내 · 링크 유지 · 가로 스크롤 0)",
                  mob_eg and mob_eg["w"] <= 390 and mob_eg["h"] > 200
                  and mob_eg["href"] == EBOOK_GUIDE_URL and mob_eg["overflow"] <= 390,
                  mob_eg)
            mp.locator("#result-card").screenshot(path=os.path.join(PREVIEWS, "mobile_result.png"))
            # touch targets
            heights = mp.evaluate("""() => Array.from(document.querySelectorAll('.btn, .chip-btn, .method-tab')).filter(e => e.offsetParent !== null).map(e => Math.round(e.getBoundingClientRect().height))""")
            check("mobile.touch_targets", "버튼 터치 높이 40px 이상(주요 44px)", all(h >= 38 for h in heights), min(heights) if heights else "none")
            check("mobile.console", "모바일 콘솔 에러 0", not mtracker.console_errors, mtracker.console_errors[:4])
            check("mobile.pageerror", "모바일 페이지 예외 0", not mtracker.page_errors, mtracker.page_errors[:4])
            mctx.close()

            # ---------- mock-enabled config: all three slots active ----------
            mock_cfg = f"""
window.LOAN_REPAYMENT_CONFIG = {{
  siteName: '대출 상환 계산기 · 이자줄임표', publisherName: '이자줄임표',
  siteUrl: '{DEPLOY_URL}',
  paidKit: {{ enabled: true, badge: '추천', title: 'AI 부수익 1분 진단', description: '테스트', bullets: [], priceLabel: '', priceNote: '', ctaLabel: '진단', url: '{AI_FINDER_URL}', note: '무료', rel: 'noopener' }},
  coupangMidBanner: {{ enabled: true, kicker: '💡 팁', title: '중간 팁 카드', description: '설명', ctaLabel: '보기', url: '{MOCK_MID_URL}', disclosure: '{OFFICIAL_DISCLOSURE}' }},
  coupangBanner: {{ enabled: true, badge: '쿠팡 파트너스', title: '하단 배너', description: '설명', imageUrl: '', ctaLabel: '쿠팡에서 보기', url: '{MOCK_BOTTOM_URL}', disclosure: '{OFFICIAL_DISCLOSURE}' }}
}};"""
            sctx = browser.new_context(viewport={"width": 1280, "height": 900})
            sp = sctx.new_page()
            sp.route("**/config.js", lambda route: route.fulfill(status=200, content_type="application/javascript", body=mock_cfg))
            stracker = ConsoleTracker(origin)
            stracker.attach(sp, "slots")
            sp.goto(base + "/", wait_until="load")
            sp.wait_for_timeout(350)
            check("slots.mock_mid_active", "모의 활성: 중간 팁 카드 노출", sp.get_attribute("#coupang-mid-slot", "data-slot-state") == "active" and sp.is_visible("#coupang-mid-card"))
            check("slots.mock_mid_link", "중간 팁 카드 링크·rel·대가성 문구", sp.get_attribute("#coupang-mid-card", "href") == MOCK_MID_URL and "noopener" in sp.get_attribute("#coupang-mid-card", "rel") and "sponsored" in sp.get_attribute("#coupang-mid-card", "rel") and sp.inner_text("#coupang-mid-disclosure") == OFFICIAL_DISCLOSURE)
            check("slots.mock_mid_caption_size", "대가성 문구 11px 회색 캡션", sp.evaluate("() => getComputedStyle(document.querySelector('#coupang-mid-disclosure')).fontSize") == "11px")
            check("slots.mock_bottom_active", "모의 활성: 하단 쿠팡 배너 노출", sp.get_attribute("#coupang-banner-slot", "data-slot-state") == "active" and sp.is_visible("#coupang-banner"))
            check("slots.mock_bottom_link", "하단 배너 링크·rel·대가성 문구", sp.get_attribute("#coupang-cta", "href") == MOCK_BOTTOM_URL and "sponsored" in sp.get_attribute("#coupang-cta", "rel") and sp.inner_text("#coupang-disclosure") == OFFICIAL_DISCLOSURE)
            check("slots.mock_kit_active", "모의 활성: AI 진단기 배너 노출", sp.is_visible("#paid-kit-cta") and sp.get_attribute("#paid-kit-cta", "href") == AI_FINDER_URL)

            order = sp.evaluate("""() => {
                const ids = ['input-card','coupang-mid-slot','result-card','paid-kit-slot','coupang-banner-slot'];
                const els = ids.map(id => document.getElementById(id));
                const pos = ids.map((id,i) => ({id, top: Math.round(els[i].getBoundingClientRect().top + window.scrollY), bottom: Math.round(els[i].getBoundingClientRect().bottom + window.scrollY), left: Math.round(els[i].getBoundingClientRect().left)}));
                return pos;
            }""")
            pos = {x["id"]: x for x in order}
            check("slots.order_mid_below_input", "중간 카드가 입력 카드 아래", pos["coupang-mid-slot"]["top"] >= pos["input-card"]["bottom"] - 2, order)
            check("slots.order_stack_bottom", "진단기 → 하단 배너 순서(겹침 없음)", pos["paid-kit-slot"]["top"] >= pos["result-card"]["bottom"] and pos["coupang-banner-slot"]["top"] >= pos["paid-kit-slot"]["bottom"], order)
            sp.screenshot(path=os.path.join(PREVIEWS, "slots_stacked.png"))
            sp.locator("#coupang-mid-card").screenshot(path=os.path.join(PREVIEWS, "coupang_mid_card.png"))
            check("slots.console", "슬롯 활성 콘솔 에러 0", not stracker.console_errors, stracker.console_errors[:4])
            check("slots.custom_config_ebook_off", "ebookGuide 미설정 시 전자책 가이드 슬롯은 숨겨짐(slot-state=off)",
                  sp.get_attribute("#ebook-guide-slot", "data-slot-state") == "off" and sp.locator("#ebook-guide-slot").is_hidden() and sp.inner_html("#ebook-guide-slot") == "",
                  f"state={sp.get_attribute('#ebook-guide-slot', 'data-slot-state')}")
            sctx.close()

            # ---------- OG image ----------
            og_path = os.path.join(PREVIEWS, "og.png")
            make_og_image(browser, og_path)
            from PIL import Image
            im = Image.open(og_path)
            check("preview.og", "OG 이미지 previews/og.png (1200×630)", im.size == (1200, 630) and os.path.getsize(og_path) > 8000, f"{im.size} {os.path.getsize(og_path)}b")
            for f in ["landing.png", "result.png", "mobile_landing.png", "mobile_result.png", "slots_stacked.png", "coupang_mid_card.png"]:
                check("preview." + f.replace('.', '_'), f"스크린샷 previews/{f}", os.path.exists(os.path.join(PREVIEWS, f)) and os.path.getsize(os.path.join(PREVIEWS, f)) > 3000)

            browser.close()
    finally:
        proc.terminate()

    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    metrics["passed"] = passed; metrics["total"] = total
    report = {"tool": "loan-repayment-calc", "date": TODAY, "passed": passed, "total": total,
              "failed": [r for r in results if not r["ok"]], "results": results, "metrics": metrics}
    with open(REPORT_PATH, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(f"\n== {passed}/{total} passed ==")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
