"""Top buyers: ranked by money spent on completed orders only (refunded/failed/pending orders never count).
Only users who actually bought something appear. Names are shown as the Telegram first name or a masked
username, never the Telegram ID."""
from django.db.models import Count, Q, Sum
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.orders.models import Order
from apps.users.models import User

LIMIT = 10
DONE = Q(orders__status=Order.Status.COMPLETED)


def _name(r: dict) -> str:
    if r["first_name"]:
        return r["first_name"][:24]
    if r["tg_username"]:
        n = r["tg_username"]
        return "@" + (n[:3] + "***" if len(n) > 4 else n[:1] + "***")
    return "Foydalanuvchi"


def _ranked():
    return (User.objects.annotate(spent=Sum("orders__total_price", filter=DONE),
                                  n=Count("orders", filter=DONE),
                                  stars=Sum("orders__quantity", filter=DONE & Q(orders__kind="stars")))
            .filter(spent__gt=0).order_by("-spent", "pk"))


class LeaderboardView(APIView):
    def get(self, request):
        ranked = list(_ranked().values("pk", "first_name", "tg_username", "spent", "n", "stars"))
        top = []
        me = None
        for i, r in enumerate(ranked, 1):
            row = {"rank": i, "name": _name(r), "spent": r["spent"], "orders": r["n"],
                   "stars": r["stars"] or 0, "me": r["pk"] == request.user.pk}
            if i <= LIMIT:
                top.append(row)
            if row["me"]:
                me = row
        totals = {"buyers": len(ranked), "spent": sum(r["spent"] for r in ranked),
                  "orders": sum(r["n"] for r in ranked), "stars": sum(r["stars"] or 0 for r in ranked)}
        return Response({"top": top, "me": me, "total_buyers": len(ranked), "totals": totals})
