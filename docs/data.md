# Data

Where every input comes from, what the desk takes from it, and what is wrong with it. Every count
on this page was measured on the pinned files.

## Source

All thirteen files come from one commit of
[scottonchain/layerzero_xgboost](https://github.com/scottonchain/layerzero_xgboost),
`0f62a1c012fd86f8021a88ce0515e8fd1d698ddd`. That repository reproduces *Sybil Detection on Public
Blockchains via XGBoost and Gas Provision Network Analysis* (Imig et al., 2025), and its own
`DATA.md` documents each file in detail: the queries behind them, the retrieval dates, and their
defects. This page records only what the desk relies on and what was checked here.

**Terms of use.** The source repository states none. Each file's entry says "Terms not
documented in this repository — to be confirmed by the authors", and the repository has no
license. So this repository does not copy the files. `make fetch` downloads them from the pinned
commit into `data/raw/`, which git ignores, and checks each one against the size and SHA-256
below. A file that does not match is deleted and the fetch stops with an error. The explorer
embeds no address for the same reason ([D21](../DECISIONS.md)).

## The files

| File | What it is | From | Rows | The desk uses it for |
|---|---|---|---:|---|
| `l0_features_*.csv` (5 files) | one row per address that sent a LayerZero message from Ethereum before the snapshot | Flipside, over LayerZero's snapshot table (retrieved 2024-11-04) | 434,788 | the wallets, and when each first and last used LayerZero |
| `20241114_1633_layer0_provision_network_000000000000.csv` | the first transfer of ETH into each address, who sent it, how much and when | BigQuery's public Ethereum traces (2024-11-14) | 604,864 | each wallet's funder, amount and time |
| `cex_evms_addresses_current_9f61b0dd2.csv` | exchange addresses | Dune Spellbook (2026-01-28) | 4,957 | services |
| `dex_ethereum_addresses_current_d2ae74352.csv` | DEX addresses | Dune Spellbook (2026-01-28) | 73 | services |
| `bridges_ethereum_current_9f61b0dd2.csv` | bridge addresses | Dune Spellbook (2026-01-28) | 136 | services |
| `All_Known_EVM_CEX_Addresses.2024-10-13.csv` | exchange addresses | hildobby's Dune query (2024-10-13) | 2,431 | services |
| `service_labels.csv` | Etherscan name tags for every funder of 50 or more users that no public list covers | looked up by the dataset's authors (2026), without the sybil lists | 36, of which 10 name a service | services |
| `initial_list.csv` | LayerZero's initial sybil list | LayerZero, 18 May 2024 | 803,093 | the answer key only |
| `fcfs_list.csv` | addresses accepted through LayerZero's bounty | LayerZero, reports of 18 to 31 May 2024 | 151,784 | the answer key only |

The label lists were compiled after the snapshot, the Dune lists in January 2026. That is
deliberate: the question is whether an address is a shared service, and a later list knows more
services. An address that became a service only after 2024 would wrongly be kept from anchoring a
cluster. Nothing here measures how often that happens.

| File | Bytes | SHA-256 |
|---|---:|---|
| `l0_features_0_100000.csv` | 44,412,467 | `53b6baa79f7382232bce4964e38d69dbbcaad837b5a4b275f722fd397d9c9431` |
| `l0_features_100000_200000.csv` | 44,414,738 | `774dcdfc7421197971328871338ef4517b608013b81d7a86da0071eed2a12450` |
| `l0_features_200000_300000.csv` | 44,412,830 | `7d96d5462d5044716f81ff626b992686731789800cef2b7615b9996911e7114c` |
| `l0_features_300000_400000.csv` | 44,417,071 | `38a5b1e4c899459616a8aabfff22dba8d035f4257a60874af4c7aa95bff67eb9` |
| `l0_features_400000_500000.csv` | 15,468,898 | `b64b0aaaa0ee193b676609e4b5607800282478b9a11acbd156d2db6b685ec729` |
| `20241114_1633_layer0_provision_network_000000000000.csv` | 124,287,435 | `aa9aeed0995c8a5995b4ccdc8c1da87d5f4df4926e3dbd4109ee81108484ebeb` |
| `cex_evms_addresses_current_9f61b0dd2.csv` | 373,492 | `800a909249c0767f63d48233f4ef0f618ef4cc2adfe8027c61514cd4ac03ee99` |
| `dex_ethereum_addresses_current_d2ae74352.csv` | 4,805 | `2644f75a7cf3d76e47d66d18456d63a67691904d71552277ef8dba2a45de3553` |
| `bridges_ethereum_current_9f61b0dd2.csv` | 11,696 | `40dbbfe8c7f6bcd6c78d2ff7fe739fc05a2a9bffd6a1655578a771581697c1ca` |
| `All_Known_EVM_CEX_Addresses.2024-10-13.csv` | 206,801 | `7f046a83c5f0a2930508e4e3804b9f3484a02f8ef5f815b6712ffd4d161719b1` |
| `service_labels.csv` | 7,589 | `48a296afa9deab4b153a9b8b8de489903c1157c7c4ecf939c8d115716cf8cd78` |
| `initial_list.csv` | 34,560,871 | `1a643f70056fe0c0b38d4a13468e968a2de0bd18de6bc25ed7139d9fa691a7cc` |
| `fcfs_list.csv` | 27,765,183 | `94347fb723f7a0acf437043f12a81b80129812469df05e7607416b1f82349b65` |

380,343,876 bytes in all. The same values are pinned in `src/sybildesk/sources.py`, and a test
fails if this table and that file disagree.

## The wallets

The universe is the 434,786 distinct addresses in the activity export, after the three repairs in
the next section: the same 434,786 the source repository trains on. Each is joined to its row in
the funding file by address, and gets a `funding_status`:

| Status | Wallets | Meaning |
|---|---:|---|
| `funded` | 434,110 | a first funding from a known sender before the snapshot: the wallet has a funder |
| `no_record` | 668 | the funding file has no row for it |
| `no_sender` | 8 | the row has no sender |
| `after_snapshot` | 0 | the first funding came after the snapshot, so it is not evidence ([D5](../DECISIONS.md)) |

Only `funded` wallets have a funder, and the build checks that.

## Defects, and what the build does about each

| What | Where | How many | What the build does |
|---|---|---:|---|
| A byte-order mark after the last line of each file, read as a row with no address | activity | 5 rows | dropped: not an address |
| `0x3aecba06e531a982cfdba16f0589ece5dc200fa9` ends the first file and starts the second | activity | 1 duplicate | keeps the first copy, by file name |
| The burn address, `0x000…000`, is the first row | activity | 1 row | dropped: nobody controls it |
| Times of LayerZero use are Unix seconds | activity | every row | converted to UTC timestamps |
| A first LayerZero message dated October 2019, before LayerZero launched | activity | 2 wallets | kept as exported; neither is in a cluster |
| The funding file also holds the users' funders, and theirs in turn | funding | 604,864 rows for 434,786 users | joined by address, so only users' rows are read |
| Rows dated after the snapshot | funding | 296 | none is a user's; a user's would be `after_snapshot` |
| Rows with no sender | funding | 203 | 8 are users': `no_sender` |
| Amounts in wei above the range of a 64-bit integer | funding | 7,136 wallets | read as 128-bit integers and compared exactly, never as floats |

Every address in every file is already lower case. The build lower-cases them anyway, and the
synthetic fixture writes some in upper case to prove it, because a join on mixed-case addresses
drops matches without failing.

## First use can come before first funding

70,385 of the 434,110 funded wallets sent their first LayerZero message before they received their
first ETH on Ethereum. The two clocks measure different things: the funding is the first ETH on
Ethereum only, while the time of first use covers a wallet's LayerZero messages from every chain.
A wallet that started on another chain and came to Ethereum later looks "used before funded".

Nothing in the desk assumes funding comes first. The funding signals read only the funding
clock and the behaviour signal reads only the first-use clock, which is also why they make two
independent families of evidence ([D9](../DECISIONS.md)).

## The answer key

LayerZero published two lists, and they share no address.

- **`initial_list.csv`**: 803,093 addresses from LayerZero's own analysis with Nansen and Chaos
  Labs, including self-reports, published on 18 May 2024 in the `LayerZero-Labs/sybil-report`
  repository. That repository has been deleted. The source repository keeps a copy, which its
  authors checked byte for byte against the Wayback Machine's capture of 24 May 2024. 1,161 of the
  addresses are 32 bytes long, not 20, consistent with Aptos, a non-EVM chain. Most of the list
  is outside this universe of addresses that sent a message from Ethereum: 34,545 are in it.
- **`fcfs_list.csv`**: 151,784 addresses accepted through the community bounty, reported between
  18 and 31 May 2024. 18,211 are in this universe. The source repository files it as the "final
  sybil list", but it is only the second list, and it holds none of the first.

Together they name 52,756 of the 434,786 wallets, 12.1%. They are loaded by
`sql/eval/answer_key.sql` into `data/answer_key.duckdb`, which the desk never opens
([D6](../DECISIONS.md)). What agreeing with them does and does not mean is in
[DESIGN section 3](../DESIGN.md#3-ground-truth-what-layerzeros-lists-are-and-are-not).

## What the build checks

`make build` writes a new database beside the old one and replaces the old one only if all of
these hold. If any fails, the build stops, deletes its partial file, and the previous database
stays as it was ([D14](../DECISIONS.md)).

1. One row per wallet.
2. A wallet has a funder exactly when its status is `funded`.
3. No cluster is anchored on a service.
4. No two clusters share an id.
5. Each cluster's recorded size equals its member count.
6. Every member shares its cluster's funder.
7. Every cluster has three signals.
8. Each signal's count equals its member list.
9. The queue holds every cluster exactly once.

The answer key is built the same way, and checked for duplicate addresses.

## Rebuilding from nothing

```bash
make fetch      # 13 files, 380 MB, each checked by SHA-256
make build      # data/desk.duckdb and data/answer_key.duckdb
make eval       # data/eval/results.json and docs/eval.md
make explorer   # docs/index.html
```

The tests never need these files: they run the same SQL on a synthetic copy with the same names,
headers and defects (`src/sybildesk/synthetic.py`).
