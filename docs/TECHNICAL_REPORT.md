# 기술 보고서: 규칙 기반 크립토 퀀트 실행 파이프라인 (rover v0.1)

> 작성일: 2026-12-03 · 레포: `limpst/rwa-side-project` · 참고 자료: AlgoRover Brand Overview (2026)

---

## 1. 개요 (Executive Summary)

이 프로젝트는 AlgoRover가 제시하는 **"Define → Backtest → Execute → Refine"** 4단계 워크플로를 최소 단위의 Python 코드(`rover` 패키지)로 직접 구현한 것이다.

- **Define** — 시장에 대한 가설(추세, 박스권, 변동성)을 명시적 규칙(진입·청산·포지션 크기)으로 코드화
- **Backtest** — 수수료·슬리피지를 반영해 과거 데이터에서 검증, look-ahead bias 차단
- **Execute** — 한 봉씩 들어오는 데이터에 반응하는 페이퍼 트레이더, 정지/일시정지/청산 제어
- **Refine** — 파라미터 그리드 탐색 + **walk-forward 검증**으로 과적합 측정

목표는 "수익 나는 전략을 찾는 것"이 아니라, **전략을 신뢰할 수 있게 검증하고 안전하게 실행하는 인프라의 핵심 원리를 이해·재현**하는 것이다.

## 2. 왜 이 일을 하는가 (Motivation)

| 문제 | 이 프로젝트의 대응 |
|---|---|
| **재량 매매의 일관성 부족** — 감정, 피로, 24/7 시장에서 놓치는 기회 | 규칙을 코드로 고정해 같은 조건에서 항상 같은 결정 |
| **백테스트 과신** — 수수료 무시, 미래 정보 누출, 짧은 기간 연환산 | 비용 내장 백테스터, 다음 봉 체결 원칙, 단기 연환산 경고 |
| **과적합(Data snooping)** — 수천 개 전략 중 우연히 좋아 보이는 것 선택 | in-sample/out-of-sample 분리한 walk-forward 검증 |
| **시장 레짐 변화** — 추세 전략은 박스권에서, 평균회귀는 추세장에서 손실 | 레짐 판별 → 전략 플레이북 매칭 |
| **운영 리스크** — 키 유출, 통제 불능 봇 | 비수탁(non-custodial) 설계, 출금권한 off, 즉시 정지 제어 |

개인적 동기:
1. 상용 플랫폼(AlgoRover 등)이 무엇을 자동화하는지 **블랙박스 없이** 이해
2. 학술적으로 검증된 전략(시계열 모멘텀, 변동성 관리)과 검증 방법론(Deflated Sharpe 등)을 실제 코드로 연결
3. 이후 실거래 어댑터, AI 에이전트(Claude Code 등) 연동으로 확장할 수 있는 기반 확보

## 3. 용어 정리 (Glossary)

| 용어 | 정의 |
|---|---|
| **OHLCV** | 시가(Open)·고가(High)·저가(Low)·종가(Close)·거래량(Volume). 봉(bar) 데이터의 기본 단위 |
| **포지션 (Position)** | 보유 노출. 본 구현에서는 `[-1, 1]`의 목표 비중 (1=전액 롱, -1=전액 숏, 0=무포지션) |
| **무기한 선물 (Perpetual Futures, Perp)** | 만기가 없는 선물. 현물가와의 괴리를 펀딩비로 조정 |
| **펀딩비 (Funding Rate)** | Perp 롱·숏 간 주기적 지급액. 양수면 롱이 숏에게 지급 |
| **백테스트 (Backtest)** | 과거 데이터로 전략을 시뮬레이션해 성과를 추정 |
| **페이퍼 트레이딩 (Paper Trading)** | 실제 자금 없이 실시간/재생 데이터로 주문·체결을 모의 실행 |
| **수수료 (Fee, bps)** | 거래 대금 대비 비용. 1 bp = 0.01%. Maker(호가 제공)/Taker(호가 소진) 구분 |
| **슬리피지 (Slippage)** | 주문 의도 가격과 실제 체결 가격의 차이 |
| **Look-ahead Bias** | 결정 시점에 알 수 없었던 미래 정보를 사용하는 오류 |
| **샤프 지수 (Sharpe Ratio)** | 초과수익의 평균 ÷ 표준편차 × √(연간 기간 수). 위험 조정 수익률 |
| **최대 낙폭 (Max Drawdown, MDD)** | 자산곡선의 고점 대비 최대 하락률 |
| **연환산 수익률 (Annualized Return)** | 기간 수익률을 1년 기준으로 환산. 짧은 기간일수록 과장됨 |
| **레짐 (Regime)** | 시장의 상태 구분: 상승추세 / 하락추세 / 박스권 / 고변동성 |
| **시계열 모멘텀 (TSMOM)** | 자산 자신의 과거 수익률 부호로 롱/숏을 정하는 추세추종 |
| **평균회귀 (Mean Reversion)** | 가격이 평균에서 멀어지면 되돌아온다는 가정에 베팅 |
| **돈치안 채널 (Donchian Channel)** | 최근 N봉 최고가/최저가로 만든 밴드. 돌파 전략에 사용 |
| **Z-score** | (가격 − 이동평균) ÷ 이동표준편차. 평균 대비 이탈 정도 |
| **변동성 타깃팅 (Volatility Targeting)** | 실현 변동성에 반비례해 포지션 크기를 조절 |
| **효율성 비율 (Efficiency Ratio, ER)** | 순이동 ÷ 경로 길이. 1에 가까우면 직선적 추세, 0이면 횡보 |
| **In-sample / Out-of-sample (IS/OOS)** | 파라미터를 고른 구간 / 고르지 않은 검증 구간 |
| **Walk-forward 분석** | IS 최적화 → 다음 OOS 평가를 창(window)을 굴리며 반복 |
| **과적합 (Overfitting)** | 과거 잡음까지 학습해 미래 성과가 무너지는 현상 |
| **비수탁 (Non-custodial)** | 자금은 거래소 계정에, API 키는 실행 장비에만 보관 |

## 4. 시스템 구조 (Architecture)

```
rover/
├── data.py        # OHLCV CSV 로더, 레짐 전환 합성 데이터 생성기
├── strategies.py  # Define: 4개 전략 (signal(df) -> 목표 포지션)
├── regime.py      # 레짐 판별 + 플레이북 추천
├── backtest.py    # Backtest/Refine: 비용 반영 백테스트, 그리드 탐색, walk-forward
├── paper.py       # Execute: 봉 단위 페이퍼 트레이더 + 운영 제어
└── cli.py         # python -m rover {regime,backtest,optimize,walkforward,paper}
tests/test_rover.py  # 15개 단위 테스트 (look-ahead, 비용, 제어 등)
```

데이터 흐름:

```
OHLCV ─▶ regime.detect ─▶ 전략 선택 ─▶ strategy.signal (t 종가 결정)
                                          │
                     ┌────────────────────┴───────────────────┐
                     ▼                                        ▼
          backtest: pos.shift(1) × ret − 비용         paper: on_bar → 주문/체결
                     │                                        │
              metrics / walk-forward                 stop / pause / close / log
```

## 5. 알고리즘 (Algorithms)

### 5.1 이동평균 교차 (MA Crossover) — 추세추종

$$
\text{pos}_t = \begin{cases} +1 & \text{SMA}_{f}(C)_t > \text{SMA}_{s}(C)_t \\ -1 & \text{otherwise} \end{cases}
$$

기본값 `fast=20`, `slow=60`. 근거: 단순 기술적 규칙의 예측력(Brock et al., 1992), 시계열 모멘텀(Moskowitz et al., 2012; Hurst et al., 2017).

### 5.2 돈치안 돌파 (Donchian Breakout) — 추세/돌파

- 진입: $C_t > \max(H_{t-N..t-1})$ 이고 $V_t \ge k \cdot \overline{V}_N$ → 롱 (대칭으로 숏)
- 청산: 롱은 $C_t < \min(L_{t-M..t-1})$, 숏은 $C_t > \max(H_{t-M..t-1})$
- 기본값 `N=40`, `M=20`, `k=1.0`. 채널은 `shift(1)`로 현재 봉을 제외해 미래 정보 차단
- PDF의 "Enter only on a breakout with higher volume" 예시 프롬프트를 거래량 필터로 구현

### 5.3 Z-score 평균회귀 — 박스권

$$
z_t = \frac{C_t - \mu_W}{\sigma_W}, \quad
\text{진입: } z_t \le -z_{in} \Rightarrow +1,\; z_t \ge z_{in} \Rightarrow -1, \quad
\text{청산: } |z_t| \le z_{out}
$$

기본값 `W=30`, `z_in=2.0`, `z_out=0.5`. 근거: 상대가치/평균회귀 규칙(Gatev et al., 2006).

### 5.4 변동성 타깃팅 (Vol Targeting) — 동적 리스크

$$
\text{pos}_t = \text{pos}^{inner}_t \cdot \min\!\left(1, \frac{\sigma^{*}}{\hat\sigma_t}\right)
$$

$\hat\sigma_t$는 48봉 실현 변동성. 고변동성 구간에서 노출을 자동 축소. 근거: Moreira & Muir (2017).

### 5.5 레짐 판별

1. **고변동성**: 최근 100봉 변동성 > 장기 중앙값 × 1.5
2. **추세**: 로그가격 회귀 기울기의 |t| > 10 **그리고** 효율성 비율 > 0.15 → 기울기 부호로 상승/하락
3. 그 외 **박스권**

| 레짐 | 추천 전략 |
|---|---|
| 상승/하락 추세 | `ma_cross`, `breakout` |
| 박스권 | `mean_reversion` |
| 고변동성 | `vol_target` |

마르코프 국면전환 모형(Hamilton, 1989)의 단순화된 규칙 기반 대안이다.

### 5.6 백테스트 엔진

$$
r^{s}_t = \text{pos}_{t-1} \cdot r_t \;-\; |\text{pos}_{t-1} - \text{pos}_{t-2}| \cdot \frac{\text{fee} + \text{slip}}{10^4}
$$

- **No look-ahead**: t 종가에서 결정한 포지션은 t+1 봉 수익률에만 적용 (테스트로 검증)
- **비용**: 회전율(turnover) × (수수료 + 슬리피지), 기본 10 bps + 2 bps
- **지표**: 총수익, 연환산, MDD, 샤프(24/7 기준 연간 기간 수 자동 추정), 승률, 비용 합계

### 5.7 Walk-forward 검증

```
[ train 600 | test 200 ]
        [ train 600 | test 200 ]
                [ train 600 | test 200 ] ...
```

각 창에서 IS 그리드 최적 파라미터를 고정해 다음 OOS 구간을 평가한다. **IS 샤프 ≫ OOS 샤프**이면 과적합 신호이다 (Bailey & López de Prado, 2014; Harvey et al., 2016).

### 5.8 페이퍼 실행 엔진

- 매 봉: 목표 비중 × 자본 × `max_position_frac` ÷ 가격 = 목표 수량 → 차이만큼 주문
- 체결가에 슬리피지, 대금에 수수료 반영. 먼지 주문(< 1 USDT) 무시
- 제어: `stop(close_positions=True/False)`, `pause_new_orders()` (축소만 허용), `resume()`
- 실거래 시 `_fill`만 거래소 어댑터로 교체 — API 키는 실행 장비 밖으로 나가지 않음

## 6. 실험 결과 (합성 데이터)

> ⚠️ 아래는 **합성 데이터**(2,000봉, 1시간봉, seed=42) 결과이다. 생성기가 강한 추세 구간을 포함하므로 추세 전략에 유리하게 편향되어 있다. 실제 성과의 근거가 아니다.

| 전략 | 총수익 | 연환산 | MDD | 샤프 | 거래 |
|---|---:|---:|---:|---:|---:|
| ma_cross | +57.98% | 641% | 48.19% | 2.83 | 32 |
| breakout | +99.36% | 1,953% | 26.56% | 4.79 | 47 |
| mean_reversion | −62.10% | −98.57% | 65.73% | −6.45 | 112 |
| vol_target | +47.81% | 454% | 40.72% | 2.88 | 521 |

Walk-forward (train 600 / test 200):

| 전략 | 평균 IS 샤프 | 평균 OOS 샤프 | 누적 OOS 수익 |
|---|---:|---:|---:|
| ma_cross | 4.22 | 6.20 | +125.25% |
| breakout | 5.13 | 6.01 | +128.76% |

**해석**
1. **연환산의 함정**: 약 83일 수익 58%가 연환산 641%로 부풀려진다. AlgoRover 자료의 고수익 수치에 붙은 "단기 외삽" 경고와 같은 현상이다.
2. **레짐 불일치**: 평균회귀는 추세 위주 데이터에서 크게 손실 → 레짐 판별 후 전략을 고르는 이유.
3. **OOS > IS는 데이터 탓**: 합성 데이터의 추세가 규칙적이라 OOS가 더 좋게 나왔다. 실제 시장에서는 보통 OOS가 IS보다 낮으며, 이 격차가 과적합의 크기다.
4. **비용 민감도**: `vol_target`은 거래 521회로 비용 부담이 가장 크다. 회전율 관리가 중요하다.

## 7. 한계와 향후 과제

- [ ] 실제 거래소 데이터 연동 (ccxt, Binance/OKX/Bybit 히스토리) 및 결과 재검증
- [ ] Deflated Sharpe Ratio, PBO(Probability of Backtest Overfitting) 계산 추가
- [ ] 펀딩비 차익(perp funding-rate arbitrage) 전략 — 펀딩비 데이터 필요
- [ ] 레짐 판별을 HMM/Markov switching으로 고도화
- [ ] 실거래 어댑터: 데모 계정 → 승인 후 라이브, 출금권한 off 키만 허용
- [ ] 시장충격 모델(Almgren & Chriss, 2001) 기반 슬리피지
- [ ] 레포 이름(RWA)에 맞춰 토큰화 실물자산(RWA) 시장으로 범위 확장 여부 결정

## 8. 참고문헌 (SCI/SSCI 학술지 중심)

**추세추종 · 기술적 분석**
1. Brock, W., Lakonishok, J., & LeBaron, B. (1992). Simple technical trading rules and the stochastic properties of stock returns. *Journal of Finance*, 47(5), 1731–1764.
2. Moskowitz, T. J., Ooi, Y. H., & Pedersen, L. H. (2012). Time series momentum. *Journal of Financial Economics*, 104(2), 228–250.
3. Hurst, B., Ooi, Y. H., & Pedersen, L. H. (2017). A century of evidence on trend-following investing. *Journal of Portfolio Management*, 44(1), 15–29.
4. Neely, C. J., Rapach, D. E., Tu, J., & Zhou, G. (2014). Forecasting the equity risk premium: The role of technical indicators. *Management Science*, 60(7), 1772–1791.

**평균회귀 · 상대가치**
5. Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs trading: Performance of a relative-value arbitrage rule. *Review of Financial Studies*, 19(3), 797–827.

**변동성 관리 · 리스크**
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

**기타 자료**
- AlgoRover. (2026). *AlgoRover Brand Overview* [회사 소개 자료]. https://www.algorover.ai

---

*본 문서와 코드는 연구·학습 목적이며 투자 권유가 아니다. 디지털 자산 파생상품 거래는 원금 손실 위험이 크다.*
