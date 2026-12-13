import tempfile
import unittest
from pathlib import Path

from timed_captions import (
    caption_chunks, build_srt, write_srt, build_combined_srt, write_combined_srt,
)


class TimedCaptionTests(unittest.TestCase):
    def test_chunks_use_three_to_seven_words_when_possible(self):
        chunks=caption_chunks("One two three four five six seven eight nine ten eleven twelve")
        self.assertTrue(all(3<=len(chunk.split())<=7 for chunk in chunks))
        self.assertEqual(" ".join(chunks),"One two three four five six seven eight nine ten eleven twelve")

    def test_srt_is_timed_and_contains_all_words(self):
        result=build_srt("Put your phone away and begin the task.",6.0)
        self.assertIn("00:00:00,000 -->",result)
        self.assertIn("Put your phone away",result)
        self.assertIn("begin the task.",result)

    def test_empty_narration_and_nonpositive_duration_fail(self):
        with self.assertRaisesRegex(ValueError,"empty narration"):
            build_srt("",5)
        with self.assertRaisesRegex(ValueError,"positive"):
            build_srt("One two three",0)

    def test_write_srt_creates_utf8_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=write_srt("A small action starts today.",4,Path(folder)/"captions.srt")
            self.assertTrue(path.is_file())
            self.assertIn("small action",path.read_text(encoding="utf-8"))

    def test_combined_timeline_offsets_scenes_and_end_card(self):
        result=build_combined_srt([
            ("One two three four five six.",3.0,3.6),
            ("Seven eight nine ten eleven twelve.",3.0,3.6),
        ])
        self.assertIn("00:00:03,250 -->",result)
        self.assertIn("Seven eight nine",result)

    def test_combined_writer_persists_utf8_caption_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_combined_srt(
                [
                    ("One two three four five six.", 3.0, 3.6),
                    ("Seven eight nine ten eleven twelve.", 3.0, 3.6),
                ],
                Path(folder) / "captions" / "combined.srt",
                transition_overlap=0.35,
            )
            self.assertTrue(path.is_file())
            content = path.read_text(encoding="utf-8")
            self.assertIn("00:00:03,250 -->", content)
            self.assertIn("Seven eight nine", content)

    def test_five_scene_and_end_card_tracks_share_one_timeline(self):
        tracks = [
            (f"Scene {index} narration has enough words.", 4.0, 4.6)
            for index in range(1, 5)
        ]
        tracks.append(("Nūr. Build the person you want to become.", 3.0, 4.2))
        result = build_combined_srt(tracks, transition_overlap=0.35)
        self.assertEqual(result.count(" --> "), 5)
        self.assertIn("Scene 4 narration", result)
        self.assertIn("Build the person", result)
        self.assertIn("00:00:16,000 -->", result)


if __name__=="__main__":
    unittest.main()
