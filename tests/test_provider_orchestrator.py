import unittest
from unittest.mock import Mock, patch

import requests

from provider_orchestrator import (
    ADAPTERS,
    CAPABILITY_ORDER,
    ProviderCallError,
    ProviderExhaustedError,
    adapter_available,
    bounded_call,
    classify_provider_error,
    _trace_from_failure,
    configuration_audit,
    live_smoke_probes,
    new_trace,
    raise_for_provider_response,
    run_with_fallback,
    simulate_fallback_paths,
)


class ProviderOrchestratorTests(unittest.TestCase):
    def test_only_registered_adapters_and_capability_chains(self):
        self.assertEqual(set(CAPABILITY_ORDER), {"text_author", "image", "motion", "voice", "audio_assembly"})
        self.assertEqual(CAPABILITY_ORDER["voice"], ("edge_tts",))
        self.assertEqual(CAPABILITY_ORDER["text_author"], ("gemini_text", "groq_text"))
        self.assertEqual(CAPABILITY_ORDER["image"], ("cloudflare_klein", "cloudflare_schnell"))
        self.assertEqual(CAPABILITY_ORDER["motion"], ("ffmpeg_motion",))
        self.assertTrue(ADAPTERS["agnes_video"]["excluded_from_free_chain"])
        self.assertFalse(ADAPTERS["agnes_video"]["fallback_capable"])
        for chain in CAPABILITY_ORDER.values():
            for key in chain:
                self.assertIn(key, ADAPTERS)
                self.assertIn("image" if key.startswith("cloudflare") else ADAPTERS[key]["capabilities"][0], ADAPTERS[key]["capabilities"])
        self.assertFalse(ADAPTERS["gemini_image"]["fallback_capable"])
        self.assertFalse(ADAPTERS["telegram_publish"]["fallback_capable"])

    def test_error_classification(self):
        self.assertEqual(classify_provider_error(401, "invalid api key"), "invalid_credential")
        self.assertEqual(classify_provider_error(403, "forbidden"), "permission")
        self.assertEqual(classify_provider_error(403, "Daily limit for inference exceeded"), "quota_exhausted")
        self.assertEqual(classify_provider_error(402, "billing not enabled"), "quota_exhausted")
        self.assertEqual(classify_provider_error(429, "rate limit exceeded"), "rate_limited")
        self.assertEqual(classify_provider_error(429, "daily quota exhausted"), "quota_exhausted")
        self.assertEqual(classify_provider_error(503, "service unavailable"), "outage")
        self.assertEqual(classify_provider_error(422, "bad request"), "validation")
        self.assertEqual(classify_provider_error(None, "policy violation"), "policy")
        self.assertEqual(classify_provider_error(None, "", exception=requests.Timeout("timed out")), "outage")
        self.assertEqual(classify_provider_error(None, "503 Server Error: UNAVAILABLE"), "outage")
        self.assertEqual(classify_provider_error(None, "HTTP 429: Too Many Requests"), "rate_limited")

    def test_raise_for_provider_response_sanitises_bearer_token(self):
        response = Mock(status_code=403, text='{"error": "Authorization: Bearer super-secret-value"}')
        with self.assertRaises(ProviderCallError) as raised:
            raise_for_provider_response(response)
        self.assertEqual(raised.exception.category, "permission")
        self.assertNotIn("super-secret-value", str(raised.exception))
        self.assertIn("[REDACTED]", str(raised.exception))

    def test_telemetry_contains_required_fields_and_no_secrets(self):
        trace = new_trace("groq_text", live=True)
        for field in ("adapter", "provider", "model", "call_type", "free_tier_eligibility",
                      "free_tier_confirmation", "quota_state", "retry_count", "latency_ms",
                      "status", "fallback_used", "sanitised_error"):
            self.assertIn(field, trace)
        self.assertEqual(trace["call_type"], "live")

    def test_bounded_call_success_after_transient_timeout(self):
        calls = []

        def operation():
            calls.append(1)
            if len(calls) < 3:
                raise requests.Timeout("read timed out")
            return "ok"

        result, trace = bounded_call("groq_text", operation, sleep=lambda _: None, clock=lambda: len(calls))
        self.assertEqual(result, "ok")
        self.assertEqual(trace["status"], "success")
        self.assertEqual(trace["retry_count"], 2)
        self.assertEqual(trace["quota_state"], "ok")
        self.assertEqual(trace["call_type"], "mocked")

    def test_bounded_call_stops_on_quota_without_retry(self):
        calls = []

        def operation():
            calls.append(1)
            raise ProviderCallError("quota_exhausted", "HTTP 403: Daily limit for inference exceeded", 403)

        with self.assertRaises(ProviderCallError) as raised:
            bounded_call("cloudflare_klein", operation, sleep=lambda _: None)
        self.assertEqual(raised.exception.category, "quota_exhausted")
        self.assertEqual(len(calls), 1)

    def test_failure_trace_preserves_retries_latency_and_attempted_model(self):
        calls = []

        def operation():
            calls.append(1)
            raise ProviderCallError("outage", "HTTP 503: high demand", 503,
                                    model="gemini-3.8-flash")

        with self.assertRaises(ProviderCallError) as raised:
            bounded_call("gemini_text", operation, max_attempts=3, base_delay=0.0,
                         sleep=lambda _: None, clock=lambda: len(calls))
        trace = _trace_from_failure("gemini_text", raised.exception, live=True)
        self.assertEqual(len(calls), 3)
        self.assertEqual(trace["status"], "failure")
        self.assertEqual(trace["call_type"], "live")
        self.assertEqual(trace["error_category"], "outage")
        self.assertEqual(trace["retry_count"], 2)
        self.assertEqual(trace["latency_ms"], 3000.0)
        self.assertEqual(trace["model"], "gemini-3.8-flash")

    def test_bounded_call_does_not_retry_invalid_credential(self):
        calls = []

        def operation():
            calls.append(1)
            raise ProviderCallError("invalid_credential", "HTTP 401: invalid api key", 401)

        with self.assertRaises(ProviderCallError):
            bounded_call("gemini_text", operation, sleep=lambda _: None)
        self.assertEqual(len(calls), 1)

    def test_fallback_success_across_free_cloudflare_models(self):
        env = {
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "CLOUDFLARE_ACCOUNT_ID": "account",
            "CLOUDFLARE_API_TOKEN": "token",
            "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
        }
        operations = {
            "cloudflare_klein": lambda: (_ for _ in ()).throw(
                ProviderCallError("outage", "HTTP 503: upstream unavailable", 503)
            ),
            "cloudflare_schnell": lambda: "legacy-image",
        }
        result, traces = run_with_fallback(
            "image", operations, environ=env, sleep=lambda _: None, clock=lambda: 0.0
        )
        self.assertEqual(result, "legacy-image")
        self.assertEqual(len(traces), 2)
        self.assertEqual(traces[0]["status"], "failure")
        self.assertEqual(traces[1]["status"], "success")
        self.assertTrue(traces[1]["fallback_used"])
        self.assertEqual(traces[1]["model"], "@cf/black-forest-labs/flux-1-schnell")

    def test_fallback_exhaustion_on_shared_quota_is_visible(self):
        env = {
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "CLOUDFLARE_ACCOUNT_ID": "account",
            "CLOUDFLARE_API_TOKEN": "token",
        }
        operations = {
            key: (lambda: (_ for _ in ()).throw(
                ProviderCallError("quota_exhausted", "HTTP 403: Daily quota exhausted", 403)
            )) for key in ("cloudflare_klein", "cloudflare_schnell")
        }
        with self.assertRaisesRegex(ProviderExhaustedError, "No eligible free image provider"):
            run_with_fallback("image", operations, environ=env)

    def test_terminal_credential_error_stops_fallback(self):
        env = {
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "CLOUDFLARE_ACCOUNT_ID": "account",
            "CLOUDFLARE_API_TOKEN": "token",
        }
        operations = {
            "cloudflare_klein": lambda: (_ for _ in ()).throw(
                ProviderCallError("invalid_credential", "HTTP 401: invalid token", 401)
            ),
            "cloudflare_schnell": lambda: "should-not-run",
        }
        with self.assertRaisesRegex(ProviderExhaustedError, "Stopped image fallback on invalid_credential"):
            run_with_fallback("image", operations, environ=env, sleep=lambda _: None)

    def test_no_cross_capability_substitution_on_voice_exhaustion(self):
        operations = {
            "edge_tts": lambda: (_ for _ in ()).throw(
                ProviderCallError("rate_limited", "HTTP 429: too many requests", 429)
            ),
            "cloudflare_klein": lambda: "wrong-capability-image",
        }
        with self.assertRaisesRegex(ProviderExhaustedError, "No eligible free voice provider"):
            run_with_fallback("voice", operations, environ={}, sleep=lambda _: None, clock=lambda: 0.0)

    def test_configuration_audit_is_redacted_and_reports_gates(self):
        env = {
            "GEMINI_API_KEY": "secret-gemini", "GROQ_API_KEY": "secret-groq",
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "CLOUDFLARE_ACCOUNT_ID": "secret-account", "CLOUDFLARE_API_TOKEN": "secret-token",
            "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
            "AGNES_VIDEO_FREE_PRICE_CONFIRMED": "no",
        }
        audit = configuration_audit(env)
        self.assertTrue(audit["no_paid_fallback"])
        self.assertFalse(audit["publishing_connected"])
        self.assertTrue(audit["adapters"]["cloudflare_klein"]["available"])
        self.assertFalse(audit["adapters"]["agnes_video"]["available"])
        self.assertEqual(audit["adapters"]["telegram_publish"]["availability_reason"], "publishing_not_authorised")
        self.assertNotIn("secret-gemini", str(audit))
        self.assertNotIn("secret-token", str(audit))
        self.assertTrue(all(
            isinstance(flag, bool)
            for flags in audit["adapters"].values()
            for flag in flags["credential_names_present"].values()
        ))

    def test_live_smoke_probes_label_mocks_and_skipped_adapters(self, ):
        import tempfile
        from pathlib import Path

        session = Mock()
        models = Mock(status_code=200, text="{}")
        models.json.return_value = {
            "models": [{"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]}],
            "data": [{"id": "openai/gpt-oss-120b", "active": True}],
        }
        generation = Mock(status_code=200, text="{}")
        generation.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "ready"}]}}],
            "choices": [{"message": {"content": "ready"}}],
        }
        session.get.return_value = models
        session.post.return_value = generation
        env = {
            "GEMINI_API_KEY": "key", "GROQ_API_KEY": "key",
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "false",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "CLOUDFLARE_ACCOUNT_ID": "account", "CLOUDFLARE_API_TOKEN": "token",
        }
        with tempfile.TemporaryDirectory() as folder, \
             patch("provider_orchestrator._probe_edge_tts", return_value=("en-GB-RyanNeural", {})), \
             patch("provider_orchestrator._probe_ffmpeg_local", return_value=("local_ambient_sound", {})):
            report = live_smoke_probes(Path(folder), environ=env, session=session, sleep=lambda _: None)
        traces = {item["adapter"]: item for item in report["traces"]}
        self.assertEqual(traces["gemini_text"]["call_type"], "live")
        self.assertEqual(traces["gemini_text"]["status"], "success")
        self.assertEqual(traces["gemini_text"]["details"]["inference"], "real_generation")
        self.assertEqual(traces["groq_text"]["call_type"], "live")
        self.assertEqual(traces["groq_text"]["status"], "success")
        self.assertEqual(traces["edge_tts"]["call_type"], "live")
        self.assertEqual(traces["ffmpeg_audio"]["call_type"], "live")
        self.assertEqual(traces["cloudflare_klein"]["call_type"], "skipped")
        self.assertEqual(traces["agnes_video"]["call_type"], "skipped")
        self.assertEqual(traces["agnes_video"]["skipped_reason"], "excluded_unverified_free_promotion")
        self.assertEqual(traces["gemini_image"]["call_type"], "skipped")
        self.assertEqual(traces["telegram_publish"]["call_type"], "skipped")
        self.assertFalse(report["publishing_connected"])
        self.assertFalse(report["secrets_exposed"])
        self.assertEqual(report["simulated_fallback_paths"]["live_calls"], 0)
        self.assertEqual(report["simulated_fallback_paths"]["scenarios"]["text_quota_exhaustion_to_groq"]["status"], "success")
        self.assertEqual(report["simulated_fallback_paths"]["scenarios"]["all_providers_exhausted"]["status"], "exhausted")

    def test_text_probes_submit_real_inference_not_catalogue_only(self):
        from provider_orchestrator import _probe_gemini_text, _probe_groq_text
        session = Mock()
        models = Mock(status_code=200, text="{}")
        models.json.return_value = {
            "models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}],
            "data": [{"id": "openai/gpt-oss-120b", "active": True}],
        }
        generation = Mock(status_code=200, text="{}")
        generation.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "ready"}]}}],
            "choices": [{"message": {"content": "ready"}}],
        }
        session.get.return_value = models
        session.post.return_value = generation
        env = {"GEMINI_API_KEY": "key", "GROQ_API_KEY": "key"}
        gemini_model, gemini_details = _probe_gemini_text(session=session, environ=env)
        groq_model, groq_details = _probe_groq_text(session=session, environ=env)
        self.assertEqual(gemini_model, "gemini-3.8-flash")
        self.assertEqual(groq_model, "openai/gpt-oss-120b")
        self.assertEqual(gemini_details["inference"], "real_generation")
        self.assertEqual(groq_details["inference"], "real_generation")
        self.assertEqual(session.post.call_count, 2)
        self.assertIn(":generateContent", session.post.call_args_list[0].args[0])
        self.assertIn("/chat/completions", session.post.call_args_list[1].args[0])
        self.assertNotIn("ready", str(gemini_details) + str(groq_details))

    def test_empty_inference_response_is_not_reported_as_success(self):
        from provider_orchestrator import _probe_groq_text
        session = Mock()
        models = Mock(status_code=200, text="{}")
        models.json.return_value = {"data": [{"id": "openai/gpt-oss-120b", "active": True}]}
        empty = Mock(status_code=200, text="{}")
        empty.json.return_value = {"choices": [{"message": {"content": ""}}]}
        session.get.return_value = models
        session.post.return_value = empty
        with self.assertRaises(ProviderCallError) as caught:
            _probe_groq_text(session=session, environ={"GROQ_API_KEY": "key"})
        self.assertEqual(caught.exception.category, "validation")

    def test_live_fallback_chain_records_real_transient_failure_to_second_provider(self):
        import tempfile
        from pathlib import Path

        session = Mock()
        models = Mock(status_code=200, text="{}")
        models.json.return_value = {
            "models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}],
            "data": [{"id": "openai/gpt-oss-120b", "active": True}],
        }
        unavailable = Mock(status_code=503, text='{"error": {"status": "UNAVAILABLE", "message": "high demand"}}')
        ready = Mock(status_code=200, text="{}")
        ready.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "ready"}]}}],
            "choices": [{"message": {"content": "ready"}}],
        }
        session.get.return_value = models
        session.post.side_effect = (
            lambda url, *args, **kwargs: unavailable
            if "generativelanguage.googleapis.com" in url else ready
        )
        env = {"GEMINI_API_KEY": "key", "GROQ_API_KEY": "key"}
        with tempfile.TemporaryDirectory() as folder, \
             patch("provider_orchestrator._probe_edge_tts", return_value=("en-GB-RyanNeural", {})), \
             patch("provider_orchestrator._probe_ffmpeg_local", return_value=("local_ambient_sound", {})):
            report = live_smoke_probes(
                Path(folder), environ=env, session=session, include_image_generation=False,
                include_fallback_chain=True, max_attempts=3, base_delay=0.0, sleep=lambda _: None,
            )
        chain = report["live_fallback_chain"]
        self.assertEqual(chain["capability"], "text_author")
        self.assertEqual(chain["status"], "success")
        self.assertTrue(chain["fallback_used"])
        self.assertIsNone(chain["simulation_label"])
        self.assertEqual([t["adapter"] for t in chain["traces"]], ["gemini_text", "groq_text"])
        self.assertEqual(chain["traces"][0]["error_category"], "outage")
        self.assertEqual(chain["traces"][0]["retry_count"], 2)
        self.assertEqual(chain["traces"][1]["status"], "success")

    def test_telegram_review_probe_is_live_only_when_configured_and_hides_secrets(self):
        import tempfile
        from pathlib import Path
        from provider_orchestrator import _probe_telegram_review
        session = Mock()
        get_me = Mock(status_code=200, text="{}")
        get_me.json.return_value = {"ok": True, "result": {"username": "nur_private_review_bot"}}
        sent = Mock(status_code=200, text="{}")
        sent.json.return_value = {"ok": True, "result": {"message_id": 42}}
        session.get.return_value = get_me
        session.post.return_value = sent
        env = {"TELEGRAM_BOT_TOKEN": "secret-bot-token", "TELEGRAM_REVIEW_CHAT_ID": "-100123"}
        model, details = _probe_telegram_review(session=session, environ=env)
        self.assertIn("private review", model)
        self.assertTrue(details["send_verified"])
        self.assertFalse(details["receive_verified_by_operator"])
        self.assertFalse(details["publishing_connected"])
        self.assertNotIn("secret-bot-token", str(details))
        self.assertEqual(session.post.call_count, 1)

        with tempfile.TemporaryDirectory() as folder, \
             patch("provider_orchestrator._probe_edge_tts", return_value=("en-GB-RyanNeural", {})), \
             patch("provider_orchestrator._probe_ffmpeg_local", return_value=("local_ambient_sound", {})):
            skipped_report = live_smoke_probes(
                Path(folder), environ={"GEMINI_API_KEY": "", "GROQ_API_KEY": ""},
                session=session, include_image_generation=False, sleep=lambda _: None,
            )
            live_report = live_smoke_probes(
                Path(folder), environ=env,
                session=session, include_image_generation=False, sleep=lambda _: None,
            )
        skipped = next(item for item in skipped_report["traces"] if item["adapter"] == "telegram_review")
        self.assertEqual(skipped["call_type"], "skipped")
        self.assertEqual(skipped["skipped_reason"], "missing_credential:TELEGRAM_BOT_TOKEN")
        live_trace = next(item for item in live_report["traces"] if item["adapter"] == "telegram_review")
        self.assertEqual(live_trace["call_type"], "live")
        self.assertEqual(live_trace["status"], "success")
        self.assertFalse(live_report["secrets_exposed"])
        self.assertNotIn("secret-bot-token", str(live_report))

    def test_simulated_fallback_paths_are_labelled_and_preserve_failure_traces(self):
        sim = simulate_fallback_paths()
        self.assertEqual(sim["live_calls"], 0)
        self.assertEqual(sim["simulation_label"], "simulated_fallback_paths_not_live_calls")
        self.assertTrue(all(
            trace["call_type"] == "mocked"
            for scenario in sim["scenarios"].values()
            for trace in scenario["traces"]
        ))
        quota = sim["scenarios"]["text_quota_exhaustion_to_groq"]
        self.assertEqual([t["adapter"] for t in quota["traces"]], ["gemini_text", "groq_text"])
        self.assertTrue(quota["traces"][1]["fallback_used"])
        invalid = sim["scenarios"]["invalid_credential_stops_immediately"]
        self.assertEqual(invalid["status"], "exhausted")
        self.assertEqual([t["adapter"] for t in invalid["traces"]], ["gemini_text"])
        self.assertEqual(invalid["traces"][0]["call_type"], "mocked")


if __name__ == "__main__":
    unittest.main()
