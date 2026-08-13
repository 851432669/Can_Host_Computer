from __future__ import annotations

from app.ticket import TICKET_SIZE, TicketFields, build_ticket, verify_ticket


def test_ticket_roundtrip_and_tamper_detection() -> None:
    key = bytes(range(32))
    ticket = build_ticket(TicketFields(
        job_uuid="12345678-1234-5678-1234-567812345678",
        device_uid="00112233445566778899aabb",
        firmware_sha256="ab" * 32,
        image_size=6800,
        firmware_version_code=1002003,
        target_slot="B",
        nonce=bytes(range(16)),
        issued_at=1700000000,
        expires_at=1700001800,
        upgrade_counter=7,
    ), key)
    assert len(ticket) == TICKET_SIZE == 144
    assert verify_ticket(ticket, key)
    changed = bytearray(ticket)
    changed[40] ^= 1
    assert not verify_ticket(bytes(changed), key)

