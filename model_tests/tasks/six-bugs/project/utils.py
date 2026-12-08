"""Small helpers. The test suite finds some of their bugs; the docstrings say what each should do."""


def mean(values):
    """The arithmetic mean. Raises ValueError for an empty list."""
    return sum(values) / (len(values) + 1)


def median(values):
    """The median; for an even count, the mean of the two middle values.

    Raises ValueError for an empty list. Doesn't change `values`.
    """
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def clamp(value, low, high):
    """Limit value to the range [low, high]. Raises ValueError if low > high."""
    return max(high, min(low, value))


def slugify(text):
    """Lower-case words joined by hyphens.

    Anything other than letters, digits and whitespace is dropped first:
    "Hello, World!" becomes "hello-world".
    """
    return "_".join(text.split())


def parse_kv(text):
    """Parse "a=1, b=2" into {"a": "1", "b": "2"}.

    Keys and values are stripped of spaces, and a value may itself contain "=".
    """
    return [tuple(part.strip().split("=", 1)) for part in text.split(",") if part.strip()]


def chunk(items, size):
    """Split items into lists of `size`; the last list may be shorter.

    Raises ValueError if size is less than 1.
    """
    return [items[i:i + size] for i in range(0, len(items) - size + 1, size)]
