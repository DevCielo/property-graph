"""
Test module with 10+ functions for static analysis testing.

This module contains various control flow and data flow patterns to test
the CFG, PDG, and Call Graph builders.
"""


def factorial(n):
    """Calculate factorial recursively."""
    if n <= 1:
        return 1
    else:
        return n * factorial(n - 1)


def fibonacci(n):
    """Calculate nth Fibonacci number."""
    if n <= 0:
        return 0
    elif n == 1:
        return 1
    else:
        a = 0
        b = 1
        for i in range(2, n + 1):
            temp = a + b
            a = b
            b = temp
        return b


def is_prime(num):
    """Check if a number is prime."""
    if num < 2:
        return False

    i = 2
    while i * i <= num:
        if num % i == 0:
            return False
        i += 1

    return True


def find_max(numbers):
    """Find maximum value in a list."""
    if not numbers:
        return None

    max_val = numbers[0]
    for num in numbers:
        if num > max_val:
            max_val = num

    return max_val


def sum_even_numbers(numbers):
    """Sum all even numbers in a list."""
    total = 0
    for num in numbers:
        if num % 2 == 0:
            total += num
    return total


def calculate_grade(score):
    """Calculate letter grade from numeric score."""
    if score >= 90:
        return 'A'
    elif score >= 80:
        return 'B'
    elif score >= 70:
        return 'C'
    elif score >= 60:
        return 'D'
    else:
        return 'F'


def process_data(data):
    """Process data with validation and transformation."""
    if not data:
        return []

    results = []
    for item in data:
        if validate_item(item):
            transformed = transform_item(item)
            results.append(transformed)

    return results


def validate_item(item):
    """Validate a data item."""
    if item is None:
        return False

    if isinstance(item, int):
        return item > 0

    return True


def transform_item(item):
    """Transform a data item."""
    if isinstance(item, str):
        return item.upper()
    elif isinstance(item, int):
        return item * 2
    else:
        return item


def binary_search(arr, target):
    """Binary search algorithm."""
    left = 0
    right = len(arr) - 1

    while left <= right:
        mid = (left + right) // 2

        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1

    return -1


def count_occurrences(text, char):
    """Count occurrences of a character in text."""
    count = 0
    for c in text:
        if c == char:
            count += 1
    return count


def merge_sorted_lists(list1, list2):
    """Merge two sorted lists."""
    result = []
    i = 0
    j = 0

    while i < len(list1) and j < len(list2):
        if list1[i] < list2[j]:
            result.append(list1[i])
            i += 1
        else:
            result.append(list2[j])
            j += 1

    while i < len(list1):
        result.append(list1[i])
        i += 1

    while j < len(list2):
        result.append(list2[j])
        j += 1

    return result


def main():
    """Main function demonstrating usage."""
    # Test factorial
    fact_result = factorial(5)
    print(f"Factorial: {fact_result}")

    # Test fibonacci
    fib_result = fibonacci(10)
    print(f"Fibonacci: {fib_result}")

    # Test prime
    prime_check = is_prime(17)
    print(f"Is prime: {prime_check}")

    # Test data processing
    data = [1, 2, 3, "hello", None]
    processed = process_data(data)
    print(f"Processed: {processed}")


if __name__ == "__main__":
    main()
