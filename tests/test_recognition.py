import unittest

import recognition


MOCK_STATUS = recognition.ModelStatus(False, "mock", "test mock", "", "")


class RecognitionTests(unittest.TestCase):
    def test_mock_mode_is_explicit(self):
        result = recognition.process_image_bytes(b"MOCK_DEMO:resident-a", MOCK_STATUS)
        self.assertEqual(result["mode"], "mock")
        self.assertEqual(len(result["faces"]), 1)
        self.assertGreater(result["faces"][0]["quality"], 0)

    def test_same_mock_seed_authorizes_and_other_seed_stays_unknown(self):
        residents = [{"id": 1, "name": "演示居民A", "consent_status": "active", "template": recognition.mock_feature_from_seed("resident-a")}]
        same = recognition.process_image_bytes(b"MOCK_DEMO:resident-a", MOCK_STATUS)["faces"][0]
        result = recognition.classify_face(same, residents, "mock", recognition.MOCK_COSINE_THRESHOLD)
        self.assertEqual(result["status"], "authorized")
        other = recognition.process_image_bytes(b"MOCK_DEMO:visitor-x", MOCK_STATUS)["faces"][0]
        result = recognition.classify_face(other, residents, "mock", recognition.MOCK_COSINE_THRESHOLD)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["resident"])

    def test_low_score_never_returns_a_resident_name(self):
        residents = [{"id": 1, "name": "演示居民A", "consent_status": "active", "template": recognition.mock_feature_from_seed("resident-a")}]
        result = recognition.find_best_match(recognition.mock_feature_from_seed("visitor-x"), residents, "mock", 0.99)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["resident"])

    def test_mock_payload_works_even_when_real_models_are_available(self):
        residents = [{"id": 1, "name": "演示居民A", "consent_status": "active", "template": recognition.mock_feature_from_seed("resident-a")}]
        batch = recognition.process_mock_demo_payload(recognition.create_mock_demo_payload("resident-a"))
        result = recognition.classify_face(batch["faces"][0], residents, "mock", recognition.MOCK_COSINE_THRESHOLD)
        self.assertEqual(batch["mode"], "mock")
        self.assertEqual(result["status"], "authorized")
        self.assertEqual(result["resident"]["name"], "演示居民A")


if __name__ == "__main__":
    unittest.main()
