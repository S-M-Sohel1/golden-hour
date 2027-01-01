# How it is built

## The system

```mermaid
flowchart LR
    city["Byte City API<br/>five banks"]
    llm["LLM<br/>Haiku 5.5"]
    subgraph app["One container, one process"]
        events["/events<br/>save, then answer 200"]
        engine["Case engine<br/>trace, decide, act"]
        portal["Portal API<br/>checks every request"]
        pages["Admin panel and bank portal"]
    end
    db[("Postgres")]
    city -- events --> events --> db
    events --> engine
    engine -- "look up, freeze, ask" --> city
    engine -- "read and write text" --> llm
    engine -- "every step" --> db
    pages --> portal --> db
```

- **One async process.** Nearly all the time goes into waiting for the city and the LLM, so one process handles every case of a run at the same time. There is no second worker to disagree with.
- **Postgres is the memory and the queue.** An event is saved before we answer 200. An action is saved before we send it.

## How a case runs

```mermaid
flowchart TD
    message["Message arrives"] --> read["LLM reads it into fields"]
    read --> kind{"What is it?"}
    kind -- "question, thanks, balance" --> answer["Answer from documents or records"]
    kind -- "not the owner" --> private["Take the report, share nothing"]
    kind -- theft --> find["Find the stolen payments in the records"]
    kind -- "release request" --> owner["Check the owner, ask for the source"]
    find --> trace["Follow the money through every account"]
    trace --> score{"Score each account"}
    score -- "4 or more" --> rule["Choose the bank's rule and gather what it needs"]
    score -- "0 or less" --> leave["Leave it alone"]
    score -- between --> more["Wait for the caller's story, then weigh"] --> score
    rule --> freeze["Freeze, confirm, renew"]
    freeze --> watch["Watch the accounts"]
    watch -- "money moves again" --> trace
    freeze --> close["Close, tell the caller, report to the banks"]
    owner --> compare{"Do the records support the story?"}
    compare -- yes --> release["Release"] --> close
    compare -- no --> refuse["Keep the freeze, say why"] --> close
```

The engine doesn't remember "which step comes next". Each time something happens, it looks at what the case already has and starts what is missing. So an event that comes late, twice or after a restart does no harm.

## When something fails

```mermaid
sequenceDiagram
    participant E as Engine
    participant D as Postgres
    participant B as Bank
    E->>D: Save "freeze 50,000 in OH-8056"
    E->>B: Freeze request
    B--xE: No answer (504)
    Note over E: It may have worked. Asking again could freeze twice.
    E->>B: Which requests did you receive?
    B-->>E: This one, pending
    E->>B: And now?
    B-->>E: Accepted
    E->>D: Save the freeze
```

| What fails | What the system does |
|---|---|
| A bank gives no answer | Looks at the bank's list first. Sends again only if the bank never got the request |
| A bank is down (503) | The request wasn't taken, so it tries again |
| The LLM is down or answers nonsense | Simple word rules read the message, and the caller gets the plain facts |
| The same event comes twice | The database accepts each event number once |
| Our service stops | Reads the missed events from the city's inbox and goes on |
| A freeze rule changes | Reads the new document and confirms the affected freezes again |

## Data

```mermaid
erDiagram
    runs ||--o{ events : receives
    runs ||--o{ cases : has
    runs ||--o{ run_rules : "changes during"
    cases ||--o{ messages : "starts from"
    cases ||--o{ actions : takes
    cases ||--o{ steps : records
    cases ||--o{ llm_calls : costs
    cases ||--o{ corrections : "corrected by"
    banks ||--o{ users : "has officers"
    banks ||--o{ notices : publishes
```

`runs` has its own number, because the city starts again at `R-1` after a reset.
