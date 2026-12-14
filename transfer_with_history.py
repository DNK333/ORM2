from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .models import Account, Transaction


@require_POST
def transfer_with_history(request):
    from_id = request.POST.get("from_id")
    to_id = request.POST.get("to_id")
    amount_value = request.POST.get("amount")

    if not from_id or not to_id or amount_value is None:
        return JsonResponse(
            {"error": "from_id, to_id and amount are required"},
            status=400,
        )

    try:
        from_pk = Account._meta.pk.to_python(from_id)
        to_pk = Account._meta.pk.to_python(to_id)
    except (ValidationError, TypeError, ValueError):
        return JsonResponse({"error": "account ids are invalid"}, status=400)

    try:
        amount = Decimal(amount_value)
    except (InvalidOperation, TypeError, ValueError):
        return JsonResponse({"error": "amount must be a valid decimal"}, status=400)

    if not amount.is_finite() or amount <= 0:
        return JsonResponse({"error": "amount must be greater than zero"}, status=400)

    if from_pk == to_pk:
        return JsonResponse({"error": "cannot transfer to the same account"}, status=400)

    with transaction.atomic():
        accounts = list(
            Account.objects.select_for_update()
            .filter(pk__in=(from_pk, to_pk))
            .order_by("pk")
        )
        accounts_by_id = {account.pk: account for account in accounts}
        sender = accounts_by_id.get(from_pk)
        recipient = accounts_by_id.get(to_pk)

        if sender is None or recipient is None:
            return JsonResponse({"error": "account not found"}, status=404)

        if sender.balance < amount:
            return JsonResponse({"error": "insufficient funds"}, status=400)

        sender.balance -= amount
        recipient.balance += amount
        sender.save(update_fields=("balance",))
        recipient.save(update_fields=("balance",))

        Transaction.objects.create(
            from_account=sender,
            to_account=recipient,
            amount=amount,
        )

    return JsonResponse({"status": "ok"})
