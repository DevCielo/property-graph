"""
Sample Python file for testing the parser.
"""

import os
import sys
from typing import List, Dict, Optional


class DataProcessor:
    """Process data with various methods."""

    def __init__(self, name: str):
        """Initialize the processor."""
        self.name = name
        self.data = []

    def add_item(self, item: str) -> None:
        """Add an item to the processor."""
        self.data.append(item)

    def process(self) -> Dict[str, int]:
        """Process all items and return statistics."""
        result = {}
        for item in self.data:
            result[item] = len(item)
        return result


async def fetch_data(url: str) -> Optional[str]:
    """Fetch data from a URL asynchronously."""
    try:
        # Simulate async fetch
        return f"Data from {url}"
    except Exception as e:
        return None


def calculate_stats(numbers: List[int]) -> tuple:
    """Calculate basic statistics for a list of numbers."""
    if not numbers:
        return (0, 0, 0)

    total = sum(numbers)
    avg = total / len(numbers)
    max_val = max(numbers)

    return (total, avg, max_val)


if __name__ == "__main__":
    processor = DataProcessor("main")
    processor.add_item("test")
    print(processor.process())
