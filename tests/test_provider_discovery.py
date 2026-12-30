import unittest
from unittest.mock import Mock, patch
import nur_generator as generator


class ProviderDiscoveryTests(unittest.TestCase):
    @patch("nur_generator.requests.get")
    def test_gemini_honours_listed_preference(self,get):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"models":[
            {"name":"models/gemini-2.5-flash","supportedGenerationMethods":["generateContent"]},
            {"name":"models/gemini-2.0-pro","supportedGenerationMethods":["generateContent"]},
            {"name":"models/embed","supportedGenerationMethods":["embedContent"]}]}
        get.return_value=r
        self.assertEqual(generator.discover_gemini_model("key","gemini-2.0-pro"),"gemini-2.0-pro")

    @patch("nur_generator.requests.get")
    def test_gemini_falls_back_to_available_flash(self,get):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"models":[
            {"name":"models/gemini-2.5-pro","supportedGenerationMethods":["generateContent"]},
            {"name":"models/gemini-2.5-flash","supportedGenerationMethods":["generateContent"]}]}
        get.return_value=r
        self.assertEqual(generator.discover_gemini_model("key","retired"),"gemini-2.5-flash")


    def test_gemini_prefers_api_recommended_new_flash(self):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"models":[
            {"name":"models/gemini-2.5-flash","supportedGenerationMethods":["generateContent"]},
            {"name":"models/gemini-3.8-flash","supportedGenerationMethods":["generateContent"]}]}
        with patch("nur_generator.requests.get",return_value=r):
            self.assertEqual(generator.discover_gemini_model("key"),"gemini-3.8-flash")

    def test_gemini_excludes_failed_model(self):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"models":[
            {"name":"models/gemini-2.5-flash","supportedGenerationMethods":["generateContent"]},
            {"name":"models/gemini-3.8-flash","supportedGenerationMethods":["generateContent"]}]}
        with patch("nur_generator.requests.get",return_value=r):
            self.assertEqual(generator.discover_gemini_model("key",excluded=["gemini-3.8-flash"]),"gemini-2.5-flash")

    @patch("nur_generator.requests.get")
    def test_groq_honours_only_available_preference(self,get):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"data":[{"id":"llama-3.3-70b-versatile"},{"id":"llama-3.1-8b-instant"}]}
        get.return_value=r
        self.assertEqual(generator.discover_groq_model("key","llama-3.1-8b-instant"),"llama-3.3-70b-versatile")
        self.assertEqual(generator.discover_groq_model("key","retired"),"llama-3.3-70b-versatile")


    def test_groq_preserves_prefixed_provider_model_id(self):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"data":[
            {"id":"openai/gpt-oss-120b","active":True}]}
        with patch("nur_generator.requests.get",return_value=r):
            self.assertEqual(
                generator.discover_groq_model("key"),
                "openai/gpt-oss-120b",
            )

    def test_gemini_retries_transport_timeout_and_transient_status(self):
        transient = Mock(status_code=503)
        success = Mock(status_code=200)
        with patch(
            "nur_generator.requests.post",
            side_effect=[generator.requests.Timeout("read timed out"), transient, success],
        ) as post, patch("nur_generator.time.sleep"):
            result = generator.post_gemini_with_retries(
                "https://example.invalid/generate",
                headers={},
                json={},
                timeout=(45, 60),
            )
        self.assertIs(result, success)
        self.assertEqual(post.call_count, 3)

    def test_gemini_stops_after_bounded_transport_retries(self):
        with patch(
            "nur_generator.requests.post",
            side_effect=generator.requests.Timeout("read timed out"),
        ) as post, patch("nur_generator.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "failed after 3 attempts"):
                generator.post_gemini_with_retries(
                    "https://example.invalid/generate",
                    headers={},
                    json={},
                    timeout=(45, 60),
                )
        self.assertEqual(post.call_count, 3)

    def test_groq_critique_retries_transient_status_and_transport(self):
        transient = Mock(status_code=503)
        success = Mock(status_code=200)
        with patch(
            "nur_generator.requests.post",
            side_effect=[generator.requests.Timeout("read timed out"), transient, success],
        ) as post, patch("nur_generator.time.sleep"):
            result = generator.post_groq_with_retries(
                "https://example.invalid/critique",
                headers={},
                json={},
                timeout=90,
            )
        self.assertIs(result, success)
        self.assertEqual(post.call_count, 3)

    def test_groq_critique_stops_after_bounded_retries(self):
        with patch(
            "nur_generator.requests.post",
            side_effect=generator.requests.ConnectionError("connection reset"),
        ) as post, patch("nur_generator.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "failed after 3 attempts"):
                generator.post_groq_with_retries(
                    "https://example.invalid/critique",
                    headers={},
                    json={},
                    timeout=90,
                )
        self.assertEqual(post.call_count, 3)

    def test_groq_rejects_small_configured_editorial_model(self):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"data":[
            {"id":"ALLaM-2-7b","active":True},
            {"id":"llama-3.3-70b-versatile","active":True}]}
        with patch("nur_generator.requests.get",return_value=r):
            self.assertEqual(generator.discover_groq_model("key","ALLaM-2-7b"),"llama-3.3-70b-versatile")

    def test_groq_fails_clearly_when_only_small_models_are_available(self):
        r=Mock(); r.raise_for_status.return_value=None
        r.json.return_value={"data":[{"id":"ALLaM-2-7b","active":True}]}
        with patch("nur_generator.requests.get",return_value=r):
            with self.assertRaisesRegex(RuntimeError,"no suitable editorial model"):
                generator.discover_groq_model("key")

    def test_missing_topic_slug_is_derived_from_story_title(self):
        plan={"video":{"title":"Take Back Your Attention"},"graphic":{}}
        self.assertEqual(generator.derive_editorial_topic_slug(plan),"take-back-your-attention")

    def test_commons_accepts_cc0_by_and_public_domain(self):
        self.assertTrue(generator._commons_license_allowed("CC0","https://creativecommons.org/publicdomain/zero/1.0/"))
        self.assertTrue(generator._commons_license_allowed("CC BY-SA 4.0","https://creativecommons.org/licenses/by-sa/4.0/"))
        self.assertTrue(generator._commons_license_allowed("Public domain","https://commons.wikimedia.org/wiki/Commons:Licensing"))

    @patch("nur_generator._search_commons", side_effect=RuntimeError("no Commons result"))
    def test_local_illustration_is_used_when_commons_fails(self, commons):
        import tempfile
        from pathlib import Path
        from PIL import Image
        generator.ASSET_ATTRIBUTIONS.clear()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "fallback.jpg"
            result = generator.generate_photo("calm room and morning light", 480, 640, target)
            self.assertTrue(result.exists())
            with Image.open(result) as image:
                self.assertEqual(image.size, (480, 640))
            self.assertEqual(generator.ASSET_ATTRIBUTIONS[-1]["media_type"], "illustration_not_photograph")


    def test_scene_caption_layouts_are_not_identical(self):
        layouts = [generator.scene_caption_layout(index) for index in range(4)]
        self.assertEqual(len({(item["left"], item["right"], item["align"]) for item in layouts}), 4)

    def test_scene_frame_renders_vertical_output(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.jpg"
            target = Path(folder) / "scene.jpg"
            Image.new("RGB", (540, 960), "#064E3B").save(source)
            generator.build_scene_frame(
                source,
                {"beat": "01 - THE HOOK", "on_screen_text": "Choose one helpful next step."},
                target,
                scene_index=1,
            )
            self.assertTrue(target.exists())
            with Image.open(target) as rendered:
                self.assertEqual(rendered.size, (1080, 1920))

    def test_commons_rejects_nc_nd_and_missing_url(self):
        self.assertFalse(generator._commons_license_allowed("CC BY-NC 4.0","https://creativecommons.org/licenses/by-nc/4.0/"))
        self.assertFalse(generator._commons_license_allowed("CC BY-ND 4.0","https://creativecommons.org/licenses/by-nd/4.0/"))
        self.assertFalse(generator._commons_license_allowed("CC BY 4.0",""))
    def test_parse_critique_rejects_invalid_score_range(self):
        from editorial_critique import parse_critique
        payload = {"approved": True, "blocking_issues": [], "suggestions": [],
                   "criteria": {"hook": 6, "message": 4, "script": 4, "visuals": 4,
                                "sound_and_captions": 4, "payoff": 4}}
        import json
        with self.assertRaisesRegex(ValueError, "hook score"):
            parse_critique(json.dumps(payload))

    def test_second_model_critique_requires_threshold(self):
        from unittest.mock import patch
        from nur_generator import run_second_model_critique
        import os
        result = {"provider":"groq","model":"critic","approved":True,
                  "blocking_issues":[],"suggestions":[],
                  "criteria":{"hook":4,"message":4,"script":4,"visuals":4,"sound_and_captions":3,"payoff":3}}
        with patch.dict(os.environ, {"GEMINI_API_KEY":"key","NUR_STRICT_AI_MEDIA":"true"}, clear=False), \
             patch("nur_generator.critique_with_gemini", return_value=result):
            with self.assertRaisesRegex(RuntimeError, "requires at least 24/30"):
                run_second_model_critique({"video":{}}, author_provider="groq")

    def test_low_critique_score_reports_provider_model_and_each_criterion(self):
        import os
        from unittest.mock import patch
        from nur_generator import run_second_model_critique, EditorialCritiqueRejected
        result = {
            "provider": "gemini",
            "model": "gemini-test-model",
            "approved": True,
            "blocking_issues": [],
            "suggestions": ["Strengthen the opening hook."],
            "criteria": {
                "hook": 2, "message": 4, "script": 4,
                "visuals": 3, "sound_and_captions": 3, "payoff": 4,
            },
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY":"key","NUR_STRICT_AI_MEDIA":"true"}, clear=False), \
             patch("nur_generator.critique_with_gemini", return_value=result):
            with self.assertRaises(EditorialCritiqueRejected) as raised:
                run_second_model_critique({"caption_video":"PRIVATE CAMPAIGN COPY"}, author_provider="groq")
        message = str(raised.exception)
        for expected in (
            "provider=gemini", "model=gemini-test-model", "score=20/30",
            "minimum_criterion=2/5", "hook=2/5", "message=4/5",
            "suggestions=[Strengthen the opening hook.]",
            "requires at least 24/30",
        ):
            self.assertIn(expected, message)
        self.assertNotIn("PRIVATE CAMPAIGN COPY", message)

    def test_critic_hard_rejection_includes_safe_issue_and_score_breakdown(self):
        import os
        from unittest.mock import patch
        from nur_generator import run_second_model_critique, EditorialCritiqueRejected
        result = {
            "provider": "gemini", "model": "gemini-test-model",
            "approved": False,
            "blocking_issues": ["Unsupported Nūr feature claim."],
            "suggestions": ["Use a verified capability only."],
            "criteria": {key: 5 for key in (
                "hook", "message", "script", "visuals", "sound_and_captions", "payoff"
            )},
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY":"key","NUR_STRICT_AI_MEDIA":"true"}, clear=False), \
             patch("nur_generator.critique_with_gemini", return_value=result):
            with self.assertRaises(EditorialCritiqueRejected) as raised:
                run_second_model_critique({"video":{}}, author_provider="groq")
        message = str(raised.exception)
        self.assertIn("critic_decision=not_approved", message)
        self.assertIn("Unsupported Nūr feature claim.", message)
        self.assertIn("score=30/30", message)

    def test_successful_critique_trace_records_exact_model(self):
        import os
        from unittest.mock import patch
        import nur_generator
        result = {
            "provider": "groq", "model": "openai/gpt-oss-120b",
            "approved": True, "blocking_issues": [], "suggestions": [],
            "criteria": {key: 5 for key in (
                "hook", "message", "script", "visuals", "sound_and_captions", "payoff"
            )},
        }
        nur_generator.PROVIDER_TRACE.clear()
        with patch.dict(os.environ, {"GROQ_API_KEY": "key"}, clear=False), \
             patch("nur_generator.critique_with_groq", return_value=result):
            outcome = nur_generator.run_second_model_critique({"video": {}}, author_provider="gemini")
        self.assertEqual(outcome["quality_score"], 30)
        critique_traces = [t for t in nur_generator.PROVIDER_TRACE if t.get("capability") == "text_critique"]
        self.assertEqual(len(critique_traces), 1)
        self.assertEqual(critique_traces[0]["model"], "openai/gpt-oss-120b")
        nur_generator.PROVIDER_TRACE.clear()

    def test_valid_critic_rejection_is_not_overridden_by_other_provider(self):
        import os
        from unittest.mock import patch
        from nur_generator import run_second_model_critique, EditorialCritiqueRejected
        rejected = {"provider":"gemini","model":"critic","approved":False,
                    "blocking_issues":["Unsupported product claim"],"suggestions":[],
                    "criteria":{"hook":5,"message":5,"script":5,"visuals":5,
                                "sound_and_captions":5,"payoff":5}}
        with patch.dict(os.environ, {"GEMINI_API_KEY":"key","GROQ_API_KEY":"key"}, clear=False), \
             patch("nur_generator.critique_with_gemini", return_value=rejected) as first, \
             patch("nur_generator.critique_with_groq") as second:
            with self.assertRaises(EditorialCritiqueRejected):
                run_second_model_critique({"video":{}}, author_provider="groq")
        first.assert_called_once()
        second.assert_not_called()


if __name__ == "__main__":
    unittest.main()
