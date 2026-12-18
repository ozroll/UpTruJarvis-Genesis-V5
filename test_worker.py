import asyncio, os, secrets, tempfile, unittest
from uagents_core.identity import Identity
from worker import build_worker
class WorkerTests(unittest.TestCase):
    def test_four_independent_identities(self):
        coordinator=Identity.from_seed(secrets.token_hex(32),0).address
        previous=os.getcwd()
        loops=[]
        agents=[]
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                for index,role in enumerate(("nova","orbit","ledger","sage")):
                    loop=asyncio.new_event_loop()
                    loops.append(loop)
                    agents.append(build_worker(role,secrets.token_hex(32),18010+index,coordinator,18000,loop))
                self.assertEqual(len({a.address for a in agents}),4)
                self.assertTrue(all(a.protocols for a in agents))
            finally:
                os.chdir(previous)
                for loop in loops: loop.close()
    def test_reject_invalid_config(self):
        coordinator=Identity.from_seed(secrets.token_hex(32),0).address
        with self.assertRaises(ValueError):
            build_worker("nova","short",18010,coordinator,18000)
        with self.assertRaises(ValueError):
            build_worker("nova",secrets.token_hex(32),18000,coordinator,18000)
if __name__=="__main__":unittest.main(verbosity=2)
