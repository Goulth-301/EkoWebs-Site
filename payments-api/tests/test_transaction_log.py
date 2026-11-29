from datetime import datetime, timezone

from app.models import PaymentResponse
from app.transaction_log import GENESIS_HASH, build_log_entry, verify_chain


def make_response(code="00", auth="AB12CD", amount=499900):
    return PaymentResponse(
        transactionId="test-transaction",
        approved=code == "00",
        responseCode=code,
        message="test",
        authCode=auth,
        panMasked="411111******1111",
        amount=amount,
        currency="PLN",
        transmittedAt=datetime(2026, 11, 29, 17, 0, tzinfo=timezone.utc),
    )


def make_chain():
    first = build_log_entry("ORD-TEST0001", make_response(), stan=1, prev_hash=GENESIS_HASH)
    second = build_log_entry("ORD-TEST0002", make_response(code="51", auth=None), stan=2, prev_hash=first.entryHash)
    return [first, second]


def test_first_entry_links_to_genesis():
    first, _ = make_chain()

    assert first.prevHash == GENESIS_HASH
    assert first.stan == "000001"
    assert first.currency == "985"


def test_untouched_chain_is_valid():
    assert verify_chain(make_chain()) is True


def test_changing_an_old_entry_breaks_the_chain():
    first, second = make_chain()
    tampered = first.model_copy(update={"amount": 1})

    assert verify_chain([tampered, second]) is False


def test_deleting_an_entry_breaks_the_chain():
    _, second = make_chain()

    assert verify_chain([second]) is False


def test_log_entry_never_contains_full_card():
    first, _ = make_chain()

    assert "4111111111111111" not in first.model_dump_json()