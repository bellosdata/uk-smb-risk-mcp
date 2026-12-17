"""Unit tests for persistent FirestoreTierStore using an in-memory Firestore double."""

from typing import Any

from uk_smb_risk_mcp.tiers import FirestoreTierStore


class _FakeSnapshot:
    def __init__(self, doc_id: str, data: dict[str, Any] | None) -> None:
        self.id = doc_id
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self) -> dict[str, Any] | None:
        return dict(self._data) if self._data is not None else None


class _FakeDocRef:
    def __init__(self, bucket: dict[str, dict[str, Any]], doc_id: str) -> None:
        self._bucket = bucket
        self._id = doc_id

    def get(self) -> _FakeSnapshot:
        return _FakeSnapshot(self._id, self._bucket.get(self._id))

    def set(self, data: dict[str, Any], merge: bool = False) -> None:
        if not merge or self._id not in self._bucket:
            self._bucket[self._id] = dict(data)
            return
        target = self._bucket[self._id]
        for k, v in data.items():
            if isinstance(v, int) and isinstance(target.get(k), int) and k not in {"expires_at"}:
                target[k] = target[k] + v
            else:
                target[k] = v

    def update(self, data: dict[str, Any]) -> None:
        self._bucket[self._id].update(data)

    def delete(self) -> None:
        self._bucket.pop(self._id, None)


class _FakeQuery:
    def __init__(self, docs: list[_FakeSnapshot]) -> None:
        self._docs = docs

    def limit(self, n: int) -> "_FakeQuery":
        return _FakeQuery(self._docs[:n])

    def stream(self):
        return iter(self._docs)


class _FakeCollection:
    def __init__(self, bucket: dict[str, dict[str, Any]]) -> None:
        self._bucket = bucket
        self._seq = 0

    def document(self, doc_id: str) -> _FakeDocRef:
        return _FakeDocRef(self._bucket, doc_id)

    def add(self, data: dict[str, Any]) -> tuple[None, _FakeDocRef]:
        self._seq += 1
        doc_id = f"auto_{self._seq}"
        self._bucket[doc_id] = dict(data)
        return None, _FakeDocRef(self._bucket, doc_id)

    def where(self, field: str, op: str, value: Any) -> _FakeQuery:
        assert op == "=="
        matched = [
            _FakeSnapshot(k, v)
            for k, v in self._bucket.items()
            if v.get(field) == value
        ]
        return _FakeQuery(matched)


class _FakeFirestoreClient:
    def __init__(self) -> None:
        self._collections: dict[str, dict[str, dict[str, Any]]] = {}

    def collection(self, name: str) -> _FakeCollection:
        bucket = self._collections.setdefault(name, {})
        return _FakeCollection(bucket)


def test_firestore_store_full_lifecycle():
    fake_db = _FakeFirestoreClient()
    store = FirestoreTierStore(client=fake_db)

    # 1. Pre-OAuth checkout upsert -> Pro tier
    uid = store.upsert_user_tier(
        email="founder@ukbuilder.co.uk",
        tier="pro",
        provider="stripe",
        event_type="checkout.session.completed",
        external_id="evt_99",
    )
    resolved_uid, tier = store.get_or_create_user_by_email("founder@ukbuilder.co.uk")
    assert resolved_uid == uid
    assert tier == "pro"

    # 2. OAuth code exchange + bearer resolution reflects Pro tier
    code = store.create_oauth_code(user_id=uid, redirect_uri="https://claude.ai/cb")
    exchanged = store.exchange_oauth_code(code=code, redirect_uri="https://claude.ai/cb")
    assert exchanged is not None
    token, _ = exchanged
    caller = store.resolve_bearer_token(token)
    assert caller is not None and caller.tier == "pro" and caller.user_id == uid

    # 3. Monthly usage counter & social install analytics rollups
    store.record_usage(user_id=uid, tool_name="vet_uk_company", tier="pro", outcome="allowed")
    store.record_usage(user_id=uid, tool_name="vet_uk_company", tier="pro", outcome="allowed")
    assert store.count_monthly_allowed_calls(uid, "vet_uk_company") == 2

    store.record_skill_install(skill_name="uk-supplier-kyb-check", source_ref="tiktok", ai_client="claude")
    summary = store.get_analytics_summary()
    assert summary["storage_backend"] == "firestore"
    assert summary["total_skill_installs"] == 1
    assert summary["installs_by_social_source"] == {"tiktok": 1}
    assert summary["billing_events_by_provider"] == {"stripe": 1}
