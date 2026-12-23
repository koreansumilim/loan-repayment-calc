/* ==========================================================================
   이자줄임표 — 대출 상환 계산기 (원리금균등 · 원금균등 · 만기일시 · 중도상환)
   계산 로직 + UI
   --------------------------------------------------------------------------
   기준일: 2026-12-23
   - 원리금균등: 매월 (원금+이자) 일정, 거치기간에는 이자만 납부
   - 원금균등: 매월 원금 일정(대출원금 ÷ 상환개월), 이자는 잔액에 비례
   - 만기일시: 만기까지 이자만 납부, 만기에 원금 일시 상환
   - 중도상환수수료 = 중도상환원금 × 수수료율 × 잔존일수 ÷ 대출기간
     · 금융소비자보호법 제20조 제1항 제4호 나목: 대출계약 성립일부터 3년 이내 상환 시에만 부과
     · 계산기는 3년(36개월)을 기준으로 잔존월수/36 비례 적용 (KB국민은행 2026년 공시 산식)
     · 은행별로 분모를 '대출기간'으로 쓰는 곳도 있어 약정서 확인 필요
   - 2026년 1월 1일 이후 KB국민은행 부동산담보 중도상환수수료율: 변동금리 0.55% · 그 외 0.75%
     (5대 은행 주담대 0.55~0.95%, 카카오뱅크 면제 등 — 2026-12 공시 기준)
   - 2027년 상반기 스트레스 DSR: 수도권·규제지역 주담대 3단계 100%,
     지방(규제지역 외) 주담대 2단계 50%, 신용대출·기타 3단계(잔액 1억원 초과 시)
   ※ 금액 단위는 만원(원화 표기 시 ×10,000)입니다.
   ========================================================================== */
(function () {
  'use strict';

  var CFG = window.LOAN_REPAYMENT_CONFIG || {};

  var POLICY = {
    standardDate: '2026-12-23',
    feeCapMonths: 36,
    feeRates: { variable: 0.55, fixed: 0.75 },
    bankDsr: 40,
    nbfiDsr: 50,
    standardDisclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
  };

  /* ------------------------------------------------------------------ *
   *  유틸
   * ------------------------------------------------------------------ */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function numOf(v) {
    var n = Number(String(v == null ? '' : v).replace(/[^0-9.\-]/g, ''));
    return isFinite(n) ? n : 0;
  }
  function clamp(v, min, max) { v = Number(v); if (!isFinite(v)) return min; return Math.max(min, Math.min(max, v)); }
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtWon(n) { return Math.round(Number(n) || 0).toLocaleString('ko-KR') + '원'; }
  function fmtMan(n) {
    n = Math.round(Number(n) || 0);
    var eok = Math.floor(n / 10000), man = n % 10000;
    if (eok > 0 && man > 0) return eok + '억 ' + man.toLocaleString('ko-KR') + '만원';
    if (eok > 0) return eok + '억원';
    return man.toLocaleString('ko-KR') + '만원';
  }
  function fmtWonShort(won) {
    // 결과 카드 보조 표기: 1억 2,345만원 등
    return fmtMan(Math.round((Number(won) || 0) / 10000));
  }

  /* ------------------------------------------------------------------ *
   *  순수 계산 로직
   * ------------------------------------------------------------------ */
  function annuity(principal, r, n) {
    if (n <= 0) return 0;
    if (r === 0) return principal / n;
    var f = Math.pow(1 + r, n);
    return principal * r * f / (f - 1);
  }

  /* 한 방식의 월별 상환 시뮬레이션 */
  function simulate(P, r, n, g, method, extra, extraMonth, feeRatePct) {
    var balance = P;
    var rows = [];
    var totalInterest = 0, totalPay = 0, totalExtra = 0, fee = 0;
    var a = Math.max(1, n - g);
    var equalPrinc = P / a;
    var feeRate = (feeRatePct || 0) / 100;
    var extraUsedMonth = 0;

    for (var m = 1; m <= n && balance > 0.000001; m++) {
      var interest = balance * r;
      var principalPaid = 0;
      var payment = 0;
      var isGrace = m <= g;
      if (isGrace) {
        payment = interest;
      } else if (method === 'equalPI') {
        var remain = n - m + 1;
        var pay = annuity(balance, r, remain);
        principalPaid = Math.min(balance, Math.max(0, pay - interest));
        payment = principalPaid + interest;
      } else if (method === 'equalPrincipal') {
        principalPaid = Math.min(balance, equalPrinc);
        payment = principalPaid + interest;
      } else { // balloon / 만기일시
        if (m === n) principalPaid = balance;
        payment = principalPaid + interest;
      }

      var extraThis = 0;
      if (extra > 0 && m === extraMonth && !isGrace && (balance - principalPaid) > 0.000001) {
        extraThis = Math.min(extra, balance - principalPaid);
        principalPaid += extraThis;
        payment += extraThis;
        extraUsedMonth = m;
        if (m < POLICY.feeCapMonths) {
          fee = extraThis * feeRate * (POLICY.feeCapMonths - m) / POLICY.feeCapMonths;
        } else {
          fee = 0;
        }
      }

      balance = Math.max(0, balance - principalPaid);
      totalInterest += interest;
      totalPay += payment;
      totalExtra += extraThis;
      rows.push({ m: m, payment: payment, interest: interest, principal: principalPaid, balance: balance, extra: extraThis });
    }

    var firstRow = rows[0] || { payment: 0, interest: 0, principal: 0, balance: P };
    var firstAfterGraceRow = rows[Math.min(g, rows.length - 1)] || firstRow; // m = g+1 (0-index g)
    var lastRow = rows[rows.length - 1] || firstRow;
    var maxPayment = 0;
    rows.forEach(function (row) { if (row.payment - row.extra > maxPayment) maxPayment = row.payment - row.extra; });

    return {
      method: method,
      months: rows.length,
      monthlyPayment: (method === 'equalPI') ? annuity(P, r, a) : firstAfterGraceRow.payment,
      firstPayment: firstRow.payment,
      gracePayment: g > 0 ? P * r : 0,
      lastPayment: lastRow.payment,
      maxPayment: maxPayment,
      totalInterest: totalInterest,
      totalPayment: totalPay,
      totalExtra: totalExtra,
      fee: fee,
      balanceEnd: balance,
      schedule: rows
    };
  }

  function calcLoan(raw) {
    raw = raw || {};
    var P = Math.max(0, numOf(raw.principal)) * 10000;       // 만원 → 원
    var rate = clamp(numOf(raw.rate), 0, 100);
    var years = clamp(numOf(raw.years), 0.5, 60);
    var n = Math.max(1, Math.round(years * 12));
    var g = Math.round(clamp(numOf(raw.graceMonths), 0, n - 1));
    var method = raw.method || 'equalPI';
    if (['equalPI', 'equalPrincipal', 'balloon'].indexOf(method) < 0) method = 'equalPI';
    var extra = Math.max(0, numOf(raw.extra)) * 10000;
    var extraMonth = Math.round(clamp(numOf(raw.extraMonth), 1, n));
    var feeRatePct = Math.max(0, numOf(raw.feeRate));
    var r = rate / 100 / 12;

    var result = simulate(P, r, n, g, method, extra, extraMonth, feeRatePct);
    var base = simulate(P, r, n, g, method, 0, 0, 0);

    // 3종 비교 (중도상환·수수료 미적용)
    var methods = ['equalPI', 'equalPrincipal', 'balloon'];
    var compare = methods.map(function (mm) {
      var s = simulate(P, r, n, g, mm, 0, 0, 0);
      return { method: mm, monthlyPayment: s.monthlyPayment, firstPayment: s.firstPayment, totalInterest: s.totalInterest, totalPayment: s.totalPayment };
    });
    compare.forEach(function (c) { c.diffVsEqualPI = c.totalInterest - compare[0].totalInterest; });

    var interestSaved = Math.max(0, base.totalInterest - result.totalInterest);
    var netSaved = interestSaved - result.fee;
    var interestShare = result.totalPayment > 0 ? result.totalInterest / result.totalPayment : 0;

    return {
      input: { principal: P / 10000, rate: rate, years: n / 12, months: n, graceMonths: g, method: method, extra: extra / 10000, extraMonth: extraMonth, feeRate: feeRatePct },
      monthlyPayment: result.monthlyPayment,
      firstPayment: result.firstPayment,
      gracePayment: result.gracePayment,
      lastPayment: result.lastPayment,
      maxPayment: result.maxPayment,
      totalInterest: result.totalInterest,
      totalPayment: result.totalPayment,
      totalFee: result.fee,
      totalExtra: result.totalExtra,
      months: result.months,
      interestShare: interestShare,
      baseInterest: base.totalInterest,
      baseTotalPayment: base.totalPayment,
      interestSaved: interestSaved,
      netSaved: netSaved,
      compare: compare,
      schedule: result.schedule
    };
  }

  var METHOD_LABEL = { equalPI: '원리금균등', equalPrincipal: '원금균등', balloon: '만기일시' };

  /* ------------------------------------------------------------------ *
   *  DOM
   * ------------------------------------------------------------------ */
  function readForm() {
    return {
      principal: $('#loan-principal') ? $('#loan-principal').value : 0,
      rate: $('#loan-rate') ? $('#loan-rate').value : 0,
      years: $('#loan-years') ? $('#loan-years').value : 30,
      graceMonths: $('#loan-grace') ? $('#loan-grace').value : 0,
      method: $('#loan-method') ? $('#loan-method').value : 'equalPI',
      extra: $('#loan-extra') ? $('#loan-extra').value : 0,
      extraMonth: $('#loan-extra-month') ? $('#loan-extra-month').value : 12,
      feeRate: $('#loan-fee-rate') ? $('#loan-fee-rate').value : 0.55
    };
  }
  function setText(sel, text) { var el = $(sel); if (el) el.textContent = text; }

  function renderCompare(res) {
    var tbody = $('#compare-body');
    if (!tbody) return;
    var html = '';
    res.compare.forEach(function (c) {
      var active = c.method === res.input.method;
      var diff = c.diffVsEqualPI;
      var diffText = diff === 0 ? '기준' : (diff > 0 ? '+' + fmtWon(diff) : '−' + fmtWon(Math.abs(diff)));
      var monthly = c.method === 'balloon' ? c.monthlyPayment : c.monthlyPayment;
      html += '<tr class="' + (active ? 'is-active' : '') + '">' +
        '<th scope="row"><span class="m-dot m-' + c.method + '"></span>' + METHOD_LABEL[c.method] + (active ? ' <em>선택</em>' : '') + '</th>' +
        '<td class="num">' + (res.input.graceMonths > 0 && c.method !== 'balloon' ? fmtWon(c.monthlyPayment) + ' <small>(거치 후)</small>' : fmtWon(monthly)) + '</td>' +
        '<td class="num">' + fmtWon(c.firstPayment) + '</td>' +
        '<td class="num"><strong>' + fmtWon(c.totalInterest) + '</strong></td>' +
        '<td class="num">' + fmtWon(c.totalPayment) + '</td>' +
        '<td class="num ' + (diff > 0 ? 'diff-plus' : (diff < 0 ? 'diff-minus' : '')) + '">' + diffText + '</td>' +
      '</tr>';
    });
    tbody.innerHTML = html;
  }

  function renderSchedule(res) {
    var tbody = $('#schedule-body');
    if (!tbody) return;
    var rows = res.schedule;
    var pick = [];
    rows.slice(0, 6).forEach(function (r) { pick.push(r); });
    if (rows.length > 10) pick.push(rows[Math.floor(rows.length / 2)]);
    if (rows.length > 7) pick.push(rows[rows.length - 1]);
    var html = '';
    pick.forEach(function (r) {
      var label = r.m + '회차' + (r.extra > 0 ? ' <em>중도상환</em>' : '');
      html += '<tr' + (r.extra > 0 ? ' class="is-extra"' : '') + '>' +
        '<th scope="row">' + label + '</th>' +
        '<td class="num">' + fmtWon(r.payment) + '</td>' +
        '<td class="num">' + fmtWon(r.interest) + '</td>' +
        '<td class="num">' + fmtWon(r.principal) + '</td>' +
        '<td class="num">' + fmtWon(r.balance) + '</td>' +
      '</tr>';
    });
    tbody.innerHTML = html;
    var more = $('#schedule-more');
    if (more) more.textContent = '전체 ' + rows.length + '개월 중 주요 회차만 표시 · 1~6회차, 중간, 마지막 회차';
  }

  function render() {
    var raw = readForm();
    var res = calcLoan(raw);

    // 상환 방식 탭 활성 표시
    $all('.method-tab').forEach(function (btn) {
      var on = btn.getAttribute('data-method') === res.input.method;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.classList.toggle('is-on', on);
    });
    var methodInput = $('#loan-method');
    if (methodInput) methodInput.value = res.input.method;

    // 상단 요약
    var methodName = METHOD_LABEL[res.input.method];
    setText('#sum-method', methodName);
    setText('#sum-term', (res.input.months) + '개월' + (res.input.graceMonths > 0 ? ' · 거치 ' + res.input.graceMonths + '개월' : ''));
    setText('#sum-rate', res.input.rate + '%');

    var mainLabel;
    if (res.input.method === 'equalPI') mainLabel = res.input.graceMonths > 0 ? '거치 후 월 납부액' : '월 납부액';
    else if (res.input.method === 'equalPrincipal') mainLabel = res.input.graceMonths > 0 ? '거치 후 첫 납부액' : '첫 달 납부액';
    else mainLabel = '매월 이자';
    setText('#res-main-label', mainLabel);
    var mainVal = res.input.method === 'equalPI' ? res.monthlyPayment : (res.input.method === 'equalPrincipal' ? res.monthlyPayment : res.gracePayment || res.firstPayment);
    if (res.input.method === 'balloon') mainVal = res.input.principal > 0 ? (res.input.principal * 10000 * res.input.rate / 100 / 12) : 0;
    setText('#res-main', fmtWon(mainVal));
    setText('#res-main-sub', res.input.method === 'equalPI'
      ? '첫 달 납부액 ' + fmtWon(res.firstPayment) + ' · 마지막 달 ' + fmtWon(res.lastPayment)
      : (res.input.method === 'equalPrincipal'
        ? '마지막 달 납부액 ' + fmtWon(res.lastPayment) + ' · 원금 ' + fmtWon(res.input.principal * 10000 / Math.max(1, res.input.months - res.input.graceMonths)) + '/월'
        : '만기에 원금 ' + fmtWon(res.input.principal * 10000) + ' 일시 상환'));

    setText('#res-total-interest', fmtWon(res.totalInterest));
    setText('#res-total-interest-sub', '원금의 ' + (res.input.principal > 0 ? Math.round(res.totalInterest / (res.input.principal * 10000) * 100) : 0) + '% 수준');
    setText('#res-total-pay', fmtWon(res.totalPayment));
    setText('#res-total-pay-sub', '원금 + 이자 합계');
    setText('#res-first-pay', fmtWon(res.firstPayment));
    setText('#res-last-pay', fmtWon(res.lastPayment));
    setText('#res-grace-pay', res.input.graceMonths > 0 ? fmtWon(res.gracePayment) : '—');

    // 이자 비중 바
    var share = Math.round(res.interestShare * 1000) / 10;
    var barInt = $('#bar-interest'); var barPrin = $('#bar-principal');
    if (barInt) barInt.style.width = clamp(share, 0, 100) + '%';
    if (barPrin) barPrin.style.width = clamp(100 - share, 0, 100) + '%';
    setText('#bar-interest-label', '이자 ' + share + '%');
    setText('#bar-principal-label', '원금 ' + (Math.round((100 - share) * 10) / 10) + '%');

    // 중도상환 카드
    var extraCard = $('#extra-card');
    var hasExtra = res.input.extra > 0 && res.input.extraMonth >= 1 && res.input.extraMonth <= res.input.months;
    if (extraCard) extraCard.classList.toggle('is-empty', !hasExtra);
    if (hasExtra) {
      setText('#ex-saved', fmtWon(res.interestSaved));
      setText('#ex-fee', fmtWon(res.totalFee));
      setText('#ex-net', fmtWon(res.netSaved));
      setText('#ex-new-interest', fmtWon(res.totalInterest));
      setText('#ex-note', res.input.extraMonth + '개월 차에 ' + fmtMan(res.input.extra) + ' 중도상환 · 수수료율 ' + res.input.feeRate + '% · 3년 기준 잔존기간 비례');
    } else {
      setText('#ex-saved', '0원');
      setText('#ex-fee', '0원');
      setText('#ex-net', '0원');
      setText('#ex-new-interest', fmtWon(res.totalInterest));
      setText('#ex-note', '중도상환 금액을 1만원 이상 입력하면 절감 이자와 수수료를 계산해 드려요.');
    }

    renderCompare(res);
    renderSchedule(res);

    var verdict = $('#res-verdict');
    if (verdict) {
      if (res.input.principal <= 0) verdict.textContent = '대출 원금을 입력하면 바로 계산돼요.';
      else if (res.input.method === 'equalPI') verdict.textContent = '매월 납부액이 일정해 가계 계획을 세우기 쉬운 방식이에요.';
      else if (res.input.method === 'equalPrincipal') verdict.textContent = '첫 달 부담이 크지만 총이자가 가장 적은 방식이에요.';
      else verdict.textContent = '당장 부담은 적지만 만기에 원금을 한 번에 갚아야 하고 총이자가 가장 많아요.';
    }
  }

  /* 공유 링크 */
  function setUrlQuery() {
    if (!history.replaceState) return;
    var f = readForm();
    var q = [
      'p=' + Math.round(numOf(f.principal)), 'r=' + numOf(f.rate), 'y=' + numOf(f.years), 'g=' + Math.round(numOf(f.graceMonths)),
      'm=' + encodeURIComponent(f.method), 'ex=' + Math.round(numOf(f.extra)), 'exm=' + Math.round(numOf(f.extraMonth)), 'fee=' + numOf(f.feeRate)
    ].join('&');
    try { history.replaceState(null, '', '?' + q + location.hash); } catch (e) { /* ignore */ }
  }
  function setVal(sel, v) { var el = $(sel); if (el && v != null) el.value = v; }
  function applyQuery() {
    var p = new URLSearchParams(location.search);
    if (!p.toString()) return;
    if (p.has('p')) setVal('#loan-principal', p.get('p'));
    if (p.has('r')) setVal('#loan-rate', p.get('r'));
    if (p.has('y')) setVal('#loan-years', p.get('y'));
    if (p.has('g')) setVal('#loan-grace', p.get('g'));
    if (p.has('m')) setVal('#loan-method', p.get('m'));
    if (p.has('ex')) setVal('#loan-extra', p.get('ex'));
    if (p.has('exm')) setVal('#loan-extra-month', p.get('exm'));
    if (p.has('fee')) setVal('#loan-fee-rate', p.get('fee'));
  }
  function resetForm() {
    setVal('#loan-principal', 30000);
    setVal('#loan-rate', 4.0);
    setVal('#loan-years', 30);
    setVal('#loan-grace', 0);
    setVal('#loan-method', 'equalPI');
    setVal('#loan-extra', 0);
    setVal('#loan-extra-month', 12);
    setVal('#loan-fee-rate', 0.55);
    render(); setUrlQuery();
  }

  function toast(msg) {
    var el = $('#toast'); if (!el) return;
    el.textContent = msg; el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.hidden = true; }, 2200);
  }
  function copyText(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast(done); }, function () { fallbackCopy(text, done); });
    } else { fallbackCopy(text, done); }
  }
  function fallbackCopy(text, done) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      document.execCommand('copy'); document.body.removeChild(ta);
      toast(done);
    } catch (e) { toast('복사에 실패했어요. 직접 선택해 복사해 주세요.'); }
  }
  function summaryText() {
    var res = calcLoan(readForm());
    var lines = [
      '대출 상환 계산 — 이자줄임표',
      '대출원금 ' + fmtMan(res.input.principal) + ' · 금리 ' + res.input.rate + '% · ' + res.input.months + '개월' + (res.input.graceMonths > 0 ? ' (거치 ' + res.input.graceMonths + '개월)' : '') + ' · ' + METHOD_LABEL[res.input.method],
      '월 납부액 ' + fmtWon(res.input.method === 'equalPI' ? res.monthlyPayment : res.firstPayment) + ' · 총 이자 ' + fmtWon(res.totalInterest) + ' · 총 상환액 ' + fmtWon(res.totalPayment)
    ];
    if (res.input.extra > 0) {
      lines.push('중도상환 ' + fmtMan(res.input.extra) + ' (' + res.input.extraMonth + '개월 차): 이자 절감 ' + fmtWon(res.interestSaved) + ' · 수수료 ' + fmtWon(res.totalFee) + ' · 순절감 ' + fmtWon(res.netSaved));
    }
    return lines.join('\n');
  }

  /* 배너 슬롯 렌더 */
  function renderSlots() {
    /* 함께 보면 좋은 실전 가이드 — 2팀 전자책 (결과 영역 아래 · 자사 전자책 안내 카드) */
    var eg = CFG.ebookGuide || {};
    var egSlot = document.getElementById('ebook-guide-slot');
    if (egSlot) {
      var egUrl = String(eg.url || '');
      if (eg.enabled && /^https?:\/\//.test(egUrl)) {
        egSlot.hidden = false;
        egSlot.setAttribute('data-slot-state', 'active');
        var egPoints = Array.isArray(eg.points) && eg.points.length
          ? '<ul class="book-guide-points" aria-label="핵심 구성">' + eg.points.map(function (pt) { return '<li>' + esc(pt) + '</li>'; }).join('') + '</ul>'
          : '';
        egSlot.innerHTML =
          '<article class="book-guide" id="ebook-guide-card" aria-labelledby="ebook-guide-title">' +
            '<div class="book-guide-cover" aria-hidden="true">' +
              (eg.coverKicker ? '<span class="book-guide-cover-kicker">' + esc(eg.coverKicker) + '</span>' : '') +
              '<strong class="book-guide-cover-title">' + esc(eg.coverTitle || eg.title || '') + '</strong>' +
              (eg.coverAuthor ? '<span class="book-guide-cover-author">' + esc(eg.coverAuthor) + '</span>' : '') +
            '</div>' +
            '<div class="book-guide-body">' +
              '<span class="book-guide-kicker">' + esc(eg.kicker || '함께 보면 좋은 실전 가이드') + '</span>' +
              '<h2 class="book-guide-title" id="ebook-guide-title">' + esc(eg.title || '') + '</h2>' +
              '<p class="book-guide-desc">' + esc(eg.description || '') + '</p>' +
              egPoints +
              '<div class="book-guide-foot">' +
                '<p class="book-guide-meta">' +
                  (eg.price ? '<strong class="book-guide-price">' + esc(eg.price) + '</strong>' : '') +
                  (eg.priceNote ? '<span class="book-guide-note">' + esc(eg.priceNote) + '</span>' : '') +
                '</p>' +
                '<a class="btn btn-primary" id="ebook-guide-cta" href="' + esc(egUrl) + '" target="_blank" rel="' + esc(eg.rel || 'noopener') + '">' +
                  esc(eg.ctaLabel || '살펴보기') +
                '</a>' +
              '</div>' +
            '</div>' +
          '</article>';
      } else {
        egSlot.hidden = true;
        egSlot.setAttribute('data-slot-state', 'off');
        egSlot.innerHTML = '';
      }
    }

    var kit = CFG.paidKit || {};
    var kitSlot = document.getElementById('paid-kit-slot');
    if (kitSlot) {
      if (kit.enabled && kit.url) {
        kitSlot.hidden = false;
        kitSlot.setAttribute('data-slot-state', 'active');
        var bullets = Array.isArray(kit.bullets) && kit.bullets.length
          ? '<ul class="promo-bullets">' + kit.bullets.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>' : '';
        kitSlot.innerHTML =
          '<aside class="promo-card promo-kit" id="paid-kit-card" aria-label="' + esc(kit.title || '연결 배너') + '">' +
            '<div class="promo-body">' +
              '<span class="promo-badge">' + esc(kit.badge || '추천') + '</span>' +
              '<h3 class="promo-title">' + esc(kit.title || '') + '</h3>' +
              '<p class="promo-desc">' + esc(kit.description || '') + '</p>' + bullets +
              (kit.note ? '<p class="promo-note">' + esc(kit.note) + '</p>' : '') +
            '</div>' +
            '<div class="promo-action">' +
              (kit.priceLabel ? '<p class="promo-price"><span>' + esc(kit.priceLabel) + '</span></p>' : '') +
              (kit.priceNote ? '<p class="promo-price-note">' + esc(kit.priceNote) + '</p>' : '') +
              '<a class="btn btn-primary" id="paid-kit-cta" href="' + esc(kit.url) + '" target="_blank" rel="' + esc(kit.rel || 'noopener') + '">' + esc(kit.ctaLabel || '보러 가기') + '</a>' +
            '</div>' +
          '</aside>';
      } else {
        kitSlot.hidden = true; kitSlot.setAttribute('data-slot-state', 'off'); kitSlot.innerHTML = '';
      }
    }

    var cp = CFG.coupangBanner || {};
    var cpSlot = document.getElementById('coupang-banner-slot');
    if (cpSlot) {
      if (cp.enabled && cp.url) {
        cpSlot.hidden = false; cpSlot.setAttribute('data-slot-state', 'active');
        cpSlot.innerHTML =
          '<aside class="promo-card promo-coupang" id="coupang-banner" aria-label="' + esc(cp.title || '쿠팡 파트너스 배너') + '">' +
            (cp.imageUrl ? '<img class="promo-image" src="' + esc(cp.imageUrl) + '" alt="" loading="lazy">' : '') +
            '<div class="promo-body">' +
              '<span class="promo-badge promo-badge-coupang">' + esc(cp.badge || '쿠팡 파트너스') + '</span>' +
              '<h3 class="promo-title">' + esc(cp.title || '') + '</h3>' +
              '<p class="promo-desc">' + esc(cp.description || '') + '</p>' +
              '<p class="promo-disclosure" id="coupang-disclosure">' + esc(cp.disclosure || '') + '</p>' +
            '</div>' +
            '<div class="promo-action"><a class="btn btn-primary" id="coupang-cta" href="' + esc(cp.url) + '" target="_blank" rel="noopener sponsored">' + esc(cp.ctaLabel || '보러 가기') + '</a></div>' +
          '</aside>';
      } else {
        cpSlot.hidden = true; cpSlot.setAttribute('data-slot-state', 'off'); cpSlot.innerHTML = '';
      }
    }

    var cm = CFG.coupangMidBanner || {};
    var cmSlot = document.getElementById('coupang-mid-slot');
    if (cmSlot) {
      if (cm.enabled && cm.url) {
        cmSlot.hidden = false; cmSlot.setAttribute('data-slot-state', 'active');
        cmSlot.innerHTML =
          '<a class="tip-pick" id="coupang-mid-card" href="' + esc(cm.url) + '" target="_blank" rel="noopener sponsored">' +
            (cm.kicker ? '<span class="tip-pick-kicker">' + esc(cm.kicker) + '</span>' : '') +
            '<span class="tip-pick-title">' + esc(cm.title || '') + '</span>' +
            '<span class="tip-pick-desc">' + esc(cm.description || '') + '</span>' +
            '<span class="tip-pick-more" id="coupang-mid-cta">' + esc(cm.ctaLabel || '자세히 보기') + ' <span aria-hidden="true">→</span></span>' +
            '<span class="tip-pick-foot"><span class="tip-pick-partner">쿠팡 파트너스</span><span id="coupang-mid-disclosure">' + esc(cm.disclosure || '') + '</span></span>' +
          '</a>';
      } else {
        cmSlot.hidden = true; cmSlot.setAttribute('data-slot-state', 'off'); cmSlot.innerHTML = '';
      }
    }
  }

  function init() {
    if (!$('#calc-form')) return;
    applyQuery();

    var form = $('#calc-form');
    form.addEventListener('submit', function (e) { e.preventDefault(); render(); setUrlQuery(); });
    form.addEventListener('input', function () { render(); setUrlQuery(); });
    form.addEventListener('change', function () { render(); setUrlQuery(); });

    $all('.method-tab').forEach(function (btn) {
      btn.addEventListener('click', function () {
        setVal('#loan-method', btn.getAttribute('data-method'));
        render(); setUrlQuery();
      });
    });
    $all('.chip-btn[data-principal]').forEach(function (btn) {
      btn.addEventListener('click', function () { setVal('#loan-principal', btn.getAttribute('data-principal')); render(); setUrlQuery(); });
    });
    $all('.chip-btn[data-rate]').forEach(function (btn) {
      btn.addEventListener('click', function () { setVal('#loan-rate', btn.getAttribute('data-rate')); render(); setUrlQuery(); });
    });
    $all('.chip-btn[data-extra]').forEach(function (btn) {
      btn.addEventListener('click', function () { setVal('#loan-extra', btn.getAttribute('data-extra')); render(); setUrlQuery(); });
    });

    var reset = $('#calc-reset'); if (reset) reset.addEventListener('click', resetForm);
    var copyBtn = $('#copy-result'); if (copyBtn) copyBtn.addEventListener('click', function () { copyText(summaryText(), '결과를 복사했어요.'); });
    var linkBtn = $('#copy-link'); if (linkBtn) linkBtn.addEventListener('click', function () { copyText(location.href.split('#')[0] + location.search, '링크를 복사했어요.'); });

    renderSlots();
    render();
  }

  window.LoanRepaymentCalc = {
    POLICY: POLICY,
    annuity: annuity,
    calcLoan: calcLoan,
    fmtWon: fmtWon,
    METHOD_LABEL: METHOD_LABEL
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
