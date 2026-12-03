# AlgoRover Brand Overview → 구현 매핑 (페이지별)

원본: *AlgoRover Brand Overview – English* (17쪽). 각 페이지의 내용이 이 레포의 어디에 반영되었는지 정리했다.
✅ 코드로 구현 · 📝 문서로 반영 · ⏳ 범위 밖(향후 과제)

| p. | PDF 내용 | 반영 위치 | 상태 |
|---:|---|---|:---:|
| 1 | *From trading thesis to live execution* — 글로벌 크립토 트레이더를 위한 AI 네이티브 퀀트 인프라 | README 헤드라인, 보고서 §1 | 📝 |
| 2 | 미국 본사, 홍콩·싱가포르 오피스. AI·퀀트 금융·소프트웨어 엔지니어링 결합 | 보고서 §2.1 | 📝 |
| 3 | 팀 전문 분야(AI, 퀀트 금융, 소프트웨어, 핀테크) / 출신(NYU, UC Berkeley, Tsinghua, Peking) | 보고서 §2.1 | 📝 |
| 4 | 글로벌 전략 리서치 네트워크: 전략 발굴 → 검증 → 최신 유지, 트레이더가 직접 검증 | `marketplace.py`(발굴), `backtest.walk_forward`(검증), `regime.regime_timeline`(업데이트 판단) | ✅ |
| 5 | 재량적 통찰(시장 관찰·해석·복기) → 체계적 규칙(진입/청산, 포지션 크기, 동적 리스크) | `strategies.py` 전체, `paper.max_position_frac`, `VolTargeted` | ✅ |
| 6 | Define · Backtest · Execute · Refine 4단계 | `strategies` / `backtest` / `paper` / `backtest.grid_search·walk_forward·reduce_drawdown` | ✅ |
| 7 | *Markets never rest* — 자리 비우면 돌파 놓침, 밤새면 꼬리 추격, 감정으로 계획 파기 → 규율 자동화 | 보고서 §3 문제 정의 | 📝 |
| 8 | 24/7 실행, 수탁·통제권 유지 / 모니터·실행, 검토·정지 / 로컬 또는 자체 VPS, 키는 실행 장비에만 / 장비·연결 온라인 유지 | `paper.PaperTrader`(on_bar, stop, run log), `security.RUN_TARGETS`, `load_credentials`, `deployment_checklist.reminder` | ✅ |
| 9 | 레짐별 플레이북: 추세(추세추종·돌파), 박스권(평균회귀), 고변동성(동적 리스크), 펀딩비 변화(펀딩 차익), 불확실(디리스크·헤지·현금) | `regime.PLAYBOOK` 6개 레짐, `FundingArbitrage`, `RiskOff` | ✅ |
| 10 | 4,600+ 전략 마켓플레이스: 마켓·스타일·타임프레임·리스크 라벨, 연환산·샤프·MDD, 비교·파라미터 조정 후 재테스트, 단기 외삽 경고 | `marketplace.CATALOG`(9개 카드), `list_cards`, `compare`, CLI `optimize`, `workbench()` 경고문 | ✅ (규모는 축소) |
| 11 | 자연어로 거래: 6가지 기능 + 예시 질문 6개 | `assistant.CAPABILITIES`, `assistant.ask` — 예시 6개 모두 테스트로 라우팅 검증 | ✅ |
| 12 | AI 에이전트(Codex, Claude Code, Cursor, WorkBuddy) 안에서 실행: 플러그인 활성화 → 거래소/페이퍼 연결 → 프롬프트·승인 | `security.SUPPORTED_AGENTS`, CLI가 에이전트에서 호출 가능한 형태, `PaperTrader(mode="live")`는 승인 필수 | ✅ (플러그인 자체는 ⏳) |
| 13 | 스타일 설명 → AI가 맞는 전략 제시 (BTC Trend and Two Profit Targets / Price Channel / Moving Average Trend) | `marketplace.match`, `TwoProfitTargets`, `PriceChannel`, `MATrend` | ✅ |
| 14 | 실제 마찰을 반영한 백테스트: 90일 BTC/USDT, 연환산·총 P&L·MDD·샤프, 10 bps maker / 10 bps taker | `BacktestConfig(maker_bps, taker_bps, maker_ratio)`, `BacktestResult.workbench()`, `total_pnl` | ✅ |
| 15 | 페이퍼에서 증명 후 라이브: 배포 점검, 페이퍼 실행, 라이브 여부는 사용자가 결정 / 모니터(Demo, Reconciled OK, 버전, 실현·미실현 P&L, 오픈 포지션, Desired 상태, 정지·청산·일시정지·로그) | `PaperExchange`, `PaperTrader.status()`, `reconcile()`, `realized_pnl`, `unrealized_pnl`, `deployed_at`, 3가지 제어 | ✅ |
| 16 | 지원 생태계(Binance, OKX, Bybit, Bitget, Gate.io / 4개 에이전트), 비수탁, 로컬 키 저장(읽기·거래만, 출금 비활성), 긴급 정지 | `security.SUPPORTED_EXCHANGES`, `check_permissions`, `PaperTrader.stop` | ✅ |
| 17 | *Ideas into rules. Rules into execution.* 웹사이트·연락처, 투자 조언 아님 고지 | README Links/Disclaimer | 📝 |

## 축소·제외한 부분과 이유

- **전략 4,600개 → 9개**: 구조(카드 메타데이터·비교·매칭)만 재현. 실제 전략 수집은 리서치 네트워크가 필요.
- **마켓플레이스 예시 수치**(예: Maple CCI 2778% 등): 다른 데이터·기간의 결과라 재현 대상이 아니며, PDF 자체도 단기 외삽 경고를 붙임 → 수치 대신 경고 문구를 `workbench()`에 반영.
- **실거래 어댑터·AI 플러그인**: 안전을 위해 MVP에서는 페이퍼만. `mode="live"`는 승인 없으면 `PermissionError`, 승인해도 `NotImplementedError`.
- **실제 거래소 시세·펀딩비**: 셸 네트워크 제한으로 합성 데이터 사용. `--csv`, `--funding-csv`로 실제 데이터 투입 가능.
