# Eval

What the desk would flag, compared with what LayerZero listed. Written by `make eval` from `data/desk.duckdb` and `data/answer_key.duckdb`; every number below is also in [`data/eval/results.json`](../data/eval/results.json), which the README is tested against.

## What "listed" means, and what it does not

A wallet is *listed* if it is on either of LayerZero's published lists: the initial list (34,545 of the desk's 434,786 wallets) or the bounty list (18,211). The two share no address. Together they list 52,756 wallets, a base rate of 12.1%.

Listed is not the same as sybil. The bounty existed because LayerZero knew its own list had missed wallets, and both lists were drawn with evidence this data does not hold, such as activity on other chains. So the measure throughout is **agreement** with a careful outside reviewer, not precision: a flag the lists do not contain is unconfirmed, not wrong, and a listed wallet the desk does not flag may have been listed for a reason this data cannot show.

The desk never opens the answer key. Only this eval holds both databases at once.

## 1. Where LayerZero's listed wallets are

By who sent each wallet its first ETH. The desk's only link between wallets is a shared first funder, and it deliberately ignores funders that are exchanges or bridges, because a thousand withdrawals from one exchange are a thousand customers, not one operator.

| First funded by | Wallets | Listed | Listing rate | Share of all listed |
|---|---|---|---|---|
| a labelled exchange | 267,150 | 40,560 | 15.2% | 76.9% |
| an unlabelled address that funded under 10 | 120,884 | 5,667 | 4.7% | 10.7% |
| an unlabelled address that funded 10+ | 32,716 | 4,439 | 13.6% | 8.4% |
| a labelled bridge | 12,773 | 2,026 | 15.9% | 3.8% |
| no usable first funding | 676 | 50 | 7.4% | 0.1% |
| a labelled dex | 457 | 13 | 2.8% | 0.0% |
| a labelled service | 130 | 1 | 0.8% | 0.0% |

The desk's clusters are the row *an unlabelled address that funded 10+*: at most 8.4% of what LayerZero listed is anywhere the desk can look. Most listed wallets were funded straight from an exchange, and whatever tied them together (deposit addresses, cross-chain patterns, behaviour on other chains) is not in this data.

## 2. Does a shared funder mean anything on its own?

Listing rate by how many wallets an unlabelled first funder funded.

| Funder funded | Funders | Wallets | Listed | Listing rate |
|---|---|---|---|---|
| 1 | 98,233 | 98,233 | 3,870 | 3.9% |
| 2-4 | 7,312 | 17,201 | 1,222 | 7.1% |
| 5-9 | 874 | 5,450 | 575 | 10.6% |
| 10-19 | 306 | 3,944 | 578 | 14.7% |
| 20-49 | 121 | 3,512 | 569 | 16.2% |
| 50-99 | 29 | 1,953 | 289 | 14.8% |
| 100+ | 29 | 23,307 | 3,003 | 12.9% |

The listing rate rises with the funder's fan-out, from 3.9% for wallets whose funder funded only them to 16.2% at 20-49, then levels off. Even the best band is listed less than one time in five, which is why sharing a funder is where a claim starts, not evidence for it.

## 3. The policies

Each policy flags the members of the clusters it selects. *Dev* and *holdout* split the clusters by a hash of the funder address, so no cluster is in both.

| Policy | Clusters | Wallets | Listed | Agreement | × base rate | Dev | Holdout | Share of all listed |
|---|---|---|---|---|---|---|---|---|
| Shared funder only (every cluster member) | 485 | 32,716 | 4,439 | 13.6% | 1.1× | 17.5% | 11.0% | 8.4% |
| A funding signal fires | 195 | 4,546 | 1,509 | 33.2% | 2.7× | 37.5% | 27.1% | 2.9% |
| The behaviour signal fires | 164 | 3,484 | 1,177 | 33.8% | 2.8× | 39.7% | 26.0% | 2.2% |
| Exactly one family fires | 73 | 1,614 | 442 | 27.4% | 2.3× | 26.8% | 28.4% | 0.8% |
| **Both families fire (the desk's rule)** | 143 | 3,208 | 1,122 | 35.0% | 2.9× | 41.7% | 26.3% | 2.1% |

Requiring both families moves agreement from 13.6% to 35.0%. The halves disagree on the level (41.7% against 26.3%) because they disagree before the rule is applied (17.5% against 11.0%); the rule's multiple over shared-funder membership is 2.4× in dev and 2.4× in holdout.

**Intervals.** 2,000 bootstrap resamples of whole clusters, because wallets in one cluster are listed or not together and are not independent draws:

| Quantity | Point | 95% interval |
|---|---|---|
| Agreement, shared funder only | 13.6% | 10.9% to 17.9% |
| Agreement, both families | 35.0% | 25.9% to 44.3% |
| Both families, × base rate | 2.9× | 2.1× to 3.6× |
| Both families, × shared funder only | 2.6× | 1.8× to 3.4× |

## 4. What the rule throws away

Against flagging every cluster member, the two-family rule removes **93% of the flags LayerZero did not make** and keeps **25% of the ones it did**. That trade is the design: a wrongly excluded wallet loses an allocation and costs an appeal, so the desk asks for two independent kinds of evidence before it lets anyone exclude, and accepts missing most of what the lists caught.

## 5. Down the queue

The queue puts clusters with both families first, largest first. Agreement for the first *k* of them:

| First k clusters | Wallets | Listed | Agreement |
|---|---|---|---|
| 10 | 1,021 | 419 | 41.0% |
| 25 | 1,532 | 655 | 42.8% |
| 50 | 2,068 | 813 | 39.3% |
| 100 | 2,772 | 1,017 | 36.7% |
| 143 | 3,208 | 1,122 | 35.0% |

Size is a weak ordering. The top of the queue agrees a little more than the bottom, not enough to skip the bottom.

## 6. Other thresholds

A signal fires when at least half the cluster's wallets are inside it. The same rule at other thresholds, recomputed from the stored signal strengths:

| Threshold | Clusters | Wallets | Listed | Agreement |
|---|---|---|---|---|
| 0.3 | 204 | 4,771 | 1,559 | 32.7% |
| 0.4 | 165 | 3,613 | 1,252 | 34.7% |
| 0.5 (the desk's) | 143 | 3,208 | 1,122 | 35.0% |
| 0.6 | 100 | 2,301 | 723 | 31.4% |
| 0.7 | 83 | 1,899 | 495 | 26.1% |
| 0.8 | 67 | 1,666 | 422 | 25.3% |

Raising the bar does not raise agreement. The clusters with the tightest evidence include some of the ones LayerZero listed least, so a stricter threshold keeps proportionally more of them. The threshold was not chosen blind: exploration looked at 0.3, 0.5 and 0.7 over all clusters before it was fixed at one half, and the table above is what that choice sits on.

## 7. All or nothing

How listing is spread across the clusters with both families:

| Clusters where | Clusters | Wallets |
|---|---|---|
| none listed | 74 | 1,282 |
| under half listed | 31 | 970 |
| half or more listed | 19 | 621 |
| all listed | 19 | 335 |

74 of the 143 clusters have no listed wallet and 19 have every wallet listed. Where LayerZero's lists touch a cluster, they often take it whole, which is what they would look like if they were drawn around the same operators the desk draws. The clusters with none listed are the open question: missed by LayerZero, or wrongly flagged by the desk. This data cannot say which.

## 8. Do bounty hunters draw the same lines?

Bounty reports were written by independent hunters, each grouping wallets their own way. Of the 18 clusters with both families and at least two bounty-listed wallets, 11 had all of them in a single report, and 92.9% of the 283 bounty-listed wallets in these clusters sit in their cluster's most common report. Where a hunter found part of a cluster, they mostly found it as one group.

## 9. Claims that may be one operator

The desk's only link between wallets is a shared first funder, so an operator who used several funders appears as several claims. Joining clusters with both families whose busiest funding hours start within three hours of each other, and whose busiest days of first use start within two days of each other, gives these groups of three or more:

| Ranks | Wallets | Listed | Agreement | First funded | First used LayerZero |
|---|---|---|---|---|---|
| 1, 2, 4, 12, 53 | 521 | 94 | 18.0% | 2022-10-21 07:21 to 09:04 | 518 between 2022-11-17 and 2022-11-19 |
| 111, 114, 134 | 30 | 0 | 0.0% | 2023-11-14 07:51 to 09:19 | 30 between 2023-11-14 and 2023-11-15 |

The largest group is 5 clusters and 521 wallets. It includes the top of the queue. Its wallets were first funded from 5 different addresses between 07:21 and 09:04 UTC on 21 October 2022. 518 of the 521 sent their first LayerZero message between 17 and 19 November 2022, 27 days later. LayerZero listed 18.0% of them.

Either the lists missed most of an operation, or this is something legitimate that looks coordinated, such as a team onboarding testers. Nothing in this data tells those apart, and that is the call the desk leaves to a person. Linking claims like these is the next signal the desk needs; it is not used yet.

## What this does not show

- That the desk is right. Agreement with LayerZero is agreement with another reviewer.
- That the desk would have caught what LayerZero caught. It sees at most the share in section 1, by construction.
- That the parameters are optimal. They are round numbers set before the final split, and section 6 shows the result is not robust to tightening them.
- Anything about an agent. No language model is in the loop; the agent surface is tested for what it can and cannot do, not for judgement.
