import pytest
from sqlalchemy import select
from app import flow, gates, publisher
from app.db import session
from app.models import Event, Item, ItemStatus, Spend
from app.signals import detect_rank_drops, detect_spikes
from app.integrations.meta import verify_signature
import hashlib, hmac


async def run(type_="calendar_thin", payload=None):
    async with session() as db:
        ev = Event(type=type_, payload=payload or {})
        db.add(ev); await db.flush(); eid = ev.id
    ids = await flow.process_event(eid)
    async with session() as db:
        return [await db.get(Item, i) for i in ids], await db.get(Event, eid)


def test_rule_voice_blocks_hype_fear_medical():
    assert gates.rule_voice_findings("BUY NOW LIMITED OFFER")
    assert gates.rule_voice_findings("Fix it before it's too late")
    assert gates.rule_voice_findings("Our serum cures acne")
    assert not gates.rule_voice_findings("A gentle reset for a long week.")


def test_promises_detected():
    for t in ["Only $20 today", "20% off", "100% guaranteed", "In stock now", "free facial"]:
        assert gates.find_promises(t), t
    assert not gates.find_promises("A gentle reset for a long week.")


async def test_routine_post_auto_scheduled_but_not_sent_in_dry_run(fake):
    items, ev = await run()
    assert ev.status == "done"
    assert items[0].status == ItemStatus.scheduled.value
    done = await publisher.publish_due()
    assert done == 1
    async with session() as db:
        i = await db.get(Item, items[0].id)
    assert i.status == "published" and i.external_id.startswith("dry-run:")


async def test_promise_goes_to_owner_and_is_never_published(fake):
    fake.body = "Book now and get 20% off, results guaranteed."
    items, _ = await run()
    assert items[0].status == ItemStatus.needs_ok.value
    assert await publisher.publish_due() == 0
    with pytest.raises(publisher.NotPublishable):
        await publisher.publish_item(items[0].id)


async def test_off_brand_goes_to_voice_review(fake):
    fake.body = "LAST CHANCE!!! HURRY before it's too late"
    items, _ = await run()
    assert items[0].status == ItemStatus.voice_review.value


async def test_llm_voice_score_blocks(fake):
    fake.voice_score = 40
    items, _ = await run()
    assert items[0].status == ItemStatus.voice_review.value


async def test_review_reply_always_needs_owner(fake):
    class L(type(fake)):
        async def json(self, system, user):
            if "Write a short brief" in system or "voice gate" in system:
                return await super().json(system, user)
            return {"items": [{"kind": "review_reply", "channel": "gbp", "title": "r", "body": "Sorry to hear that, please contact us."}]}
    from app import llm
    llm.set_llm(L())
    items, _ = await run("one_star_review", {"rating": 1, "review_id": "abc"})
    assert items[0].status == ItemStatus.needs_ok.value
    assert items[0].meta["review_id"] == "abc"  # target comes from the event, not the model


async def test_budget_gate_without_cap_needs_owner(fake):
    async with session() as db:
        r = await gates.evaluate(db, kind="post", text="Hello there.", cost_cents=500)
    assert r.status == ItemStatus.needs_ok  # template cap is $0


async def test_spend_recorded_on_publish(fake):
    items, _ = await run()
    await publisher.publish_due()
    async with session() as db:
        assert (await db.execute(select(Spend))).scalars().all()


def test_spike_and_rank_detection():
    base = [{"keys": ["a"], "clicks": 28, "position": 3}]
    recent = [{"keys": ["a"], "clicks": 60, "impressions": 500, "position": 8}, {"keys": ["b"], "clicks": 5}]
    assert detect_spikes(recent, base, 1.5, 20)[0]["query"] == "a"
    assert detect_rank_drops(recent, base, 3)[0]["to"] == 8


def test_meta_signature():
    body = b'{"x":1}'
    sig = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    assert verify_signature("sec", body, sig)
    assert not verify_signature("sec", body, "sha256=bad")
    assert not verify_signature("", body, sig)
