from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .models import User


CATEGORIES = (("COW", "cows", _("Cows")), ("DAIRY", "dairy", _("Dairy products")),
              ("EQUIPMENT", "equipment", _("Farm equipment")))

PUBLIC_ROUTES = {
    "home", "catalog", "search", "category", "listing_detail", "seller_store", "info",
    "signup", "login", "staff_access", "reviewer_register", "reviewer_login", "admin_login",
    "password_reset", "password_reset_done", "password_reset_confirm", "password_reset_complete",
    "accept_invite", "verify",
}


def navigation(request, mode):
    match = request.resolver_match
    user = request.user
    if not user.is_authenticated or match is None:
        return None
    buyer_market = user.role == User.Role.USER and mode == "BUYER" and match.url_name in {"catalog", "search", "category", "listing_detail", "seller_store"}
    if match.url_name in PUBLIC_ROUTES and not buyer_market:
        return None

    def link(label, route, args=None, **query):
        url = reverse(route, args=args, query=query or None)
        active = request.path == url.split("?")[0] and all(request.GET.get(k) == v for k, v in query.items())
        return {"label": label, "url": url, "active": active, "specificity": len(query)}

    def group(label, icon, *links):
        return {"label": label, "icon": icon, "links": links}

    if user.role == User.Role.ADMIN:
        groups = [
            group(_("Overview"), "grid", link(_("Dashboard"), "admin_dashboard")),
            group(_("Accounts and staff"), "user", link(_("All accounts"), "admin_users"),
                  link(_("Listing Reviewers"), "admin_users", role="REVIEWER"),
                  link(_("Appoint reviewer"), "admin_invite"), link(_("Seller verification"), "admin_sellers")),
            group(_("Listing management"), "leaf", link(_("All listings"), "admin_listings"),
                  *(link(label, "admin_listings", category=key) for key, _, label in CATEGORIES),
                  link(_("Review assignments"), "admin_reviews"), link(_("Ratings"), "admin_ratings")),
            group(_("Transactions"), "chat", link(_("Inquiries"), "admin_transactions", ["inquiries"]),
                  link(_("Product orders"), "admin_transactions", ["orders"]),
                  link(_("Cow requests"), "admin_transactions", ["requests"]),
                  link(_("Complaints and disputes"), "admin_cases")),
            group(_("System"), "shield", link(_("Audit log"), "admin_audit"),
                  link(_("Reference data"), "admin_master"), link(_("Settings"), "admin_settings")),
        ]
    elif user.role == User.Role.REVIEWER:
        groups = [
            group(_("Overview"), "grid", link(_("Dashboard"), "reviewer_dashboard")),
            group(_("Review queue"), "shield", link(_("All pending listings"), "reviewer_dashboard", queue="all"),
                  *(link(label, "reviewer_dashboard", category=key) for key, _, label in CATEGORIES),
                  link(_("Assigned to me"), "reviewer_dashboard", assigned="1")),
            group(_("Review history"), "bell", link(_("Previous reviews"), "review_history"),
                  link(_("Approved"), "review_history", decision="APPROVED"),
                  link(_("Corrections requested"), "review_history", decision="CHANGES"),
                  link(_("Rejected"), "review_history", decision="REJECTED")),
            group(_("Assisted listings"), "leaf",
                  *(link(label, "assisted_listing", [key.lower()]) for key, _, label in CATEGORIES)),
        ]
    elif mode == "SELLER":
        groups = [
            group(_("Overview"), "grid", link(_("Overview"), "seller_dashboard")),
            group(_("My listings"), "leaf", link(_("My listings"), "seller_dashboard", listings="all")),
            group(_("Selling activity"), "chat", link(_("Selling activity"), "seller_cows")),
            group(_("Orders"), "cart", link(_("Orders"), "seller_orders")),
            group(_("Messages"), "chat", link(_("Messages"), "inbox")),
            group(_("Seller verification"), "shield", link(_("Seller verification"), "verification")),
        ]
    else:
        groups = [
            group(_("Overview"), "grid", link(_("Overview"), "buyer_dashboard")),
            group(_("Marketplace"), "leaf", link(_("Marketplace"), "catalog")),
            group(_("Favourites"), "heart", link(_("Favourites"), "favorites")),
            group(_("Compare cows"), "grid", link(_("Compare cows"), "compare")),
            group(_("Cart"), "cart", link(_("Cart"), "cart")),
            group(_("Purchase orders"), "cart", link(_("Purchase orders"), "buyer_orders")),
            group(_("My cow requests"), "shield", link(_("My cow requests"), "buyer_cows")),
            group(_("Messages"), "chat", link(_("Messages"), "inbox")),
        ]
        if buyer_market:
            groups[1]["links"][0]["active"] = True
    # Preserve section highlighting while viewing a detail or action page.
    if user.role == User.Role.USER:
        destination = None
        if match.url_name in {"cow_detail", "cow_transition"}:
            destination = "seller_cows" if mode == "SELLER" else "buyer_cows"
        elif match.url_name in {"order_detail", "order_transition"}:
            destination = "seller_orders" if mode == "SELLER" else "buyer_orders"
        elif match.url_name in {"listing_preview", "listing_edit"} and mode == "SELLER":
            destination = "seller_dashboard"
        if destination:
            for section in groups:
                for item in section["links"]:
                    item["active"] = item["url"].split("?")[0] == reverse(destination) and (destination != "seller_dashboard" or "listings=" in item["url"])
    account = group(_("Account"), "user", link(_("My profile"), "profile"),
                    link(_("Change password"), "password_change"))
    if user.role == User.Role.USER:
        account["links"] += (link(_("Saved addresses"), "addresses"),)
    account["account"] = True
    active = max((item for section in groups for item in section["links"] if item["active"]),
                 key=lambda item: item["specificity"], default=None)
    for section in groups:
        for item in section["links"]:
            item["active"] = item is active
        section["open"] = section["account"] if "account" in section else (
            any(item["active"] for item in section["links"]) or section["icon"] == "grid"
        )
    role = (_("Seller mode") if mode == "SELLER" else _("Buyer mode")) if user.role == User.Role.USER else user.get_role_display()
    # The listing filter belongs to My listings rather than Overview.
    if mode == "SELLER" and user.role == User.Role.USER and match.url_name == "seller_dashboard" and request.GET.get("listings"):
        groups[0]["links"][0]["active"] = False
        groups[1]["links"][0]["active"] = True
    if mode == "SELLER" and user.role == User.Role.USER and match.url_name == "seller_dashboard" and request.GET.get("create"):
        groups[0]["links"][0]["active"] = False
    return {"sections": groups, "role": role, "account": account}
