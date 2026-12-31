import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProjectStructureTests(unittest.TestCase):
    def test_required_files_exist(self):
        for relative in [
            "app.py",
            "database.py",
            "recognition.py",
            "auth.py",
            "download_models.py",
            "seed_demo_data.py",
            "models/README.md",
            "requirements.txt",
            ".env.example",
        ]:
            self.assertTrue((ROOT / relative).exists(), relative)

    def test_app_is_valid_python_and_mentions_streamlit(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        ast.parse(source)
        self.assertIn("streamlit", source)
        self.assertIn("当前为模拟模式", source)
        self.assertIn("知情同意", source)

    def test_required_ui_contracts_are_present(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        for marker in [
            "st.file_uploader",
            "st.camera_input",
            "review_event",
            "cleanup_expired_data",
            "st.download_button",
            "FAR",
            "FRR",
            "匿名替代方案",
        ]:
            self.assertIn(marker, source)


if __name__ == "__main__":
    unittest.main()
