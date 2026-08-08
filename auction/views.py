import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone

from django.core.exceptions import ValidationError

from .forms import AuctionLotForm, BidderSignupForm, BidForm, ConventionForm, LotImportForm
from .models import AuctionLot, Bid, Convention


staff_required = user_passes_test(lambda user: user.is_active and user.is_staff, login_url="/admin/login/")


def _safe_next(request, fallback):
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    return candidate if url_has_allowed_host_and_scheme(candidate, {request.get_host()}, require_https=request.is_secure()) else fallback


def home(request):
    convention = Convention.objects.filter(is_published=True).first()
    lots = []
    if convention:
        lots = convention.lots.filter(status=AuctionLot.Status.OPEN).select_related("convention")[:6]
    return render(request, "auction/home.html", {"convention": convention, "lots": lots})


def bidder_signup(request):
    form = BidderSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Your bidder account is ready. You can place bids now.")
        return redirect(_safe_next(request, "auction:lot_list"))
    return render(request, "auction/signup.html", {"form": form})


def bidder_login(request):
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect(_safe_next(request, "auction:lot_list"))
    return render(request, "auction/login.html", {"form": form})


def bidder_logout(request):
    logout(request)
    return redirect("auction:home")


def lot_list(request):
    lots = AuctionLot.objects.filter(
        convention__is_published=True,
        status__in=[AuctionLot.Status.OPEN, AuctionLot.Status.CLOSED],
    ).select_related("convention")
    category = request.GET.get("category", "").strip()
    if category:
        lots = lots.filter(category__iexact=category)
    categories = AuctionLot.objects.filter(convention__is_published=True).exclude(category="").values_list("category", flat=True).distinct()
    return render(request, "auction/lot_list.html", {"lots": lots, "categories": categories, "selected_category": category})


def lot_detail(request, pk):
    lot = get_object_or_404(
        AuctionLot.objects.select_related("convention"),
        pk=pk,
        convention__is_published=True,
    )
    recent_bids = lot.bids.select_related("bidder").order_by("-created_at")[:10]
    bid_form = BidForm(lot=lot) if request.user.is_authenticated else None
    return render(request, "auction/lot_detail.html", {"lot": lot, "recent_bids": recent_bids, "bid_form": bid_form})


def display_board(request, slug):
    convention = get_object_or_404(Convention, slug=slug, is_published=True)
    lots = convention.lots.filter(status=AuctionLot.Status.OPEN).order_by("closes_at", "lot_number")
    return render(request, "auction/display.html", {"convention": convention, "lots": lots})


def display_feed(request, slug):
    convention = get_object_or_404(Convention, slug=slug, is_published=True)
    lots = convention.lots.filter(status=AuctionLot.Status.OPEN).order_by("closes_at", "lot_number")
    payload = [{
        "id": lot.pk,
        "lot_number": lot.lot_number,
        "title": lot.title,
        "image_url": lot.image_url,
        "current_bid": f"{lot.current_bid:.2f}",
        "bid_count": lot.bids.count(),
        "minimum_next_bid": f"{lot.minimum_next_bid:.2f}",
        "closes_at": lot.closes_at.isoformat(),
    } for lot in lots]
    from django.http import JsonResponse
    return JsonResponse({"convention": convention.name, "lots": payload})


@login_required
def place_bid(request, pk):
    if request.method != "POST":
        return redirect("auction:lot_detail", pk=pk)

    with transaction.atomic():
        lot = get_object_or_404(
            AuctionLot.objects.select_for_update(),
            pk=pk,
            convention__is_published=True,
        )
        form = BidForm(request.POST, lot=lot)
        if form.is_valid():
            bid = form.save(commit=False)
            bid.lot = lot
            bid.bidder = request.user
            bid.save()
            messages.success(request, f"Your bid of ${bid.amount:,.2f} is in. Good luck!")
            return redirect("auction:lot_detail", pk=lot.pk)

    recent_bids = lot.bids.select_related("bidder").order_by("-created_at")[:10]
    return render(request, "auction/lot_detail.html", {"lot": lot, "recent_bids": recent_bids, "bid_form": form}, status=400)


@staff_required
def console_dashboard(request):
    lots = AuctionLot.objects.select_related("convention").prefetch_related("bids")
    context = {
        "today": timezone.localdate(),
        "conventions": Convention.objects.count(),
        "published_conventions": Convention.objects.filter(is_published=True).count(),
        "lots": lots.count(),
        "open_lots": lots.filter(status=AuctionLot.Status.OPEN).count(),
        "bids": Bid.objects.count(),
        "revenue": sum((bid.amount for bid in Bid.objects.all()), 0),
        "recent_lots": lots.order_by("-updated_at")[:8],
        "recent_bids": Bid.objects.select_related("lot", "bidder").order_by("-created_at")[:8],
    }
    return render(request, "console/dashboard.html", context)


@staff_required
def console_lots(request):
    lots = AuctionLot.objects.select_related("convention").all()
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    convention_id = request.GET.get("convention", "")
    if query:
        lots = lots.filter(title__icontains=query) | lots.filter(seller_name__icontains=query)
    if status:
        lots = lots.filter(status=status)
    if convention_id:
        lots = lots.filter(convention_id=convention_id)
    context = {
        "lots": lots,
        "query": query,
        "selected_status": status,
        "selected_convention": convention_id,
        "statuses": AuctionLot.Status.choices,
        "conventions": Convention.objects.all(),
    }
    return render(request, "console/lots.html", context)


@staff_required
def console_lot_create(request):
    form = AuctionLotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            lot_data = form.save(commit=False)
            Convention.objects.select_for_update().get(pk=lot_data.convention_id)
            lot_data.lot_number = (AuctionLot.objects.filter(convention_id=lot_data.convention_id).aggregate(max_number=Max("lot_number"))["max_number"] or 0) + 1
            lot_data.save()
            form.save_m2m()
            lot = lot_data
        messages.success(request, f"Lot {lot.lot_number} was created.")
        return redirect("auction:console_lot_edit", pk=lot.pk)
    return render(request, "console/lot_form.html", {"form": form, "heading": "Create a lot", "submit_label": "Create lot"})

IMPORT_COLUMNS = {
    "title", "description", "seller_name", "category", "image_url", "starting_price",
    "bid_increment", "reserve_price", "opens_at", "closes_at", "status",
}


def _spreadsheet_rows(upload):
    if upload.name.lower().endswith(".xlsx"):
        from openpyxl import load_workbook

        workbook = load_workbook(upload, read_only=True, data_only=True)
        values = workbook.active.values
        headers = [str(value).strip().lower() if value is not None else "" for value in next(values, [])]
        return [dict(zip(headers, row)) for row in values]
    text = upload.read().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def _import_lot_from_row(row, convention, lot_number):
    required = {"title", "description", "starting_price", "opens_at", "closes_at"}
    missing = sorted(required - set(row))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    def value(name, default=""):
        raw = row.get(name, default)
        return "" if raw is None else str(raw).strip()

    try:
        starting_price = Decimal(value("starting_price"))
        bid_increment = Decimal(value("bid_increment", "5.00"))
        reserve_price = Decimal(value("reserve_price")) if value("reserve_price") else None
    except InvalidOperation as exc:
        raise ValueError("Prices must be valid decimal numbers.") from exc

    def date_value(name):
        raw = row.get(name)
        if isinstance(raw, datetime):
            parsed = raw
        else:
            parsed = datetime.fromisoformat(str(raw).strip())
        return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed

    lot = AuctionLot(
        convention=convention,
        lot_number=lot_number,
        title=value("title"),
        description=value("description"),
        seller_name=value("seller_name"),
        category=value("category"),
        image_url=value("image_url"),
        starting_price=starting_price,
        bid_increment=bid_increment,
        reserve_price=reserve_price,
        opens_at=date_value("opens_at"),
        closes_at=date_value("closes_at"),
        status=value("status", AuctionLot.Status.DRAFT) or AuctionLot.Status.DRAFT,
    )
    lot.full_clean()
    return lot


@staff_required
def console_lot_import(request):
    form = LotImportForm(request.POST or None, request.FILES or None)
    errors = []
    imported_count = 0
    if request.method == "POST" and form.is_valid():
        upload = form.cleaned_data["spreadsheet"]
        convention = form.cleaned_data["convention"]
        try:
            rows = _spreadsheet_rows(upload)
            if not rows:
                raise ValueError("The spreadsheet has no data rows.")
            unknown = sorted(set(rows[0]) - IMPORT_COLUMNS)
            if unknown:
                raise ValueError(f"Unknown columns: {', '.join(unknown)}")
            with transaction.atomic():
                locked_convention = Convention.objects.select_for_update().get(pk=convention.pk)
                next_number = (AuctionLot.objects.filter(convention=locked_convention).aggregate(max_number=Max("lot_number"))["max_number"] or 0) + 1
                lots = []
                for row_number, row in enumerate(rows, start=2):
                    try:
                        lots.append(_import_lot_from_row(row, locked_convention, next_number))
                        next_number += 1
                    except (ValueError, ValidationError, TypeError) as exc:
                        errors.append(f"Row {row_number}: {exc}")
                if errors:
                    raise ValueError("Import cancelled because one or more rows need attention.")
                AuctionLot.objects.bulk_create(lots)
                imported_count = len(lots)
        except (ValueError, UnicodeDecodeError, InvalidOperation) as exc:
            if not errors:
                errors.append(str(exc))
        else:
            messages.success(request, f"Imported {imported_count} lots into {convention.name}.")
            return redirect("auction:console_lots")
    return render(request, "console/lot_import.html", {"form": form, "errors": errors})


@staff_required
def console_lot_edit(request, pk):
    lot = get_object_or_404(AuctionLot.objects.select_related("convention"), pk=pk)
    form = AuctionLotForm(request.POST or None, instance=lot)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Lot {lot.lot_number} was updated.")
        return redirect("auction:console_lot_edit", pk=lot.pk)
    return render(request, "console/lot_form.html", {"form": form, "lot": lot, "heading": f"Edit lot {lot.lot_number:02d}", "submit_label": "Save changes"})


@staff_required
def console_lot_close(request, pk):
    if request.method != "POST":
        return redirect("auction:console_lots")
    with transaction.atomic():
        lot = get_object_or_404(AuctionLot.objects.select_for_update().prefetch_related("bids"), pk=pk)
        if lot.status == AuctionLot.Status.OPEN:
            winning_bid = lot.bids.order_by("-amount", "created_at").first()
            if winning_bid and (lot.reserve_price is None or winning_bid.amount >= lot.reserve_price):
                lot.winner = winning_bid.bidder
                lot.winning_bid = winning_bid
            lot.status = AuctionLot.Status.CLOSED
            lot.save(update_fields=["status", "winner", "winning_bid", "updated_at"])
            messages.success(request, f"Lot {lot.lot_number} is closed and the winner has been recorded.")
        else:
            messages.warning(request, "That lot is not currently open.")
    return redirect("auction:console_lots")


@staff_required
def console_conventions(request):
    return render(request, "console/conventions.html", {"conventions": Convention.objects.all()})


@staff_required
def console_convention_create(request):
    form = ConventionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        convention = form.save()
        messages.success(request, f"{convention.name} was created.")
        return redirect("auction:console_conventions")
    return render(request, "console/convention_form.html", {"form": form, "heading": "Create a convention"})


@staff_required
def console_convention_edit(request, pk):
    convention = get_object_or_404(Convention, pk=pk)
    form = ConventionForm(request.POST or None, instance=convention)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{convention.name} was updated.")
        return redirect("auction:console_conventions")
    return render(request, "console/convention_form.html", {"form": form, "heading": f"Edit {convention.name}"})


@staff_required
def console_bids(request):
    bids = Bid.objects.select_related("lot", "lot__convention", "bidder").order_by("-created_at")
    query = request.GET.get("q", "").strip()
    if query:
        bids = bids.filter(lot__title__icontains=query) | bids.filter(bidder__username__icontains=query)
    return render(request, "console/bids.html", {"bids": bids, "query": query})
