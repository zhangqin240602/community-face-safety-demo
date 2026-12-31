import tempfile
import unittest
from pathlib import Path

import database
from recognition import mock_feature_from_seed


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        database.init_db(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_consent_resident_event_and_revoke(self):
        template = mock_feature_from_seed("test-resident")
        resident_id = database.add_resident(
            name="演示居民测试",
            building_unit="T-101",
            contact="demo@example.invalid",
            template=template,
            template_count=2,
            db_path=self.db_path,
        )
        residents = database.get_residents(active_only=True, db_path=self.db_path)
        self.assertEqual(len(residents), 1)
        self.assertEqual(residents[0]["id"], resident_id)
        self.assertEqual(len(residents[0]["template"]), len(template))
        event_id = database.insert_event(
            resident_id=resident_id,
            status="unknown",
            similarity=0.2,
            threshold=0.9,
            processing_ms=1.2,
            mode="mock",
            input_type="upload",
            face_count=1,
            quality=0.8,
            db_path=self.db_path,
        )
        self.assertEqual(database.get_events(pending_only=True, db_path=self.db_path)[0]["id"], event_id)
        self.assertEqual(database.dashboard_counts(self.db_path)["pending_reviews"], 1)
        self.assertTrue(database.review_event(event_id, "false_positive", "security", "课程测试", db_path=self.db_path))
        self.assertEqual(database.get_events(db_path=self.db_path)[0]["reviewer_status"], "false_positive")
        self.assertTrue(database.revoke_resident(resident_id, db_path=self.db_path))
        self.assertEqual(database.get_residents(active_only=True, db_path=self.db_path), [])

    def test_fairness_and_csv(self):
        database.add_fairness_case("group-a", "authorized", "authorized", 0.9, db_path=self.db_path)
        database.add_fairness_case("group-a", "unknown", "unknown", 0.1, db_path=self.db_path)
        self.assertEqual(len(database.get_fairness_cases(self.db_path)), 2)
        database.insert_audit(actor_username="admin", actor_role="admin", action="test", detail="ok", db_path=self.db_path)
        self.assertIn("actor_username", database.export_audit_csv(self.db_path))


if __name__ == "__main__":
    unittest.main()
