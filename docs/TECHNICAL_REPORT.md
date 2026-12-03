# 기술 보고서: 규칙 기반 크립토 퀀트 실행 파이프라인 (rover v0.2)

> 작성일: 2026-12-03 · 레포: `limpst/rwa-side-project`
> 원자료: *AlgoRover Brand Overview – English* (17쪽) — 페이지별 반영 내역은 [PDF_COVERAGE.md](PDF_COVERAGE.md)

---

## 1. 개요 (Executive Summary)

AlgoRover는 *"From trading thesis to live execution"* 을 표방하는, 글로벌 크립토 트레이더용 **AI 네이티브 퀀트 인프라**다. 핵심은 재량적 시장 통찰을 체계적 규칙으로 바꾸고, **Define → Backtest → Execute → Refine** 4단계로 실전 실행까지 연결하는 것이다.

이 프로젝트는 그 흐름 전체를 작은 Python 패키지 `rover`로 직접 재구현했다.

| 단계 | 내용 | 구현 |
|---|---|---|
| **Define** | 가설을 진입·청산·포지션 크기·동적 리스크 규칙으로 코드화 | 전략 9종, 6개 레짐 플레이북 |
| **Backtest** | 수수료(maker/taker)·슬리피지 반영, look-ahead 차단 | 비용 내장 엔진, 워크벤치 리포트 |
| **Execute** | 페이퍼에서 증명 후 사용자가 라이브 여부 결정 | 페이퍼 거래소, 모니터, 대사(reconcile), 정지/일시정지 |
| **Refine** | 체결 추적, 레짐 변화 대응, 과적합 측정 | 그리드 탐색, walk-forward, 낙폭 축소 탐색 |

여기에 **전략 마켓플레이스**(비교·스타일 매칭), **자연어 인터페이스**(6가지 기능), **보안 점검**(비수탁·로컬 키·출금 차단)을 더해 PDF의 17쪽 전 내용을 코드 또는 문서로 반영했다. 37개 테스트로 동작을 검증한다.

## 2. 배경

### 2.1 원자료 출처: AlgoRover

- **거점**: 미국 본사, 홍콩·싱가포르 오피스 — "Based in the U.S. Built for global markets."
- **역량**: AI, 퀀트 금융, 소프트웨어 엔지니어링, 핀테크의 결합
- **팀 출신**: New York University, UC Berkeley, Tsinghua University, Peking University
- **리서치 네트워크**: 퀀트 연구자·개발자와 협업해 전략을 **발굴 → 검증 → 최신 유지**하고, 트레이더가 결과를 직접 검증할 수 있게 함
- **생태계**: 거래소 Binance·OKX·Bybit·Bitget·Gate.io, AI 에이전트 Codex·Claude Code·Cursor·WorkBuddy(preview)

### 2.2 왜 이 일을 하는가 (Motivation)

1. **블랙박스 해체** — 상용 플랫폼이 무엇을 자동화하는지 직접 구현해 원리를 이해한다.
2. **학술 근거와 코드 연결** — 시계열 모멘텀, 변동성 관리, 백테스트 과적합 같은 검증된 연구를 실제 코드로 옮긴다.
3. **신뢰할 수 있는 검증 습관** — 화려한 단기 연환산 수익률이 아니라 비용·과적합·레짐을 고려한 평가를 체화한다.
4. **확장 기반** — 실거래 어댑터, AI 에이전트 연동, 레포 이름(RWA)에 맞춘 토큰화 실물자산 시장 확장의 토대를 만든다.

## 3. 문제 정의: "Markets never rest. But you can."

| 문제 (PDF p.7) | 결과 | rover의 대응 |
|---|---|---|
| 자리를 비우면 돌파를 놓친다 | 기회 손실 | 24/7 봉 단위 실행(`PaperTrader.on_bar`) |
| 밤새 지켜보면 꼬리(wick)를 쫓는다 | 피로 매매, 고점 매수 | 종가 기준 규칙, 다음 봉 체결 |
| 감정으로 매매하면 계획이 깨진다 | 일관성 붕괴 | 규칙을 코드로 고정 |
| 백테스트 과신 | 실전 성과 붕괴 | 비용 반영, walk-forward, 단기 연환산 경고 |
| 레짐 변화 | 전략 부적합 손실 | 레짐 판별 → 플레이북 |
| 키 유출·통제 불능 봇 | 자금 손실 | 비수탁, 출금권한 차단, 즉시 정지, 대사 불일치 시 자동 일시정지 |

## 4. 용어 정리 (Glossary)

| 용어 | 정의 |
|---|---|
| **OHLCV** | 시가·고가·저가·종가·거래량. 봉(bar) 데이터의 기본 단위 |
| **포지션 (Position)** | 보유 노출. 본 구현에서는 `[-1, 1]`의 목표 비중 (1=전액 롱, -1=전액 숏, 0=무포지션) |
| **포지션 사이징 (Position Sizing)** | 신호 강도와 자본에 따라 보유 수량을 정하는 규칙 |
| **무기한 선물 (Perpetual, Perp)** | 만기가 없는 선물. 현물가와의 괴리를 펀딩비로 조정 |
| **펀딩비 (Funding Rate)** | Perp 롱·숏 간 주기적(보통 8시간) 지급액. 양수면 롱이 숏에게 지급 |
| **델타 중립 (Delta-neutral)** | 현물 롱 + Perp 숏처럼 가격 방향 노출을 상쇄한 포지션 |
| **캐리 (Carry)** | 가격 변화가 아닌 보유 자체에서 생기는 수익 (예: 펀딩비 수취) |
| **백테스트 (Backtest)** | 과거 데이터로 전략을 시뮬레이션해 성과를 추정 |
| **워크벤치 (Workbench)** | 백테스트 결과를 연환산·총 P&L·MDD·샤프·수수료 조건으로 요약한 카드 |
| **페이퍼 트레이딩 / 데모 계정** | 실제 자금 없이 주문·체결을 모의 실행 |
| **Maker / Taker 수수료** | 호가를 제공(지정가 대기)하면 maker, 호가를 소진(시장가)하면 taker. 1 bp = 0.01% |
| **슬리피지 (Slippage)** | 의도한 가격과 실제 체결가의 차이 |
| **Look-ahead Bias** | 결정 시점에 알 수 없었던 미래 정보를 쓰는 오류 |
| **샤프 지수 (Sharpe Ratio)** | 평균 수익 ÷ 표준편차 × √(연간 기간 수). 위험 조정 수익률 |
| **최대 낙폭 (MDD)** | 자산곡선 고점 대비 최대 하락률 |
| **연환산 수익률** | 기간 수익률의 1년 환산. 짧은 기간일수록 과장됨(단기 외삽) |
| **실현 / 미실현 P&L** | 청산으로 확정된 손익 / 보유 포지션의 평가 손익 |
| **대사 (Reconciliation)** | 시스템이 기대하는 포지션과 거래소 계정 실제 포지션을 대조 |
| **레짐 (Regime)** | 시장 상태: 상승·하락 추세 / 박스권 / 고변동성 / 펀딩비 변화 / 불확실 |
| **시계열 모멘텀 (TSMOM)** | 자산 자신의 과거 수익 부호로 롱/숏을 정하는 추세추종 |
| **평균회귀 (Mean Reversion)** | 평균에서 멀어진 가격이 되돌아온다는 가정 |
| **돈치안 / 가격 채널** | 최근 N봉 최고가·최저가로 만든 밴드, 돌파 전략에 사용 |
| **Z-score** | (가격 − 이동평균) ÷ 이동표준편차 |
| **변동성 타깃팅** | 실현 변동성에 반비례해 포지션 크기 조절 |
| **익절 / 손절 (Take-profit / Stop-loss)** | 목표 수익 도달 시 청산 / 허용 손실 도달 시 청산 |
| **히스테리시스 (Hysteresis)** | 진입과 청산 기준을 다르게 둬 잦은 왕복 매매를 줄이는 기법 |
| **효율성 비율 (ER)** | 순이동 ÷ 경로 길이 (1=직선 추세, 0=횡보) |
| **IS / OOS** | 파라미터를 고른 구간 / 고르지 않은 검증 구간 |
| **Walk-forward 분석** | IS 최적화 → OOS 평가를 창을 굴리며 반복 |
| **과적합 (Overfitting)** | 과거 잡음까지 맞춰 미래 성과가 무너지는 현상 |
| **비수탁 (Non-custodial)** | 자금은 거래소 계정에, 키는 실행 장비에만 |
| **최소 권한 (Least Privilege)** | API 키에 읽기·거래만 허용, 출금 비활성 |
| **VPS** | 사용자가 직접 운영하는 가상 서버. 24/7 실행 환경 |

## 5. 시스템 구조

```
rover/
├── data.py         OHLCV·펀딩비 로더, 합성 데이터 생성
├── strategies.py   Define: 전략 9종 (signal(df) → 목표 포지션)
├── regime.py       6개 레짐 판별, 플레이북, 레짐 타임라인
├── backtest.py     Backtest/Refine: 비용 엔진, 워크벤치, 그리드, walk-forward, 낙폭 축소
├── marketplace.py  전략 카드, 비교, 스타일 매칭
├── assistant.py    자연어 의도 → 6가지 기능
├── paper.py        Execute: 페이퍼 거래소, 트레이더, 모니터, 대사, 제어
├── security.py     키 로딩, 권한 점검, 배포 체크리스트
└── cli.py          python -m rover {regime,market,match,compare,backtest,optimize,
                                     walkforward,improve,paper,ask,check}
```

```
 자연어 요청 ─▶ assistant.ask ─┬─▶ regime.detect ─▶ PLAYBOOK ─▶ marketplace.compare
                               ├─▶ marketplace.match (스타일 → 전략 카드)
                               ├─▶ backtest.run / workbench / reduce_drawdown / grid_search
                               └─▶ paper.PaperTrader ─▶ PaperExchange (자금·포지션 보관)
                                         │                    ▲
                                         └── reconcile ───────┘  불일치 시 신규 주문 중지
```

## 6. 알고리즘

### 6.1 추세추종 계열

**이동평균 교차 (`ma_cross`)** — $\text{SMA}_{20} > \text{SMA}_{60}$ 이면 +1, 아니면 −1.

**이동평균 추세 (`ma_trend`, PDF의 "Moving Average Trend")** — $C_t > \text{SMA}_{50}$ 이면 +1, 아니면 −1. 일봉 신호, 숏 가능.

**거래량 확인 돌파 (`breakout`)** — $C_t > \max(H_{t-40..t-1})$ 이고 $V_t \ge k\,\overline{V}_{40}$ 이면 롱(대칭으로 숏). 반대편 20봉 채널 이탈 시 청산. PDF 예시 *"Enter only on a breakout with higher volume"* 을 $k$로 구현.

**가격 채널 (`price_channel`, PDF의 "Price Channel")** — 거래량 필터 없는 20/10봉 돈치안. 일봉 신호, 숏 가능.

**추세 + 2단계 익절 (`two_profit_targets`, PDF의 "BTC Trend and Two Profit Targets")**

```
진입:  SMA20 > SMA100  and  C > SMA100  and  (직전 청산 후 추세 조건이 한 번 꺼졌다 켜짐)
보유:  수익률 ≥ +3%  → 비중 0.5 (절반 익절)
청산:  수익률 ≥ +6%  or  ≤ −3% (손절)  or  추세 조건 소멸
```

롱 전용, 체크 빈도 낮음 — PDF의 "fewer check-ins, long only, two take-profit orders" 설명에 대응.

### 6.2 평균회귀 (`mean_reversion`)

$z_t = (C_t-\mu_{30})/\sigma_{30}$; $z\le-2$ 롱, $z\ge2$ 숏, $|z|\le0.5$ 청산.

### 6.3 동적 리스크 (`vol_target`)

$\text{pos}_t = \text{pos}^{inner}_t \cdot \min(1, \sigma^*/\hat\sigma_t)$, $\hat\sigma_t$는 48봉 실현 변동성.

### 6.4 펀딩비 차익 (`funding_arb`)

델타 중립 캐리. 가격 수익이 아니라 펀딩비만 수익원이며, 현물·Perp 두 다리를 거래하므로 비용 ×2.

$$
r^{s}_t = \text{pos}_{t-1}\cdot f_t \;-\; 2\,|\Delta\text{pos}|\cdot\frac{\text{fee}+\text{slip}}{10^4}
$$

- $\bar f$(72봉 평균) > 임계값 → +1 (현물 롱 / Perp 숏, 양의 펀딩 수취)
- $\bar f$ < −임계값 → −1 (현물 숏 / Perp 롱)
- **히스테리시스**: 펀딩 부호가 바뀔 때만 청산 → 두 다리 비용이 캐리를 잠식하는 것을 방지 (적용 전 샤프 −7.6 → 적용 후 +0.44)

### 6.5 디리스크 (`risk_off`)

불확실 레짐에서 신규 진입 없이 현금 유지. 기존 포지션은 `stop(close_positions=True)`로 정리.

### 6.6 레짐 판별과 플레이북

판별 순서 (최근 100봉):

1. **펀딩비 변화**: 최근 24봉 평균 펀딩과 그 이전 24봉 평균의 부호가 다름
2. **고변동성**: 최근 변동성 > 장기 중앙값 × 1.5
3. **추세**: 로그가격 회귀 기울기 |t| > 10 이고 ER > 0.15
4. **박스권**: ER ≤ 0.08
5. **불확실**: 그 외

| 레짐 | 접근 (PDF p.9) | 전략 |
|---|---|---|
| 상승 추세 | Trend following and breakouts | ma_cross, breakout, two_profit_targets, ma_trend |
| 하락 추세 | Trend following and breakouts | ma_cross, price_channel, ma_trend |
| 박스권 | Mean reversion and range trading | mean_reversion |
| 고변동성 | Volatility & dynamic risk controls | vol_target |
| 펀딩비 변화 | Perp funding rate arbitrage | funding_arb |
| 불확실 | De-risk, hedge, or stay in cash | risk_off |

Hamilton(1989) 국면전환 모형의 규칙 기반 단순화이며, `regime_timeline()`으로 시점별 레짐 변화를 추적해 전략 교체 시점(Refine)을 판단한다.

### 6.7 백테스트 엔진

$$
r^{s}_t = \text{pos}_{t-1}\cdot r_t - L\,|\text{pos}_{t-1}-\text{pos}_{t-2}|\cdot\frac{\phi_{eff}+s}{10^4},\qquad
\phi_{eff} = m\,\phi_{maker} + (1-m)\,\phi_{taker}
$$

- $L$: 다리 수(일반 1, 펀딩 차익 2), $m$: maker 체결 비율, $s$: 슬리피지
- t 종가 결정 → t+1 봉 적용 (look-ahead 없음, 테스트로 검증)
- 지표: 총수익, 연환산, **총 P&L(USDT)**, MDD, 샤프(24/7 기준 연간 기간 수 자동 추정), 승률, 비용 합계, 일평균 거래 수
- `workbench()`: PDF p.14 형식(기간·마켓, 연환산, 총 P&L, MDD, 샤프, maker/taker 수수료) + 1년 미만이면 **단기 외삽 경고** 자동 표기

### 6.8 Refine: 개선과 과적합 측정

- **그리드 탐색**: 파라미터 조합을 샤프 순으로 정렬
- **Walk-forward**: train 600 / test 200 창을 굴리며 IS 최적 파라미터로 OOS 평가. IS ≫ OOS 이면 과적합 (Bailey & López de Prado, 2014; Harvey et al., 2016)
- **낙폭 축소 (`reduce_drawdown`)**: *"Cut max drawdown without killing upside"* — 기준 수익의 80% 이상을 유지하는 후보 중 MDD 최소 조합 선택

### 6.9 마켓플레이스와 스타일 매칭

각 전략 카드: 스타일, 타임프레임, 마켓, 리스크 라벨(High risk / Regime specific / Moderate / Low), 진입·청산 규칙 설명, 롱 전용 여부, 체크 빈도.

매칭 점수 = (문장 단어 ∩ 카드 태그) + (언급된 마켓) + (바쁨/소수 체크인 → 체크 빈도 낮은 카드 +2) + ("daily" → 일봉 카드 +2) − (숏 원함인데 롱 전용 −3).

PDF p.13 예시 *"I trade BTC trends and can't watch the market all day"* → 1위 BTC Trend and Two Profit Targets, 2·3위 Price Channel / Moving Average Trend — PDF의 제안과 동일 (테스트로 고정).

### 6.10 자연어 인터페이스 (`assistant.ask`)

키워드 기반 의도 분류 → 6가지 기능으로 라우팅. PDF p.11의 예시 질문 6개 + p.14 백테스트 요청을 모두 테스트로 검증한다.

| 예시 질문 | 의도 | 동작 |
|---|---|---|
| BTC is ranging. What setups fit? | explore | 박스권 플레이북 전략 비교 |
| Enter only on a breakout with higher volume. | define_rules | 거래량 1.5배 필터 돌파 규칙 생성·백테스트 |
| How did this setup hold up over the last year? | backtest | 최근 1년 워크벤치 |
| Cut max drawdown without killing upside. | improve | `reduce_drawdown` |
| Run this in paper so I can step away overnight. | deploy_paper | 페이퍼 실행·모니터 |
| Funding flipped negative. How should I adjust? | funding_adjust | 펀딩 부호 해석 + 차익 전략 백테스트 |

실제 AI 에이전트(Codex, Claude Code, Cursor 등) 안에서는 에이전트가 언어 이해를 맡고 같은 CLI를 호출하는 구조다.

### 6.11 페이퍼 실행과 모니터

- **PaperExchange**가 자금·포지션을 보관(비수탁 구조 모사), 트레이더는 주문만 전송
- 목표 수량 = 목표 비중 × 자본 × `max_position_frac` ÷ 가격, **10% 리밸런싱 밴드**로 불필요한 미세 주문 억제 (체결 283건 → 33건)
- 평균단가 기반 **실현/미실현 P&L**, 수수료 차감
- 매 봉 **대사**: 트레이더 포지션 ≠ 계정 포지션이면 로그 기록 + 신규 주문 자동 중지
- 상태: 거래소·Demo, 전략 버전, 배포·갱신 시각, Desired 상태, Reconciled OK/MISMATCH, 오픈 포지션
- 제어: Stop and close positions / Stop (keep positions) / Pause new orders / Run log
- `mode="live"`: 승인 없으면 `PermissionError`, 승인해도 MVP에서는 `NotImplementedError`

### 6.12 보안

- 키는 실행 장비의 환경변수(`BINANCE_API_KEY` 등)에서만 로드, `repr`에서 마스킹
- `check_permissions`: 출금 권한이 켜져 있으면 거부, 읽기·거래 권한 필수
- `deployment_checklist`: 지원 거래소, 실행 위치(local/vps), 모드(live면 경고), "장비와 거래소 연결을 온라인으로 유지" 안내

## 7. 실험 결과 (합성 데이터)

> ⚠️ 합성 데이터(1시간봉 2,000개 ≈ 83일, seed=42, 수수료 10/10 bps + 슬리피지 2 bps) 결과다. 생성기가 강한 추세 구간을 포함해 추세 전략에 유리하다. **실제 성과의 근거가 아니다.**

| 전략 | 리스크 라벨 | 연환산 | 샤프 | MDD | 일평균 거래 |
|---|---|---:|---:|---:|---:|
| Price Channel | Regime specific | 2,842% | 4.93 | 27.5% | 1.21 |
| Volume-Confirmed Breakout | High risk | 1,953% | 4.79 | 26.6% | 0.56 |
| Moving Average Trend | Regime specific | 1,447% | 3.71 | 30.9% | 1.30 |
| Moving Average Crossover | Moderate | 641% | 2.83 | 48.2% | 0.38 |
| Volatility-Targeted Trend | Moderate | 454% | 2.88 | 40.7% | 6.26 |
| Perp Funding Rate Arbitrage | Low | 0.6% | 0.44 | 0.9% | 0.08 |
| Stay in Cash | Low | 0% | — | 0% | 0 |
| BTC Trend and Two Profit Targets | Moderate | −71.3% | −4.73 | 25.6% | 0.90 |
| Z-Score Range Fade | High risk | −98.6% | −6.45 | 65.7% | 1.34 |

**Walk-forward (train 600 / test 200)**

| 전략 | 평균 IS 샤프 | 평균 OOS 샤프 | 누적 OOS 수익 |
|---|---:|---:|---:|
| ma_cross | 4.22 | 6.20 | +125.3% |
| breakout | 5.13 | 6.01 | +128.8% |
| price_channel | 5.52 | **3.60** | +49.6% |
| ma_trend | 4.94 | 6.82 | +147.2% |

**낙폭 축소 (`improve --strategy ma_cross`)**: (20, 60) → (10, 50)으로 MDD 48.2% → 30.8%, 총수익 58.0% → 86.8%.

**해석**

1. **연환산의 함정** — 83일 수익을 연환산하면 수천 %가 된다. PDF 마켓플레이스의 고수익 수치에도 같은 단기 외삽 경고가 붙어 있다. 이 때문에 `workbench()`는 1년 미만 결과에 경고를 자동으로 붙인다.
2. **레짐이 전부** — 같은 데이터에서 추세 전략은 큰 이익, 평균회귀는 큰 손실. 2단계 익절 전략도 하락 비중이 큰 구간이라 롱 전용 한계로 손실. 전략 선택 전에 레짐 판별이 필요한 이유다.
3. **과적합 신호** — price_channel은 IS 5.52 → OOS 3.60으로 떨어져 파라미터 선택 효과가 일부 우연임을 시사한다. 다른 전략의 OOS > IS는 합성 데이터의 규칙적 추세 때문이며, 실제 시장에서는 보통 반대다.
4. **비용 민감도** — vol_target은 하루 6회 이상 거래로 비용 부담이 크고, 펀딩 차익은 히스테리시스 없이는 비용 때문에 손실이었다.

## 8. 한계와 향후 과제

- [ ] 실제 거래소 시세·펀딩비(ccxt, Binance/OKX/Bybit 히스토리)로 재검증
- [ ] Deflated Sharpe Ratio, PBO(Probability of Backtest Overfitting) 추가
- [ ] 레짐 판별을 HMM / Markov switching으로 고도화
- [ ] 거래소 데모 계정 어댑터 → 승인 기반 라이브 어댑터 (출금 권한 off 키만 허용)
- [ ] AI 에이전트 플러그인(MCP 서버 형태)으로 `rover` 기능 노출
- [ ] Almgren & Chriss(2001) 시장충격 모델 기반 슬리피지
- [ ] 전략 카탈로그 확장 및 자동 재검증(Keep strategies up to date)
- [ ] RWA(토큰화 실물자산) 시장으로 범위 확장 여부 결정

## 9. 참고문헌 (SCI/SSCI 학술지 중심)

**추세추종 · 기술적 분석**
1. Brock, W., Lakonishok, J., & LeBaron, B. (1992). Simple technical trading rules and the stochastic properties of stock returns. *Journal of Finance*, 47(5), 1731–1764.
2. Moskowitz, T. J., Ooi, Y. H., & Pedersen, L. H. (2012). Time series momentum. *Journal of Financial Economics*, 104(2), 228–250.
3. Hurst, B., Ooi, Y. H., & Pedersen, L. H. (2017). A century of evidence on trend-following investing. *Journal of Portfolio Management*, 44(1), 15–29.
4. Neely, C. J., Rapach, D. E., Tu, J., & Zhou, G. (2014). Forecasting the equity risk premium: The role of technical indicators. *Management Science*, 60(7), 1772–1791.

**평균회귀 · 상대가치**
5. Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs trading: Performance of a relative-value arbitrage rule. *Review of Financial Studies*, 19(3), 797–827.

**변동성 관리 · 성과 평가**
6. Moreira, A., & Muir, T. (2017). Volatility-managed portfolios. *Journal of Finance*, 72(4), 1611–1644.
7. Sharpe, W. F. (1966). Mutual fund performance. *Journal of Business*, 39(1), 119–138.
8. Lo, A. W. (2002). The statistics of Sharpe ratios. *Financial Analysts Journal*, 58(4), 36–52.

**백테스트 과적합 · 다중검정**
9. Bailey, D. H., & López de Prado, M. (2014). The deflated Sharpe ratio: Correcting for selection bias, backtest overfitting, and non-normality. *Journal of Portfolio Management*, 40(5), 94–107.
10. Harvey, C. R., Liu, Y., & Zhu, H. (2016). …and the cross-section of expected returns. *Review of Financial Studies*, 29(1), 5–68.

**레짐**
11. Hamilton, J. D. (1989). A new approach to the economic analysis of nonstationary time series and the business cycle. *Econometrica*, 57(2), 357–384.

**암호화폐**
12. Liu, Y., & Tsyvinski, A. (2021). Risks and returns of cryptocurrency. *Review of Financial Studies*, 34(6), 2689–2727.
13. Liu, Y., Tsyvinski, A., & Wu, X. (2022). Common risk factors in cryptocurrency. *Journal of Finance*, 77(2), 1133–1177.
14. Detzel, A., Liu, H., Strauss, J., Zhou, G., & Zhu, Y. (2021). Learning and predictability via technical analysis: Evidence from bitcoin and stocks with hard-to-value fundamentals. *Financial Management*, 50(1), 107–137. doi:10.1111/fima.12310

**집행 · 거래비용**
15. Almgren, R., & Chriss, N. (2001). Optimal execution of portfolio transactions. *Journal of Risk*, 3(2), 5–39.

**원자료**
- AlgoRover. (2026). *AlgoRover Brand Overview – English* [회사 소개 자료, 17쪽]. https://www.algorover.ai

---

*본 문서와 코드는 연구·학습 목적의 개인 프로젝트이며 AlgoRover와 제휴·보증 관계가 없다. 투자 권유가 아니며, 디지털 자산 파생상품 거래는 원금 손실 위험이 크다.*
