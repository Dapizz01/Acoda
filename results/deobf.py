def get_unique_elements(my_list):
    return list(set(my_list))


def test_get_unique_elements():
    test_case1 = [1, 1, 1, 1, 1, 1, 1, 1]
    test_case2 = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    correct_result1 = [1]
    correct_result2 = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert get_unique_elements(test_case1) == correct_result1
    assert get_unique_elements(test_case2) == correct_result2


if __name__ == "__main__":
    test_get_unique_elements()
