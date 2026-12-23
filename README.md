# MANAGE MONEY

**AI-Powered Personal Finance & Intelligent Money Management Platform**

MANAGE MONEY is a full-stack personal finance SaaS application built with **React + Vite + Tailwind CSS** and **Python FastAPI + SQLAlchemy + Alembic + scikit-learn**. It provides deterministic decimal-based financial accounting, ML-assisted categorization and forecasting, OCR receipt scanning with mandatory review, smart budgeting with deduplicated alerts, savings goals without double-counting, debt tracking, and downloadable PDF/Excel/CSV reports.

---

## Key Features

- **Authentication & Security**: Registration, login, logout, JWT access + rotating refresh tokens, forgot/reset password flow, change password, session management/revocation, bcrypt password hashing, per-user DB isolation, rate limiting, security headers, JSON data export & account deletion.
- **Interactive Dashboard**: Real-time Available Balance, Total Income, Total Expenses, Net Savings, Savings Rate, Budget Utilization, Income vs Expenses bar chart, Spending Distribution donut chart, Recent Transactions, Upcoming Renewals, and period/custom date filters.
- **Income & Expense Management**: Full CRUD, search, category/date/payment filters, pagination, custom categories, file attachments, and hybrid **auto-categorization** (user rules → scikit-learn TF-IDF + MultinomialNB → keyword baseline) that learns from user corrections.
- **Smart Budgets**: Overall and category budgets, Safe / Approaching (≥80%) / Exceeded (≥100%) indicators, planned vs actual chart, historical 3-month adjustment suggestions, and strictly **deduplicated** alert notifications.
- **Savings Goals**: Progress tracking, contribution history, estimated completion dates, and zero double-counting (contributions are tracked as balance allocations, never as expenses).
- **Subscriptions & Loans**: Track recurring services with renewal reminders and monthly-equivalent totals; manage manually entered loans with EMI calculation and principal/interest repayment tracking.
- **AI Financial Assistant**: Conversational chat grounded strictly in deterministic backend database queries (supports **Gemini API**, **OpenAI API**, or a built-in deterministic fallback when no API key is configured). Never invents numbers.
- **ML Predictive Analytics**: Ridge regression expense forecasting with residual-based confidence bounds, 30-day habit shift detection, recurring merchant discovery, `IsolationForest` anomaly detection with human-readable explanations, and savings goal projections.
- **Smart Receipt Scanner**: PDF extraction (`pdfplumber`), optional image OCR (`pytesseract` or Gemini Vision), SHA-256 duplicate detection, and mandatory user review before creating any expense.
- **Financial Health Score**: Transparent 100-point weighted wellness indicator (Savings Rate, Budget Adherence, Expense-to-Income, Emergency Fund, Debt Repayment) with methodology and disclaimer.
- **Report Generation**: Export custom date-range reports as **PDF** (with embedded bar chart), **Excel (.xlsx)** (multi-sheet styled workbook), and **CSV**.
- **Modern UI/UX**: Light & Dark mode, collapsible responsive sidebar, loading skeletons, empty/error states, toast notifications, and confirmation dialogs.

---

## Architecture

```
tracker/
├── backend/
│   ├── alembic/                 # Database migrations
│   ├── app/
│   │   ├── api/routes/          # auth, users, categories, transactions, dashboard, planning, intelligence
│   │   ├── core/                # config, security, exceptions, Money Decimal serializer, rate limiter
│   │   ├── db/                  # SQLAlchemy session & default category seeder
│   │   ├── ml/                  # scikit-learn categorization, Ridge forecasting, IsolationForest anomalies
│   │   ├── models/              # Normalized SQLAlchemy 2.0 ORM models (19 tables)
│   │   ├── schemas/             # Pydantic v2 request/response schemas
│   │   ├── services/            # finance math, notifications, OCR, AI assistant, PDF/XLSX/CSV reports
│   │   └── main.py              # FastAPI app, CORS, StaticFiles, lifespan startup
│   ├── tests/                   # Pytest integration suite
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                 # Axios client with automatic JWT refresh
│   │   ├── components/          # AppLayout, Modal, ConfirmDialog, Common UI
│   │   ├── context/             # AuthContext, ThemeContext, ToastContext
│   │   ├── pages/               # 14 complete functional pages
│   │   ├── test/                # Vitest + React Testing Library tests
│   │   └── utils/               # Currency & date formatting
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docker-compose.yml
└── .env.example
```

---

## Local Development Setup

### 1. Environment Variables
```bash
cp .env.example .env
# Edit .env and set a strong SECRET_KEY (and optional GEMINI_API_KEY / OPENAI_API_KEY)
```

### 2. Backend (Python 3.12+)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 3. Frontend (Node.js 20+)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` and `/uploads` to `http://127.0.0.1:8000`.

---

## Running Tests

**Backend (Pytest):**
```bash
cd backend
pytest -v
```

**Frontend (Vitest + Build):**
```bash
cd frontend
npm test
npm run build
```

---

## Deployment

### Docker Compose (PostgreSQL + Backend + Nginx Frontend)
```bash
docker compose up --build -d
```
- Frontend: `http://localhost`
- Backend API: `http://localhost:8000/docs`

### Free-Tier Hosting Options
- **Database**: Neon or Supabase (PostgreSQL free tier) → set `DATABASE_URL`
- **Backend**: Render Web Service (Docker or Python 3.12) → set `SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGINS`
- **Frontend**: Vercel or Netlify → build command `npm run build`, output `dist`, set `VITE_API_URL` to your deployed backend `/api` URL

---

## Optional Integrations
- **AI Assistant**: Set `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env` for LLM-generated explanations. Without a key, the app runs honestly in **Deterministic Mode**, computing and formatting exact database figures.
- **Image Receipt OCR**: Install `Tesseract-OCR` (and optionally set `TESSERACT_CMD`) or configure `GEMINI_API_KEY` for Vision OCR. Text-based PDF receipts work out of the box via `pdfplumber`.

---

## Disclaimer
MANAGE MONEY provides **educational personal-finance analytics** calculated from user-entered records. It does not connect to live bank accounts, credit bureaus, or payment providers, and its Health Score and AI recommendations are **not** certified financial or credit advice.
