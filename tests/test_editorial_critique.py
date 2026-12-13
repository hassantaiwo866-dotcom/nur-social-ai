import unittest

from editorial_critique import build_critique_prompt


class EditorialCritiquePayloadTests(unittest.TestCase):
    def test_critic_receives_character_and_audio_directions(self):
        plan = {
            "pillar_label": "Practical tools",
            "video": {
                "scenes": [{
                    "beat": "DEVELOPMENT",
                    "voiceover": "Pause and choose one step.",
                    "on_screen_text": "Choose one step",
                    "image_prompt": "The lead writes in a notebook.",
                    "character_id": "nur_lead_01",
                    "character_direction": "Same recurring adult male lead.",
                    "camera_direction": "Medium shot.",
                    "movement": "Slow push in.",
                    "sound_effect": "Pencil touching paper.",
                    "ambient_sound": "Quiet room tone.",
                }]
            },
        }
        prompt = build_critique_prompt(plan)
        for expected in (
            "nur_lead_01",
            "Same recurring adult male lead.",
            "Pencil touching paper.",
            "Quiet room tone.",
            "camera_direction",
            "ambient_sound",
        ):
            self.assertIn(expected, prompt)

    def test_critic_is_explicitly_told_to_check_identity_and_audio(self):
        prompt = build_critique_prompt({"video": {"scenes": []}})
        self.assertIn("contradictory named or gendered protagonist", prompt)
        self.assertIn("sound_effect and ambient_sound", prompt)


if __name__ == "__main__":
    unittest.main()
