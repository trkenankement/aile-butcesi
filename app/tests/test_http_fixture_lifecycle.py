"""HTTP test fixtures must drain post-response database writes before changing the test DB."""
from __future__ import annotations

import http.client
import threading
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest import mock

import test_server
import test_security
import db
import security_log


class HttpFixtureLifecycleTests(unittest.TestCase):
    def test_transaction_fixture_drains_post_response_flush(self):
        self.check_fixture(test_server.TransactionApiTests())

    def test_signed_out_fixture_drains_post_response_flush(self):
        self.check_fixture(test_security.SignedOutTests())

    def check_fixture(self, fixture):
        fixture.setUp()
        original_flush = security_log.flush
        original_database = db.database
        original_cleanup = fixture.temp_dir.cleanup
        local = threading.local()
        response_flush = threading.Event()
        allow_flush = threading.Event()
        opened = threading.Event()
        closed = threading.Event()
        release = threading.Event()
        progress = threading.Event()
        joining = threading.Event()
        finished = threading.Event()
        workers = []
        cleanup_states = []
        errors = []
        closer = None

        @contextmanager
        def hold_database():
            with original_database() as connection:
                if getattr(local, "after_response", False):
                    worker = threading.current_thread()
                    workers.append(worker)
                    join = worker.join

                    def observed_join(*args, **kwargs):
                        joining.set()
                        progress.set()
                        return join(*args, **kwargs)

                    worker.join = observed_join
                    opened.set()
                    if not release.wait(10):
                        raise AssertionError("test did not release the database")
                yield connection
            if getattr(local, "after_response", False):
                closed.set()

        def flush():
            local.calls = getattr(local, "calls", 0) + 1
            if local.calls != 2:  # send_json flushes first, guarded finally flushes after writing the response.
                return original_flush()
            local.after_response = True
            response_flush.set()
            if not allow_flush.wait(10):
                raise AssertionError("test did not release the response")
            try:
                return original_flush()
            finally:
                local.after_response = False

        def cleanup():
            cleanup_states.append(closed.is_set())
            return original_cleanup()

        def tear_down():
            try:
                fixture.tearDown()
            except Exception as error:
                errors.append(error)
            finally:
                finished.set()
                progress.set()

        fixture.temp_dir.cleanup = cleanup
        with mock.patch.object(security_log, "flush", flush), mock.patch.object(db, "database", hold_database):
            try:
                # Consume the real response before permitting its final security log DB write.
                with closing(http.client.HTTPConnection("127.0.0.1", fixture.port, timeout=10)) as request:
                    request.request("GET", "/api/session")
                    with closing(request.getresponse()) as response:
                        self.assertEqual(response.status, 200)
                        response.read()
                self.assertTrue(response_flush.wait(10), "post-response flush not reached")
                security_log.later("lockout", 1, None, ":1")
                allow_flush.set()
                self.assertTrue(opened.wait(10), "security event write did not open real database")

                closer = threading.Thread(target=tear_down, daemon=True)
                closer.start()
                self.assertTrue(progress.wait(10), "teardown neither joined the request nor completed")
                # A daemon handler is not joined by ThreadingHTTPServer.server_close().
                # On the old fixture, cleanup immediately attempts to remove an open SQLite file.
                self.assertTrue(joining.is_set(), f"request not joined before cleanup: {cleanup_states}, {errors}")
                self.assertFalse(finished.is_set())
                self.assertEqual(cleanup_states, [])
            finally:
                # Always release the instrumented handler, including on the old failing fixture.
                allow_flush.set()
                release.set()
                if closer is not None:
                    closer.join(10)
                for worker in workers:
                    worker.join(10)
                fixture.temp_dir.cleanup = original_cleanup
                if closer is None:
                    fixture.tearDown()
                if Path(fixture.temp_dir.name).exists():
                    original_cleanup()
        self.assertTrue(finished.is_set())
        self.assertFalse(closer.is_alive())
        self.assertTrue(closed.is_set())
        self.assertEqual(errors, [])
        self.assertEqual(cleanup_states, [True])
        self.assertFalse(Path(fixture.temp_dir.name).exists())


if __name__ == "__main__":
    unittest.main()
