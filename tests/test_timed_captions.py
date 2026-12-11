import tempfile
import unittest
from pathlib import Path
from timed_captions import caption_chunks, build_srt, write_srt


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


if __name__=="__main__":
    unittest.main()


if __name__=="__main__":
    unittest.main()
    def test_combined_timeline_offsets_scenes_and_end_card(self):
        from timed_captions import build_combined_srt
        result=build_combined_srt([
            ("One two three four five six.",3.0,3.6),
            ("Seven eight nine ten eleven twelve.",3.0,3.6),
        ])
        self.assertIn("00:00:03,250 -->",result)
        self.assertIn("Seven eight nine",result)


