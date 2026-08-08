from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Convention(models.Model):
    name = models.CharField(max_length=160)
    slug = models.SlugField(unique=True)
    city = models.CharField(max_length=120, blank=True)
    timezone = models.CharField(max_length=64, default="UTC")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["-starts_at"]

    def __str__(self):
        return self.name


class AuctionLot(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open for bids"
        CLOSED = "closed", "Closed"
        SETTLED = "settled", "Settled"
        WITHDRAWN = "withdrawn", "Withdrawn"

    convention = models.ForeignKey(Convention, on_delete=models.CASCADE, related_name="lots")
    lot_number = models.PositiveIntegerField()
    title = models.CharField(max_length=180)
    description = models.TextField()
    seller_name = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=80, blank=True)
    image_url = models.URLField(blank=True)
    starting_price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    bid_increment = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("5.00"))
    reserve_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    opens_at = models.DateTimeField()
    closes_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    winner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="won_lots")
    winning_bid = models.ForeignKey("Bid", null=True, blank=True, on_delete=models.SET_NULL, related_name="winning_lots")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["lot_number"]
        constraints = [
            models.UniqueConstraint(fields=["convention", "lot_number"], name="unique_lot_number_per_convention"),
            models.CheckConstraint(condition=models.Q(bid_increment__gt=0), name="positive_bid_increment"),
            models.CheckConstraint(condition=models.Q(starting_price__gte=0), name="nonnegative_starting_price"),
        ]

    def __str__(self):
        return f"Lot {self.lot_number}: {self.title}"

    @property
    def current_bid(self):
        bid = self.bids.order_by("-amount", "created_at").first()
        return bid.amount if bid else self.starting_price

    @property
    def minimum_next_bid(self):
        return self.current_bid + self.bid_increment

    @property
    def is_accepting_bids(self):
        now = timezone.now()
        return self.status == self.Status.OPEN and self.opens_at <= now < self.closes_at

    def clean(self):
        if self.closes_at <= self.opens_at:
            raise ValidationError("A lot must close after it opens.")
        if self.reserve_price is not None and self.reserve_price < self.starting_price:
            raise ValidationError("The reserve price cannot be below the starting price.")


class Bid(models.Model):
    lot = models.ForeignKey(AuctionLot, on_delete=models.CASCADE, related_name="bids")
    bidder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="auction_bids")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["lot", "bidder", "amount"], name="unique_bid_amount_per_bidder_lot"),
        ]

    def __str__(self):
        return f"{self.bidder} bid {self.amount} on {self.lot}"
