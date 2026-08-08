from django.contrib import admin
from django.db import transaction
from django.db.models import Max

from .models import AuctionLot, Bid, Convention


@admin.register(Convention)
class ConventionAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "starts_at", "ends_at", "is_published")
    list_filter = ("is_published",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(AuctionLot)
class AuctionLotAdmin(admin.ModelAdmin):
    list_display = ("lot_number", "title", "convention", "status", "closes_at", "current_bid")
    list_filter = ("status", "convention", "category")
    search_fields = ("title", "description", "seller_name")
    readonly_fields = ("lot_number", "created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        if not change:
            with transaction.atomic():
                Convention.objects.select_for_update().get(pk=obj.convention_id)
                obj.lot_number = (AuctionLot.objects.filter(convention_id=obj.convention_id).aggregate(max_number=Max("lot_number"))["max_number"] or 0) + 1
                super().save_model(request, obj, form, change)
            return
        super().save_model(request, obj, form, change)


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ("lot", "bidder", "amount", "created_at")
    list_filter = ("lot__convention",)
    search_fields = ("lot__title", "bidder__username", "bidder__email")
    readonly_fields = ("created_at",)
