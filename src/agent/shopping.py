shopping_list = []


def add_item(item):
    shopping_list.append(item)
    return f"added {item}. The list is now {shopping_list}"


def get_items():
    return f"The list is {shopping_list}"
