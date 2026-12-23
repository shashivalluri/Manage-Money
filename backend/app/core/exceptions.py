from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Any

from fastapi import HTTPException, status
from pydantic import PlainSerializer

TWO_PLACES = Decimal("0.01")


def to_decimal(value: Any) -> Decimal:
    if value is None:
        return Decimal("0.00")
    if isinstance(value, Decimal):
        return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def safe_percent(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator is None or denominator <= Decimal("0.00"):
        return Decimal("0.00")
    return ((numerator / denominator) * Decimal("100")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


Money = Annotated[
    Decimal,
    PlainSerializer(lambda v: float(to_decimal(v)), return_type=float, when_used="json"),
]


class AppException(HTTPException):
    def __init__(self, status_code: int, message: str, detail: Any = None):
        super().__init__(
            status_code=status_code,
            detail={"message": message, "detail": detail} if detail is not None else message,
        )


def not_found(entity: str = "Resource") -> AppException:
    return AppException(status.HTTP_404_NOT_FOUND, f"{entity} not found")


def forbidden(message: str = "You do not have permission to access this resource") -> AppException:
    return AppException(status.HTTP_403_FORBIDDEN, message)


def bad_request(message: str) -> AppException:
    return AppException(status.HTTP_400_BAD_REQUEST, message)
