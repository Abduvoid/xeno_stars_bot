from .base import SupplierRequest, SupplierResult, SupplierService


class ManualSupplier(SupplierService):
    """No automatic delivery: the order waits in Manual Processing for an admin."""

    def submit(self, req: SupplierRequest) -> SupplierResult:
        return SupplierResult("manual", message="awaiting manual fulfilment")

    def check(self, req: SupplierRequest) -> SupplierResult:
        return SupplierResult("manual")
