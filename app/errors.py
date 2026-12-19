class BookingError(Exception):
    status_code = 400
    code = "booking_error"

    def __init__(self, detail: str, code: str | None = None):
        self.detail = detail
        if code:
            self.code = code
        super().__init__(detail)


class NotFound(BookingError):
    status_code = 404
    code = "not_found"


class ValidationFailed(BookingError):
    status_code = 422
    code = "validation_failed"


class SlotTaken(BookingError):
    status_code = 409
    code = "slot_taken"


class InvalidState(BookingError):
    status_code = 409
    code = "invalid_state"


class Unauthorized(BookingError):
    status_code = 401
    code = "unauthorized"


class Forbidden(BookingError):
    status_code = 403
    code = "forbidden"
