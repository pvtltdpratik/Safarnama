"""Integer-paise money helpers. ₹1 = 100 paise. Never use floats for amounts."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def to_paise(text):
    """'2,499.50' -> 249950. Returns None for blank or invalid input; rejects negatives."""
    if text is None:
        return None
    cleaned = str(text).replace(',', '').replace('₹', '').strip()
    if not cleaned:
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    if value < 0 or value > Decimal('100000000'):
        return None
    return int((value * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def apply_bp(amount_paise, basis_points):
    """amount × rate, where 1200 basis points = 12 %, rounded half-up to the paisa."""
    return int((Decimal(amount_paise) * Decimal(basis_points) / Decimal(10000)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def format_inr(paise, show_paise=False):
    if paise is None:
        return '—'
    negative = paise < 0
    paise = abs(int(paise))
    rupees, rem = divmod(paise, 100)
    digits = str(rupees)
    # Indian grouping: last three digits, then pairs (12,34,567)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ','.join(groups + [tail])
    text = f'₹{digits}' + (f'.{rem:02d}' if show_paise or rem else '')
    return f'−{text}' if negative else text


def split_evenly(amount_paise, n):
    """Splits an amount into n shares that add up exactly; the first shares carry the leftover paise."""
    if n <= 0:
        raise ValueError('n must be positive')
    base, extra = divmod(amount_paise, n)
    return [base + (1 if i < extra else 0) for i in range(n)]
