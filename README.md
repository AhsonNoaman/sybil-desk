# sybil-desk

A review desk for airdrop sybil clusters. It groups wallets by the address that first funded
them, checks each group for two independent kinds of evidence that one operator is behind it,
and queues the groups for a person to decide. Nothing is excluded until a named person applies
an action whose preconditions pass, and every decision is appended to a log that is never
edited.

The deliverable is not a classifier. It is a decision with its evidence attached: which
wallets, which signals, how far each one clears its threshold, how many wallets would have to
be carved out before the claim falls, and who signed it. The desk is then scored against the
decisions LayerZero actually made.

Built on public data: 434,786 Ethereum addresses that used LayerZero before its 1 May 2024
snapshot, with the address that sent each one its first ETH, from
[scottonchain/layerzero_xgboost](https://github.com/scottonchain/layerzero_xgboost) (the code and
data accompanying *Sybil Detection on Public Blockchains via XGBoost and Gas Provision Network
Analysis*, Imig et al., 2025); and the two sybil lists LayerZero published before its June 2024
airdrop.

**[See every cluster](https://ahsonnoaman.github.io/sybil-desk/).** All 485 clusters drawn as
dandelions, the funder at the centre and its wallets as seeds, with LayerZero's verdict as the
colour. Then the threshold, the rule against simpler ones, and what the desk cannot see.

---

## Status

**The eval has been run.** The desk's rule flags 143 clusters holding 3,208 wallets, and 35.0%
of those wallets are on LayerZero's lists, against 12.1% of all wallets. The full result is in
[docs/eval.md](docs/eval.md), and part of it is unflattering: five clusters, including the two
at the top of the queue, look like one operation and LayerZero listed only 18.0% of their
wallets, and the most the desk can ever reach is 8.4% of what LayerZero listed.

| Milestone | State |
|---|---|
| M0 the decision, the object model, the evidence rule | done. See [DESIGN.md](DESIGN.md) |
| M1 fetch, verify, SQL pipeline | done. 434,786 wallets. See [docs/data.md](docs/data.md) |
| M2 premise test | done. See [docs/eval.md](docs/eval.md), sections 1 and 2 |
| M3 ontology: six object types, fourteen typed links | done |
| M4 actions, preconditions, decision log | done |
| M5 the desk: API, analyst page, propose-only agent | done |
| M6 eval against LayerZero's lists | done. See [docs/eval.md](docs/eval.md) |
| M7 explorer | done. **[live](https://ahsonnoaman.github.io/sybil-desk/)** |

---

## What has been measured, including the inconvenient part

Agreement is the share of the wallets a policy flags that LayerZero listed. Every policy is
scored on the same 485 clusters; intervals are 95%, from 2,000 resamples of whole clusters.

| Policy | Clusters | Wallets | Agreement | 95% interval |
|---|---:|---:|---:|---|
| every member of every cluster | 485 | 32,716 | 13.6% | 10.9% to 17.9% |
| a funding signal fires | 195 | 4,546 | 33.2% | |
| the behaviour signal fires | 164 | 3,484 | 33.8% | |
| exactly one family fires | 73 | 1,614 | 27.4% | |
| **both families fire: the rule** | 143 | 3,208 | 35.0% | 25.9% to 44.3% |

The base rate across all 434,786 wallets is 12.1%.

**A shared funder alone is barely evidence.** Every member of every cluster is listed at 13.6%,
against 12.1% for everyone. The listing rate does climb with how many wallets a funder funded,
from 3.9% where it funded one to 16.2% where it funded 20 to 49, and then levels off. Sharing a
funder is where a claim starts, not proof of one.

**Two kinds of evidence are worth more than either.** Requiring a funding signal and a
behaviour signal together lifts agreement to 35.0%, and the clusters where exactly one family
fires sit at 27.4%. Against flagging every member, the rule removes 93% of the flags LayerZero
did not make and keeps 25% of those it did. That trade is the design: a wrong exclusion costs
a real person an allocation and an appeal, so the desk asks for two independent kinds of
evidence and accepts missing most of what the lists caught.

**The two halves disagree on the level, and agree on the lift.** Split by funder, the rule
agrees 41.7% on one half and 26.3% on the other. The halves already disagree before the rule
is applied (17.5% against 11.0%), and the rule's multiple over shared-funder membership is 2.4×
on both.

**Stricter is not better.** At a threshold of 0.3 the rule agrees 32.7%; at the desk's 0.5,
35.0%; at 0.8, 25.3%. The threshold was not chosen blind: 0.3, 0.5 and 0.7 were looked at
while exploring, so 0.5 sitting at the peak is weaker evidence than it looks.

**The biggest claim on the desk is barely listed.** Ranks 1, 2, 4, 12 and 53 are five funders and
521 wallets, all first funded within two hours of each other on 21 October 2022; 518 of them
sent their first LayerZero message within the same two days a month later. LayerZero listed
18.0% of them. Either the lists missed most of an operation, or this is legitimate coordination
such as a team onboarding testers. This data cannot tell those apart, and that is exactly the
call the desk leaves to a person.

**There is a hard ceiling.** 76.9% of LayerZero's listed wallets were first funded straight
from an exchange, where a shared funder means nothing. At most 8.4% of what LayerZero listed
sits in any cluster, and the rule's flags hold 2.1% of it. The desk is a tool for the slice
where funding structure is visible, not a replacement for LayerZero's process.

Every number here is written by `make eval`, and `tests/test_readme.py` fails if this README
disagrees with `data/eval/results.json`.

---

## Five minutes to a working instance

Needs Python 3.11+ and `make`. Nothing has to be downloaded for the first three steps: the
tests and the demo run on a synthetic fixture with the same file names, headers and defects as
the real data, arranged so each rule has a case on both sides of it.

```
git clone https://github.com/AhsonNoaman/sybil-desk && cd sybil-desk
make setup      # venv + dependencies from public PyPI
make check      # ruff, mypy --strict, 77 tests (~5s)
make demo       # the desk on the synthetic fixture, at http://127.0.0.1:8000
```

Then the real data:

```
make fetch      # 13 files, 380 MB, each checked against a pinned SHA-256
make build      # data/desk.duckdb and data/answer_key.duckdb (~4s)
make eval       # docs/eval.md and data/eval/results.json
make explorer   # docs/index.html
make serve      # the desk on the real build
```

`make fetch` refuses a file whose hash differs from the one pinned in
`src/sybildesk/sources.py`, and nothing is built from it. The source files are never
committed: their terms of use are not documented, so every clone fetches its own copy from one
pinned commit ([docs/data.md](docs/data.md)).

---

## How it works

**Three stores, kept apart.** `data/desk.duckdb` is built by numbered SQL files and is
read-only once built. `data/decisions.jsonl` is the only thing that writes. LayerZero's lists
live in `data/answer_key.duckdb`, which the desk never opens: only the eval attaches both. The
desk cannot peek at the answer by accident because the answer is in a different file.

**The object model.** Six object types, reached through the same three calls: get one by id,
find by whitelisted properties, traverse a named link.

| Object | What it is | Where it comes from |
|---|---|---|
| Wallet | an address that used LayerZero before the snapshot | SQL |
| Funder | an address that sent at least one wallet its first ETH | SQL |
| Cluster | the wallets one non-service funder first funded, if ten or more | SQL |
| Signal | one piece of evidence about one cluster: its window, members and strength | SQL |
| Case | a cluster under review, and where its review stands | the decision log |
| Decision | one applied action: who, when, why, and the diff it made | the decision log |

Fourteen typed links in seven inverse pairs (`funded_by`/`funded`, `anchored_on`/`anchors`,
`members`/`member_of`, `evidence`/`about`, `inside`/`signals`, `case`/`cluster`,
`decisions`/`on_case`). A test walks every link from every object type and back again.

**Actions with submission criteria.** Five action types: `open_case`, `exclude_cluster`,
`clear_cluster`, `remove_wallet` and `reopen_case`. Each declares its preconditions by name, and
`exclude_cluster` has six, including `two_evidence_families` and `enough_wallets_remain`.
`simulate` runs every precondition and returns each failure and the diff the action would make,
writing nothing. `apply` runs them again under a lock, adds `actor_is_human`, and appends one
decision. Carving a wallet out of a cluster re-scores the evidence against the cluster's
original size, so a carve-out can only weaken a claim, never manufacture one ([D11](DECISIONS.md)).

**The agent proposes and cannot decide.** It gets three tools, `find_objects`,
`traverse_links` and `simulate_action`, in the Anthropic tool-use format, with descriptions
generated from the ontology so they cannot drift from it. There is no apply tool, and `apply`
refuses any actor that is not a person. No model is called anywhere in this repository: the case
brief is drafted by deterministic code that drives only those three tools, so its transcript is
reproducible and the tests check that it cites only objects that exist. It proposes exclusion
only when both families fire, never proposes clearing, and says how many wallets would have to
be carved out to change the call ([D15](DECISIONS.md)).

**The evidence rule.** Three signals in two families. Funding: `funding_burst`, the share of a
cluster's wallets first funded inside its busiest hour, and `same_amount`, the share sent
exactly its most common first amount, compared in wei. Behaviour: `activity_sync`, the share
whose first LayerZero message fell inside its busiest day. A signal fires at half the cluster,
and exclusion needs a fired signal from each family ([D9](DECISIONS.md)), because each family
alone has an innocent explanation: a payroll or a faucet funds in bursts, and a launch day
synchronises first use. Every threshold is a row in the `parameter` table, and the analyst's
page shows it.

---

## What is deliberately not claimed

**Listed is not sybil.** LayerZero's lists are one careful reviewer's judgement, made with
evidence this repository does not have (its own clustering, outside analytics firms,
self-reports, bounty hunters). The measure throughout is agreement with that reviewer, not
precision. A flag the lists lack is unconfirmed, not wrong.

**The desk sees one chain's funding.** A wallet's first funding here is the first ETH it
received on Ethereum. 70,385 wallets first used LayerZero before that, most plausibly from
another chain, and whatever funded them there is invisible to the desk.

**The parameters are stated, not fitted.** Ten wallets, one hour, one day and one half are round
numbers written down before the eval's split. They are not tuned, and the threshold sweep shows
tuning would not obviously help.

**Nobody who does this work has been interviewed yet.** The decisions those conversations could
reverse are listed at the end of [DECISIONS.md](DECISIONS.md), and the questions are in
[docs/interview-guide.md](docs/interview-guide.md), written to falsify.

---

## Layout

```
sql/                 the pipeline, 00_parameters to 07_queue, and eval/answer_key.sql
src/sybildesk/
  pipeline.py        runs the SQL, checks every invariant, swaps the database in atomically
  ontology/          objects, typed links, the read-only store, the desk overlay
  actions/           action types, preconditions, simulate and apply, the decision log
  agent/             the three tools and the brief drafter
  api/               FastAPI over the desk
  eval/              agreement, intervals, the eval document
  synthetic.py       the fixture the tests and the demo run on
  sources.py         the 13 source files, pinned by commit and SHA-256
web/index.html       the analyst's page
scripts/             fetch, eval, explorer, serve
docs/                the eval, data provenance, the interview guide, the explorer page
tests/               77 tests, all on the synthetic fixture
```

| Document | What it is |
|---|---|
| [DESIGN.md](DESIGN.md) | the operator, the decision, the object model, the actions, the measure |
| [DECISIONS.md](DECISIONS.md) | 22 decisions: what was chosen, what was rejected, and the mistakes |
| [docs/eval.md](docs/eval.md) | the eval, generated from the results file |
| [docs/data.md](docs/data.md) | where every source file comes from, its hash, and its defects |
| [docs/interview-guide.md](docs/interview-guide.md) | discovery questions, written to falsify |
| **[the explorer](https://ahsonnoaman.github.io/sybil-desk/)** | every cluster as a dandelion |
