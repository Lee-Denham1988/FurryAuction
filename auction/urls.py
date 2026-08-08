from django.urls import path

from . import views

app_name = "auction"

urlpatterns = [
    path("", views.home, name="home"),
    path("account/signup/", views.bidder_signup, name="signup"),
    path("account/login/", views.bidder_login, name="login"),
    path("account/logout/", views.bidder_logout, name="logout"),
    path("display/<slug:slug>/", views.display_board, name="display_board"),
    path("display/<slug:slug>/feed/", views.display_feed, name="display_feed"),
    path("lots/", views.lot_list, name="lot_list"),
    path("lots/<int:pk>/", views.lot_detail, name="lot_detail"),
    path("lots/<int:pk>/bid/", views.place_bid, name="place_bid"),
    path("console/", views.console_dashboard, name="console_dashboard"),
    path("console/lots/", views.console_lots, name="console_lots"),
    path("console/lots/new/", views.console_lot_create, name="console_lot_create"),
        path("console/lots/import/", views.console_lot_import, name="console_lot_import"),
    path("console/lots/<int:pk>/edit/", views.console_lot_edit, name="console_lot_edit"),
    path("console/lots/<int:pk>/close/", views.console_lot_close, name="console_lot_close"),
    path("console/conventions/", views.console_conventions, name="console_conventions"),
    path("console/conventions/new/", views.console_convention_create, name="console_convention_create"),
    path("console/conventions/<int:pk>/edit/", views.console_convention_edit, name="console_convention_edit"),
    path("console/bids/", views.console_bids, name="console_bids"),
]
