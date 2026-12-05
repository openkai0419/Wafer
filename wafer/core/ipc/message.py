from __future__ import annotations
import uuid
from typing import Any

import msgpack

from ..logs import AppLogger


class Message:
    __slots__ = ("db", "destination", "payload", "request_id", "source", "topic")

    def __init__(self, topic: str, source: str, destination: str, db: str, payload: Any, request_id: str | None):
        self.topic = topic
        self.source = source
        self.destination = destination
        self.db = db
        self.payload = payload
        self.request_id = request_id

    @classmethod
    def build(cls, topic: str, payload: Any = None, *, src: str = "", dst: str = "ALL", db: str = "", rid: str | None = None) -> Message:
        return cls(topic, src, dst, db, payload, rid)

    def to_frames(self) -> tuple[bytes, bytes]:
        header = {"t": self.topic, "s": self.source, "d": self.destination, "db": self.db}
        if self.request_id:
            header["r"] = self.request_id
        return (msgpack.packb(header, use_bin_type=True), msgpack.packb(self.payload, use_bin_type=True))

    @classmethod
    def from_frames(cls, frames: list[bytes] | tuple[bytes, ...], *, with_payload: bool = True) -> Message | None:
        """Without the payload, the payload stays undecoded (None): a broker routes on the header alone."""
        if len(frames) < 2:
            return None
        try:
            header = msgpack.unpackb(frames[0], raw=False)
            if not cls.is_header(header):
                AppLogger.debug(f"Message.from_frames: dropped a message whose header is not a Wafer header: {header!r:.200}")
                return None
            payload = cls.decode_payload(frames[1]) if with_payload else None
        except Exception as e:
            AppLogger.debug(f"Message.from_frames failed: {e}")
            return None
        return cls(
            topic=header.get("t", ""),
            source=header.get("s", ""),
            destination=header.get("d", "ALL"),
            db=header.get("db", ""),
            payload=payload,
            request_id=header.get("r"),
        )

    @staticmethod
    def is_header(header: Any) -> bool:
        if not isinstance(header, dict):
            return False
        request_id = header.get("r")
        return all(isinstance(header.get(key, ""), str) for key in ("t", "s", "d", "db")) and (request_id is None or isinstance(request_id, str))

    @staticmethod
    def decode_payload(frame: bytes) -> Any:
        return msgpack.unpackb(frame, raw=False)

    def reply(self, payload: Any = None, *, topic: str | None = None) -> Message:
        return Message(
            topic=topic or self.topic,
            source=self.destination,
            destination=self.source,
            db=self.db,
            payload=payload,
            request_id=self.request_id,
        )

    @staticmethod
    def make_request_id(prefix: str = "") -> str:
        return f"{prefix}{uuid.uuid4().hex[:12]}"
