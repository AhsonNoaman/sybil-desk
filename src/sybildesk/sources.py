"""The source files, pinned to one commit of their repository and checked by hash.

Nothing in data/raw is committed here: the source repository documents no terms
of use (docs/data.md), so each clone fetches the files itself, from the exact
commit below, and every byte is checked against the hash recorded here before
anything is built from it.
"""

from __future__ import annotations

from dataclasses import dataclass

REPOSITORY = "scottonchain/layerzero_xgboost"
COMMIT = "0f62a1c012fd86f8021a88ce0515e8fd1d698ddd"


@dataclass(frozen=True)
class Source:
    path: str  # in the source repository
    sha256: str
    size: int
    lfs: bool  # large files live in Git LFS and are served from a different host

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def url(self) -> str:
        if self.lfs:
            return f"https://media.githubusercontent.com/media/{REPOSITORY}/{COMMIT}/{self.path}"
        return f"https://raw.githubusercontent.com/{REPOSITORY}/{COMMIT}/{self.path}"


_FEATURES = "data/20241104_layer0_sybil_features"
_LABELS = "data/20260128_dune_spellbook_labels"

SOURCES: tuple[Source, ...] = (
    # What each wallet did on LayerZero, from Ethereum, before the snapshot.
    Source(
        f"{_FEATURES}/l0_features_0_100000.csv",
        "53b6baa79f7382232bce4964e38d69dbbcaad837b5a4b275f722fd397d9c9431",
        44_412_467,
        True,
    ),
    Source(
        f"{_FEATURES}/l0_features_100000_200000.csv",
        "774dcdfc7421197971328871338ef4517b608013b81d7a86da0071eed2a12450",
        44_414_738,
        True,
    ),
    Source(
        f"{_FEATURES}/l0_features_200000_300000.csv",
        "7d96d5462d5044716f81ff626b992686731789800cef2b7615b9996911e7114c",
        44_412_830,
        True,
    ),
    Source(
        f"{_FEATURES}/l0_features_300000_400000.csv",
        "38a5b1e4c899459616a8aabfff22dba8d035f4257a60874af4c7aa95bff67eb9",
        44_417_071,
        True,
    ),
    Source(
        f"{_FEATURES}/l0_features_400000_500000.csv",
        "b64b0aaaa0ee193b676609e4b5607800282478b9a11acbd156d2db6b685ec729",
        15_468_898,
        True,
    ),
    # Who sent each wallet its first ETH.
    Source(
        "data/20241114_gas_provision/20241114_1633_layer0_provision_network_000000000000.csv",
        "aa9aeed0995c8a5995b4ccdc8c1da87d5f4df4926e3dbd4109ee81108484ebeb",
        124_287_435,
        True,
    ),
    # Which addresses are exchanges, DEXes, bridges and other shared services.
    Source(
        f"{_LABELS}/cex_evms_addresses_current_9f61b0dd2.csv",
        "800a909249c0767f63d48233f4ef0f618ef4cc2adfe8027c61514cd4ac03ee99",
        373_492,
        False,
    ),
    Source(
        f"{_LABELS}/dex_ethereum_addresses_current_d2ae74352.csv",
        "2644f75a7cf3d76e47d66d18456d63a67691904d71552277ef8dba2a45de3553",
        4_805,
        False,
    ),
    Source(
        f"{_LABELS}/bridges_ethereum_current_9f61b0dd2.csv",
        "40dbbfe8c7f6bcd6c78d2ff7fe739fc05a2a9bffd6a1655578a771581697c1ca",
        11_696,
        False,
    ),
    Source(
        "data/20241013_hildobby_cex_evms/All_Known_EVM_CEX_Addresses.2024-10-13.csv",
        "7f046a83c5f0a2930508e4e3804b9f3484a02f8ef5f815b6712ffd4d161719b1",
        206_801,
        True,
    ),
    Source(
        "data/20260930_etherscan_service_labels/service_labels.csv",
        "48a296afa9deab4b153a9b8b8de489903c1157c7c4ecf939c8d115716cf8cd78",
        7_589,
        False,
    ),
    # The answer key: LayerZero's two published lists. Only the eval reads these.
    Source(
        "review_support/initial_list/initial_list.csv",
        "1a643f70056fe0c0b38d4a13468e968a2de0bd18de6bc25ed7139d9fa691a7cc",
        34_560_871,
        True,
    ),
    Source(
        "data/20240915_final_sybil_list/fcfs_list.csv",
        "94347fb723f7a0acf437043f12a81b80129812469df05e7607416b1f82349b65",
        27_765_183,
        True,
    ),
)
