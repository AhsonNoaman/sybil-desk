# Discovery interview guide

Conversations with people who have reviewed airdrop sybils, reported them, or been on the other
side of the list. Not yet held. Until they are, the desk's workflow is built from the data and
from LayerZero's public account of its own process, and the analyst it is built for is a
construct.

**These questions are written to falsify.** Each one is designed so that the most likely honest
answer contradicts something this repository currently assumes. A question whose expected answer
confirms the design has been cut. If every conversation agrees with everything below, the
questions were bad, not the design validated.

Sessions are 30 minutes. Ask about the last list the person worked on, not what they believe in
general. Recalled specifics beat stated policy.

---

## Who to talk to

In descending order of usefulness:

1. Someone who has decided exclusions for a token distribution: on a foundation's team, or at an
   analytics firm hired to produce the list.
2. Someone who submitted reports to a sybil bounty, LayerZero's or another's, and had some
   accepted and some rejected. They know what evidence a reviewer actually accepts.
3. Someone who handled appeals from people who said they were wrongly excluded.
4. Someone who has farmed airdrops with many wallets and will talk about how. They know which of
   these signals are cheap to avoid.

The fourth is the most uncomfortable and the most useful for the signals. The third is the
hardest to find and the most useful for everything after the decision.

---

## 1. Against the cluster as the unit (D1, the most exposed decision)

The desk assumes the reviewer decides a claim about a group: these wallets are one operator,
exclude them or not.

- Walk me through the last batch you reviewed. Did you sign off on groups, or on wallets?
- When a group was mostly guilty, what happened to the wallets in it that looked clean?
- Has a decision ever been reversed for one wallet but not for the rest of its group?
- **If you were handed a list of wallets with a score each, and no groups, what would you do
  first?**

*What would falsify the design:* reviewers decide wallet by wallet, and the group is context
they assemble themselves. If two of three say this, the queue is the wrong shape and carve-outs
are the main work, not the exception.

---

## 2. Against needing both kinds of evidence (D9)

The desk refuses an exclusion unless the wallets were both funded together and used together.

- Think of the last group you excluded. What did you have on it? Was any one thing enough?
- Have you seen wallets funded in one burst that turned out to be legitimate? Wallets that
  started on one day?
- **Would you exclude fifty wallets that all made their first move within an hour of each other,
  if each was funded from a different exchange?**
- Which mistake gets noticed: a farm that got paid, or a real user who did not?

*What would falsify the design:* reviewers routinely exclude on synchronised behaviour alone,
because farms fund through exchanges precisely to break the funding link. The eval says that
policy would agree with LayerZero about as often as the rule does, so this is the cheapest
decision to reverse.

---

## 3. Against the signals

The desk has three signals: a burst of first fundings within an hour, one exact amount, and
first use within a day.

- In the reports you accepted, what was the evidence that convinced you? Was it any of these?
- What do you look at that is not on this list? Transaction sequences, bridge routes, gas
  settings, where the tokens went after the claim?
- **To the farmer: which of these three would you have to change your setup to avoid, and how
  long would that take?**

*What would falsify the design:* the evidence that decides cases is behavioural similarity
across many transactions, or shared deposit addresses, which this data does not have. The desk
would then see only the careless farms, and its agreement with LayerZero would measure
carelessness.

---

## 4. Against how carve-outs are scored (D11)

When a reviewer removes a wallet from a cluster, the desk keeps scoring the evidence against the
cluster's original size, so removing wallets can only weaken a claim.

- The last time you took a wallet out of a group, why? A mistake in the group, or an appeal?
- How often is a group wrong at the edges: a farm's funder that also paid a few real people?
- Has anyone ever trimmed a group to make a case stronger?

*What would falsify the design:* carve-outs are mostly corrections to over-broad groups, made
before any decision, and the original denominator punishes the reviewer for cleaning up. The
rule would then guard against a manipulation nobody attempts.

---

## 5. Against the ten-wallet floor (D4)

- What is the smallest group you have excluded with confidence?
- Where are the confident calls: in the big groups or the small ones?

*What would falsify the design:* the clearest cases are groups of three to nine, run by people
who are careful enough not to fund fifty wallets at once. The floor would then hide the cases
reviewers find easiest.

---

## 6. Against the reference (D18)

The eval measures agreement with LayerZero's two lists and calls it agreement, not accuracy.

- How was the list you worked on decided, and by how many people? Did they agree with each other?
- How much of it was reversed after appeals?
- **Were bounty reports ever accepted because they were persuasive rather than right?**

*What would falsify the design:* the lists are noisy enough that agreement with them separates
nothing, or the bounty rewarded volume. The eval would then need a different reference, and
there may not be one.

---

## 7. Against keeping a model out (D15)

- Where does review time go: finding the evidence, or writing down why?
- Who reads the justification afterwards, and what do they need from it?

*What would falsify the design:* the slow part is writing defensible justifications for
hundreds of groups. A model-drafted brief, checked against the evidence the way the
deterministic one is, would then be worth a blind comparison with reviewers.

---

## 8. After the decision

The desk records every decision and lets a reviewer reopen a case. It says nothing about appeals.

- How did an excluded person reach you, and what did they have to show?
- Who could reverse an exclusion, and did anyone check the reversals?
- What was the person told about why they were excluded?

*What would falsify the design:* appeals are where most of the work and all of the reputational
risk sit, and a desk that ends at "excluded" has stopped where the hard part begins.

---

## Recording

One page per conversation in `docs/interviews/`, written within 24 hours. For each: what was
asked, what was said, and (separately, and explicitly) **which decision in `DECISIONS.md` it
supports or contradicts.** A conversation that changes nothing gets written up saying so.

Talk to no one about a specific wallet or a specific person's exclusion. The questions are
about how the work is done.

If the conversations do not happen, this file stays, and `DECISIONS.md` continues to name the
decisions that remain untested. The published questions are the honest version of not having
done the interviews.
