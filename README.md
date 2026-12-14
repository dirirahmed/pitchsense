# PitchSense

**Live demo:** https://pitchsense-0ydl.onrender.com

Soccer match prediction, live replay, and full-season simulation. Pick a real 2015/16 match, see what the models thought would happen, press Play, and watch the win probability move with every goal — then jump to the season simulator to see how the whole league would have played out if the 10,000-run dice had fallen differently.

## What it does

- **Pre-match predictions** from Logistic Regression and Gradient Boosting, benchmarked against an always-pick-home floor and Bet365's implied probabilities
- **Dynamic Elo ratings** that evolve chronologically across every historical match, fed back into the models as features
- **Live replay** of every goal in the real match, streamed over WebSocket
- **Monte Carlo win probability** recomputed after each goal (10,000 simulations per call, Poisson goal rates adjusted for score and red cards)
- **Clutch moment detection** when a goal swings the probability by more than 15 pp
- **Full-season Monte Carlo** — replay an entire league season 10,000 times from the stored match probabilities to get title / top-4 / top-6 / relegation odds per team
- **Walk-forward evaluation lab** showing how the models performed across six held-out seasons rather than one lucky split
- **Team analytics** with Elo evolution charts

## Tech stack

| Layer | Stack |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy, Alembic, WebSockets |
| ML | scikit-learn, NumPy, Pandas, custom Elo engine |
| Database | PostgreSQL (Neon serverless in production) |
| Frontend | React, TypeScript, Vite, React Router, Recharts |
| Tests | pytest + httpx (backend), Vitest + Testing Library (frontend) |
| Infra | Docker, Docker Compose, GitHub Actions, Render |

## Architecture

```
┌──────────────┐   HTTPS/WSS    ┌──────────────┐    SQL     ┌──────────────┐
│  React SPA   │ ─────────────> │  FastAPI     │ ────────>  │  PostgreSQL  │
│  (Render     │ <───────────── │  (Render     │ <────────  │  (Neon)      │
│   Static)    │                │   Docker)    │            │              │
└──────────────┘                └──────────────┘            └──────────────┘
                                      │
                                      ├─ Pre-match REST
                                      ├─ WebSocket replay
                                      ├─ Live Monte Carlo engine
                                      ├─ Full-season Monte Carlo
                                      ├─ Elo history + evaluation lab
                                      └─ Walk-forward metrics
```

Offline training writes models and precomputed predictions to `data/artifacts/`. An ETL pipeline ingests the Kaggle European Soccer Database into Postgres and folds every match through the Elo engine.

## Results

### Walk-forward validation

Every row trains on all seasons before the target and tests on the target season. No single-split cherry-picking.

| Season | LR accuracy | GB accuracy | Bet365 (benchmark) |
|---|---|---|---|
| 2010/11 | 50.7% | 49.5% | ~52% |
| 2011/12 | 53.3% | 51.5% | ~52% |
| 2012/13 | 51.2% | 50.3% | ~52% |
| 2013/14 | 53.3% | 53.0% | ~52% |
| 2014/15 | 52.2% | 51.7% | ~52% |
| 2015/16 | 50.4% | 50.0% | 52.3% |

- **Baseline (always pick home):** ~44.2% across all seasons
- **Mean LR accuracy:** 51.8% · **Mean GB accuracy:** 51.0%
- **LR log loss (2015/16):** 0.993 · **Bet365 log loss (2015/16):** 0.975

The models are **stable across every season** — not a lucky one-split result. They beat the trivial baseline by 6–8 points and come within 2 points of Bet365's implied probabilities on the 2015/16 test set.

### Feature set

- Last-5-match points per game (per team)
- Last-5-match goals scored and conceded (per team)
- Head-to-head record over the last 5 meetings
- Average FIFA "overall" rating for the starting XI
- **Dynamic Elo pre-match rating** (and Elo difference) for both teams

### Dataset

| | Count |
|---|---|
| Matches | 25,979 |
| Teams | 299 |
| Players | 11,060 |
| FIFA rating snapshots | 183,142 |
| Starting XI lineups | 542,281 player slots |
| Goal events | 39,798 (across 13,222 matches) |
| Elo snapshots | 51,958 (one per team per match) |
| Pre-match predictions | 3,089 (2015/16 holdout) |
| Evaluation runs | 12 (6 seasons × 2 models) |

### Testing

| Suite | Count | Coverage |
|---|---|---|
| Backend (pytest) | 78 | 69% |
| Frontend (Vitest) | 7 | not measured |

## Known limitations

- **FIFA ratings are video-game ratings**, not measured performance. Useful as a squad-strength proxy, nothing more.
- **~210 matches in the 2015/16 test season** have no prediction because at least one starting player lacked a FIFA snapshot before the match date. Opening-weekend signings are the main cause.
- **Goal event XML is incomplete in some leagues.** Premier League, Bundesliga, Serie A and La Liga have ~100% coverage in 2015/16; Ligue 1 has 66%, other leagues very little. Matches without events still show predictions but have an empty replay.
- **Season simulator uses stored predictions.** It samples from each match's gradient-boosting probability triple — fast and consistent, but doesn't rerun the model against alternate pre-match states.
- **No tactical adjustments** for substitutions — they trigger a recalculation but don't modify goal rates. Inventing effects wasn't worth faking.
- **The free hosting spins down after 15 minutes** of no traffic. First load after a quiet period takes about 60 seconds for the backend to wake up.

## Local setup

Requires Docker, [uv](https://docs.astral.sh/uv/), and Node 22+.

```bash
cp .env.example .env            # defaults work for local dev
docker compose up --build       # Postgres + backend + Vite
```

The frontend serves at http://localhost:5173, the API at http://localhost:8000, and interactive API docs at http://localhost:8000/docs.

### Full ingest and training pipeline

Download the [Kaggle European Soccer Database](https://www.kaggle.com/datasets/hugomathien/soccer) into `data/raw/database.sqlite`. From `backend/`:

```bash
uv run alembic upgrade head
uv run python -m pitchsense.etl.load_esd ../data/raw/database.sqlite -v
uv run python -m pitchsense.etl.load_goals ../data/raw/database.sqlite -v
uv run python -m pitchsense.etl.compute_elo -v
uv run python -m pitchsense.ml.train --out ../data/artifacts --walk-forward -v
uv run python -m pitchsense.etl.load_predictions ../data/artifacts/predictions.csv -v
uv run python -m pitchsense.etl.load_evaluations ../data/artifacts/walkforward.csv -v
```

## API

| Route | Purpose |
|---|---|
| `GET /health` | Liveness probe (DB connection) |
| `GET /matches` | List matches by season and league |
| `GET /matches/{id}` | Single match detail |
| `GET /matches/{id}/prediction` | Pre-match predictions from all 4 sources |
| `WS /ws/matches/{id}/replay` | Stream goals + live Monte Carlo probabilities |
| `GET /teams/{id}/elo-history` | Team's Elo rating evolution |
| `GET /evaluation/walk_forward` | Walk-forward metrics across all seasons |
| `GET /season-simulation` | Full-season Monte Carlo rollouts per league |

## Development

- `uv run pytest --cov` — backend test suite against a running Postgres
- `uv run ruff check . && uv run mypy` — backend lint + type check
- `npm test` — frontend tests
- `npm run lint && npm run typecheck` — frontend checks

CI runs the whole thing on every push to `main`. Render redeploys only after CI passes.

## Credits

- Historical match data: [European Soccer Database by Hugo Mathien (Kaggle)](https://www.kaggle.com/datasets/hugomathien/soccer)
- Big Five leagues 2015/16 overlap inspired by StatsBomb's open data release

---

Built by Dirir Ibrahim. [GitHub](https://github.com/dirirahmed/pitchsense).
