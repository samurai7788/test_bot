import asyncio
import unittest
from services.matching import Matcher, Profile

class MatchingTests(unittest.IsolatedAsyncioTestCase):
    async def test_fifo_and_profile_lifetime(self):
        m = Matcher()
        p = Profile("Other", "25-34")
        await m.join(1, p)
        result = await m.join(2, p)
        self.assertEqual(result, ("matched", 1))
        self.assertEqual(m.waiting, {})
        self.assertEqual(await m.partner(1), 2)
        await m.record(1, 2, {"text": "hi"})
        self.assertEqual(await m.leave(1), 2)
        self.assertFalse(m.pairs)
        self.assertFalse(m.messages)

    async def test_concurrent_users_pair_once(self):
        m = Matcher()
        await asyncio.gather(*(m.join(i, Profile("Male", "18-24")) for i in range(101)))
        self.assertEqual(len(m.pairs), 100)
        self.assertEqual(len(m.waiting), 1)
        for user, partner in m.pairs.items(): self.assertEqual(m.pairs[partner], user)

    async def test_rolling_buffer(self):
        m = Matcher()
        p = Profile("Other", "45+")
        await m.join(1, p); await m.join(2, p)
        for n in range(8): await m.record(1, 2, {"n": n})
        self.assertEqual((await m.snapshot(2))[1], [{"n": n} for n in range(3, 8)])
