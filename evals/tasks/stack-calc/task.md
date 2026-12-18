Implement run(program: str) -> list in calc.py: an interpreter for a tiny stack language. Tokens are separated by
whitespace. Integers (possibly negative, like -3) are pushed. Operators: + - * / (integer division truncating toward
zero; division by zero raises ZeroDivisionError), dup, swap, drop, over. "x y over" -> x y x.
"( ... )" is a comment and can span tokens. ": name body ;" defines a word (case-insensitive; later definitions
override earlier ones; a word may use previously defined words and builtins, and redefining a builtin is allowed).
Errors: popping from an empty stack raises IndexError("stack underflow"); unknown words raise NameError.
Return the final stack as a list (bottom first).
