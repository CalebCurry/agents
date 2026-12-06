shopping_list = []


def add_items(items):
    shopping_list.extend(items)
    return f"added {items}. The list is now {shopping_list}"


def get_items():
    return f"The list is {shopping_list}"
