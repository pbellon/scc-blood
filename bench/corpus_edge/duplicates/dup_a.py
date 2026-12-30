# Duplicate payload for -d and DRYness testing
def shared_helper(values):
    acc = 0
    for v in values:
        if v > 0:
            acc += v
    return acc
