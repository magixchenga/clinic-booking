class BookingError(Exception):
    status_code = 400
    code = "booking_error"

    def __init__(self, detail: str, code: str | None = None, headers: dict | None = None):
        self.detail = detail
        self.headers = headers or {}
        if code:
            self.code = code
        super().__init__(detail)


class NotFound(BookingError):
    status_code = 404
    code = "not_found"


class ValidationFailed(BookingError):
    status_code = 422
    code = "validation_failed"


class Conflict(BookingError):
    status_code = 409
    code = "conflict"


class SlotTaken(Conflict):
    code = "slot_taken"


class InvalidState(Conflict):
    code = "invalid_state"


class Unauthorized(BookingError):
    status_code = 401
    code = "unauthorized"


class Forbidden(BookingError):
    status_code = 403
    code = "forbidden"


class TooManyRequests(BookingError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, detail: str, retry_after: int = 60):
        super().__init__(detail, headers={"Retry-After": str(retry_after)})
