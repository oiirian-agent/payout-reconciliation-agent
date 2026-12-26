"""Synthetic fixtures only.

Every amount, identifier, and ledger entry in this file was invented for
this demo. There are no real wallet addresses, transaction hashes, email
addresses, account identifiers, or personal names here.

Field meanings (all amounts are in a fictional unit, ``COIN``):
- ``onchain_deposit``: amount visible in the synthetic deposit balance.
- ``spot_balance``: amount currently visible in the synthetic Spot balance.
- ``ledger_credit``: amount the synthetic Spot ledger shows as credited.
- ``ledger_spend``: amount the synthetic Spot ledger shows as spent/converted
  after crediting.
- ``held``: amount a platform says is held/pending and has not landed.
- ``expected``: the correct classification under the fixed (v2) logic.
"""

SCENARIOS = [
    {
        "id": "landed_credited_unspent",
        "onchain_deposit": 1.00,
        "spot_balance": 1.00,
        "ledger_credit": 1.00,
        "ledger_spend": 0.00,
        "held": 0.00,
        "expected": "LANDED_CREDITED",
    },
    {
        # The headline bug: Spot is 0 only because the credited amount was
        # already spent/converted. Reading Spot alone says "stuck"; reading
        # the ledger says "credited, then spent".
        "id": "credited_then_spent_spot_zero",
        "onchain_deposit": 2.50,
        "spot_balance": 0.00,
        "ledger_credit": 2.50,
        "ledger_spend": 2.50,
        "held": 0.00,
        "expected": "CREDITED_THEN_SPENT",
    },
    {
        "id": "stuck_uncredited",
        "onchain_deposit": 1.25,
        "spot_balance": 0.00,
        "ledger_credit": 0.00,
        "ledger_spend": 0.00,
        "held": 0.00,
        "expected": "STUCK_UNCREDITED",
    },
    {
        # Held is not landed. Counting held as received money is the
        # double-counting half of the v1 bug.
        "id": "held_not_landed",
        "onchain_deposit": 0.00,
        "spot_balance": 0.00,
        "ledger_credit": 0.00,
        "ledger_spend": 0.00,
        "held": 0.80,
        "expected": "HELD_NOT_LANDED",
    },
    {
        "id": "credited_partially_spent",
        "onchain_deposit": 4.00,
        "spot_balance": 1.50,
        "ledger_credit": 4.00,
        "ledger_spend": 2.50,
        "held": 0.00,
        "expected": "CREDITED_PARTIALLY_SPENT",
    },
    {
        "id": "no_payout",
        "onchain_deposit": 0.00,
        "spot_balance": 0.00,
        "ledger_credit": 0.00,
        "ledger_spend": 0.00,
        "held": 0.00,
        "expected": "NO_PAYOUT",
    },
    {
        "id": "amount_mismatch",
        "onchain_deposit": 1.00,
        "spot_balance": 0.90,
        "ledger_credit": 0.90,
        "ledger_spend": 0.00,
        "held": 0.00,
        "expected": "AMOUNT_MISMATCH",
    },
    {
        # One payout landed and was credited; a second, separate payout is
        # still held. The held amount must not be added to the landed one.
        "id": "landed_plus_separate_held",
        "onchain_deposit": 1.00,
        "spot_balance": 1.00,
        "ledger_credit": 1.00,
        "ledger_spend": 0.00,
        "held": 0.50,
        "expected": "LANDED_CREDITED_WITH_HELD_SEPARATE",
    },
]

SCENARIOS_BY_ID = {scenario["id"]: scenario for scenario in SCENARIOS}
