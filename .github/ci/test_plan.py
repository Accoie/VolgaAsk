from unittest import TestCase

from plan import select_checks


class CheckSelectionTests(TestCase):
    def test_workflow_changes_run_every_check(self):
        full = select_checks(None)
        self.assertTrue(all(full.values()))
        self.assertEqual(full, select_checks([".github/workflows/ci.yml"]))

    def test_documentation_only_skips_builds(self):
        self.assertFalse(any(select_checks(["src/Backend/README.md"]).values()))

    def test_backend_dockerfile_checks_backend_and_compose(self):
        checks = select_checks(["src/Backend/Dockerfile"])
        self.assertTrue(checks["backend"] and checks["docker"])
        self.assertFalse(checks["frontend"] or checks["core"])

    def test_shared_library_runs_its_tests_and_consumers(self):
        checks = select_checks(["src/Core/Shared/Messaging/rabbitmq.py"])
        modules = {job["module"] for job in checks["core"]}
        self.assertEqual(modules, {"Shared/Messaging", "DocumentIndexer", "DocumentReview"})

    def test_all_modules_with_tests_are_in_the_matrix(self):
        from pathlib import Path

        root = Path("src/Core")
        expected = {path.parent.relative_to(root).as_posix()
                    for pattern in ("*/tests", "Shared/*/tests") for path in root.glob(pattern)}
        self.assertEqual(expected, {job["module"] for job in select_checks(None)["core"]})
