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
    if not user.is_authenticated or match is None or match.url_name in PUBLIC_ROUTES:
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
                  link(_("Rejected"), "review_history", decision="REJECTED")),
            group(_("Assisted listings"), "leaf",
                  *(link(label, "assisted_listing", [key.lower()]) for key, _, label in CATEGORIES)),
        ]
    elif mode == "SELLER":
        groups = [
            group(_("Overview"), "grid", link(_("Dashboard"), "seller_dashboard")),
            group(_("Create a listing"), "leaf",
                  *(link(label, "listing_new", [key.lower()]) for key, _, label in CATEGORIES)),
            group(_("Manage listings"), "shield", link(_("All my listings"), "seller_dashboard", listings="all"),
                  *(link(label, "seller_dashboard", listings=state) for label, state in (
                      (_("Pending"), "pending"), (_("Approved"), "PUBLISHED"), (_("Rejected"), "REJECTED"),
                      (_("Reserved"), "RESERVED"), (_("Sold"), "SOLD"))),
                  link(_("Seller verification"), "verification")),
            group(_("Selling activity"), "chat", link(_("Inquiries and messages"), "inbox"),
                  link(_("Incoming cow requests"), "seller_cows"), link(_("Sales orders"), "seller_orders"),
                  link(_("Completed orders"), "seller_orders", status="completed"),
                  link(_("My support cases"), "cases")),
        ]
    else:
        groups = [
            group(_("Overview"), "grid", link(_("Dashboard"), "buyer_dashboard")),
            group(_("Marketplace"), "leaf", link(_("Browse all listings"), "catalog"),
                  *(link(label, "category", [slug]) for _, slug, label in CATEGORIES),
                  link(_("Favourites"), "favorites"), link(_("Compare cows"), "compare")),
            group(_("Buying activity"), "cart", link(_("Cart"), "cart"),
                  link(_("Inquiries and messages"), "inbox"), link(_("My cow requests"), "buyer_cows"),
                  link(_("Purchase orders"), "buyer_orders"), link(_("Completed orders"), "buyer_orders", status="completed"),
                  link(_("My support cases"), "cases")),
        ]
    account = group(_("Account"), "user", link(_("My profile"), "profile"),
                    link(_("Change password"), "password_change"))
    if user.role == User.Role.USER:
        account["links"] += (link(_("Saved addresses"), "addresses"),)
    account["account"] = True
    groups.append(account)
    active = max((item for section in groups for item in section["links"] if item["active"]),
                 key=lambda item: item["specificity"], default=None)
    for section in groups:
        for item in section["links"]:
            item["active"] = item is active
        section["open"] = section["account"] if "account" in section else (
            any(item["active"] for item in section["links"]) or section["icon"] == "grid"
        )
    role = (_("Seller mode") if mode == "SELLER" else _("Buyer mode")) if user.role == User.Role.USER else user.get_role_display()
    return {"sections": groups, "role": role}
