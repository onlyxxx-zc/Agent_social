from app.platforms import publish_desktop


def test_publish_screen_ticket_is_private_single_use_and_bound_to_active_verification(monkeypatch):
    session = publish_desktop._Desktop("owner", "owner_note")
    monkeypatch.setattr(publish_desktop, "_desktop", session)
    assert publish_desktop.issue_ticket("owner") is None
    session.request_verification(True)
    assert publish_desktop.verification_pending("owner", "owner_note")
    assert not publish_desktop.verification_pending("owner", "owner_other")
    assert publish_desktop.issue_ticket("other") is None
    ticket = publish_desktop.issue_ticket("owner")
    assert publish_desktop.consume_ticket(ticket)
    assert not publish_desktop.consume_ticket(ticket)
    unused = publish_desktop.issue_ticket("owner")
    session.request_verification(False)
    assert not publish_desktop.consume_ticket(unused)
    assert not publish_desktop.verification_pending("owner", "owner_note")
