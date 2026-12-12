"""One number format for every chart, table and document, so nothing is ever rounded up."""
import math


def pct(x, none="n/a") -> str:
    """0.9925 -> '99.25%', 0.975 -> '97.5%', 1.0 -> '100%', 11/38 -> '28.94%' (cut, never rounded up)."""
    if x is None:
        return none
    v = math.floor(x * 10000 + 1e-9) / 100
    return f"{v:.2f}".rstrip("0").rstrip(".") + "%"
