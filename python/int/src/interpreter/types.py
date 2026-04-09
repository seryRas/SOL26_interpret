"""komentar xd"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from . import input_model
from .error_codes import ErrorCode
from .exceptions import InterpreterError

Runtime = Any


class Value(ABC):
    """base for all values"""

    @property
    @abstractmethod
    def type_name(self) -> str:
        """return type name for this value"""
        raise NotImplementedError

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """message handling"""

        if selector == "identicalTo":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG)
            return TRUE if arguments[0] is self else FALSE

        if selector == "equalTo":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG)
            return TRUE if arguments[0] is self else FALSE

        if selector == "asString":
            return StringValue("")

        if selector in ("isNumber", "isString", "isBlock", "isNil", "isBoolean"):
            return FALSE
        raise InterpreterError(ErrorCode.INT_DNU, f"Message not understood: {selector}")

    def as_bool(self) -> bool:
        """truth value"""
        return True

    def __repr__(self) -> str:
        return f"<{self.type_name}>"


class IntegerValue(Value):
    """integer value representing whole numbers"""
    def __init__(self, value: int) -> None:
        self.value = value

    @property
    def type_name(self) -> str:
        """return the type name of integer"""
        return "Integer"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """process message"""
        if selector == "isNumber":
            return TRUE
        if selector == "asString":
            return StringValue(str(self.value))
        if selector == "asInteger":
            return self
        if selector == "timesRepeat:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                       "timesRepeat: expects one argument")
            return self._times_repeat(arguments[0], runtime_context)



        if len(arguments) != 1:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "expected only single argument")
        if selector == "equalTo:":
            if isinstance(arguments[0], IntegerValue):
                return TRUE if self.value == arguments[0].value else FALSE

            return FALSE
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
        if selector == "greaterThan:":
            return TRUE if self.value > arguments[0].value else FALSE

        return super().send(selector, arguments, runtime_context)


    def _div(self, other_value: IntegerValue) -> Value:
        if other_value.value == 0:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "division by zero")
        return IntegerValue(int(self.value / other_value.value))


    def _times_repeat(self, arg: Value, runtime_context: Runtime) -> Value:
        n = int(self.value)
        if n <= 0:
            return NIL
        result: Value = NIL
        for i in range(1, n + 1):
            try:
                result = arg.send("value:", [IntegerValue(i)], runtime_context)
            except NotImplementedError as e:
                raise InterpreterError(ErrorCode.INT_DNU,
                                       "argument does not understand value:") from e
        return result

    def __repr__(self) -> str:
        return f"<Integer {self.value}>"


class StringValue(Value):
    """string value"""
    def __init__(self, value: str) -> None:
        self.value = value

    @property
    def type_name(self) -> str:
        """return the type name"""
        return "String"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """process message"""
        if selector == "isString":
            return TRUE

        if selector == "print":
            return self._print()

        if selector == "asString":
            return self

        if selector == "asInteger":
            return self._as_integer()

        if selector == "length":
            return IntegerValue(len(self.value))

        if selector == "startsWith:endsBefore:":
            if len(arguments) != 2:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                       "startsWith:endsBefore: expects 2 arguments")

            if (not isinstance(arguments[0], IntegerValue)
                or not isinstance(arguments[1], IntegerValue)):
                return NIL
            return self._starts_with_ends_before(arguments[0], arguments[1])

        if len(arguments) != 1:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "expected one argument")

        if selector == "concatenateWith:":
            if not isinstance(arguments[0], StringValue):
                return NIL
            return StringValue(self.value + arguments[0].value)

        if selector == "equalTo:":
            if not isinstance(arguments[0], StringValue):
                return FALSE
            return TRUE if self.value == arguments[0].value else FALSE


        return super().send(selector, arguments, runtime_context)


    def _print(self) -> StringValue:
        print(self.value, end="")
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
    """boolean value used only in TRUE and FALSE"""

    def __init__(self, value: bool) -> None:
        self.value = bool(value)

    @property
    def type_name(self) -> str:
        """return the type name"""
        return "Boolean"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """process message wont be used, overriden by TRUE and FALSE"""
        return super().send(selector, arguments, runtime_context)
    def as_bool(self) -> bool:
        """return the truth value"""
        return bool(self.value)

    def __repr__(self) -> str:
        return f"<Boolean {self.value}>"


class TrueValue(BooleanValue):
    """singleton True value"""

    def __init__(self) -> None:
        super().__init__(True)

    @property
    def type_name(self) -> str:
        return "True"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """process messages for true"""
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
        return super().send(selector, arguments, runtime_context)



class FalseValue(BooleanValue):
    """singleton false value"""

    def __init__(self) -> None:
        super().__init__(False)

    @property
    def type_name(self) -> str:
        return "False"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """process false messages"""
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
        return super().send(selector, arguments, runtime_context)



class NilValue(Value):
    """singleton nil value"""
    @property
    def type_name(self) -> str:
        """return nil type name"""
        return "Nil"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """messages processig fo nil"""
        if selector == "asString":
            return StringValue("nil")
        if selector == "isNil":
            return TRUE
        return super().send(selector, arguments, runtime_context)

    def as_bool(self) -> bool:
        """return bool value for nil"""
        return False

    def __repr__(self) -> str:
        return "<Nil>"


class BlockValue(Value):
    """representation of block"""

    def __init__(self, block: input_model.Block, env: dict[str, Value] | None = None) -> None:
        """initialize block"""
        self.block = block
        self.env: dict[str, Value] = env or {}

    @property
    def type_name(self) -> str:
        """return block type name"""
        return "Block"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """process message to block"""
        if selector == "isBlock":
            return TRUE

        expected_selector = self._arity_processing()
        if selector == expected_selector:
            if len(arguments) != self.block.arity:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                       "Block received wrong amount of arguments")
            return runtime_context.evaluate_block(self.block, self.env, arguments)

        if selector == "whileTrue:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_INVALID_ARG,
                                       "whileTrue expects single argument")
            return self._while_true(arguments[0], runtime_context)

        return super().send(selector, arguments, runtime_context)

    def _arity_processing(self):
        arity = self.block.arity
        if arity == 0:
            return "value"
        return "value:" * arity

    def _while_true(self, body, runtime_context) -> Value:
        last_result = NIL

        while True:
            #loop condition
            condition_val = self.send("value", [], runtime_context)

            if condition_val is not TRUE:
                break

            #block result
            last_result = body.send("value", [], runtime_context)

        return last_result



    def __repr__(self) -> str:  # pragma: no cover - convenience only
        return f"<Block arity={self.block.arity}>"


class ClassReferenceValue(Value):
    """representation of class"""
    def __init__(self, class_name: str) -> None:
        self.class_name = class_name

    @property
    def type_name(self) -> str:
        """return type name class."""
        return "Class"

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """send message to itself"""
        return runtime_context.dispatch_class_message(self.class_name, selector, arguments)

    def __repr__(self) -> str:
        return f"<ClassRef {self.class_name}>"


class ClassDef:
    """class data"""

    def __init__(self, name: str, parent: str | None, methods: dict[str, BlockValue]) -> None:
        """init class data storage"""
        self.name = name
        self.parent = parent
        self.methods = methods

    def lookup_method(self, selector: str) -> BlockValue | None:
        """return method looked for or none"""
        return self.methods.get(selector)


class InstanceValue(Value):
    """instance of class"""

    def __init__(self, class_def: ClassDef) -> None:
        """make new instance of class"""
        self.class_def = class_def
        self.fields: dict[str, Value] = {}

    @property
    def type_name(self) -> str:
        """return the classname of instance"""
        return self.class_def.name

    def send(self, selector: str, arguments: list[Value], runtime_context: Runtime) -> Value:
        """send message to this instance"""
        return runtime_context.dispatch_instance_message(self, selector, arguments)

    def __repr__(self) -> str:
        return f"<Instance {self.class_def.name}>"


NIL = NilValue()
TRUE = TrueValue()
FALSE = FalseValue()


def literal_to_value(input_literal: input_model.Literal) -> Value:
    """makes class from input"""
    class_id = input_literal.class_id
    value = input_literal.value

    if class_id == "Integer":
        try:
            return IntegerValue(int(value))
        except ValueError as e:
            raise ValueError(f"Invalid integer literal: {value}") from e
    if class_id == "String":
        return StringValue(value)
    if class_id == "Nil":
        return NIL
    if class_id == "True":
        return TRUE
    if class_id == "False":
        return FALSE
    if class_id == "class":
        return ClassReferenceValue(value)

    raise ValueError(f"unknown literal class: {class_id}")


__all__ = [
    "BlockValue",
    "BooleanValue",
    "ClassDef",
    "ClassReferenceValue",
    "InstanceValue",
    "IntegerValue",
    "NilValue",
    "StringValue",
    "Value",
    "literal_to_value",
]
