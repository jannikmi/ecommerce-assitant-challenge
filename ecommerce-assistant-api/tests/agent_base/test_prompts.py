import unittest
from pathlib import Path
from assistant_api.agent_base.prompts import PromptTemplate
from assistant_api.agent_base.exceptions import AgentBaseError

class TestPromptTemplate(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(__file__).parent
        self.template_path = self.test_dir / "test_template.txt"
        self.template_path.write_text("Hello {{name}}!", encoding="utf-8")

    def tearDown(self):
        if self.template_path.exists():
            self.template_path.unlink()

    def test_render_success(self):
        template = PromptTemplate(self.template_path)
        result = template.render({"name": "World"})
        self.assertEqual(result, "Hello World!")

    def test_render_missing_variable(self):
        template = PromptTemplate(self.template_path)
        with self.assertRaises(AgentBaseError):
            template.render({})

    def test_file_not_found(self):
        template = PromptTemplate(Path("non_existent.txt"))
        with self.assertRaises(AgentBaseError):
            template.render({})

if __name__ == '__main__':
    unittest.main()

