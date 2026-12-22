import tempfile
import unittest
from pathlib import Path

from extract_translation_strings import collect_gd_strings, collect_scene_strings


class ExtractionTests(unittest.TestCase):
    def collect(self, source, scene=False):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ("sample.tscn" if scene else "sample.gd")
            path.write_text(source, encoding="utf-8")
            return (collect_scene_strings if scene else collect_gd_strings)(path)

    def test_argument_indices_and_code_literals(self):
        found = self.collect('''
addButtonAt(3, "Visible label", "Helpful tooltip", "private_state")
addAction("private_action", 0.5, "Action label", "Action description")
# saynn("Comment text")
var generated = 'saynn("Generated code")'
''')
        self.assertEqual(found, {"Visible label", "Helpful tooltip", "Action label", "Action description"})

    def test_getters_fields_and_node_assignments(self):
        found = self.collect('''
$Label.text = "Node label"
var description:String = "Item description"
var data = {
    "title": "Dictionary title",
    name = "Dictionary name",
}
func getVisibleName():
    return "Sprint"
func getID():
    return "private_id"
''')
        self.assertEqual(found, {"Node label", "Item description", "Dictionary title", "Dictionary name", "Sprint"})

    def test_multiline_and_resource_ids(self):
        self.assertEqual(self.collect('roomDescription = "First line\\nSecond line"\nroomID = "private_id"', True),
                         {"First line\nSecond line"})
        self.assertEqual(self.collect('roomDescription = "First line\nSecond line"', True),
                         {"First line\nSecond line"})

    def test_prose_literals_in_multiline_random_choice_arrays(self):
        found = self.collect('''
func getText():
    var choices:Array = [
        "{dom.You} {dom.youVerb('pound')} {sub.your} tailhole.",
        "Her pussy clenches and twitches!",
        "private_state",
    ]
    return RNG.grab(choices)
''')
        self.assertIn("{dom.You} {dom.youVerb('pound')} {sub.your} tailhole.", found)
        self.assertIn("Her pussy clenches and twitches!", found)
        self.assertNotIn("private_state", found)

    def test_text_array_selected_later_is_extracted_without_unrelated_code(self):
        found = self.collect('''
func getText():
    var choices:Array = [
        "{dom.You} {dom.youVerb('punch', 'punches')} {sub.yourHis} jaw.",
        "private_action_id",
    ]
    return RNG.pick(choices)
''')
        self.assertIn(
            "{dom.You} {dom.youVerb('punch', 'punches')} {sub.yourHis} jaw.",
            found,
        )
        self.assertNotIn("private_action_id", found)


if __name__ == "__main__":
    unittest.main()
