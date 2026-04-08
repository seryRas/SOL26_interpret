"""komentar xd"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from . import input_model
from .error_codes import ErrorCode
from .exceptions import InterpreterError

Runtime = Any


class Value(ABC):
    """Abstract base for all runtime values."""

    @property
    @abstractmethod
    def type_name(self) -> str:
        """Return the runtime type name for this value."""
        raise NotImplementedError

    @abstractmethod
    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """Handle message send / method invocation.

        `runtime_context` is an opaque execution context provided by the interpreter.
        Implementations should raise appropriate errors for invalid messages
        or argument lists.
        """
        raise NotImplementedError

    def as_bool(self) -> bool:
        """Truthiness for control flow. Override in subclasses where needed."""
        return True

    def __repr__(self) -> str:  # pragma: no cover - convenience only
        return f"<{self.type_name}>"


class IntegerValue(Value):
    """Runtime integer value representing an integral literal."""
    def __init__(self, value: int) -> None:
        self.value = value

    @property
    def type_name(self) -> str:
        """Return the type name `Integer`."""
        return "Integer"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """Dispatch a message sent to this integer."""
        if selector == "asString":
            return StringValue(str(self.value))
        if selector == "asInteger":
            return self
        if selector == "timesRepeat:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG, "timesRepeat: expects one argument")
            return self._times_repeat(arguments[0], runtime_context)



        if len(arguments) != 1:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "expected only single argument")
        if not isinstance(arguments[0], IntegerValue):
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "expected int as second argument")

        if selector == "plus:":
            return IntegerValue(self.value + arguments[0].value)
        if selector == "minus:":
            return IntegerValue(self.value - arguments[0].value)
        if selector == "multiplyBy:":
            return IntegerValue(self.value * arguments[0].value)
        if selector == "divBy:":
            return self._div(arguments[0])
        if selector == "equalTo:":
            return TRUE if self.value == arguments[0].value else FALSE
        if selector == "greaterThan:":
            return TRUE if self.value > arguments[0].value else FALSE

        raise NotImplementedError("Integer message dispatch not implemented")


    def _div(self, other_value: IntegerValue) -> Value:
        if other_value.value == 0:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "division by zero")
        return IntegerValue(self.value // other_value.value)


    def _times_repeat(self, arg: Value, runtime_context: Runtime) -> Value:
        """Execute `arg` (a block-like value) `self.value` times.

        Passes the iteration index (1..n) as an IntegerValue to the block via
        the `value:` message. If `n <= 0` returns `NIL`. If the argument does
        not understand `value:` raise `InterpreterError(INT_DNU)`.
        """
        n = int(self.value)
        if n <= 0:
            return NIL
        result: Value = NIL
        for i in range(1, n + 1):
            try:
                result = arg.send("value:", [IntegerValue(i)], runtime_context)
            except NotImplementedError as e:
                raise InterpreterError(ErrorCode.INT_DNU, "argument does not understand value:") from e
        return result

    def __repr__(self) -> str:
        return f"<Integer {self.value}>"


class StringValue(Value):
    """Runtime string value representing a string literal."""
    def __init__(self, value: str) -> None:
        self.value = value

    @property
    def type_name(self) -> str:
        """Return the type name `String`."""
        return "String"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """Dispatch a message sent to this string."""
        if selector == "print":
            return self._print()

        if selector == "asString":
            return self

        if selector == "asInteger":
            return self._as_integer()

        if selector == "length":
            return IntegerValue(len(self.value))

        if len(arguments) < 1:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "not enough arguments")

        if selector == "concatenateWith:":
            if not isinstance(arguments[0], StringValue):
                return NIL
            return StringValue(self.value + arguments[0].value)

        if selector == "equalTo:":
            if not isinstance(arguments[0], StringValue):
                raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Expected String as in equalTo:")
            return TRUE if self.value == arguments[0].value else FALSE

        if selector == "startsWith:endsBefore:":
            if len(arguments) != 2:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                       "startsWith:endsBefore: expects 2 arguments")

            if (not isinstance(arguments[0], IntegerValue)
                or not isinstance(arguments[1], IntegerValue)):
                return NIL
            return self._starts_with_ends_before(arguments[0], arguments[1])

        raise NotImplementedError("String message dispatch not implemented")


    def _print(self) -> StringValue:
        print(self.value)
        return self


    def _as_integer(self) -> Value:
        try:
            return IntegerValue(int(self.value))
        except ValueError:
            return NIL


    def _starts_with_ends_before(self, first_argument: IntegerValue,
                                 second_argument: IntegerValue) -> Value:

        if first_argument.value <= 0 or second_argument.value <= 0:
            return NIL
        start = first_argument.value - 1
        end = second_argument.value - 1

        if end <= start:
            return StringValue("")

        if start >= len(self.value):
            return StringValue("")

        if end > len(self.value):
            return StringValue(self.value[start:])

        return StringValue(self.value[start:end])


    def __repr__(self) -> str:
        return f"<String {self.value!r}>"


class BooleanValue(Value):
    """Base runtime boolean value for `True` and `False`."""

    def __init__(self, value: bool) -> None:
        self.value = bool(value)

    @property
    def type_name(self) -> str:
        """Return the (generic) type name `Boolean`."""
        return "Boolean"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """Generic boolean dispatch. Concrete `True`/`False` subclasses override this."""
        raise NotImplementedError("Boolean message dispatch not implemented")

    def as_bool(self) -> bool:
        """Return the truth value for control flow."""
        return bool(self.value)

    def __repr__(self) -> str:
        return f"<Boolean {self.value}>"


class TrueValue(BooleanValue):
    """Singleton-like runtime `True` value."""

    def __init__(self) -> None:
        super().__init__(True)

    @property
    def type_name(self) -> str:
        return "True"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """Handle `True` selectors defined in the spec."""
        if selector == "asString":
            return StringValue("true")
        if selector == "not":
            return FALSE
        if selector == "and:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG, "and: expects one argument")
            first_argument = arguments[0]
            try:
                return first_argument.send("value", [], runtime_context)
            except NotImplementedError as e:
                raise InterpreterError(ErrorCode.INT_DNU,
                                       "argument does not understand value") from e
        if selector == "or:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG, "or: expects one argument")
            return TRUE
        if selector == "ifTrue:ifFalse:":
            if len(arguments) != 2:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                       "ifTrue:ifFalse: expects two arguments")
            try:
                return arguments[0].send("value", [], runtime_context)
            except NotImplementedError as e:
                raise InterpreterError(ErrorCode.INT_DNU,
                                        "first argument does not understand value") from e
        if selector == "isBoolean":
            return TRUE
        raise NotImplementedError("True message dispatch not implemented")



class FalseValue(BooleanValue):
    """Singleton-like runtime `False` value."""

    def __init__(self) -> None:
        super().__init__(False)

    @property
    def type_name(self) -> str:
        return "False"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """Handle `False` selectors defined in the spec."""
        if selector == "asString":
            return StringValue("false")
        if selector == "not":
            return TRUE
        if selector == "and:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG, "and: expects one argument")
            return FALSE
        if selector == "or:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG, "or: expects one argument")
            arg = arguments[0]
            try:
                return arg.send("value", [], runtime_context)
            except NotImplementedError as e:
                raise InterpreterError(ErrorCode.INT_DNU,
                                        "argument does not understand value") from e
        if selector == "ifTrue:ifFalse:":
            if len(arguments) != 2:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                        "ifTrue:ifFalse: expects two arguments")
            try:
                return arguments[1].send("value", [], runtime_context)
            except NotImplementedError as e:
                raise InterpreterError(ErrorCode.INT_DNU,
                                        "second argument does not understand value") from e
        if selector == "isBoolean":
            return TRUE
        raise NotImplementedError("False message dispatch not implemented")



class NilValue(Value):
    """Singleton-like runtime representation of `nil`."""
    @property
    def type_name(self) -> str:
        """Return the type name `Nil`."""
        return "Nil"

    def send(self, selector: str, args: list[Value], runtime_context: Runtime) -> Value:
        """Nil does not support messages by default."""
        raise NotImplementedError("Nil has no messages")

    def _as_string(self) -> StringValue:
        return StringValue("nil")

    def as_bool(self) -> bool:
        """Nil is falsy."""
        return False

    def __repr__(self) -> str:
        return "<Nil>"


class BlockValue(Value):
    """Runtime representation of a block/closure.

    Holds the XML model for the block (`input_model.Block`) and an environment
    mapping variable names to `Value` instances. Fill in `send` to support
    invocation (e.g. 'call' selector or a direct call mechanism used by the
    interpreter).
    """

    def __init__(self, block: input_model.Block, env: dict[str, Value] | None = None) -> None:
        """Create a `BlockValue` with the XML `block` model and optional env."""
        self.block = block
        self.env: dict[str, Value] = env or {}

    @property
    def type_name(self) -> str:
        """Return the type name `Block`."""
        return "Block"

    def send(self, selector: str, args: list[Value], runtime_context: Runtime) -> Value:
        """Invoke the block with the given arguments."""
        raise NotImplementedError("Block invocation not implemented")

    def __repr__(self) -> str:  # pragma: no cover - convenience only
        return f"<Block arity={self.block.arity}>"


class ClassDef:
    """Container for class metadata (methods, parent name, etc.).

    Holds the runtime mapping of selector → `BlockValue` for methods.
    """

    def __init__(self, name: str, parent: str | None, methods: dict[str, BlockValue]) -> None:
        """Create a class definition.

        `parent` is the parent class name or `None`.
        """
        self.name = name
        self.parent = parent
        self.methods = methods

    def lookup_method(self, selector: str) -> BlockValue | None:
        """Return the `BlockValue` for `selector` if present, else `None`."""
        return self.methods.get(selector)


class InstanceValue(Value):
    """Runtime instance holding fields and a reference to its class."""

    def __init__(self, class_def: ClassDef) -> None:
        """Create a new instance of `class_def`."""
        self.class_def = class_def
        self.fields: dict[str, Value] = {}

    @property
    def type_name(self) -> str:
        """Return the instance's class name."""
        return self.class_def.name

    def send(self, selector: str, args: list[Value], runtime_context: Runtime) -> Value:
        """Dispatch a message to this instance (lookup on class + inheritance).

        Should bind `self` and invoke the method block.
        """
        raise NotImplementedError("Instance message dispatch not implemented")

    def __repr__(self) -> str:  # pragma: no cover - convenience only
        return f"<Instance {self.class_def.name}>"


class BuiltinFunction(Value):
    """Wrap a Python callable as a runtime builtin function value."""

    def __init__(self, fn: Callable[..., Value], name: str | None = None) -> None:
        """Create a builtin from `fn`."""
        self.fn = fn
        self.name = name or "<builtin>"

    @property
    def type_name(self) -> str:
        """Return the type name `BuiltinFunction`."""
        return "BuiltinFunction"

    def send(self, selector: str, args: list[Value], runtime_context: Runtime) -> Value:
        """Invoke the underlying Python callable with runtime `Value` args."""
        # Convention: call the builtin when it's invoked; selector may be ignored
        return self.fn(*args)

    def __repr__(self) -> str:  # pragma: no cover - convenience only
        return f"<Builtin {self.name}>"


# Singletons required by the language specification
NIL = NilValue()
TRUE = TrueValue()
FALSE = FalseValue()


def literal_to_value(lit: input_model.Literal) -> Value:
    """Convert `input_model.Literal` into a runtime `Value`.

    This is a small helper to centralize literal handling. Implement escaping
    / parsing rules here according to the language spec.
    """
    cid = lit.class_id
    raw = lit.value

    if cid == "Integer":
        try:
            return IntegerValue(int(raw))
        except ValueError as e:
            raise ValueError(f"Invalid integer literal: {raw}") from e
    if cid == "String":
        return StringValue(raw)
    # Singletons for Nil / True / False per specification
    if cid == "Nil":
        return NIL
    if cid == "True":
        return TRUE
    if cid == "False":
        return FALSE

    raise ValueError(f"Unknown literal class: {cid}")


__all__ = [
    "BlockValue",
    "BooleanValue",
    "BuiltinFunction",
    "ClassDef",
    "InstanceValue",
    "IntegerValue",
    "NilValue",
    "StringValue",
    "Value",
    "literal_to_value",
]
