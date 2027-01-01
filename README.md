# Golden Hour

An AI fraud desk shared by the five banks of Byte City. A customer reports stolen money in Bangla, Banglish or English. The system reads the report, follows the money across banks, freezes it under the right bank's rules, answers the customer, and records every step. No case waits for a person.

Built for the RUET "Byte City" AI Hackathon, Mission 02. All people, banks and money in it are made up.

**The idea in one line:** the LLM only reads and writes text. Plain code follows the money, picks the rule and acts.

- [How it is built](docs/architecture.md): system, case flow, failures, data
- [How it decides](docs/decisions.md): scoring, rules, who sees what, options we rejected

## What works

| Part | What it does |
|---|---|
| Theft reports | Finds the payments, asks the caller, traces every hop, freezes, confirms, renews, and follows money that moves again |
| Release requests | Checks the owner and the story against the bank's records, then releases or refuses with reasons |
| Questions | Answers from the bank's own documents and notices |
| Messages from non-owners | Takes the report, shares nothing about the account |
| Rule changes during a run | Reads the new document, updates the rule, confirms the affected freezes again |
| Admin panel | Approve and suspend banks, activity and failures at every bank, LLM cost in total and for each case |
| Bank portal | The bank's cases and freezes, every step, its documents (read only), its own notices |

Optional tasks:

| Task | Where to check it |
|---|---|
| Linked cases | Open a theft case: "Linked cases" lists other thefts that went through the same accounts |
| Money map | Open a theft case: "Where the money is" |
| Officer corrections | As a bank officer, open a case, then "This was wrong" beside one of your bank's accounts. Later cases with the same signs use it |
| Private logs | Phone numbers are hidden before anything is logged or saved: `backend/app/privacy.py` |

## Run it

You need Docker and a Postgres database.

```sh
cp .env.example .env        # then fill it in
docker build -t golden-hour .
docker run -d --name golden-hour --env-file .env -p 8000:8000 golden-hour
```

Open <http://localhost:8000>. The event API is `http://localhost:8000/events`. The tables and the first logins are made at the first start.

For development, with Python 3.13 and Node 24:

```sh
cd backend && python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # bin/pip on Linux
.venv/Scripts/python -m uvicorn app.main:app --port 18027
cd frontend && npm ci && npm run dev
```

Tests: `cd backend && python -m pytest tests`

Hard messages: `cd backend && python -m evals.run messages 50000` measures the LLM's reading on our own 103 short, vague, misspelled, mixed and hostile messages in Bangla, Banglish and English. `answers` and `questions` measure the rest. The number is the most tokens it may use, and saved answers are not asked again.

## Stop and restart

| Where | Stop | Start again |
|---|---|---|
| Railway | Service, Deployments, the three dots of the live deployment, **Remove** | The same menu, **Restart** or **Redeploy** |
| Docker | `docker stop golden-hour` | `docker start golden-hour` |

It can be stopped at any moment, even in the middle of a case. Everything is in Postgres, and each action is saved before it is sent. After a start, the system reads the events it missed from the city's inbox and goes on. Run **one** instance only, because one process owns the running cases.

## Folders

```
backend/app/domain     the rules of the work, without any network or database: trace, score, choose a rule
backend/app/engine     running cases: events, actions, retries, what the LLM reads and writes
backend/app/portal     sign-in, admin panel and bank portal API, and who may see what
backend/app/data       the bank documents and the freeze rules made from them
backend/evals          our own hard messages and questions, to measure the LLM
backend/tools          prepares the bank documents before a run
frontend/src           admin panel and bank portal
```

## Credits

- **Data:** the bank documents, accounts and messages come from the hackathon's Byte City API. We added no other data.
- **LLM:** Claude Haiku 5.5 through TokenHarbor.
- **Coding help:** we used Claude Code as an AI assistant.
- **Libraries:** FastAPI, Uvicorn, HTTPX, asyncpg, Pydantic, PyMuPDF, pytest, React, React Router, Vite, Tailwind CSS, react-markdown. Fonts: IBM Plex and Noto Sans Bengali.
