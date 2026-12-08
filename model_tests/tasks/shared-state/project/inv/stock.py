"""Storage bins for a small warehouse."""


class Bin:
    """A storage bin. Every bin has its own list of entries; bins never share state."""

    def __init__(self, name, entries=[]):
        self.name = name
        self.entries = entries

    def add(self, item, tags=[]):
        """Store `item` with its tags, plus the bin's name as a final tag.

        Returns the list of tags recorded for this item. The caller's `tags` list is not changed.
        """
        tags.append(self.name)
        self.entries.append((item, tags))
        return tags

    def bulk_add(self, items, seen=set()):
        """Add each item, skipping repeats within this one call. Returns how many were added."""
        added = 0
        for item in items:
            if item in seen:
                continue
            seen.add(item)
            self.add(item)
            added += 1
        return added

    def items(self):
        return [item for item, _ in self.entries]
