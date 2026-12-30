"""Tests for the AI Advisor API endpoint."""

from unittest import mock
import json

from django.core.management import call_command
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from openai import BadRequestError, OpenAIError, UnprocessableEntityError

from apps.ai_advisor import services
from apps.ai_advisor.models import AIRecommendation
from apps.destinations.models import Destination
from apps.listings.models import Listing
from apps.scoring.models import ScoreSnapshot
from apps.scoring.services import calculate_destination_score

NO_PROVIDER = {"OPENAI_API_KEY": "", "OPENAI_API_URL": "", "OPENAI_MODEL": ""}


@override_settings(**NO_PROVIDER)
class AIAdvisorAPITest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data")

    def test_generate(self):
        url = reverse("ai-advisor-generate")
        response = self.client.post(url, {"destination_id": Destination.objects.get(name__iexact="Carles").id}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)
        self.assertIn("summary", data)
        self.assertIn("strengths", data)
        self.assertIn("weaknesses", data)
        self.assertIn("recommendations", data)
        self.assertIsInstance(data["recommendations"], list)

    def test_generate_accepts_destination_name(self):
        url = reverse("ai-advisor-generate")
        response = self.client.post(url, {"destination_name": "Carles"}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)
        self.assertIn("summary", data)
        self.assertIn("recommendations", data)

    def test_generate_returns_404_for_unknown_destination_name(self):
        url = reverse("ai-advisor-generate")
        response = self.client.post(url, {"destination_name": "Unknown Place"}, content_type="application/json")
        self.assertEqual(response.status_code, 404)
        data = json.loads(response.content)
        self.assertEqual(data["detail"], "Destination not found.")

    def test_generate_accepts_destination_id_camel_case(self):
        url = reverse("ai-advisor-generate")
        response = self.client.post(
            url,
            {"destinationId": Destination.objects.get(name__iexact="Carles").id},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content)
        self.assertIn("summary", data)
        self.assertIn("recommendations", data)

    def test_recommendations_always_has_3_items(self):
        """Fallback placeholder must always return exactly 3 recommendations."""
        url = reverse("ai-advisor-generate")
        destination_id = Destination.objects.get(name__iexact="Carles").id
        for _ in range(3):
            response = self.client.post(
                url, {"destination_id": destination_id}, content_type="application/json"
            )
            self.assertEqual(response.status_code, 200)
            data = json.loads(response.content)
            recs = data.get("recommendations", [])
            self.assertEqual(len(recs), 3, "Expected exactly 3 recommendations")
            for rec in recs:
                self.assertIn(rec.get("priority"), ("high", "medium", "low"))
                self.assertIn("title", rec)
                self.assertIn("affected_category", rec)
                self.assertIn("reason", rec)
                self.assertIn("suggested_next_step", rec)


def _rec(title="Verify cafes", **overrides):
    return {
        "title": title,
        "affected_category": "Internet & Work Readiness",
        "priority": "high",
        "reason": "Few verified work spots.",
        "suggested_next_step": "Survey cafes.",
        **overrides,
    }


class AIAdvisorModelResponseTest(TestCase):
    """Behaviour when a model is configured, using a fake client."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)
        cls.destination = Destination.objects.get(name="Carles")

    def setUp(self):
        self.client_mock = mock.Mock()
        patcher = mock.patch.object(services, "_get_client", return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)

    @property
    def create(self):
        return self.client_mock.chat.completions.create

    def _reply(self, content):
        if not isinstance(content, str):
            content = json.dumps(content)
        self.create.return_value.choices = [mock.Mock(message=mock.Mock(content=content))]

    def _reply_recs(self, recs):
        self._reply({"summary": "AI summary", "strengths": ["S"], "weaknesses": ["W"], "recommendations": recs})

    def _post(self):
        response = self.client.post(
            reverse("ai-advisor-generate"),
            {"destination_id": self.destination.id},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_always_three_recommendations(self):
        for count in (1, 2, 3, 5):
            with self.subTest(count=count):
                calculate_destination_score(self.destination.id)  # new snapshot, no saved advice
                self._reply_recs([_rec(f"AI {i}") for i in range(count)])
                recs = self._post()["recommendations"]
                self.assertEqual(len(recs), 3)
                expected = [f"AI {i}" for i in range(min(count, 3))]
                self.assertEqual([r["title"] for r in recs][: len(expected)], expected)

    def test_priority_is_normalized(self):
        self._reply_recs([_rec("a", priority="HIGH"), _rec("b", priority="URGENT"), _rec("c", priority=None)])
        self.assertEqual([r["priority"] for r in self._post()["recommendations"]], ["high", "medium", "medium"])

    def test_malformed_recommendations_are_dropped(self):
        self._reply_recs(["text", {"title": "only a title"}, _rec("good")])
        recs = self._post()["recommendations"]
        self.assertEqual(recs[0]["title"], "good")
        self.assertEqual(len(recs), 3)
        self.assertTrue(all(all(r.values()) for r in recs))

    def test_advice_is_saved_and_reused(self):
        self._reply_recs([_rec(f"AI {i}") for i in range(3)])
        first = self._post()
        self.assertEqual(first["summary"], "AI summary")
        self.assertEqual(self._post(), first)
        self.assertEqual(self.create.call_count, 1)
        self.assertEqual(AIRecommendation.objects.count(), 3)

    def test_recalculating_score_requests_fresh_advice(self):
        self._reply_recs([_rec(f"AI {i}") for i in range(3)])
        self._post()
        calculate_destination_score(self.destination.id)
        self._post()
        self.assertEqual(self.create.call_count, 2)

    def test_failures_return_unsaved_placeholder(self):
        cases = {
            "not json": "sorry, no",
            "json list": "[1, 2]",
            "no recommendations": {"summary": "x", "recommendations": []},
            "wrong type": {"recommendations": 5},
        }
        for name, content in cases.items():
            with self.subTest(name), self.assertLogs(services.logger, "WARNING"):
                self._reply(content)
                self.assertEqual(len(self._post()["recommendations"]), 3)
        self.create.side_effect = OpenAIError("down")
        with self.assertLogs(services.logger, "ERROR"):
            self.assertEqual(len(self._post()["recommendations"]), 3)
        self.assertFalse(AIRecommendation.objects.exists())

    def test_unstorable_characters_are_removed(self):
        # PostgreSQL rejects NUL characters and unpaired surrogates.
        self._reply({
            "summary": "Good\x00 summary",
            "strengths": ["Beach\ud800es"],
            "recommendations": [_rec("Verify\x00 cafes"), _rec("\x00")],
        })
        data = self._post()
        self.assertEqual(data["summary"], "Good summary")
        self.assertEqual(data["strengths"], ["Beaches"])
        self.assertEqual(data["recommendations"][0]["title"], "Verify cafes")
        self.assertTrue(all(rec["title"] for rec in data["recommendations"]))
        self.assertEqual(self._post(), data)
        self.assertEqual(self.create.call_count, 1)

    def test_advice_is_returned_when_saving_fails(self):
        self._reply_recs([_rec(f"AI {i}") for i in range(3)])
        real_create = AIRecommendation.objects.create
        titles = []

        def fail_on_second(**kwargs):
            titles.append(kwargs["title"])
            if len(titles) == 2:
                raise DatabaseError("down")
            return real_create(**kwargs)

        with mock.patch.object(
            AIRecommendation.objects, "create", side_effect=fail_on_second
        ), self.assertLogs(services.logger, "ERROR"):
            self.assertEqual(self._post()["summary"], "AI summary")
        # The first row was written, so this also proves the rollback.
        self.assertEqual(len(titles), 2)
        self.assertFalse(AIRecommendation.objects.exists())

    def test_incomplete_saved_advice_is_replaced(self):
        self._reply_recs([_rec(f"Old {i}") for i in range(3)])
        self._post()
        AIRecommendation.objects.get(title="Old 1").delete()
        self._reply_recs([_rec(f"New {i}") for i in range(3)])
        first = self._post()
        self.assertEqual([r["title"] for r in first["recommendations"]], ["New 0", "New 1", "New 2"])
        self.assertEqual(self._post(), first)
        self.assertEqual(AIRecommendation.objects.count(), 3)

    def test_source_says_where_advice_came_from(self):
        self._reply_recs([])
        with self.assertLogs(services.logger, "WARNING"):
            self.assertEqual(self._post()["source"], "placeholder")
        self._reply_recs([_rec()])
        self.assertEqual(self._post()["source"], "ai")
        self.assertEqual(self._post()["source"], "ai")  # saved

    def test_padding_uses_lowest_uncovered_categories_and_names_no_places(self):
        self._reply_recs([_rec()])
        padding = self._post()["recommendations"][1:]
        self.assertEqual(
            [rec["affected_category"] for rec in padding],
            ["Long-Stay Accommodation", "Transport & Access"],
        )
        self.assertNotRegex(json.dumps(padding), "Carles|Gigantes|Iloilo")

    def test_padding_recognizes_category_with_non_breaking_hyphen(self):
        self._reply_recs([_rec(affected_category="Long\u2011Stay Accommodation")])
        categories = [rec["affected_category"] for rec in self._post()["recommendations"]]
        self.assertEqual(
            categories,
            ["Long-Stay Accommodation", "Internet & Work Readiness", "Transport & Access"],
        )

    def test_prompt_has_every_category_score(self):
        self._reply_recs([_rec()])
        self._post()
        prompt = self.create.call_args.kwargs["messages"][1]["content"]
        self.assertIn(
            "Internet & Work Readiness: 45, Long-Stay Accommodation: 70, "
            "Safety & Essential Services: 75, Transport & Access: 70, "
            "Tourism & Lifestyle Appeal: 100",
            prompt,
        )

    def test_prompt_counts_verified_listings_per_category(self):
        # Given only the total, a live model called all 19 accommodations.
        Listing.objects.create(
            destination=self.destination, name="Draft cafe", category="work_spot",
            verification_status="draft", details={"wifi_speed_mbps": 50},
        )
        self._reply_recs([_rec()])
        self._post()
        prompt = self.create.call_args.kwargs["messages"][1]["content"]
        verified = Listing.objects.filter(verification_status="lgu_verified")
        self.assertIn(f"{verified.count()} in total across all categories (", prompt)
        for category, label in Listing.Category.choices:
            self.assertIn(f"{label}: {verified.filter(category=category).count()}", prompt)
        self.assertIn(
            "Unconfirmed data (no verified listing confirms it yet): Wi-Fi speed for 1 of 3 work spots; ", prompt
        )

    def test_missing_text_is_filled_from_the_scores(self):
        self._reply({"recommendations": [_rec()]})
        data = self._post()
        self.assertIn("Internet & Work Readiness, at 45 out of 100", data["summary"])
        self.assertIn("Tourism & Lifestyle Appeal (score: 100)", data["strengths"])
        self.assertEqual(data["weaknesses"], ["Internet & Work Readiness (score: 45) — needs improvement"])

    def test_retry_shares_the_time_limit(self):
        error = UnprocessableEntityError("no", response=mock.MagicMock(status_code=422), body=None)
        self._reply_recs([_rec()])
        reply = self.create.return_value
        self.create.side_effect = [error, reply]
        with mock.patch.object(services, "time", **{"monotonic.side_effect": [100, 115]}):
            self.assertEqual(self._post()["source"], "ai")
        self.assertEqual(self.create.call_args.kwargs["timeout"], 5)

    def test_no_retry_once_time_is_up(self):
        self.create.side_effect = BadRequestError("no", response=mock.MagicMock(status_code=400), body=None)
        with mock.patch.object(services, "time", **{"monotonic.side_effect": [100, 121]}), self.assertLogs(
            services.logger, "ERROR"
        ):
            self.assertEqual(self._post()["source"], "placeholder")
        self.assertEqual(self.create.call_count, 1)

    def test_seed_command_leaves_saved_advice_alone(self):
        self._reply_recs([_rec("Same title"), _rec("Same title"), _rec("Other")])
        calculate_destination_score(self.destination.id)
        for _ in range(2):
            call_command("seed_ai_recommendations", verbosity=0)
        self.assertEqual(AIRecommendation.objects.count(), 3)

    def test_seeded_rows_are_not_treated_as_saved_advice(self):
        self._reply_recs([])
        calculate_destination_score(self.destination.id)
        with self.assertLogs(services.logger, "WARNING"):
            call_command("seed_ai_recommendations", verbosity=0)
        self.assertEqual(AIRecommendation.objects.count(), 3)
        self._reply_recs([_rec(f"AI {i}") for i in range(3)])
        self.assertEqual(self._post()["summary"], "AI summary")

    def test_advice_never_changes_the_score(self):
        self._reply({"overall_score": 99, "recommendations": [_rec()]})
        self.assertNotIn("overall_score", self._post())
        self.assertEqual(ScoreSnapshot.objects.get().overall_score, 68)

    def test_snapshot_must_belong_to_destination(self):
        other = Destination.objects.create(name="Other", province="P", municipality="M")
        snapshot = calculate_destination_score(self.destination.id)
        with self.assertRaises(ScoreSnapshot.DoesNotExist):
            services.generate_readiness_advice(other.id, snapshot.id)


class MissingDataTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", verbosity=0)

    def _missing(self):
        return services._missing_data(list(Listing.objects.filter(verification_status="lgu_verified")))

    def test_seed_data_gaps_explain_the_points_lost(self):
        self.assertEqual(self._missing(), [
            "Wi-Fi speed for 1 of 3 work spots",
            "desk, kitchen or laundry access at accommodations",  # accommodation: 70
            "laundry or grocery service",  # safety: 75
            "safety notes",
            "local transport details",  # transport: 70
            "travel time",
        ])

    def test_empty_destination_lists_every_expected_item(self):
        self.assertEqual(services._missing_data([]), [
            "verified work spots",
            "verified accommodations",
            "monthly rates",
            "accommodation Wi-Fi",
            "desk, kitchen or laundry access at accommodations",
            "clinic or hospital",
            "police or emergency contact",
            "pharmacy",
            "ATM",
            "laundry or grocery service",
            "safety notes",
            "main access route from Iloilo City",
            "port or terminal",
            "local transport details",
            "transport schedules or fares",
            "travel time",
            "island hopping or beach activity",
            "tour operator",
            "food, culture, nature or wellness activity",
            "event or community activity",
        ])

    def test_complete_data_scores_100_and_reports_nothing_missing(self):
        # Fails if an expected item no longer matches what scoring accepts.
        destination = Destination.objects.create(name="Full", province="P", municipality="M")
        complete = {
            "work_spot": [{
                "wifi_speed_mbps": 50, "zoom_friendly": True, "power_outlets": True,
                "mobile_data_available": True,
            }] * 5,
            "accommodation": [{"monthly_rate_available": True, "has_wifi": True, "has_desk": True}] * 5,
            "service": [
                {"service_type": kind, "has_safety_notes": True}
                for kind in ("clinic", "police", "pharmacy", "atm", "laundry")
            ],
            "transport": [{
                "route_from_iloilo": True, "is_port": True, "local_transport": True,
                "schedule_available": True, "travel_time_hours": 3,
            }],
            "attraction": [{
                "island_hopping": True, "has_tour_operator": True, "activity_type": "food",
                "has_community_event": True,
            }] * 5,
        }
        listings = [
            Listing.objects.create(
                destination=destination, name=category, category=category,
                verification_status="lgu_verified", details=details,
            )
            for category, rows in complete.items() for details in rows
        ]
        self.assertEqual(calculate_destination_score(destination.id).overall_score, 100)
        self.assertEqual(services._missing_data(listings), [])


class PlaceholderAdviceTest(SimpleTestCase):
    """Built-in advice may only state what the snapshot says."""

    def _advice(self, *scores, top_gaps=()):
        snapshot = ScoreSnapshot(
            overall_score=50,
            score_label="Emerging Destination",
            top_gaps=list(top_gaps),
            **dict(zip(services.CATEGORY_NAMES, scores)),
        )
        return services._placeholder_advice(Destination(name="Carles"), snapshot)

    def test_recommends_lowest_categories_with_their_scores(self):
        advice = self._advice(80, 30, 75, 40, 100, top_gaps=["Long\u2011Stay Accommodation low (30)", "Transport & Access low (40)"])
        self.assertEqual(
            [(rec["affected_category"], rec["priority"]) for rec in advice["recommendations"]],
            [
                ("Long-Stay Accommodation", "high"),
                ("Transport & Access", "high"),
                ("Safety & Essential Services", "medium"),
            ],
        )
        self.assertIn("scores 30 out of 100", advice["recommendations"][0]["reason"])

    def test_names_no_places_and_claims_no_strength_at_zero(self):
        advice = self._advice(0, 0, 0, 0, 0)
        self.assertNotRegex(json.dumps(advice["recommendations"]), "Carles|Gigantes|Iloilo")
        self.assertNotIn("excels", advice["summary"])
        self.assertEqual(advice["strengths"], ["No strong categories identified."])


class AIProviderSettingsTest(SimpleTestCase):
    @override_settings(**NO_PROVIDER)
    def test_no_provider(self):
        self.assertIsNone(services._get_client())

    @override_settings(OPENAI_API_KEY="test-key", OPENAI_API_URL="", OPENAI_MODEL="")
    def test_key_only_uses_hosted_openai(self):
        client = services._get_client()
        self.assertEqual(client.base_url.host, "api.openai.com")
        # Together these keep the page from waiting past the time limit.
        self.assertEqual((client.timeout, client.max_retries), (20, 0))
        self.assertEqual(services._get_model_name(), "gpt-4o-mini")

    @override_settings(OPENAI_API_KEY="", OPENAI_API_URL="http://ollama:11434/", OPENAI_MODEL="")
    def test_custom_server(self):
        self.assertEqual(str(services._get_client().base_url), "http://ollama:11434/v1/")
        self.assertEqual(services._get_model_name(), "llama2")

    @override_settings(OPENAI_API_KEY="k", OPENAI_API_URL="", OPENAI_MODEL="custom")
    def test_model_override(self):
        self.assertEqual(services._get_model_name(), "custom")
