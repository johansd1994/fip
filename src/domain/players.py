"""Player naming rules, independent of any data source."""

import re

from src.domain.fixtures import normalise_name

# A lone letter followed by a dot, as in "J. Doe" or "Jean-P. Doe".
_INITIAL = re.compile(r"(?:^|[\s-])[^\W\d_]\.")


def is_abbreviated(name: str) -> bool:
    """An abbreviated name says too little to suggest two players are one."""
    return _INITIAL.search(normalise_name(name)) is not None
