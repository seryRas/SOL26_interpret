"""Runtime value types, class definitions, and lexical environments for SOL26."""
from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING

from . import input_model
from .error_codes import ErrorCode
from .exceptions import InterpreterError

if TYPE_CHECKING:
    from .interpreter import Interpreter

BUILTIN_FUNCTIONS_NO_PAR = { "asString", "asInteger", "isNumber", "isString", "isBlock",
                                "isNil", "isBoolean", "print", "length", "value", "not"}

class FoundVariable(IntEnum):
    NONE = 0,
    PARAMETER = 1,
    VARIABLE = 2



class Environment:
    """scope for saving variables, parameters and their values"""
    def __init__(self, parent: Environment | None = None) -> None:
        self.vars: dict[str, Value] = {}
        self.parent = parent
        self.params: set[str] = set()

    def define_variable(self, name: str, value: Value) -> None:
        """define variable in current scope"""
        self.vars[name] = value

    def define_parameter(self, name: str, value: Value) -> None:
        """define immutable parameter in current scope"""
        self.vars[name] = value
        self.params.add(name)

    def get(self, name: str) -> Value | None:
        """get variable"""
        current: Environment | None = self
        while current is not None:
            if name in current.vars:
                return current.vars[name]
            current = current.parent
        return None

    def assign(self, name: str, value: Value) -> FoundVariable:
        """assign new value to existing variable"""
        current: Environment | None = self
        while current is not None:
            if name in current.vars:
                if name in current.params:
                    return FoundVariable.PARAMETER
                current.vars[name] = value
                return FoundVariable.VARIABLE
            current = current.parent

        return FoundVariable.NONE


class Value:
    """base for all values"""

    def __init__(self) -> None:
        self.fields: dict[str, Value] = {}
        self.override_class_name: str | None = None
        self.name: str = "Value"

    @property
    def type_name(self) -> str:
        """return type name for this value"""
        return self.name if self.override_class_name is None else self.override_class_name

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """message handling"""

        if selector == "identicalTo:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER)
            return TRUE if arguments[0] is self else FALSE

        if selector == "equalTo:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER)
            return TRUE if arguments[0] is self else FALSE

        if selector == "asString":
            return StringValue("")

        if selector in ("isNumber", "isString", "isBlock", "isNil", "isBoolean"):
            return FALSE

        return None

    def has_builtin_no_par_method(self, attr_name: str) -> bool:
        """Checks if this value has a builtin method with no parameters matching attr_name."""
        if attr_name in ("asString", "isNumber", "isString", "isBlock", "isNil", "isBoolean"):
            return True
        if isinstance(self, StringValue) and attr_name in ("print", "length", "asInteger"):
            return True
        if isinstance(self, IntegerValue) and attr_name == "asInteger":
            return True
        if (self is TRUE or self is FALSE) and attr_name == "not":
            return True
        if isinstance(self, BlockValue) and attr_name == "value":
            return hasattr(self, "block") and self.block.arity == 0

        return False

    def __repr__(self) -> str:
        return f"<{self.type_name}>"


class IntegerValue(Value):
    """integer value representing whole numbers"""
    def __init__(self, value: int) -> None:
        super().__init__()
        self.value = value
        self.name = "Integer"


    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """process message"""
        if selector == "isNumber":
            return TRUE

        if selector == "asString":
            return StringValue(str(self.value))

        if selector == "asInteger":
            return self

        if selector == "timesRepeat:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER,
                                       "timesRepeat: expects one argument")
            return self._times_repeat(arguments[0], interpreter)

        if selector in {"equalTo:", "plus:", "minus:", "multiplyBy:", "divBy:", "greaterThan:"}:
            result = process_single_arg_func(arguments, selector, self)
            if result is not None:
                return result
        return super().send(selector, arguments, interpreter)


    def _div(self, other_value: IntegerValue) -> Value:
        if other_value.value == 0:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "division by zero")
        return IntegerValue(int(self.value / other_value.value))


    def _times_repeat(self, arg: Value, interpreter: Interpreter) -> Value | None:
        if isinstance(arg, BlockValue) and arg.block.arity != 1:
            raise InterpreterError(ErrorCode.INT_DNU,
                    "times repeat expects as parameter instance that understands message 'value:'")
        n = int(self.value)
        if n <= 0:
            return NIL
        result: Value | None = NIL
        for i in range(1, n + 1):
            result = interpreter.dispatch_instance_message(arg, "value:", [IntegerValue(i)])
        return result

    def __repr__(self) -> str:
        return f"<Integer {self.value}>"


class StringValue(Value):
    """string value"""
    def __init__(self, value: str) -> None:
        super().__init__()
        self.value = value
        self.name = "String"

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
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
                raise InterpreterError(ErrorCode.INT_OTHER,
                                       "startsWith:endsBefore: expects 2 arguments")

            if (not isinstance(arguments[0], IntegerValue)
                or not isinstance(arguments[1], IntegerValue)):
                return NIL
            return self._starts_with_ends_before(arguments[0], arguments[1])

        if selector in {"concatenateWith:", "equalTo:"}:
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER, "expected one argument")

            if selector == "concatenateWith:":
                if not isinstance(arguments[0], StringValue):
                    return NIL
                return StringValue(self.value + arguments[0].value)

            if selector == "equalTo:":
                if not isinstance(arguments[0], StringValue):
                    return FALSE
                return TRUE if self.value == arguments[0].value else FALSE


        return super().send(selector, arguments, interpreter)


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
        super().__init__()
        self.value = bool(value)
        self.name = "Boolean"

    def __repr__(self) -> str:
        return f"<Boolean {self.value}>"


class TrueValue(BooleanValue):
    """singleton True value"""

    def __init__(self) -> None:
        super().__init__(True)
        self.name = "True"

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """process messages for true"""
        if selector == "asString":
            return StringValue("true")

        if selector == "not":
            return FALSE

        if selector == "and:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER, "and: expects one argument")
            first_argument = arguments[0]
            return interpreter.dispatch_instance_message(first_argument, "value", [])

        if selector == "or:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER, "or: expects one argument")
            return TRUE

        if selector == "ifTrue:ifFalse:":
            if len(arguments) != 2:
                raise InterpreterError(ErrorCode.INT_OTHER,
                                       "ifTrue:ifFalse: expects two arguments")
            return interpreter.dispatch_instance_message(arguments[0], "value", [])

        if selector == "isBoolean":
            return TRUE
        return super().send(selector, arguments, interpreter)



class FalseValue(BooleanValue):
    """singleton false value"""

    def __init__(self) -> None:
        super().__init__(False)
        self.name = "False"

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """process false messages"""
        if selector == "asString":
            return StringValue("false")

        if selector == "not":
            return TRUE

        if selector == "and:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER, "and: expects one argument")
            return FALSE

        if selector == "or:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER, "or: expects one argument")
            arg = arguments[0]
            return interpreter.dispatch_instance_message(arg, "value", [])

        if selector == "ifTrue:ifFalse:":
            if len(arguments) != 2:
                raise InterpreterError(ErrorCode.INT_OTHER,
                                        "ifTrue:ifFalse: expects two arguments")
            return interpreter.dispatch_instance_message(arguments[1], "value", [])

        if selector == "isBoolean":
            return TRUE

        return super().send(selector, arguments, interpreter)



class NilValue(Value):
    """singleton nil value"""

    def __init__(self) -> None:
        super().__init__()
        self.name = "Nil"


    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """process messages for nil"""
        if selector == "asString":
            return StringValue("nil")
        if selector == "isNil":
            return TRUE
        return super().send(selector, arguments, interpreter)

    def __repr__(self) -> str:
        return "<Nil>"


class BlockValue(Value):
    """representation of block"""

    def __init__(self, block: input_model.Block, env: Environment | None = None) -> None:
        """initialize block"""
        super().__init__()
        self.block = block
        self.env: Environment = env or Environment()
        self.name = "Block"

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """process message to block"""
        if selector == "isBlock":
            return TRUE

        expected_selector = self._arity_processing()
        if selector == expected_selector:
            if len(arguments) != self.block.arity:
                raise InterpreterError(ErrorCode.INT_DNU,
                                       "Block received wrong amount of arguments")
            return interpreter.evaluate_block(self.block, self.env, arguments)

        if selector.startswith("value") and selector.replace("value", "").replace(":", "") == "":
            raise InterpreterError(ErrorCode.INT_DNU,
                                   "Block received message with wrong arity")

        if selector == "whileTrue:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.INT_OTHER,
                                       "whileTrue expects single argument")
            return self._while_true(arguments[0], interpreter)

        return super().send(selector, arguments, interpreter)

    def _arity_processing(self) -> str:
        arity = self.block.arity
        if arity == 0:
            return "value"
        return "value:" * arity

    def _while_true(self, body: Value, interpreter: Interpreter) -> Value | None:
        last_result: Value | None = NIL

        while True:
            #loop condition
            condition_val = interpreter.dispatch_instance_message(self, "value", [])

            if condition_val is not TRUE:
                break

            #block result
            last_result = interpreter.dispatch_instance_message(body, "value", [])

        return last_result



    def __repr__(self) -> str:
        return f"<Block arity={self.block.arity}>"


class ClassReferenceValue(Value):
    """representation of class"""
    def __init__(self, class_name: str) -> None:
        super().__init__()
        self.class_name = class_name
        self.name = "Class"

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """send message to itself"""
        return interpreter.dispatch_class_message(self.class_name, selector, arguments)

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
        super().__init__()
        self.class_def = class_def
        self.name = class_def.name

    def send(self, selector: str, arguments: list[Value], interpreter: Interpreter)-> Value | None:
        """send message to this instance"""
        return interpreter.dispatch_instance_message(self, selector, arguments)

    def __repr__(self) -> str:
        return f"<Instance {self.class_def.name}>"


NIL = NilValue()
TRUE = TrueValue()
FALSE = FalseValue()


def literal_to_value(input_literal: input_model.Literal) -> Value:
    """makes instance from value"""
    class_id = input_literal.class_id
    value = input_literal.value

    if class_id == "Integer":
        try:
            return IntegerValue(int(value))
        except ValueError as e:
            raise InterpreterError(ErrorCode.INT_STRUCTURE, "invalid integer value") from e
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

    raise InterpreterError(ErrorCode.INT_STRUCTURE, f"unknown literal class: {class_id}")


__all__ = [
    "FALSE",
    "NIL",
    "TRUE",
    "BlockValue",
    "BooleanValue",
    "ClassDef",
    "ClassReferenceValue",
    "Environment",
    "InstanceValue",
    "IntegerValue",
    "NilValue",
    "StringValue",
    "Value",
    "literal_to_value",
]


def process_single_arg_func(arguments: list[Value], selector: str, self: IntegerValue)\
                                                                     -> Value | None:
    if len(arguments) != 1:
        raise InterpreterError(ErrorCode.INT_OTHER, "expected only single argument")
    if selector == "equalTo:":
        if isinstance(arguments[0], IntegerValue):
            return TRUE if self.value == arguments[0].value else FALSE
        return FALSE
    if not isinstance(arguments[0], IntegerValue):
        raise InterpreterError(ErrorCode.INT_OTHER, "expected int as second argument")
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

    return None
