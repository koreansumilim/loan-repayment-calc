/* ==========================================================================
   이자줄임표 — 대출 상환 계산기 (원리금균등 · 원금균등 · 만기일시 · 중도상환)
   --------------------------------------------------------------------------
   이 파일만 수정하면 사이트에 바로 반영됩니다. (빌드 과정 없음)

   1) siteUrl — 배포 주소 (canonical · og:url · og:image · 공유 링크)
   2) paidKit — 결과 하단 AI 부수익 1분 진단기 배너 (2026-12-23 첫 배포부터 활성)
   3) coupangMidBanner — 입력 카드 아래 첫 화면 상시 노출 '에디터 추천 팁' 카드
      · 본문 파스텔 톤에 녹아든 네이티브 카드 · 카드 전체가 링크
      · 쿠팡 파트너스 대가성 문구는 카드 하단 11px 회색 캡션
      · 1팀 쿠팡 파트너스 단축 링크를 받으면 url 입력 후 enabled: true 로 변경
   4) coupangBanner — 페이지 하단 배너 슬롯 (1팀 단축 링크 대기 · enabled:false)
   5) 계산 기준(중도상환수수료 3년 상한 · 금리 계산식)은 app.js 상단 POLICY 객체에 정리
   ========================================================================== */

window.LOAN_REPAYMENT_CONFIG = {
  siteName: '대출 상환 계산기 · 이자줄임표',
  publisherName: '이자줄임표',

  /* 배포 주소 */
  siteUrl: 'https://koreansumilim.github.io/loan-repayment-calc/',

  /* AI 부수익 1분 진단기 연결 배너 슬롯 (결과 하단 · 2026-12-23 라이브 활성) */
  paidKit: {
    enabled: true,
    badge: '이자 줄이는 동안 같이 챙기기',
    title: '매달 나가는 이자, 조금이라도 덜고 싶다면 — 내게 맞는 AI 부수익 루트 1분 진단',
    description: '대출 상환 부담이 클수록 작은 현금흐름 하나가 힘이 돼요. 얼굴·인스타 없이 집에서 시작하는 AI 부업 유형을 6문항으로 확인해 보세요.',
    bullets: [],
    priceLabel: '',
    priceNote: '',
    ctaLabel: '1분 무료 진단 해보기',
    url: 'https://koreansumilim.github.io/ai-income-finder/',
    note: '무료 · 회원가입 없음 · 답변은 브라우저에만 저장',
    rel: 'noopener'
  },

  /* 쿠팡 파트너스 중간 추천 카드 (입력 카드 아래 · 첫 화면 상시 노출 · 네이티브 팁 카드)
     ※ 1팀 쿠팡 파트너스 단축 링크 대기 — url 입력 후 enabled: true 로 변경 */
  coupangMidBanner: {
    enabled: false,
    kicker: '💡 대출 갈아타기 전에 같이 챙기는 것',
    title: '금리 비교만큼 중요한 건 서류·한도 미리 정리해 두는 거예요',
    description: '대출 실행 전에 준비하면 좋은 서류 보관함과 상환 계획표. 고정·변동 금리 조건을 나란히 적어 두면 갈아타기 판단이 쉬워져요.',
    ctaLabel: '준비물 살펴보기',
    url: '',
    disclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
  },

  /* 쿠팡 파트너스 하단 배너 슬롯 (페이지 하단 · 1팀 단축 링크 대기 · enabled:false) */
  coupangBanner: {
    enabled: false,
    badge: '쿠팡 파트너스',
    title: '대출 상환·가계 관리에 도움 되는 안내서',
    description: '이자 계산과 상환 계획을 정리할 때 곁에 두면 좋은 책',
    imageUrl: '',
    ctaLabel: '쿠팡에서 보기',
    url: '',
    disclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
  }
};
