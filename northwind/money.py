"""High precision arithmetic and explicit propagation of missing measurements."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, getcontext

getcontext().prec = 50
ZERO = Decimal(0)
CENT = Decimal("0.01")


def decimal(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid numeric amount: {value!r}") from exc
    if not result.is_finite():
        raise ValueError("Non-finite amounts are forbidden")
    return result


def reported(value):
    """JSON number at final presentation precision; never used in calculations."""
    return float(decimal(value).quantize(CENT, rounding=ROUND_HALF_UP))


@dataclass
class Amount:
    """constant + sum(coefficient * unresolved adjustment), all in the same currency.

    The SGD symbol is a DELTA from the book value, not an estimated FX rate.
    It cancels only where algebra proves an output does not depend on it.
    """

    constant: Decimal = ZERO
    terms: dict = field(default_factory=dict)

    def __post_init__(self):
        self.constant = decimal(self.constant)
        self.terms = {k: decimal(v) for k, v in self.terms.items() if decimal(v)}

    def __add__(self, other):
        other = as_amount(other)
        terms = dict(self.terms)
        for key, coefficient in other.terms.items():
            terms[key] = terms.get(key, ZERO) + coefficient
        return Amount(self.constant + other.constant, terms)

    __radd__ = __add__

    def __neg__(self):
        return self * -1

    def __sub__(self, other):
        return self + -as_amount(other)

    def __rsub__(self, other):
        return as_amount(other) + -self

    def __mul__(self, scalar):
        scalar = decimal(scalar)
        return Amount(self.constant * scalar, {k: v * scalar for k, v in self.terms.items()})

    __rmul__ = __mul__

    def __truediv__(self, scalar):
        return self * (Decimal(1) / decimal(scalar))

    @property
    def known(self):
        return not self.terms

    def exact_zero(self, tolerance=Decimal("1e-35")):
        return not self.terms and abs(self.constant) <= tolerance

    def payload(self, reasons):
        result = {"amount_gbp": reported(self.constant) if self.known else None}
        if self.terms:
            result.update(
                reason="; ".join(reasons[k] for k in sorted(self.terms)),
                constant_component_gbp=reported(self.constant),
                unresolved_adjustments={k: str(v) for k, v in sorted(self.terms.items())},
                interpretation="Constant component is not a final valuation; add unresolved adjustments.",
            )
        return result


def as_amount(value):
    return value if isinstance(value, Amount) else Amount(value)
