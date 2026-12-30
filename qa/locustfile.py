"""Single-process, loopback-only profile read test with disposable guest sessions."""
import os
import sys
import tempfile
from pathlib import Path
from locust import HttpUser, between, events, task
from locust.exception import StopUser

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import accounts

HOST = "http://127.0.0.1:8765"
tokens = []
used = set()


@events.test_start.add_listener
def seed(environment, **kwargs):
    path = Path(os.environ["DOCMIND_DB_PATH"]).resolve()
    if path.name != "load.sqlite" or Path(tempfile.gettempdir()) not in path.parents or path.exists():
        raise ValueError("Use a fresh temporary load.sqlite database")
    with accounts.database() as db:
        tokens.extend(accounts.start_session(db)["token"] for _ in range(100))


class Guest(HttpUser):
    host = HOST
    wait_time = between(0.6, 1.2)

    def on_start(self):
        if self.host != HOST or not tokens:
            raise StopUser()
        self.token = tokens.pop()
        self.client.headers["Authorization"] = "Bearer " + self.token

    @task
    def profile(self):
        with self.client.get("/auth/me", catch_response=True, timeout=6, allow_redirects=False) as res:
            if res.status_code != 200 or res.json() != {"role": "guest"}:
                res.failure("Unexpected profile")
            else:
                used.add(self.token)


@events.quitting.add_listener
def check(environment, **kwargs):
    print("Distinct successful sessions:", len(used))
    if len(used) != 100 or environment.stats.total.num_failures or environment.runner.exceptions:
        environment.process_exit_code = 1
