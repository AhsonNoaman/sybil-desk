"""A small synthetic copy of the source files, for the tests and a no-download demo.

Every file has the same name, header and quirks as the real one (CRLF line
endings, a stray byte-order mark at the end of each activity file, the burn
address, one address split across two files), so the same SQL runs on both. The
wallets are made up and arranged so that each rule has a case on either side of
it:

    cluster   funder   wallets  what it is built to show
    both      f1...    12       every signal fires: both families
    funding   f2...    10       burst only: funding family alone
    behaviour f3...    10       synchronised first use only: behaviour family alone
    edge      f4...    10       every signal at exactly half: fires, and one carve-out stops it
    quiet     f5...    10       nothing fires; funder has an Etherscan tag marked not a service
    (none)    e0...    15       a labelled exchange: never a cluster, however it looks
    (none)    b0...    11       a bridge tagged on Etherscan: never a cluster
    (none)    f6...     3       too few wallets to be a claim

    python -m sybildesk.synthetic data/raw-synthetic
"""

from __future__ import annotations

import csv
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ETH = 10**18
BURN = "0x" + "0" * 40


def addr(tag: str, n: int) -> str:
    """A readable fake address: a hex tag, then a counter, 40 hex digits in all."""
    return "0x" + tag + format(n, f"0{40 - len(tag)}x")


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


FUNDERS = {
    "both": addr("f1", 1),
    "funding": addr("f2", 1),
    "behaviour": addr("f3", 1),
    "edge": addr("f4", 1),
    "quiet": addr("f5", 1),
    "exchange": addr("e0", 1),
    "bridge": addr("b0", 1),
    "household": addr("f6", 1),
}


def wallets() -> list[dict[str, object]]:
    """One dict per synthetic wallet: group, address, funder, amount, funded_at, first_lz."""
    rows: list[dict[str, object]] = []

    def add(group: str, tag: str, n: int, funded: datetime, amount: int, first: datetime) -> None:
        rows.append(
            {
                "group": group,
                "address": addr(tag, n),
                "funder": FUNDERS[group],
                "amount": amount,
                "funded_at": funded,
                "first_lz": first,
            }
        )

    base = _t("2023-03-01 10:00:00")
    for i in range(12):  # both families: one hour, one amount, one day
        add(
            "both",
            "a1",
            i,
            base + timedelta(minutes=4 * i),
            ETH // 100,
            _t("2023-03-05 12:00:00") + timedelta(minutes=10 * i),
        )
    base = _t("2023-04-01 09:00:00")
    for i in range(10):  # funding only: a burst, but first use spread over weeks
        add(
            "funding",
            "a2",
            i,
            base + timedelta(minutes=5 * i),
            ETH // 100 + i * 10**12,
            _t("2023-05-01 00:00:00") + timedelta(days=7 * i),
        )
    base = _t("2023-06-01 09:00:00")
    for i in range(10):  # behaviour only: funded a day apart, first use within hours
        add(
            "behaviour",
            "a3",
            i,
            base + timedelta(days=i),
            ETH // 50 + i * 10**12,
            _t("2023-07-01 08:00:00") + timedelta(minutes=12 * i),
        )
    base = _t("2023-08-01 09:00:00")
    for i in range(10):  # exactly half inside every signal
        inside = i < 5
        add(
            "edge",
            "a4",
            i,
            base + timedelta(minutes=10 * i) if inside else base + timedelta(days=3 * i),
            ETH // 20 if inside else ETH // 20 + i * 10**12,
            _t("2023-09-01 10:00:00") + (timedelta(hours=i) if inside else timedelta(days=5 * i)),
        )
    base = _t("2022-01-01 00:00:00")
    for i in range(10):  # no signal at all
        add(
            "quiet",
            "a5",
            i,
            base + timedelta(days=17 * i),
            ETH // 10 + i * 10**12,
            _t("2023-01-01 00:00:00") + timedelta(days=11 * i),
        )
    base = _t("2023-10-01 12:00:00")
    for i in range(15):  # an exchange: looks like a farm, is a withdrawal queue
        add(
            "exchange",
            "c1",
            i,
            base + timedelta(minutes=2 * i),
            ETH // 100,
            _t("2023-10-02 12:00:00") + timedelta(minutes=i),
        )
    for i in range(11):  # a bridge
        add(
            "bridge",
            "c2",
            i,
            base + timedelta(minutes=3 * i),
            ETH // 100,
            _t("2023-10-03 12:00:00") + timedelta(minutes=i),
        )
    for i in range(3):  # a household
        add(
            "household",
            "c3",
            i,
            _t("2023-02-01 10:00:00") + timedelta(minutes=i),
            ETH // 100,
            _t("2023-02-02 10:00:00"),
        )
    return rows


def members() -> dict[str, list[str]]:
    """Group name -> the addresses its funder first funded, in the order they were made."""
    out: dict[str, list[str]] = {}
    for r in wallets():
        out.setdefault(str(r["group"]), []).append(str(r["address"]))
    return out


#: Wallets that exercise the funding statuses other than `funded`.
LATE = addr("d1", 1)  # first funded by f1 after the snapshot
NO_RECORD = addr("d2", 1)  # used LayerZero, no first-funding row at all
NO_SENDER = addr("d3", 1)  # first-funding row with an empty sender
SPLIT = addr("d4", 1)  # appears in two activity files


def write(raw: Path) -> Path:
    """Write every source file the pipeline reads into `raw`, and return it."""
    raw.mkdir(parents=True, exist_ok=True)
    rows = wallets()

    activity: list[tuple[str, datetime]] = []
    for r in rows:
        first = r["first_lz"]
        assert isinstance(first, datetime)
        activity.append((str(r["address"]), first))
    activity += [
        (LATE, _t("2024-03-01 00:00:00")),
        (NO_RECORD, _t("2023-03-01 00:00:00")),
        (NO_SENDER, _t("2023-03-02 00:00:00")),
        (FUNDERS["both"], _t("2023-02-20 00:00:00")),  # the funder used LayerZero too
    ]
    header = [
        "ADDR",
        "N_L0_SOURCE_CHAINS",
        "N_L0_DEST_CHAINS",
        "N_L0_PROJECTS",
        "N_L0_TXS",
        "EARLIEST_L0_TX_TIME",
        "LATEST_L0_TX_TIME",
        "L0_TO_ETH_MAX_STARGATE_SWAP",
    ]

    def line(address: str, first: datetime) -> list[str]:
        start = int(first.timestamp())
        return [address, "1", "2", "2", "3.0", str(start), str(start + 86_400), "null"]

    half = len(activity) // 2
    files = {
        "l0_features_0_100000.csv": [line(BURN, _t("2024-01-01"))]
        + [line(a, t) for a, t in activity[:half]]
        + [line(SPLIT, _t("2023-05-05 00:00:00"))],
        "l0_features_100000_200000.csv": [line(SPLIT, _t("2023-05-05 00:00:00"))]
        + [line(a, t) for a, t in activity[half:]],
    }
    for name, body in files.items():
        with (raw / name).open("w", newline="") as f:
            csv.writer(f, lineterminator="\r\n").writerows([header, *body])
        with (raw / name).open("ab") as fb:
            fb.write(b"\xef\xbb\xbf")  # the stray byte-order mark the real export ends with

    stamp = "%Y-%m-%d %H:%M:%S UTC"
    funding = [
        [
            "activated_address",
            "gas_provider",
            "gas_provision_amount",
            "first_gas_provision_time",
            "block_number",
            "tx_hash",
        ],
        [BURN, "", str(5 * ETH), "2015-07-30 20:40:19 UTC", "5305", ""],
    ]
    for n, r in enumerate(rows):
        funded = r["funded_at"]
        assert isinstance(funded, datetime)
        funding.append(
            [
                str(r["address"]).upper().replace("0X", "0x"),
                str(r["funder"]),
                str(r["amount"]),
                funded.strftime(stamp),
                str(17_000_000 + n),
                "0x" + format(n, "064x"),
            ]
        )
    funding += [
        [
            LATE,
            FUNDERS["both"],
            str(ETH // 100),
            "2024-06-01 00:00:00 UTC",
            "20000000",
            "0x" + "1" * 64,
        ],
        [NO_SENDER, "", str(ETH // 100), "2023-03-01 00:00:00 UTC", "17999999", ""],
        [
            SPLIT,
            FUNDERS["household"],
            str(ETH // 100),
            "2023-05-01 00:00:00 UTC",
            "17999998",
            "0x" + "2" * 64,
        ],
        [
            FUNDERS["both"],
            addr("e0", 1),
            str(ETH),
            "2023-02-01 00:00:00 UTC",
            "16999999",
            "0x" + "3" * 64,
        ],
    ]
    _csv(raw / "20241114_1633_layer0_provision_network_000000000000.csv", funding)

    _csv(
        raw / "cex_evms_addresses_current_9f61b0dd2.csv",
        [
            ["address", "name", "detail", "added_date"],
            [FUNDERS["exchange"], "Examplex", "Examplex 1", "2022-08-28"],
        ],
    )
    _csv(
        raw / "dex_ethereum_addresses_current_d2ae74352.csv",
        [["address", "name", "detail", "added_date"]],
    )
    _csv(
        raw / "bridges_ethereum_current_9f61b0dd2.csv",
        [["address", "name", "detail", "added_date"]],
    )
    _csv(
        raw / "All_Known_EVM_CEX_Addresses.2024-10-13.csv",
        [
            ["address", "cex_name", "distinct_name", "added_by", "added_date"],
            [
                FUNDERS["exchange"].upper().replace("0X", "0x"),
                "Examplex",
                "Examplex 1",
                "test",
                "2022-08-28",
            ],
        ],
    )
    _csv(
        raw / "service_labels.csv",
        [
            [
                "address",
                "etherscan_url",
                "checked_on",
                "lookup_reason",
                "address_kind",
                "name_tag",
                "tag_badges",
                "entity_type",
                "interactors_funded",
                "covered_by_public_list",
                "in_rule_scope",
                "labeled",
                "decision_reason",
            ],
            [
                FUNDERS["bridge"],
                "",
                "2026-09-30",
                "test",
                "account",
                "Example Bridge: Relayer",
                "",
                "bridge_or_relayer",
                "11",
                "False",
                "True",
                "True",
                "shared_service_tag",
            ],
            [
                FUNDERS["quiet"],
                "",
                "2026-09-30",
                "test",
                "account",
                "someone.eth",
                "",
                "personal",
                "10",
                "False",
                "True",
                "False",
                "personal_name",
            ],
        ],
    )

    # The answer key. Some of each kind of cluster is on a list, so the eval has
    # both agreement and disagreement to count.
    m = members()
    initial = m["both"][:6] + m["funding"][:2] + m["exchange"][:5]
    bounty = m["both"][6:9] + m["behaviour"][:1] + m["edge"][:2]
    _csv(raw / "initial_list.csv", [["ADDRESS"], *([a] for a in initial)])
    _csv(
        raw / "fcfs_list.csv",
        [
            [
                "Address",
                "Reward Address1",
                "Reward Address2",
                "Commonwealth Report link",
                "Github issue",
                "Timestamp",
                "Allocation",
            ],
            *(
                [
                    a,
                    addr("99", 1),
                    "",
                    "https://example.org/report/1",
                    "",
                    "2024-05-20 10:00:00+00:00",
                    "2.5",
                ]
                for a in bounty
            ),
        ],
    )
    return raw


def _csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", newline="") as f:
        csv.writer(f).writerows(rows)


if __name__ == "__main__":
    out = write(Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw-synthetic"))
    print(f"wrote synthetic source files to {out}")
