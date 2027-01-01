# How it decides

## Is this account part of the theft?

Each sign adds or removes points and keeps its reason in words. No single sign is enough (City Notice 3).

- **4 or more:** freeze. **0 or less:** leave it alone. **Between:** wait for the caller's story. If it is still unclear, the LLM weighs the facts, and its opinion is recorded as such.
- Signs of theft: a first payment from this sender, far more than a usual month, money that leaves again within an hour, a recent SIM change, several new senders in one night.
- Signs of an honest account: earlier payments from the same sender, a shop with steady months, a payment note such as "phone baki".

What the caller says is only a claim. It can add one point, never decide.

## Which rule?

The freeze rules of each bank are data (`backend/app/data/freeze_rules.json`), made from the bank documents before the run: what evidence is needed, the largest amount, approvals, temporary freezes, night hours. Documents from anyone but the five banks and the city are ignored, and a newer document replaces an older one (City Notice 1). When a bank changes a rule during a run, the LLM reads the new document into the same form.

A bank's own notices are used only to answer questions. The code that chooses freezes never reads them, so a notice can't allow a freeze.

## Who sees what

The server checks every request against the database, so a suspension works at once.

| In a case that crosses banks | Victim's bank | Another bank in the case | A bank not in the case |
|---|---|---|---|
| Steps, decisions, amounts, freezes | Yes | Yes | Nothing |
| Its own accounts, and accounts that paid them or were paid by them | Yes | Yes | |
| Other accounts | "an account at NEON" | "an account at NEON" | |
| The reasons for a decision | Own accounts | Own accounts | |
| What the customer wrote | Yes | Only its own customers | |

## Answering a question from the documents

1. The LLM turns the question, in any language, into the words a bank document would use, in English and in Bangla.
2. A word search over all passages of the bank's and the city's valid documents finds the best 6. This costs nothing.
3. The LLM answers from those passages and the bank's own notices, and names the documents it used.
4. Only if they don't hold the answer, it gets the next 18. If that doesn't help either, it says so instead of guessing.

We measured this with our own hard questions (`backend/evals`). Sending whole documents took about 8,900 input tokens for a question, and passages take about 2,800.

## LLM cost

About $0.0005 for a case, with one cheap model. The bank documents are read once, before any run. The LLM is called to read a message or an answer and to write to the caller, not to plan. A bare transfer id is read without it. The admin panel shows tokens and cost for each purpose, and "price unknown" for a model that isn't in our price list.

## Options we rejected

| Option | Why not |
|---|---|
| An LLM agent that chooses the tools | Slower, costs more, can't be tested, and could freeze an honest shop because of a clever message |
| Sending a request again after no answer | The city only says "*if* the bank recognises a key". One that doesn't would freeze twice |
| Splitting a large NEON freeze to avoid the police report | It gets around the rule. We hold the money with temporary freezes until the report comes |
| A vector database | A bank has about 25 documents, or 200 passages, which fit in memory. What matters for the cost is sending passages and not whole documents, and a word search finds those. Our LLM provider has no embedding model, and customers write Bangla in Latin letters, which embeddings handle badly |
| Whole documents in the prompt | The best answers, but three times the tokens for each question |
| Redis or a separate queue | Postgres already keeps the events and actions safe. One more service is one more thing that can fail |
| Many database connections | Our database takes 15. Each copy of the backend uses at most 5, so a redeploy, when two copies run for a moment, still fits |
