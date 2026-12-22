# FRMS: Multi-Entity Financial & Management Reporting System

Phase 1: **standalone reporting for each legal entity** on one shared Level Master, with JV-to-TB reconciliation controls and drill-down from Level 1 to the journal line.

Entities set up:

| Code | Legal entity | Data |
|---|---|---|
| FMB | Fabtech Modular Building LLC | Loaded from the FMB Financial Pack workbook |
| FEN | Fabtech Engineering LLC | Sample data until the real TB and JV are uploaded |
| FCO | Fabtech Coating LLC | Sample data until the real TB and JV are uploaded |

## What it does

- **One Level Master for every entity.** Five levels (L1 to L5), uploaded once and applied to all entities. Fixed / Variable tags at Level 3 drive break-even analysis.
- **Level Master reconciliation.** Every TB code and JV MapCode of every entity is checked against the master. Missing codes are highlighted with their balance and a suggested place. They can be added one by one (into an existing Level 4 group or a new one) or all at once. An addition applies immediately to every entity and records who added it and when.
- **Uploads gated on legal entity.** The JV dump and final TB can only be uploaded after a legal entity is selected; files load into that entity alone. Each upload is versioned. The Level Master upload is shared.
- **Reconciliation controls per entity and year:** opening balance roll-forward, debit = credit, GL-wise JV movement against TB activity, account mapping, duplicates, and the year-end Retained Earnings / P&L transfer. A year is *Validated* only when all pass.
- **Reports for each entity:** income statement, balance sheet, cash flow (indirect method), trial balance, major and other ratios with benchmarks, break-even with a cost-volume-profit chart, five-year trend, and monthly analysis (for validated years). Every account drills to its monthly movement and paged, searchable JV lines.
- **Journal entry review (Audit and review).** Month-end entries of one entity tested for data integrity, nature, ledger health and IFRS compliance. It stops when the ledger does not balance or agree to the TB, unless the reviewer continues, and then every figure is marked provisional. Each exception has one status (non-compliant, potential non-compliance, control issue), the entry numbers, a paragraph reference, the evidence needed and, where the data allows, a proposed correction. Corrections are never posted. UAE VAT and corporate tax points are listed apart. The result downloads as an Excel workbook. Materiality defaults to 1% of revenue and should be set by the reviewer. The tests are rules, not an audit opinion.
- **Main dashboard.** All entities side by side, or one entity alone, chosen from the top bar. The all-entities view is a comparison, **not a consolidation**: there is no total column and no intercompany elimination, because the entities hold balances with each other.

## Stack

| Layer | Technology |
|---|---|
| Database | PostgreSQL 16 |
| API | Python 3.12, FastAPI, SQLAlchemy 2 |
| Web | React 18, TypeScript, Vite; served by nginx |
| Run | Docker Compose |

```
backend/
  app/models.py            tables: entity, level_master, cost_tag, upload, tb_balance, jv_line, jv_monthly, jv_year_stat
  app/services/ledger.py   figures for one entity (TB is the control source; JV gives part-year figures)
  app/services/reports.py  statements, cash flow, ratios, break-even, trend, monthly
  app/services/lmreco.py   Level Master reconciliation and additions
  app/services/ingest.py   CSV / Excel parsing for Level Master, TB and JV
  app/services/jereview/   journal entry review: engine (entries, integrity), rules (tests), workbook (Excel)
  app/routers/api.py       REST API under /api
  app/seed.py              loads the workbook and the sample entities
  tests/                   API tests (pytest, SQLite)
frontend/
  src/pages/               Home, Dashboard, Statements, Analysis, Data, LevelMaster
  src/components/          statement tree, drill-down pane, charts
```

## Sign in

The first start creates the user **admin** with the password **admin@123** (set `FRMS_ADMIN_USER` / `FRMS_ADMIN_PASSWORD` in `.env` before the first start to choose others). Change the password in the app: top bar → **Change password**. Every API call except sign-in needs a signed-in session (12-hour cookie).

## Run it in GitHub Codespaces (like FPMS)

1. On the repository page: **Code → Codespaces → Create codespace on main** (or reopen the existing one from github.com/codespaces).
2. The app builds and starts by itself (`.devcontainer/start.sh`, about 5 minutes the first time, under a minute afterwards). Progress: `cat /tmp/frms-start.log` in the codespace terminal; it ends with `FRMS-READY`.
3. Open the **Ports** tab and click the globe next to port **8080 (FRMS)**. The address looks like `https://<codespace-name>-8080.app.github.dev/`.
4. Sign in, open **Upload TB and JV**, select **FMB**, and upload the FMB Financial Pack under **Whole Financial Pack workbook**. It loads the Level Master, TB and JV (about a minute and a half) and the FEN and FCO sample data.

To start it by hand: `docker compose up -d` in the codespace terminal. Data is kept in the codespace's Docker volume until the codespace is deleted.

## Run it with Docker

```bash
cp .env.example .env                       # set a database password
docker compose up -d --build               # db, api (port 8000), web (port 8080)

# load data: put the workbook in ./data first (it is git-ignored, never committed)
docker compose exec api python -m app.seed --workbook "/data/FMB FInancial Pack.xlsx" --sample
```

Open http://localhost:8080. Loading the FMB JV (about 450,000 lines) takes around a minute.

Without the workbook, upload a Level Master in **Upload TB and JV**, then each entity's TB and JV.

### Development

```bash
# API
cd backend && pip install -r requirements-dev.txt
export FRMS_DATABASE_URL=postgresql+psycopg://frms:frms@localhost:5432/frms
uvicorn app.main:app --reload            # http://localhost:8000/docs
pytest -q

# Web
cd frontend && npm install && npm run dev  # http://localhost:5173, proxies /api to :8000
```

## File formats

| Upload | Layout |
|---|---|
| Level Master | `Level 5 Code, Level 5 Name, Level 4 Code, … Level 1 Name` (sheet `LEVEL MASTER` or first sheet) |
| Final TB | `Level 5 Code` plus `YYYY Activity` and `YYYY Balance` columns (sheet `TB Engine`), or `Account Code, Year, Activity, Closing Balance` |
| JV dump | `Date, Series, Number, Type, Trans. #, Creator, Control Acct, G/L Acct/BP Code, G/L Acct/BP Name, Debit, Credit, MapCode` (sheet `Data JV`) |

The JV dump can also carry `Remarks`, `Document Date`, `Creation Date`, `Currency` and `Project`. They are optional; the journal entry review uses them to test narration, back-dating, currency and project coding.

Amounts are debit positive. Uploading a TB or JV for a year replaces that entity's data for the same year.

## Main API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/meta` | Entities, years and status per year |
| GET | `/api/entities/{entity}/reports/{kind}?year&month` | `income-statement`, `balance-sheet`, `cash-flow`, `trial-balance`, `ratios`, `break-even`, `trend`, `monthly`, `dashboard`, `reconciliation` |
| GET | `/api/compare/{kind}?year&month` | The same report for every entity, side by side (`consolidated: false`) |
| GET | `/api/entities/{entity}/accounts/{code}` and `…/jv-lines` | Drill-down |
| GET | `/api/entities/{entity}/je-review?year&month` | Journal entry review (`overall`, `trivial`, `mom_pct`, `mom_amount` optional); `…/workbook` returns Excel |
| GET | `/api/level-master/reconciliation?entity=ALL` | Codes missing from the Level Master |
| POST | `/api/level-master/accounts` | Add an account (existing or new Level 4 group) |
| POST | `/api/uploads/tb`, `/api/uploads/jv` | Upload; form field `entity` is required |
| POST | `/api/uploads/level-master` | Replace the shared Level Master |
| POST | `/api/uploads/workbook` | Whole Financial Pack for one entity (background job; poll `/api/uploads/jobs/{id}`) |
| POST | `/api/auth/login`, `/api/auth/logout`, `/api/auth/change-password` | Sign-in |

Interactive documentation: http://localhost:8000/docs

## Not yet built (next steps)

More users and roles (preparer, reviewer, approver), approval of reconciliation differences and Level Master additions, budget vs actual, FX translation to AED for non-AED entities, PDF report packs, and audit trail views. Consolidation stays out of scope for Phase 1.
