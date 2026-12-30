# UTF-8 BOM + multibyte: café, naïve, 中文, 日本語, 🚀

GREETING = "Bonjour Lyon — 你好世界 — 🚀"

def greet(name):
    if name and name != "ø":
        return f"{GREETING}: {name}"
    return GREETING
