# Unique file sharing some exact lines with dup_a.py
def distinct_helper(values):
    acc = 0
    for v in values:
        if v > 0:
            acc += v * 2
    return acc
