from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import AuctionLot, Convention, Bid


class ConventionForm(forms.ModelForm):
    class Meta:
        model = Convention
        fields = ["name", "slug", "city", "timezone", "starts_at", "ends_at", "is_published"]
        widgets = {
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }


class BidderSignupForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = get_user_model()
        fields = ["username", "email", "password1", "password2"]


class AuctionLotForm(forms.ModelForm):
    class Meta:
        model = AuctionLot
        fields = [
            "convention", "title", "description", "seller_name", "category", "image_url",
            "starting_price", "bid_increment", "reserve_price", "opens_at", "closes_at", "status",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "opens_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "closes_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }


class LotImportForm(forms.Form):
    convention = forms.ModelChoiceField(queryset=Convention.objects.all())
    spreadsheet = forms.FileField(help_text="Upload a CSV or Excel .xlsx file.")

    def clean_spreadsheet(self):
        spreadsheet = self.cleaned_data["spreadsheet"]
        if not spreadsheet.name.lower().endswith((".csv", ".xlsx")):
            raise forms.ValidationError("Use a .csv or .xlsx spreadsheet.")
        if spreadsheet.size > 10 * 1024 * 1024:
            raise forms.ValidationError("The spreadsheet must be smaller than 10 MB.")
        return spreadsheet


class BidForm(forms.ModelForm):
    class Meta:
        model = Bid
        fields = ["amount"]
        widgets = {
            "amount": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "inputmode": "decimal"}),
        }

    def __init__(self, *args, lot=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.lot = lot
        self.fields["amount"].help_text = f"Minimum next bid: ${lot.minimum_next_bid:,.2f}"

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if not self.lot.is_accepting_bids:
            raise forms.ValidationError("This lot is not accepting bids right now.")
        if amount < self.lot.minimum_next_bid:
            raise forms.ValidationError(f"Your bid must be at least ${self.lot.minimum_next_bid:,.2f}.")
        return amount
