import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from media_quality import enhance_photo, render_scene_frame, render_editorial_poster


class MediaQualityTests(unittest.TestCase):
    def test_photo_finishing_preserves_dimensions_and_jpeg(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.jpg"
            Image.new("RGB", (640, 480), (90, 110, 100)).save(path)
            result = enhance_photo(path)
            with Image.open(result) as image:
                self.assertEqual(image.size, (640, 480))
                self.assertEqual(image.format, "JPEG")

    def test_scene_frame_is_vertical_and_uses_consistent_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.jpg"
            target = Path(folder) / "frame.jpg"
            Image.new("RGB", (720, 1280), (50, 90, 70)).save(source)
            render_scene_frame(
                source,
                {"beat": "THE RESPONSE", "on_screen_text": "Choose one useful next step."},
                target,
                scene_index=3,
            )
            with Image.open(target) as image:
                self.assertEqual(image.size, (1080, 1920))
                self.assertEqual(image.format, "JPEG")

    def test_scene_overlay_uses_primary_emerald_brand_rule(self):
        from media_quality import render_scene_overlay
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "overlay.png"
            render_scene_overlay({"beat": "HOOK", "on_screen_text": "Pause before reacting."}, target)
            with Image.open(target) as image:
                self.assertEqual(image.getpixel((500, 151))[:3], (11, 93, 59))

    def test_scene_frame_rejects_overlong_caption(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.jpg"
            target = Path(folder) / "frame.jpg"
            Image.new("RGB", (720, 1280), (50, 90, 70)).save(source)
            with self.assertRaisesRegex(ValueError, "three lines"):
                render_scene_frame(
                    source,
                    {"beat": "HOOK", "on_screen_text": " ".join(["unusuallylongword"] * 30)},
                    target,
                )

    def test_editorial_poster_is_photo_led_4_by_5(self):
        with tempfile.TemporaryDirectory() as folder:
            photo = Path(folder) / "photo.jpg"
            target = Path(folder) / "poster.png"
            Image.new("RGB", (1000, 700), (75, 105, 85)).save(photo)
            plan = {
                "pillar_label": "INTENTIONAL LIVING",
                "graphic": {
                    "headline": "Make room for a better choice",
                    "subtext": "Pause, notice what you need, and take one useful step.",
                },
            }
            render_editorial_poster(plan, target, photo)
            with Image.open(target) as image:
                self.assertEqual(image.size, (1080, 1350))
                self.assertEqual(image.format, "PNG")

    @patch("media_quality._duration", side_effect=[4.0, 5.0, 6.0])
    @patch("media_quality.subprocess.run")
    def test_video_assembly_uses_video_and_audio_crossfades(self, run, duration):
        from media_quality import join_video_segments
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name in ("one.mp4", "two.mp4", "three.mp4"):
                path = Path(folder) / name
                path.write_bytes(b"placeholder")
                paths.append(path)
            output = Path(folder) / "joined.mp4"
            join_video_segments(paths, output, transitions=["wipeleft", "smoothright"])
        command = run.call_args.args[0]
        filter_graph = command[command.index("-filter_complex") + 1]
        self.assertEqual(filter_graph.count("xfade="), 2)
        self.assertIn("transition=wipeleft", filter_graph)
        self.assertIn("transition=smoothright", filter_graph)
        self.assertIn("concat=n=3:v=0:a=1", filter_graph)
        self.assertIn("loudnorm=I=-16:TP=-1.5:LRA=11", filter_graph)
        self.assertIn("offset=3.650", filter_graph)
        self.assertIn("[0:a]atrim=duration=3.650", filter_graph)
        self.assertIn("[1:a]atrim=duration=4.650", filter_graph)
        self.assertIn("[2:a]atrim=duration=6.000", filter_graph)
        self.assertEqual(filter_graph.count("xfade="), 2)

    def test_motion_accent_filter_uses_emerald_and_alternates(self):
        from nur_generator import motion_accent_filter
        a = motion_accent_filter(0, "cinematic_documentary")
        b = motion_accent_filter(1, "tactile_editorial_collage")
        self.assertIn("0B5D3B", a)
        self.assertIn("y=151", a)
        self.assertIn("y=1435", b)
        self.assertIn("min(t/", a)
        self.assertIn("min(t/", b)
        self.assertNotEqual(a, b)

    def test_voice_audio_filter_has_polish_and_fades(self):
        from media_quality import voice_audio_filter
        filters = voice_audio_filter(5.0)
        self.assertIn("highpass=f=75", filters)
        self.assertIn("acompressor=", filters)
        self.assertIn("loudnorm=I=-16", filters)
        self.assertIn("afade=t=in", filters)
        self.assertIn("afade=t=out:st=4.840", filters)

    @patch("media_quality.subprocess.run")
    def test_stock_clip_vertical_reframe_preserves_full_shot(self, run):
        from media_quality import render_scene_overlay
        from pathlib import Path
        from PIL import Image
        import tempfile
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            overlay = Path(folder) / "overlay.png"
            render_scene_overlay(
                {"beat": "THE PAUSE", "on_screen_text": "Notice the moment."},
                overlay,
            )
            with Image.open(overlay) as image:
                self.assertEqual(image.size, (1080, 1920))
                self.assertEqual(image.mode, "RGBA")
            generator_path = Path(folder) / "clip.mp4"
            audio = Path(folder) / "voice.mp3"
            output = Path(folder) / "output.mp4"
            generator_path.write_bytes(b"clip")
            audio.write_bytes(b"audio")
            import nur_generator
            nur_generator.make_video_segment_from_clip(
                generator_path, overlay, audio, output, 4.0
            )
        command = run.call_args.args[0]
        graph = command[command.index("-filter_complex") + 1]
        self.assertIn("boxblur", graph)
        self.assertIn("force_original_aspect_ratio=decrease", graph)
        self.assertIn("overlay=(W-w)/2:(H-h)/2", graph)


    def test_collage_style_adds_tactile_paper_caption(self):
        from media_quality import render_scene_frame, render_scene_overlay
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.jpg"
            frame = Path(folder) / "collage.jpg"
            overlay = Path(folder) / "collage.png"
            Image.new("RGB", (720, 1280), (80, 100, 90)).save(source)
            scene = {"beat": "RE-HOOK", "on_screen_text": "A different response is possible."}
            render_scene_frame(source, scene, frame, 2, "tactile_editorial_collage")
            render_scene_overlay(scene, overlay, 2, "hybrid_documentary_collage")
            with Image.open(frame) as image:
                self.assertEqual(image.size, (1080, 1920))
            with Image.open(overlay) as image:
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.size, (1080, 1920))

    @patch("media_quality.subprocess.run")
    def test_burn_subtitle_track_uses_libass_and_preserves_audio(self, run):
        from media_quality import burn_subtitle_track
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            video=Path(folder)/"source.mp4"
            srt=Path(folder)/"captions.srt"
            output=Path(folder)/"captioned.mp4"
            video.write_bytes(b"source")
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nOne small step\n",encoding="utf-8")
            def create_output(*args,**kwargs):
                output.write_bytes(b"x"*60000)
                return run.return_value
            run.side_effect=create_output
            result=burn_subtitle_track(video,srt,output)
            self.assertEqual(result,output)
        command=run.call_args.args[0]
        self.assertIn("-c:a",command)
        self.assertIn("copy",command)
        self.assertTrue(any("subtitles=" in item for item in command))



if __name__ == "__main__":
    unittest.main()


class MotionAccentCompatibilityTests(unittest.TestCase):
    def test_accent_uses_static_ffmpeg_coordinates(self):
        from nur_generator import motion_accent_filter
        for index in range(4):
            value = motion_accent_filter(index)
            self.assertIn("drawbox=x=", value)
            self.assertNotIn("eval=", value)
            self.assertNotIn("t*560", value)
            self.assertNotIn("W-190", value)
            self.assertIn("color=0B5D3B@1", value)


    def test_still_scene_motion_uses_scene_direction(self):
        import nur_generator
        from unittest.mock import patch
        with patch.object(nur_generator, "run_command") as run:
            nur_generator.make_video_segment("frame.jpg", "voice.mp3", "out.mp4", 4.0, scene_index=0, movement="gentle pan right")
        video_filter = run.call_args.args[0][run.call_args.args[0].index("-vf") + 1]
        self.assertIn("(0.18+(0.68-0.18)*on/", video_filter)
        with patch.object(nur_generator, "run_command") as run:
            nur_generator.make_video_segment("frame.jpg", "voice.mp3", "out.mp4", 4.0, scene_index=0, movement="subtle tilt down")
        video_filter = run.call_args.args[0][run.call_args.args[0].index("-vf") + 1]
        self.assertIn("y='(ih-ih/zoom)*(0.3+(0.62-0.3)*on/", video_filter)



class TransitionSafetyTests(unittest.TestCase):
    @patch("media_quality._duration", side_effect=[4.0, 4.0])
    @patch("media_quality.subprocess.run")
    def test_unknown_transition_falls_back_to_fade(self, run, duration):
        from media_quality import join_video_segments
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name in ("one.mp4", "two.mp4"):
                path = Path(folder) / name
                path.write_bytes(b"clip")
                paths.append(path)
            join_video_segments(paths, Path(folder) / "out.mp4", transitions=["not-a-transition"])
        graph = run.call_args.args[0][run.call_args.args[0].index("-filter_complex") + 1]
        self.assertIn("transition=fade", graph)
        self.assertNotIn("transition=not-a-transition", graph)

    @patch("media_quality._duration", side_effect=[4.0, 4.0])
    @patch("media_quality.subprocess.run")
    def test_soft_cut_alias_is_normalized_to_fade(self, run, duration):
        from media_quality import join_video_segments
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name in ("one.mp4", "two.mp4"):
                path = Path(folder) / name
                path.write_bytes(b"clip")
                paths.append(path)
            join_video_segments(paths, Path(folder) / "out.mp4", transitions=["soft_cut"])
        graph = run.call_args.args[0][run.call_args.args[0].index("-filter_complex") + 1]
        self.assertIn("transition=fade", graph)

    @patch("media_quality._duration", side_effect=[0.2, 4.0])
    @patch("media_quality.subprocess.run")
    def test_short_segment_is_rejected_before_ffmpeg(self, run, duration):
        from media_quality import join_video_segments
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name in ("one.mp4", "two.mp4"):
                path = Path(folder) / name
                path.write_bytes(b"clip")
                paths.append(path)
            with self.assertRaisesRegex(ValueError, "too short"):
                join_video_segments(paths, Path(folder) / "out.mp4", transition=0.35)
        run.assert_not_called()



class VoiceAudioDurationSafetyTests(unittest.TestCase):
    def test_negative_duration_is_clamped_to_minimum(self):
        from media_quality import voice_audio_filter
        filters = voice_audio_filter(-3.0)
        self.assertIn("afade=t=out:st=0.090:d=0.15", filters)

    def test_non_finite_duration_is_rejected(self):
        from media_quality import voice_audio_filter
        for duration in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(duration=duration):
                with self.assertRaisesRegex(ValueError, "finite"):
                    voice_audio_filter(duration)



class AnimatedBrandAccentTests(unittest.TestCase):
    def test_accent_expression_moves_in_opposite_directions_by_scene(self):
        from nur_generator import motion_accent_filter
        even = motion_accent_filter(0, duration=4)
        odd = motion_accent_filter(1, duration=4)
        self.assertIn("min(t/4.000,1)", even)
        self.assertIn("80+180*min(t/4.000,1)", even)
        self.assertIn("800-180*min(t/4.000,1)", odd)
        self.assertIn("color=0B5D3B@1", even)

    def test_accent_duration_is_bounded_and_invalid_values_are_safe(self):
        from nur_generator import motion_accent_filter
        short = motion_accent_filter(0, duration=0.01)
        long = motion_accent_filter(0, duration=100)
        invalid = motion_accent_filter(0, duration=float("nan"))
        self.assertIn("min(t/0.250,1)", short)
        self.assertIn("min(t/4.000,1)", long)
        self.assertIn("min(t/4.000,1)", invalid)


class VideoAudioTimelineTests(unittest.TestCase):
    @patch("media_quality._duration", side_effect=[4.0, 5.0, 6.0, 7.0, 3.0])
    @patch("media_quality.subprocess.run")
    def test_four_scene_joins_use_exactly_four_transitions(self, run, duration):
        from media_quality import join_video_segments, VIDEO_TRANSITION_DURATION
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for index in range(5):
                path = Path(folder) / f"segment_{index}.mp4"
                path.write_bytes(b"placeholder")
                paths.append(path)
            join_video_segments(
                paths,
                Path(folder) / "joined.mp4",
                transition=VIDEO_TRANSITION_DURATION,
                transitions=["fade", "wipeleft", "fade", "smoothright"],
            )
        graph = run.call_args.args[0][run.call_args.args[0].index("-filter_complex") + 1]
        self.assertEqual(graph.count("xfade="), 4)
        self.assertEqual(graph.count("atrim=duration="), 5)
        self.assertIn("[4:a]atrim=duration=3.000", graph)
        self.assertNotIn("[4:a]atrim=duration=2.650", graph)

    @patch("media_quality._duration", side_effect=[4.0, 5.0])
    @patch("media_quality.subprocess.run")
    def test_transition_trim_does_not_truncate_narration_segments(self, run, duration):
        from media_quality import join_video_segments
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name in ("first.mp4", "last.mp4"):
                path = Path(folder) / name
                path.write_bytes(b"placeholder")
                paths.append(path)
            join_video_segments(paths, Path(folder) / "joined.mp4")
        graph = run.call_args.args[0][run.call_args.args[0].index("-filter_complex") + 1]
        self.assertIn("[0:a]atrim=duration=3.650", graph)
        self.assertIn("[1:a]atrim=duration=5.000", graph)
