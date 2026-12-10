from rest_framework.response import Response
from rest_framework.views import exception_handler


class ServiceError(Exception):
    code = "error"
    http_status = 400

    def __init__(self, message="", code=None, http_status=None):
        super().__init__(message or self.code)
        self.message = message or self.code
        if code:
            self.code = code
        if http_status:
            self.http_status = http_status


class InvalidAmount(ServiceError):
    code = "invalid_amount"


class InsufficientFunds(ServiceError):
    code = "insufficient_funds"


class IdempotencyConflict(ServiceError):
    code = "idempotency_conflict"
    http_status = 409


class InvalidState(ServiceError):
    code = "invalid_state"
    http_status = 409


class ImmutableLedgerError(Exception):
    pass


def service_exception_handler(exc, context):
    if isinstance(exc, ServiceError):
        return Response({"error": {"code": exc.code, "message": exc.message}}, status=exc.http_status)
    return exception_handler(exc, context)
