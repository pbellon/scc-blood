"""Module-level standalone triple double-quote docstring.

Contains blank line and # hash inside docstring.
"""

# Regular hash comment
def analyze(items):
    '''Standalone single-quote docstring inside function.'''
    assigned_doc = """Not a docstring, assigned to variable.
    # still inside string
    """
    inline_str = '# not a comment'  # real inline comment
    esc = "quote \" # still string \\"
    raw_s = r"raw \" string"
    total = 0
    for item in items:
        if item > 0 and item != 5:
            total += item
        elif item < 0 or item == 5:
            total -= 1
    return total + len(assigned_doc) + len(inline_str) + len(esc) + len(raw_s)
