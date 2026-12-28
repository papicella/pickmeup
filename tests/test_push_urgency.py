"""A new-order push must leave the server marked urgent, so a sleeping Android phone is woken straight away."""
import base64
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import app as appmod


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class FakeResponse:
    status_code = 201
    text = ""


def test_pushes_go_out_urgent_with_a_time_to_live(db, monkeypatch):
    sent = []
    import pywebpush

    def fake_post(url, data=None, headers=None, timeout=None, **kw):
        sent.append({k.lower(): v for k, v in (headers or {}).items()})
        return FakeResponse()

    monkeypatch.setattr(pywebpush.requests, "post", fake_post)
    key = ec.generate_private_key(ec.SECP256R1())
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    sub = {"id": 1, "endpoint": "https://fcm.googleapis.com/fcm/send/abc", "p256dh": b64(pub), "auth": b64(os.urandom(16))}
    ok, failed, _err = appmod.send_push(db, [sub], {"title": "New order", "body": "test"})
    assert (ok, failed) == (1, 0) and len(sent) == 1
    assert sent[0].get("urgency") == "high"
    assert int(sent[0].get("ttl", 0)) >= 3600
    assert "vapid" in sent[0].get("authorization", "").lower()
