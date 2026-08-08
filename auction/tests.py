from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AuctionLot, Bid, Convention


class AuctionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="snowpaws", password="test-password")
        now = timezone.now()
        self.convention = Convention.objects.create(
            name="North Star Fur Meet", slug="north-star", starts_at=now, ends_at=now + timedelta(days=2), is_published=True,
        )
        self.lot = AuctionLot.objects.create(
            convention=self.convention, lot_number=1, title="Hand-painted badge", description="A bright badge.",
            starting_price=Decimal("20.00"), bid_increment=Decimal("5.00"), opens_at=now - timedelta(hours=1),
            closes_at=now + timedelta(hours=1), status=AuctionLot.Status.OPEN,
        )

    def test_minimum_next_bid_uses_increment(self):
        self.assertEqual(self.lot.minimum_next_bid, Decimal("25.00"))
        Bid.objects.create(lot=self.lot, bidder=self.user, amount=Decimal("25.00"))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.minimum_next_bid, Decimal("30.00"))

    def test_bid_view_requires_login(self):
        response = self.client.post(reverse("auction:place_bid", args=[self.lot.pk]), {"amount": "25.00"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/account/login/", response.url)

    def test_bid_view_rejects_below_minimum(self):
        self.client.login(username="snowpaws", password="test-password")
        response = self.client.post(reverse("auction:place_bid", args=[self.lot.pk]), {"amount": "24.99"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Bid.objects.count(), 0)
        self.assertContains(response, "Your bid must be at least", status_code=400)

    def test_bid_view_records_valid_bid(self):
        self.client.login(username="snowpaws", password="test-password")
        response = self.client.post(reverse("auction:place_bid", args=[self.lot.pk]), {"amount": "25.00"})
        self.assertRedirects(response, reverse("auction:lot_detail", args=[self.lot.pk]))
        self.assertEqual(Bid.objects.get().amount, Decimal("25.00"))

    def test_lot_validation_rejects_backwards_time(self):
        self.lot.closes_at = self.lot.opens_at
        with self.assertRaises(ValidationError):
            self.lot.full_clean()

    def test_console_requires_staff_access(self):
        response = self.client.get(reverse("auction:console_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)

    def test_staff_can_view_console_and_create_lot(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.client.login(username="snowpaws", password="test-password")
        response = self.client.get(reverse("auction:console_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Open lots")
        response = self.client.post(reverse("auction:console_lot_create"), {
            "convention": self.convention.pk,
            "title": "Hand-sewn tail bow",
            "description": "A soft bow.",
            "seller_name": "Snowpaws",
            "category": "Accessories",
            "starting_price": "10.00",
            "bid_increment": "5.00",
            "reserve_price": "",
            "opens_at": (timezone.now() - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "closes_at": (timezone.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "status": AuctionLot.Status.DRAFT,
        })
        self.assertEqual(response.status_code, 302)
        created_lot = AuctionLot.objects.get(title="Hand-sewn tail bow")
        self.assertEqual(created_lot.lot_number, 2)
        response = self.client.post(reverse("auction:console_lot_create"), {
            "convention": self.convention.pk,
            "title": "Second tail bow",
            "description": "Another soft bow.",
            "starting_price": "10.00",
            "bid_increment": "5.00",
            "opens_at": (timezone.now() - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "closes_at": (timezone.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "status": AuctionLot.Status.DRAFT,
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AuctionLot.objects.get(title="Second tail bow").lot_number, 3)

    def test_staff_close_selects_highest_bid_above_reserve(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        bidder = get_user_model().objects.create_user(username="brightfox", password="test-password")
        Bid.objects.create(lot=self.lot, bidder=bidder, amount=Decimal("30.00"))
        self.client.login(username="snowpaws", password="test-password")
        response = self.client.post(reverse("auction:console_lot_close", args=[self.lot.pk]))
        self.assertRedirects(response, reverse("auction:console_lots"))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.status, AuctionLot.Status.CLOSED)
        self.assertEqual(self.lot.winner, bidder)

    def test_staff_can_import_csv_lots_with_automatic_numbers(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.client.login(username="snowpaws", password="test-password")
        csv_data = "title,description,starting_price,opens_at,closes_at\nImported badge,A bright badge,15.00,2026-08-08 18:00,2026-08-09 18:00\nSecond badge,Another badge,20.00,2026-08-08 18:00,2026-08-09 18:00\n"
        response = self.client.post(reverse("auction:console_lot_import"), {
            "convention": self.convention.pk,
            "spreadsheet": SimpleUploadedFile("lots.csv", csv_data.encode("utf-8"), content_type="text/csv"),
        })
        self.assertRedirects(response, reverse("auction:console_lots"))
        self.assertEqual(list(AuctionLot.objects.filter(convention=self.convention).values_list("lot_number", flat=True)), [1, 2, 3])

    def test_invalid_import_is_all_or_nothing(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.client.login(username="snowpaws", password="test-password")
        csv_data = "title,description,starting_price,opens_at,closes_at\nValid badge,A bright badge,15.00,2026-08-08 18:00,2026-08-09 18:00\nBroken badge,Missing price,,2026-08-08 18:00,2026-08-09 18:00\n"
        response = self.client.post(reverse("auction:console_lot_import"), {
            "convention": self.convention.pk,
            "spreadsheet": SimpleUploadedFile("lots.csv", csv_data.encode("utf-8"), content_type="text/csv"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Row 3", status_code=200)
        self.assertEqual(AuctionLot.objects.filter(convention=self.convention).count(), 1)

    def test_bidder_can_sign_up_and_place_bid(self):
        response = self.client.post(reverse("auction:signup"), {
            "username": "brightfox",
            "email": "bright@example.com",
            "password1": "A-strong-test-password-123",
            "password2": "A-strong-test-password-123",
        })
        self.assertRedirects(response, reverse("auction:lot_list"))
        response = self.client.post(reverse("auction:place_bid", args=[self.lot.pk]), {"amount": "25.00"})
        self.assertRedirects(response, reverse("auction:lot_detail", args=[self.lot.pk]))
        self.assertEqual(Bid.objects.get().bidder.username, "brightfox")

    def test_display_feed_is_public_and_does_not_expose_bidder_identity(self):
        response = self.client.get(reverse("auction:display_feed", args=[self.convention.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["lots"][0]["bid_count"], 0)
        self.assertNotIn("bidder", response.json()["lots"][0])

    def test_display_board_only_shows_open_published_convention_lots(self):
        response = self.client.get(reverse("auction:display_board", args=[self.convention.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.lot.title)
