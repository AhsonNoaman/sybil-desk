# DESIGN

The problem, the premise as it was measured before the desk was built, the object model, the
actions and the measure. Dated 2026-12-09. The numbers in section 2 come from the exploration
that preceded the pipeline; everything after it describes the code as built.

Contents:

1. [Problem statement](#1-problem-statement)
2. [The premise, measured before anything was built](#2-the-premise-measured-before-anything-was-built)
3. [Ground truth: what LayerZero's lists are, and are not](#3-ground-truth-what-layerzeros-lists-are-and-are-not)
4. [The object model](#4-the-object-model)
5. [The evidence rule](#5-the-evidence-rule)
6. [The measure](#6-the-measure)
7. [Scope guard](#7-scope-guard)

Companion documents: [DECISIONS.md](DECISIONS.md), [docs/eval.md](docs/eval.md),
[docs/data.md](docs/data.md), [docs/interview-guide.md](docs/interview-guide.md).

---

## 1. Problem statement

A protocol about to airdrop a token has a list of every address that used it, a snapshot date,
and a few weeks. Some of those addresses belong to farms: one operator running hundreds of
wallets to collect hundreds of allocations. The person responsible for excluding them, whether
on the protocol's own trust and safety team or at an analytics firm it hired, has a fixed
number of review hours and two ways to get the call wrong.

Excluding too little pays the farms, and the real users who were supposed to receive that
supply notice. Excluding too much is worse in a way that is easy to underweight: a person who
used the protocol in good faith loses an allocation, finds out in public, and appeals. Every
wrong exclusion becomes a support ticket, a forum thread, and an argument that the whole list is
arbitrary. LayerZero's own process added a self-report window and a paid community bounty to
its own list, which says how hard the first error is to avoid.

What that reviewer needs is not a score per wallet. It is a queue of claims, each claim a group
of wallets with the evidence that one operator controls them, ordered so the strongest claims
come first, with a way to carve out the wallets that do not belong, and a record of who decided
what and why. The deliverable here is that desk, and an honest measurement of how its
decisions line up with the ones LayerZero actually made.

---

## 2. The premise, measured before anything was built

The obvious first idea, and the one the source repository's own model leans on, is that farms
are funded from a common source. Before building anything around that idea, the exploration
asked whether it holds in this data.

| Question | Measured |
|---|---|
| Wallets in the universe | 434,786 |
| Listed by LayerZero (initial list or bounty) | 52,756, a base rate of 12.1% |
| Share of listed wallets first funded by a labelled exchange or bridge | 81% |
| Connected components of the funding graph, exchanges cut, above the base rate | none |
| Listed wallets that are alone in their component | 82% (43,151) |
| Bounty reports with five or more wallets in this data | 200 |
| ... of which one unlabelled funder explains the report | 7 |
| ... of which the wallets are scattered across funders | 141 (16,320 wallets) |
| Unlabelled funders of ten or more wallets | 485, holding 32,716 wallets |
| Listing rate of those wallets | 13.6% |

### 2.1 What the measurement did to the idea

**Funding structure explains a small slice of what LayerZero listed.** Four in five listed
wallets were funded straight from an exchange or a bridge, where a shared funder is meaningless:
thousands of unrelated customers withdraw from the same hot wallet. The bounty hunters, who
could look at anything, mostly did not group wallets by funder either. So the desk was scoped
to the slice where funding structure is visible, and the coverage ceiling is stated in the
README rather than discovered by a reader.

**Connected components were dropped.** Following funding chains through intermediate wallets
glues unrelated groups together; no component came out above the base rate. The desk's claim
unit became the star: the wallets one funder sent their first ETH to directly
([D2](DECISIONS.md)).

**A shared funder alone is not evidence.** Its members are listed at 13.6% against 12.1% for
everyone. But the distribution is not flat: of the 485 clusters, 25 were entirely listed and
another 24 were 80% to 99% listed, while 235 had no listed wallet at all. Something separates
those groups, and it is not the funder. The evidence rule in section 5 is the attempt to find
what.

### 2.2 Data traps found before the pipeline was written

- The activity export ends each file with a stray byte-order mark that parses as an empty row,
  repeats one address across the boundary between its first two files, and starts with the
  burn address. Each is handled in `sql/02_wallets.sql` and pinned by a test.
- The funding file covers more than the LayerZero users: it also holds their funders, and their
  funders' funders. 296 of its rows are dated after the snapshot and 203 have no sender. None of
  the late rows is a user's; 8 of the senderless ones are, and 668 users have no row at all.
  Each wallet records which of these it is (`funding_status`) rather than a guess.
- 70,385 wallets first used LayerZero before their recorded first funding, because first
  funding here is the first ETH received on Ethereum and a wallet can start from another chain.
  Any signal that assumes funding precedes use would be wrong for one wallet in six.

All of these are written up in [docs/data.md](docs/data.md).

---

## 3. Ground truth: what LayerZero's lists are, and are not

Two lists, published before the June 2024 airdrop:

- **The initial list**, 803,093 addresses, published by LayerZero on 18 May 2024 after its own
  analysis with outside firms. 34,545 of the desk's wallets are on it.
- **The bounty list**, 151,784 addresses reported by community hunters between 18 and 31 May
  2024 and accepted by LayerZero, each with the report it came from. 18,211 of the desk's
  wallets are on it.

The two share no address. A wallet on either is *listed*.

Listed is not the same as sybil. The second list exists because the first had missed wallets,
so neither is complete; some entries are self-reports; and both were drawn with evidence this
data does not hold, such as activity on other chains. So the lists are treated as a second
careful reviewer, and the measure is **agreement** with that reviewer, never precision or
recall. A flag the lists lack is unconfirmed, not wrong.

The lists are the answer key, and the desk must never see them. They are loaded into their own
database, `data/answer_key.duckdb`, by `sql/eval/answer_key.sql`. The desk process opens only
`data/desk.duckdb`; only the eval attaches both, read-only ([D6](DECISIONS.md)).

---

## 4. The object model

Six object types, fourteen typed links, five action types. Four object types are built by SQL
and never change after the build; two are folded from the decision log at read time, so the
desk's state is always the log replayed in order.

### 4.1 Objects and properties

**Wallet** (`address`). An address in the export of LayerZero users.

| Property | Meaning |
|---|---|
| `funder` | who sent it its first ETH on Ethereum, if that funding is usable evidence |
| `funding_status` | `funded`, `after_snapshot`, `no_sender` or `no_record`: why there is or is not a funder |
| `funded_at`, `amount_wei`, `amount_eth`, `funding_tx` | the first funding itself; amounts compared in wei, never as floats |
| `first_layerzero_at`, `last_layerzero_at` | first and last LayerZero message, UTC |
| `layerzero_messages`, `source_chains`, `destination_chains`, `projects` | activity counts from the export |
| `status` | `eligible` or `excluded`, derived from the decision log, never stored |

**Funder** (`address`). Any address that first funded at least one wallet.

| Property | Meaning |
|---|---|
| `wallets_funded`, `first_funded_at`, `last_funded_at` | its fan-out and when |
| `is_service`, `service_name`, `service_kind` | on a public label list as an exchange, DEX, bridge or other service |
| `is_wallet` | it is itself a LayerZero user: farms are often funded in chains |

**Cluster** (`cluster_id`, `cl_` and the first ten hex digits of the funder). The wallets one
non-service funder first funded, when there are at least ten.

| Property | Meaning |
|---|---|
| `funder`, `wallets`, `first_funded_at`, `last_funded_at` | the claim's anchor and size |
| `funding_evidence`, `behaviour_evidence`, `families` | which evidence families fired, and how many |
| `review_rank` | its place in the queue: two families first, then one, then none; larger first |
| `members_now`, `case_status` | derived from the log: size after carve-outs, and the review state |

**Signal** (`signal_id`, the cluster id and the kind). One piece of evidence about one cluster.
Every cluster has exactly three, fired or not, so the absence of evidence is visible rather than
missing.

| Property | Meaning |
|---|---|
| `kind`, `family` | `funding_burst` and `same_amount` (funding), `activity_sync` (behaviour) |
| `wallets_inside`, `cluster_wallets`, `strength` | how many of the cluster's wallets are inside it, and the share |
| `fired` | strength at or above the threshold |
| `window_start`, `window_end`, `amount_wei` | where the signal sits: the busiest hour or day, or the common amount |
| `detail` | one sentence an analyst can read aloud |

**Case** (`case_id`). A cluster under review. Opened, decided (`excluded` or `cleared`) and
possibly reopened, with who did each and the wallets carved out.

**Decision** (`decision_id`). One applied action: `action`, `actor`, `actor_kind`, `at`,
`reason`, `params` and the `diff` it made. Appended and never edited; a reversal is another
decision.

### 4.2 Links

| Link | From | To | Many | Inverse | Meaning |
|---|---|---|---|---|---|
| `funded_by` | Wallet | Funder | no | `funded` | who sent this wallet its first ETH |
| `anchored_on` | Cluster | Funder | no | `anchors` | the shared funder the claim rests on |
| `members` | Cluster | Wallet | yes | `member_of` | wallets in the claim, minus any carved out |
| `evidence` | Cluster | Signal | yes | `about` | the three signals checked for this cluster |
| `inside` | Signal | Wallet | yes | `signals` | the wallets inside this signal's window |
| `case` | Cluster | Case | no | `cluster` | the review of this cluster, if opened |
| `decisions` | Case | Decision | yes | `on_case` | every action applied to this case, in order |

Each link is declared once, with its inverse, in `src/sybildesk/ontology/links.py`. The tests
resolve every link from every object type, check the target type, and walk each inverse back
to where it started.

### 4.3 What was rejected

- **An Operator object**, the person or team behind several clusters. It is the thing a reviewer
  actually wants to exclude, and section 9 of the eval shows five clusters that look like one.
  But there is no evidence in this data that ties clusters to an operator strongly enough to act
  on, and an object the desk cannot populate honestly would invite exactly the guess it exists
  to prevent. Linking clusters is reported, not modelled ([D20](DECISIONS.md)).
- **A Transaction object.** The desk reasons about first funding and first use. Modelling every
  transaction would make the graph larger without adding a fact any rule reads.
- **A Report object** for bounty reports. Reports are part of the answer key, so they cannot
  appear in the desk's model without leaking it.
- **A per-wallet risk score.** See [D1](DECISIONS.md): the decision is about a group, and a score
  invites thresholding people one at a time with no story an appeal could answer.

### 4.4 Actions

| Action | Parameters | Preconditions |
|---|---|---|
| `open_case` | cluster | `cluster_exists`, `no_case_yet` |
| `exclude_cluster` | cluster, reason | `cluster_exists`, `case_exists`, `case_is_open`, `reason_given`, `enough_wallets_remain`, `two_evidence_families` |
| `clear_cluster` | cluster, reason | `cluster_exists`, `case_exists`, `case_is_open`, `reason_given` |
| `remove_wallet` | cluster, address, reason | `cluster_exists`, `case_exists`, `case_is_open`, `wallet_is_member`, `reason_given` |
| `reopen_case` | cluster, reason | `cluster_exists`, `case_exists`, `case_is_decided`, `reason_given` |

`simulate` evaluates every precondition and returns each failure by name with a sentence
saying why, plus the diff the action would make: how many wallets change status, the evidence
before and after a carve-out. It writes nothing. Only `cluster_exists` short-circuits, because
every other check needs the cluster; the rest all run, so an analyst sees every problem at
once rather than one per attempt ([D13](DECISIONS.md)).

`apply` takes the log's lock, re-runs the simulation against the current state, adds one more
precondition, `actor_is_human`, and appends one decision. Two people deciding the same case at
the same moment cannot both succeed: the second re-simulates after the first has written, and
its `case_is_open` fails.

**Carve-outs re-score against the original size.** After `remove_wallet`, a signal's strength
is the wallets still inside it divided by the cluster's original size, not its current size. If
the denominator shrank, carving out the wallets outside a window would raise the share inside
it, and a reviewer could manufacture a claim by removing inconvenient evidence. With the
original denominator a carve-out can only weaken a claim, and `enough_wallets_remain` stops an
exclusion once fewer than two wallets are left ([D11](DECISIONS.md)).

### 4.5 The action the agent does not have

The agent's tools are `find_objects`, `traverse_links` and `simulate_action`. It can read
everything the analyst can, and it can find out exactly what any action would do and which
preconditions it would fail. It cannot apply anything: there is no tool for it, and `apply`
checks the actor's kind besides, so a future tool that forgot would still be refused.

The brief it drafts proposes `exclude_cluster` only when both families fire and the only
preconditions that fail are procedural (no case open yet). It never proposes `clear_cluster`:
the absence of evidence in this data is not evidence of innocence, and saying so is the
analyst's call, not a default. Every brief ends with what would change the call: how many
wallets of the weakest firing signal would have to be carved out before it stops firing.

---

## 5. The evidence rule

Three signals, computed in `sql/06_signals.sql` for every cluster:

- **`funding_burst`** (funding): the largest share of the cluster's wallets first funded within
  any 60-minute window. A script funds wallets in a burst; a person funding friends does not.
- **`same_amount`** (funding): the share of wallets whose first funding was exactly the
  cluster's most common amount, compared in wei. A script sends one amount; people round
  differently.
- **`activity_sync`** (behaviour): the largest share whose first LayerZero message fell within
  any 24-hour window. Wallets driven by one operator start together.

A signal fires when its strength is at least one half. A cluster is flagged for exclusion only
when a funding signal **and** the behaviour signal fire ([D9](DECISIONS.md)). Each family alone
has an innocent explanation: a payroll, a faucet or an exchange batch funds many wallets in an
hour, and a launch day or a popular campaign makes many wallets start on the same day. It is the
two together, funded together and then used together, that is hard to explain without one
operator.

The queue ranks clusters by families fired, then by size, so the strongest and largest claims
are reviewed first. Every number the rule uses lives in `sql/00_parameters.sql` and in the
`parameter` table the analyst's page shows: the snapshot, ten wallets, one hour, one day, one
half, two families.

---

## 6. The measure

**Agreement.** For a policy that flags a set of wallets, the share of them on either of
LayerZero's lists. Reported against the base rate (12.1%) and against the simplest policy,
flagging every member of every cluster.

**Intervals by cluster.** Wallets in one cluster are listed or not together, so treating them as
independent draws would give intervals far too narrow. The bootstrap resamples whole clusters,
2,000 times, with a fixed seed.

**Two halves by funder.** A hash of the funder address splits the clusters into dev and holdout,
so no cluster is in both. The halves are reported side by side rather than one being used to
tune the other, because the parameters were not tuned.

**Policies compared.** Shared funder only; a funding signal fires; the behaviour signal fires;
exactly one family fires; both families fire. Also the queue's top *k*, the rule at thresholds
from 0.3 to 0.8, how listing is spread across flagged clusters, whether bounty hunters grouped
the same wallets, and which flagged clusters may be one operator.

**What it cannot measure.** Whether the desk is right. There is no adjudicated truth for this
airdrop, only a second reviewer, and the eval says so at the top and the bottom.

---

## 7. Scope guard

In scope: the funding and LayerZero activity in the source data, before the snapshot; a single
team running the desk on one machine; a reviewer deciding claims one cluster at a time.

Out of scope, and why:

- **Other chains.** Funding is Ethereum-only in this data. A desk that saw Arbitrum or BSC
  funding would see more clusters, and nothing in the model would have to change except the
  pipeline.
- **Deposit-address clustering.** Wallets that withdraw from an exchange to deposit addresses
  controlled by one person are the standard way to cluster exchange-funded farms. The data has
  no deposit addresses.
- **Authentication.** The analyst types their name. A real deployment would sign decisions
  with an identity, and that is the first thing it would replace ([D16](DECISIONS.md)).
- **Appeals as a workflow.** `reopen_case` makes a reversal possible and recorded. Who may
  reopen, on what evidence, and how the excluded person is told are open questions for the
  people who run appeals ([docs/interview-guide.md](docs/interview-guide.md)).
- **A language model.** The agent surface is built and tested; nothing calls a model
  ([D15](DECISIONS.md)).
