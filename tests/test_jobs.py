import threading
import unittest

from spotgen.errors import SpotgenError, UsageLimitError
from spotgen.llm import CallNotice
from spotgen.server.jobs import JobManager, JobProgress


def wait(manager: JobManager, timeout=5.0):
    done = threading.Event()

    def poll():
        while manager.current().status == "running":
            done.wait(0.01)
        done.set()

    threading.Thread(target=poll, daemon=True).start()
    assert done.wait(timeout)
    return manager.current()


class Progress(unittest.TestCase):
    def test_counts_done_and_cached_but_not_failed_or_start(self):
        progress = JobProgress()
        progress.plan(3)
        for notice in (CallNotice("start", "a"), CallNotice("done", "a"), CallNotice("done", "b", cached=True),
                       CallNotice("failed", "c")):
            progress.observe(notice)
        self.assertEqual(progress.read(), ("", 2, 3))

    def test_done_never_exceeds_total(self):
        progress = JobProgress()
        progress.plan(1)
        for _ in range(3):
            progress.observe(CallNotice("done", "x"))
        self.assertEqual(progress.read()[1], 1)

    def test_concurrent_observers_do_not_lose_counts(self):
        progress = JobProgress()
        threads = [threading.Thread(target=lambda: [progress.observe(CallNotice("done", "x")) for _ in range(200)])
                   for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(progress.read()[1], 1000)


class Manager(unittest.TestCase):
    def test_second_submit_while_running_is_busy(self):
        manager = JobManager()
        release = threading.Event()
        manager.submit("analyze", lambda progress: release.wait(5) and {})
        with self.assertRaises(SpotgenError) as ctx:
            manager.submit("normalize", lambda progress: {})
        self.assertEqual(ctx.exception.issues[0].code, "JOB_BUSY")
        release.set()
        self.assertEqual(wait(manager).status, "done")

    def test_result_and_stage_are_reported(self):
        manager = JobManager()

        def work(progress):
            progress.stage("roles")
            progress.plan(2)
            progress.observe(CallNotice("done", "x"))
            return {"value": 1}

        manager.submit("analyze", work)
        snapshot = wait(manager)
        self.assertEqual((snapshot.status, snapshot.result, snapshot.stage, snapshot.done, snapshot.total),
                         ("done", {"value": 1}, "roles", 1, 2))

    def test_spotgen_error_becomes_error_status(self):
        manager = JobManager()

        def work(progress):
            raise SpotgenError.of("INPUT_SCHEMA", "плохо")

        manager.submit("analyze", work)
        snapshot = wait(manager)
        self.assertEqual(snapshot.status, "error")
        self.assertEqual(snapshot.issues[0]["code"], "INPUT_SCHEMA")

    def test_usage_limit_code_is_kept(self):
        manager = JobManager()

        def work(progress):
            raise UsageLimitError(*SpotgenError.of("LLM_USAGE_LIMIT", "лимит").issues)

        manager.submit("analyze", work)
        self.assertEqual(wait(manager).issues[0]["code"], "LLM_USAGE_LIMIT")

    def test_unexpected_exception_is_internal_error(self):
        manager = JobManager()

        def work(progress):
            raise RuntimeError("boom")

        manager.submit("analyze", work)
        snapshot = wait(manager)
        self.assertEqual(snapshot.issues[0]["code"], "INTERNAL")

    def test_new_job_allowed_after_finish(self):
        manager = JobManager()
        manager.submit("a", lambda progress: {})
        wait(manager)
        manager.submit("b", lambda progress: {})
        self.assertEqual(wait(manager).kind, "b")


if __name__ == "__main__":
    unittest.main()
