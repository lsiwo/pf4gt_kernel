# SPDX-License-Identifier: GPL-2.0-only
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch
from policy import Policy, Subject, Scope, MAX_ACTIVE, REQUEST_TTL, MAX_GRANT_TTL, MAX_UID_ACTIVE

class Tests(unittest.TestCase):
    def setUp(self):
        self.now = 10**9
        self.p = Policy(lambda: self.now)
        self.s = Subject(0, 10123, "org.reos.test", "a"*64, "b"*32)
        self.scope = Scope.SESSION_START

    def advance(self, seconds):
        self.now += seconds * 10**9

    def request(self):
        return self.p.request(self.s, self.scope)

    def grant(self, ttl=30):
        t = self.request()
        self.assertTrue(self.p.owner_decision(t, self.s, self.scope, True, ttl))
        return t

    def test_default_deny(self):
        self.assertFalse(self.p.consume("0"*64, self.s, self.scope))
        self.assertFalse(self.p.consume(self.request(), self.s, self.scope))

    def test_owner_denial(self):
        t = self.request()
        self.assertFalse(self.p.owner_decision(t, self.s, self.scope, False))
        self.assertFalse(self.p.owner_decision(t, self.s, self.scope, True))
        self.assertFalse(self.p.consume(t, self.s, self.scope))

    def test_one_shot(self):
        t = self.grant()
        self.assertTrue(self.p.consume(t, self.s, self.scope))
        self.assertFalse(self.p.consume(t, self.s, self.scope))

    def test_approval_replay(self):
        t = self.grant()
        self.assertFalse(self.p.owner_decision(t, self.s, self.scope, True))
        self.assertTrue(self.p.consume(t, self.s, self.scope))

    def test_scope_binding(self):
        t = self.request()
        self.assertFalse(self.p.owner_decision(t, self.s, Scope.MODULE_ADMIN, True))
        self.assertTrue(self.p.owner_decision(t, self.s, self.scope, True))
        self.assertFalse(self.p.consume(t, self.s, Scope.MODULE_ADMIN))

    def test_identity_binding(self):
        t = self.grant()
        for other in (replace(self.s, user_id=1), replace(self.s, uid=10124),
                      replace(self.s, package="org.other.test"),
                      replace(self.s, signer_sha256="c"*64),
                      replace(self.s, install_id="d"*32)):
            self.assertFalse(self.p.consume(t, other, self.scope))
        self.assertTrue(self.p.consume(t, self.s, self.scope))

    def test_wrong_approval_identity(self):
        t = self.request()
        self.assertFalse(self.p.owner_decision(t, replace(self.s, uid=10124), self.scope, True))
        self.assertFalse(self.p.consume(t, self.s, self.scope))

    def test_request_expiry(self):
        t = self.request()
        self.advance(REQUEST_TTL)
        self.assertFalse(self.p.owner_decision(t, self.s, self.scope, True))

    def test_grant_expiry(self):
        t = self.grant(1)
        self.advance(1)
        self.assertFalse(self.p.consume(t, self.s, self.scope))

    def test_invalid_ttl(self):
        for ttl in (0, -1, MAX_GRANT_TTL+1, True, "30"):
            t = self.request()
            self.assertFalse(self.p.owner_decision(t, self.s, self.scope, True, ttl))
            self.assertFalse(self.p.consume(t, self.s, self.scope))

    def test_revocation(self):
        a = self.grant()
        b = self.request()
        self.assertEqual(self.p.revoke(self.s), 2)
        self.assertFalse(self.p.consume(a, self.s, self.scope))
        self.assertFalse(self.p.owner_decision(b, self.s, self.scope, True))

    def test_reset_and_restart(self):
        t = self.grant()
        self.p.reset()
        self.assertFalse(self.p.consume(t, self.s, self.scope))
        self.assertFalse(Policy(lambda: self.now).consume(t, self.s, self.scope))

    def test_clock_rollback(self):
        t = self.grant()
        self.now -= 1
        self.assertFalse(self.p.consume(t, self.s, self.scope))
        self.advance(10)
        self.assertIsNone(self.request())

    def test_capacity(self):
        for i in range(MAX_ACTIVE):
            self.assertIsNotNone(self.p.request(replace(self.s, uid=20000+i), self.scope))
        self.assertIsNone(self.request())
        self.advance(REQUEST_TTL)
        self.assertIsNotNone(self.request())

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            replace(self.s, signer_sha256="invalid")
        self.assertIsNone(self.p.request(self.s, "session_start"))
        self.assertFalse(self.p.consume([], self.s, self.scope))
        self.assertFalse(self.p.owner_decision(self.request(), self.s, self.scope, 1))

    def test_atomic_consumption(self):
        t = self.grant()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.p.consume(t, self.s, self.scope), range(32)))
        self.assertEqual(sum(results), 1)

    def test_uid_capacity(self):
        for _ in range(MAX_UID_ACTIVE):
            self.assertIsNotNone(self.request())
        self.assertIsNone(self.request())
        self.assertIsNotNone(self.p.request(replace(self.s, uid=10124), self.scope))

    def test_uid_cap_spans_packages_and_grants(self):
        self.grant()
        for i in range(MAX_UID_ACTIVE-1):
            other=replace(self.s, package="org.other.p"+str(i))
            self.assertIsNotNone(self.p.request(other, Scope.MODULE_ADMIN))
        self.assertIsNone(self.p.request(replace(self.s, install_id="f"*32), self.scope))

    def test_uid_expiry_releases_capacity(self):
        for _ in range(MAX_UID_ACTIVE):
            self.grant(1)
        self.assertIsNone(self.request())
        self.advance(1)
        self.assertIsNotNone(self.request())

    def test_uid_lifecycle_revoke(self):
        grant=self.grant()
        replaced=replace(self.s, install_id="f"*32)
        pending=self.p.request(replaced, self.scope)
        other=replace(self.s, uid=10124)
        surviving=self.p.request(other, self.scope)
        self.assertEqual(self.p.revoke_uid(self.s.uid),2)
        self.assertFalse(self.p.consume(grant,self.s,self.scope))
        self.assertFalse(self.p.owner_decision(pending,replaced,self.scope,True))
        self.assertTrue(self.p.owner_decision(surviving,other,self.scope,True))

    def test_invalid_uid_revoke(self):
        grant=self.grant()
        for uid in (True,-1,None,"10123"):
            self.assertEqual(self.p.revoke_uid(uid),0)
        self.assertTrue(self.p.consume(grant,self.s,self.scope))

    def test_uid_concurrent_requests(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _: self.request(),range(32)))
        self.assertEqual(sum(r is not None for r in results),MAX_UID_ACTIVE)

    def test_entropy_failure(self):
        grant=self.grant()
        with patch("policy.secrets.token_hex",side_effect=OSError("entropy unavailable")):
            self.assertIsNone(self.request())
        self.assertFalse(self.p.consume(grant,self.s,self.scope))
        self.assertIsNone(self.request())

    def test_entropy_collision(self):
        grant=self.grant()
        with patch("policy.secrets.token_hex",return_value=grant):
            self.assertIsNone(self.request())
        self.assertFalse(self.p.consume(grant,self.s,self.scope))

    def test_entropy_bad_format(self):
        with patch("policy.secrets.token_hex",return_value="bad"):
            self.assertIsNone(self.request())
        self.p.reset()
        self.assertIsNone(self.request())

if __name__ == "__main__":
    unittest.main()
