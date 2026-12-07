# SPDX-License-Identifier: GPL-2.0-only
"""Host-only Re:SU authorization model. No Android IPC or privileged operations."""
from dataclasses import dataclass
from enum import Enum
import re
import secrets
from threading import RLock
import time

MAX_ACTIVE = 128
MAX_UID_ACTIVE = 4
REQUEST_TTL = 60
MAX_GRANT_TTL = 300

class Scope(Enum):
    SESSION_START = "session_start"
    MODULE_ADMIN = "module_admin"

@dataclass(frozen=True)
class Subject:
    user_id: int
    uid: int
    package: str
    signer_sha256: str
    install_id: str

    def __post_init__(self):
        # The real backend must derive these from authenticated OS state.
        if (type(self.user_id) is not int or self.user_id < 0
                or type(self.uid) is not int or self.uid < 0
                or not isinstance(self.package, str)
                or len(self.package) > 255
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", self.package)
                or not isinstance(self.signer_sha256, str)
                or not re.fullmatch(r"[0-9a-f]{64}", self.signer_sha256)
                or not isinstance(self.install_id, str)
                or not re.fullmatch(r"[0-9a-f]{32}", self.install_id)):
            raise ValueError("invalid subject")

@dataclass(frozen=True)
class Ticket:
    subject: Subject
    scope: Scope
    deadline: int

class Policy:
    """In-memory one-shot ticket model, not an authenticated service.

    Owner decisions and observed identities are trusted inputs in this model.
    The future platform adapter must establish them independently of callers.
    """
    def __init__(self, clock=time.monotonic_ns):
        self._clock = clock
        self._last = -1
        self._failed = False
        self._pending = {}
        self._grants = {}
        self._lock = RLock()

    def _now(self):
        if self._failed:
            return None
        try:
            now = self._clock()
            if type(now) is not int or now < 0 or now < self._last:
                raise ValueError("untrusted monotonic clock")
        except Exception:
            self._pending.clear()
            self._grants.clear()
            self._failed = True
            return None
        self._last = now
        for table in (self._pending, self._grants):
            for key, ticket in list(table.items()):
                if now >= ticket.deadline:
                    del table[key]
        return now

    @staticmethod
    def _valid(subject, scope):
        return type(subject) is Subject and type(scope) is Scope

    @staticmethod
    def _valid_id(ticket_id):
        return isinstance(ticket_id, str) and re.fullmatch(r"[0-9a-f]{64}", ticket_id) is not None

    def request(self, subject, scope):
        with self._lock:
            now = self._now()
            if (now is None or not self._valid(subject, scope)
                    or len(self._pending) + len(self._grants) >= MAX_ACTIVE):
                return None
            # Count both pending requests and grants across package/install identities
            # sharing the same authenticated UID. Never evict another app's tickets.
            if sum(t.subject.uid == subject.uid for table in (self._pending, self._grants)
                   for t in table.values()) >= MAX_UID_ACTIVE:
                return None
            try:
                ticket_id = secrets.token_hex(32)
                if (not self._valid_id(ticket_id) or ticket_id in self._pending
                        or ticket_id in self._grants):
                    raise ValueError("invalid or repeated random ticket")
            except Exception:
                # A failed entropy source invalidates the entire model instance.
                self._pending.clear()
                self._grants.clear()
                self._failed = True
                return None
            self._pending[ticket_id] = Ticket(subject, scope, now + REQUEST_TTL * 10**9)
            return ticket_id

    def owner_decision(self, ticket_id, subject, scope, approved, ttl=30):
        """Model a decision received from a trusted owner UI, not app IPC."""
        with self._lock:
            now = self._now()
            if (now is None or not self._valid_id(ticket_id)
                    or not self._valid(subject, scope) or type(approved) is not bool):
                return False
            ticket = self._pending.get(ticket_id)
            if ticket is None or ticket.subject != subject or ticket.scope is not scope:
                return False
            # A matching decision consumes the request, including denial or invalid TTL.
            del self._pending[ticket_id]
            if not approved:
                return False
            if type(ttl) is not int or not 1 <= ttl <= MAX_GRANT_TTL:
                return False
            self._grants[ticket_id] = Ticket(subject, scope, now + ttl * 10**9)
            return True

    def consume(self, ticket_id, observed_subject, scope):
        """Single-use model decision. True is NOT a root grant or execution."""
        with self._lock:
            now = self._now()
            if (now is None or not self._valid_id(ticket_id)
                    or not self._valid(observed_subject, scope)):
                return False
            ticket = self._grants.get(ticket_id)
            if ticket is None or ticket.subject != observed_subject or ticket.scope is not scope:
                return False
            del self._grants[ticket_id]
            return True

    def revoke(self, subject):
        """Invalidate outstanding requests and grants for this exact identity."""
        with self._lock:
            self._now()
            if type(subject) is not Subject:
                return 0
            count = 0
            for table in (self._pending, self._grants):
                for key, ticket in list(table.items()):
                    if ticket.subject == subject:
                        del table[key]
                        count += 1
            return count

    def revoke_uid(self, uid):
        """Trusted lifecycle event: discard tickets for a UID across installs.

        Only the future authenticated platform adapter may expose this operation.
        Does not terminate an already started privileged session.
        """
        with self._lock:
            self._now()
            if type(uid) is not int or uid < 0:
                return 0
            count = 0
            for table in (self._pending, self._grants):
                for key, ticket in list(table.items()):
                    if ticket.subject.uid == uid:
                        del table[key]
                        count += 1
            return count

    def reset(self):
        """Discard all outstanding state; clock fault still requires new instance."""
        with self._lock:
            self._pending.clear()
            self._grants.clear()
