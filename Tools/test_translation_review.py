import unittest

from translate_argos_offline import CODE_SOURCE, valid
from review_argos_cache import restore_token_casing, strip_added_terminal_punctuation


class TranslationReviewTests(unittest.TestCase):
    def test_markup_and_parentheses_must_be_preserved(self):
        self.assertTrue(valid("[b]Hello[/b] (friend)", "[b]Olá[/b] (amigo)"))
        self.assertFalse(valid("[b]Hello[/b] (friend)", "[b]Olá[/b] amigo"))

    def test_code_like_sources_are_not_prose(self):
        self.assertRegex("func getLines(_args:Array):", CODE_SOURCE)
        self.assertRegex("RahiModule.rahiAffection", CODE_SOURCE)
        self.assertRegex("data/saves/file.json", CODE_SOURCE)

    def test_parenthetical_label_drops_added_period(self):
        self.assertEqual(strip_added_terminal_punctuation("Agility", "Agilidade."), "Agilidade")
        self.assertEqual(strip_added_terminal_punctuation("This is a sentence.", "Isto é uma frase."), "Isto é uma frase.")

    def test_markup_case_is_restored_but_plain_square_brackets_translate(self):
        self.assertEqual(restore_token_casing("[b]Hello[/b]", "[B]Olá[/b]"), "[b]Olá[/b]")
        self.assertTrue(valid("[ Nowhere ]", "[ Em lugar nenhum ]"))


if __name__ == "__main__":
    unittest.main()
