# Reversing a Linked List in Python

## Node Definition

```python
class Node:
    def __init__(self, value, next=None):
        self.value = value
        self.next = next
```

## 1. Iterative Approach (recommended)

Walk the list once and flip each `next` pointer so it points to the previous node.

```python
def reverse_iterative(head):
    prev = None
    current = head
    while current:
        next_node = current.next  # save the rest of the list
        current.next = prev       # flip the pointer
        prev = current            # move prev forward
        current = next_node       # move current forward
    return prev                   # prev is the new head
```

- **Time:** O(n)
- **Space:** O(1)

## 2. Recursive Approach

Reverse the rest of the list, then attach the current node to the end of it.

```python
def reverse_recursive(head):
    if head is None or head.next is None:
        return head
    new_head = reverse_recursive(head.next)
    head.next.next = head  # the next node now points back to head
    head.next = None       # head becomes the tail
    return new_head
```

- **Time:** O(n)
- **Space:** O(n) because of the call stack. Python's default recursion limit is about 1000, so very long lists will fail.

## Helper Functions and Demo

```python
def build_list(values):
    head = None
    for value in reversed(values):
        head = Node(value, head)
    return head


def to_list(head):
    result = []
    while head:
        result.append(head.value)
        head = head.next
    return result


if __name__ == "__main__":
    head = build_list([1, 2, 3, 4, 5])
    print("Original: ", to_list(head))  # [1, 2, 3, 4, 5]

    head = reverse_iterative(head)
    print("Iterative:", to_list(head))  # [5, 4, 3, 2, 1]

    head = reverse_recursive(head)
    print("Recursive:", to_list(head))  # [1, 2, 3, 4, 5] (reversed back)
```

## How the Iterative Version Works

```
Start:   None    1 -> 2 -> 3 -> None
         prev    curr

Step 1:  None <- 1    2 -> 3 -> None
                prev  curr

Step 2:  None <- 1 <- 2    3 -> None
                     prev  curr

Step 3:  None <- 1 <- 2 <- 3    None
                          prev  curr

Done: return prev (3) as the new head
```
