# DECISIONS

Every non-obvious choice, what was rejected, and why. Includes the ones that went wrong. The
project was built in one sitting on 2026-12-09, so the entries are grouped by milestone rather
than dated. A decision revised after this gets a new entry rather than an edit to the old one.

---

## M0 and M1: the decision and the data

### D1. The unit of decision is the cluster, not the wallet

**Chosen:** the desk decides claims about groups of wallets: this funder's wallets are one
operator, here is the evidence, exclude them or not.

**Rejected:** a per-wallet classifier, which is what the source repository trains (XGBoost and
friends over 62 features per address).

**Why:** the decision a reviewer signs, and the one an excluded person appeals, is about a
group: "these wallets were funded in one hour and started on one day". A per-wallet score
invites thresholding people one at a time with no story attached, and its errors cannot be
explained to the person they land on. Collective evidence is also the only kind this data
holds that does not depend on a model's opinion.

**Could be reversed by:** reviewers who say they actually decide wallet by wallet, with the
group as background. That is the first question in the
[interview guide](docs/interview-guide.md).

---

### D2. A cluster is one funder's direct fan-out, not a connected component

**Chosen:** the wallets a single address sent their first ETH to directly.

**Rejected:** connected components of the funding graph with exchanges removed, which is the
natural first idea and close to the source repository's provision trees.

**Why:** measured before anything was built: no component came out above the base rate, and
82% of listed wallets were alone in theirs. Funding chains pass through intermediate wallets
that unrelated people share, and following them glues unrelated groups together. A star is a
claim a person can check: one address, its wallets, one funding transaction each.

**Could be reversed by:** a cheap way to tell an operator's intermediate wallet from a shared
one. With that, a two-hop cluster would catch farms funded through a relay.

---

### D3. Services never anchor a cluster

**Chosen:** an address on any public label list as an exchange, DEX, bridge or service cannot
be a cluster's funder. The lists: Dune Spellbook's exchange, DEX and bridge tables, hildobby's
list of exchange addresses, and the Etherscan name tags the dataset's authors looked up for every
large funder that no public list covered, where the tag names a shared service. 5,195 addresses
in all.

**Rejected:** a fan-out ceiling (any funder of more than N wallets is a service).

**Why:** a thousand withdrawals from one exchange hot wallet are a thousand customers. Without
this, every one of the largest "clusters" is an exchange. A fan-out ceiling would have thrown
away real farms too: the largest unlabelled funder here funded 7,518 wallets, and a ceiling
cannot tell that from an exchange. An Etherscan tag that is a personal name, or an exchange
deposit address (one customer's account), does not count as a service.

**Could be reversed by:** nothing in this data. A better label source would change which
funders count, not the rule.

---

### D4. Ten wallets, and nothing smaller

**Chosen:** a funder needs at least ten wallets to anchor a cluster.

**Rejected:** five, which would roughly triple the queue.

**Why:** a group of three to five can be a household or a group of friends, and a review slot is
expensive. It is a round number, not a fitted one. The eval's listing rate by fan-out
([section 2](docs/eval.md)) is consistent with it: 10.6% for funders of five to nine wallets,
14.7% for ten to nineteen, and between 12.9% and 16.2% above that.

**Could be reversed by:** reviewers who say small groups are where the confident calls are.

---

### D5. Funding after the snapshot is not evidence

**Chosen:** a wallet whose first funding came after the 1 May 2024 snapshot gets no funder and
the status `after_snapshot`.

**Why:** anything that happened after eligibility was fixed cannot be evidence about who farmed
it, and a funder that appeared later would add wallets to a cluster they had no part in.

**Honest note:** the rule catches nothing in the real data; every first funding there precedes
the snapshot. It is kept because the synthetic fixture shows it working and a re-fetch with
later data would need it.

---

### D6. The answer key lives in its own database

**Chosen:** LayerZero's lists are loaded by `sql/eval/answer_key.sql` into
`data/answer_key.duckdb`. The desk process opens only `data/desk.duckdb`; the eval attaches both,
read-only.

**Rejected:** a `listed` column on the wallet table, or a view the desk is trusted not to query.

**Why:** if the answer is one join away, some query eventually uses it: a filter in the page, a
sort in the queue, a feature in a signal. Separation by file is checkable: a test opens the desk
and confirms the lists are not reachable from it, and that no code on the desk's side names them.

**The mistake:** the explorer's build first attached the lists to a connection opened on the
desk file. In DuckDB that attaches them to every connection the process has open on that file,
so in the test run the desk could see them. The test above found it. The explorer now opens both
files read-only in a connection of their own, as the eval always did.

---

### D7. The source files are fetched and verified, never committed

**Chosen:** `make fetch` downloads 13 files (380 MB) from one pinned commit of the source
repository and checks each against a pinned SHA-256. A file that does not match is deleted and
the fetch stops with an error.

**Rejected:** committing the files, or a sample of them.

**Why:** the source repository documents its data's terms of use as "not documented, to be
confirmed by the authors". Redistributing it would be making a decision that is not mine to
make. Pinning the commit and the hashes gives the same reproducibility without copying the data:
every clone gets byte-identical inputs or an error.

---

## M2: the premise and the evidence

### D8. Three signals in two families, and one that was dropped

**Chosen:** `funding_burst` and `same_amount` (funding), `activity_sync` (behaviour), each
computed for every cluster whether it fires or not.

**Rejected:** a fourth signal for identical activity, wallets whose message, chain and project
counts all match. It was tried in exploration and did not separate listed clusters from unlisted
ones in the expected direction, so it was dropped rather than reinterpreted. A signal whose
direction is not understood is not evidence.

**Why these three:** each describes something a script does and a crowd does not: fund wallets
within an hour, send them one exact amount, start them on one day. Each is a share of the
cluster, so a large cluster and a small one are judged on the same scale, and each comes with
its window, so an analyst can check it.

---

### D9. Exclusion needs both families

**Chosen:** `exclude_cluster` requires a fired signal from the funding family and from the
behaviour family. It is a precondition, `two_evidence_families`, not a guideline.

**Rejected:** any fired signal; a weighted score across the three.

**Why:** each family alone has an innocent explanation. A payroll, a faucet or an exchange's
batch withdrawal funds many wallets in an hour; a launch day or a popular campaign starts many
wallets on one day. Funded together **and** used together is much harder to explain without one
operator. Measured in exploration on two halves of the clusters: shared-funder membership agreed
with LayerZero 9.3% and 11.4%, and both families together 34.4% and 35.5%. The rule was fixed on
that. The eval later re-split the clusters (see the note) and measured 35.0% overall, against
27.4% where exactly one family fires.

A weighted score was rejected because its threshold is a number nobody can explain to an
excluded person. "Both kinds of evidence were present" is a sentence; "0.73" is not.

**Note on the split:** exploration split clusters with DuckDB's `hash()`, which is not stable
across versions. The eval splits by the first hex digit of the funder's MD5 instead. The levels
moved (41.7% and 26.3%, see D18); the rule's multiple over shared-funder membership did not
(2.4× on both halves).

**Could be reversed by:** reviewers who would exclude on behaviour alone. The eval says that
policy agrees 33.8%, close to the rule, at a cost of flagging 276 more wallets.

---

### D10. One half, stated rather than fitted

**Chosen:** a signal fires when at least half the cluster's wallets are inside it.

**Rejected:** a threshold tuned for agreement.

**Why:** "most of them" is a claim a reviewer can say out loud. Tuning on LayerZero's lists would
turn the desk into an imitation of LayerZero, which is the one thing it should not be.

**Honest note:** exploration looked at 0.3, 0.5 and 0.7 over all clusters before the value was
fixed, so it was not chosen blind. The eval's sweep shows 0.5 at the peak of agreement, which is
weaker evidence for it than it looks, and shows that stricter thresholds agree less, not more.

---

## M3 and M4: the ontology and the actions

### D11. A carve-out is re-scored against the original size

**Chosen:** after `remove_wallet`, each signal's strength is the wallets still inside it divided
by the cluster's original size.

**Rejected:** dividing by the current size, which is what "share of the cluster" would naively
mean.

**Why:** with the current size, removing wallets from outside a window raises the share inside
it. A reviewer could carve out the inconvenient wallets and watch a signal start firing: a claim
manufactured by deleting the evidence against it. With the original size a carve-out can only
weaken a claim. A test carves the outside wallets out of a cluster and checks that no signal
moves, then carves out one inside wallet and checks that the exclusion is refused.

**Could be reversed by:** a case where carving out is correcting the cluster (a funder that also
paid a few real friends) rather than editing the evidence. The interview guide asks whether
reviewers see that.

---

### D12. The decision log is append-only, and a case is a fold of it

**Chosen:** every applied action is one line of JSON in `data/decisions.jsonl`, written under a
lock and fsynced. Cases and wallet statuses are computed by replaying the log in order. Nothing
is ever updated or deleted; a reversal is another decision.

**Rejected:** a case table in the database with updates in place.

**Why:** the history is the audit. "Who excluded this wallet, when, on what evidence, and was it
ever reversed" has to be answerable from the record, not from a row that was overwritten. It
also keeps the desk database read-only after the build, so rebuilding it can never lose a
decision.

**Cost:** one writer at a time, on one machine. The lock makes concurrent decisions safe: a test
has eight threads race to decide one case, and exactly one decision lands. A desk used from
several machines would need a real database.

---

### D13. Every precondition runs, and only one short-circuits

**Chosen:** `simulate` runs every declared precondition and reports every failure. Only
`cluster_exists` stops early, because nothing else can be checked without the cluster.

**The mistake:** the first version also stopped at `case_exists`. Simulating an exclusion on a
cluster with no open case reported one failure and hid the evidence check behind it, so a brief
could not say "every precondition passes except that no case is open yet": it never learned
whether the others passed.

**Why it matters:** an analyst who fixes one failure and then meets the next one is being drip-fed.
Every failure at once, each with a sentence, is what lets them decide whether the claim is worth
the work.

---

### D14. The build is atomic and checks its own invariants

**Chosen:** `make build` writes to `desk.duckdb.building`, checks nine invariants (one row per
wallet, no cluster anchored on a service, every member sharing its cluster's funder, three
signals per cluster, the queue holding every cluster once, and four more), and only then
replaces the live database. A failed build deletes its partial file and leaves the previous
database untouched. The answer key is built the same way.

**The mistakes:** the first version left the partial file behind whenever a build failed, and
the answer-key build deleted the previous database before it started, so a failed build lost it.
A test now breaks the desk build on purpose and checks that the old database is unchanged byte
for byte and that nothing is left behind.

---

## M5: the desk

### D15. No model in the loop, yet

**Chosen:** the agent surface (three tools in the Anthropic tool-use format, errors returned as
data, no apply) is built and tested, and the case brief is drafted by deterministic code that
drives only those three tools. No language model is called anywhere in the repository.

**Rejected:** a model writing the brief.

**Why:** there is nothing to evaluate a model's judgement against except LayerZero's lists, which
are public and could be in its training data, so a good score would not mean what it seems to.
And the brief's content is fully determined by the evidence: which signals fire, by what margin,
what would change the call. A model would add phrasing, not facts. A deterministic drafter makes
the transcript reproducible and lets the tests check that every object it cites exists.

**Could be reversed by:** analysts deciding faster, or more consistently, from model-written
briefs in a blind comparison. That is a study with reviewers, not a benchmark.

---

### D16. No login: the analyst types a name

**Chosen:** the person applying an action types their name, and the log records it.

**Why:** enough for one team on one machine, and it keeps the point of the project (who decided,
on what evidence) visible without an identity system in the way. It is the first thing a real
deployment would replace, and the README says so.

---

### D17. Tool descriptions are generated from the ontology

**Chosen:** the three tools' descriptions list the filterable properties, the links by object
type and the actions with their preconditions, all read from the same declarations the desk
uses.

**Rejected:** hand-written descriptions.

**Why:** a hand-written description drifts the first time a link is added, and an agent that is
told about a link that does not exist will try it. Generated descriptions cannot drift, and a
tool call that still goes wrong comes back as `{"ok": false, "error": ...}` naming the valid
options, never as an exception.

**The mistakes:** the filters for cases and decisions were first written into the description by
hand, and a filter value of the wrong type ("maybe" for a yes-or-no property) reached DuckDB and
came back as an exception. Both were found while writing this entry. The filters now come from
one list that the desk also enforces, and a value of the wrong type is an error the agent can
read; both are tested.

---

## M6: the eval

### D18. Agreement, not precision; intervals by cluster; halves by funder

**Chosen:** the measure is agreement with LayerZero's lists. Intervals come from resampling
whole clusters. Dev and holdout are split by the funder's hash, so no cluster is in both.

**Rejected:** precision and recall against the lists; a per-wallet bootstrap.

**Why:** the lists are a second reviewer, not the truth ([DESIGN section 3](DESIGN.md)). Wallets
in one cluster are listed or not together; resampling them independently would give intervals
several times too narrow. The halves disagree on the level, 41.7% against 26.3%, and the
eval reports that rather than averaging it away: they disagree before the rule is applied too.

---

### D19. Every number in the eval is generated, and the README is tested against it

**Chosen:** `docs/eval.md` is written by code from `data/eval/results.json`, including the prose
around the tables, and `tests/test_readme.py` parses the README and fails if it disagrees with
the results file.

**The mistake that motivated it:** the first draft of the operator-group paragraph said the
group's wallets were funded until 10:03. That was the end of the busiest-hour window, not the
last funding, which was at 09:04. It was caught by reading the sentence against the data. A
sentence with a number in it is now computed from the data or it is not written.

---

### D20. Linking clusters is reported, not used

**Chosen:** the eval joins flagged clusters whose busiest funding hours start within three hours
of each other and whose busiest days of first use start within two days, and reports the groups.
The queue does not use them.

**Why:** the largest group is five clusters, including the first, second and fourth in the
queue: 521 wallets, listed at 18%.
That is the most interesting thing in the eval and exactly the kind of evidence that should be
measured before it changes anyone's allocation. As a signal it would let one strong cluster drag
weak neighbours into an exclusion.

**Could be reversed by:** an evaluation of linked groups as a unit, with reviewers.

---

## M7: the explorer

### D21. The explorer embeds no address

**Chosen:** the GitHub Pages explorer draws every wallet as a seed encoded in two characters (a
distance step and a set of flags). Clusters are named by their id, which carries the first ten
hex digits of the funder. A test fails if a full address appears anywhere in the page.

**Why:** the source data's terms are undocumented (D7), and a public page listing
which addresses LayerZero excluded, next to an analysis that calls them a farm, is not a page
this project should publish. The shapes carry the argument; the addresses add nothing to it.

---

## Tests and tooling

### D22. The tests run on a synthetic fixture with the real files' defects

**Chosen:** `sybildesk.synthetic` writes every source file with the real names, headers and
defects (line endings, the trailing byte-order mark, the duplicated boundary address, the burn
address, a funding with no sender, a funding after the snapshot), plus addresses in upper case,
which the pinned files do not have but a re-export could. Its wallets are arranged so each rule
has a case on both sides of it: a cluster where both families fire, one for each family alone,
one where every signal sits at exactly one half, one where nothing fires, an exchange and a
bridge that must never anchor, and a household too small to.

**Why:** CI cannot download 380 MB, and a test against a hand-picked slice of real data would
need the data. The fixture runs the same SQL in about a second, and every count in it can be
worked out by hand.

**The mistake:** the fixture first recorded each group's members in a module-level dictionary
that every call appended to, so once the fixture had been written twice in one test run, every
wallet was listed twice. A test that carves out every member but one reached each wallet twice
and failed on `wallet_is_member` the second time. The members are now computed by a pure
function.

---

## Open, pending discovery

Nobody who reviews airdrop sybils for a living has been interviewed yet. These are the decisions
a conversation could reverse, most exposed first:

1. **D1, the cluster as the unit.** If reviewers decide per wallet, the queue is the wrong shape.
2. **D9, both families.** If a reviewer would exclude on synchronised behaviour alone, the rule
   is too strict, and the eval says the cost would be modest.
3. **D11, carve-outs.** If carving out is mostly correcting clusters rather than editing evidence,
   the original denominator is too harsh.
4. **D4, ten wallets.** If confident calls come from small groups, the floor hides them.
5. **D15, no model.** If the slow part of review is writing the justification, a model-drafted
   brief is worth measuring.
6. **Appeals.** Who may reopen, on what evidence, and how the excluded person is told. The desk
   records reversals and has no opinion on any of that.

The questions are in [docs/interview-guide.md](docs/interview-guide.md).
