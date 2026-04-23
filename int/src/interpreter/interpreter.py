"""
This module contains the main logic of the interpreter.

IPP: You must definitely modify this file. Bend it to your will.

Author: Ondřej Ondryáš <iondryas@fit.vut.cz>
Author: Rastislav Šerý
"""

import logging
from pathlib import Path
from typing import TextIO

from lxml import etree
from lxml.etree import ParseError
from pydantic import ValidationError

from .error_codes import ErrorCode
from .exceptions import InterpreterError
from .input_model import Assign, Block, Expr, Program, Send
from .types import (
    FALSE,
    NIL,
    TRUE,
    BlockValue,
    BooleanValue,
    ClassDef,
    ClassReferenceValue,
    Environment,
    FalseValue,
    FoundVariable,
    InstanceValue,
    IntegerValue,
    NilValue,
    StringValue,
    TrueValue,
    Value,
    literal_to_value,
)

logger = logging.getLogger(__name__)


class Interpreter:
    """
    The main interpreter class, responsible for loading the source file and executing the program.
    """

    def __init__(self) -> None:
        self.current_program: Program | None = None
        self.runtime_classes: dict[str, ClassDef] = {}
        self.io_stream: TextIO | None = None

    def load_program(self, source_file_path: Path) -> None:
        """
        Reads the source SOL-XML file and stores it as the target program for this interpreter.
        If any program was previously loaded, it is replaced by the new one.

        IPP: If you wish to run static checks on the program before execution, this is a good place
             to call them from.
        """
        logger.info("Opening source file: %s", source_file_path)
        try:
            xml_tree = etree.parse(source_file_path)
        except ParseError as e:
            raise InterpreterError(
                error_code=ErrorCode.INT_XML, message="Error parsing input XML"
            ) from e
        try:
            self.current_program = Program.from_xml_tree(xml_tree.getroot())  # type: ignore
        except ValidationError as e:
            raise InterpreterError(
                error_code=ErrorCode.INT_STRUCTURE, message="Invalid SOL-XML structure"
            ) from e
        self._run_static_checks()

    def _run_static_checks(self) -> None:
        if not self.current_program:
            return
        for cls_model in self.current_program.classes:
            for method_model in cls_model.methods:
                self._check_block(method_model.block)

    def _check_block(self, block: Block) -> None:
        param_names = set()
        for p in block.parameters:
            if p.name in param_names:
                raise InterpreterError(ErrorCode.SEM_ERROR,
                                       "parameter is redefined")
            param_names.add(p.name)

        for assign in block.assigns:
            self._check_expr(assign.expr)

    def _check_expr(self, expr: Expr) -> None:
        if expr.block is not None:
            self._check_block(expr.block)
        elif expr.send is not None:
            self._check_expr(expr.send.receiver)
            for arg in expr.send.args:
                self._check_expr(arg.expr)

    def execute(self, input_io: TextIO) -> None:
        """
        Executes the currently loaded program, using the provided input stream
                                         as standard input.
        """
        logger.info("Executing program")
        self.io_stream = input_io

        if not self.current_program:
            return

        self._build_classes()

        main_class = self.runtime_classes.get("Main")
        if not main_class or not main_class.lookup_method("run"):
            raise InterpreterError(ErrorCode.SEM_MAIN, "Class Main or method run(...) missing")

        main_inst = InstanceValue(main_class)
        self.dispatch_instance_message(main_inst, "run", [])

    def _build_classes(self) -> None:
        """construct class definitions from AST"""
        self.runtime_classes = {
            "Object": ClassDef("Object", None, {}),
            "Integer": ClassDef("Integer", "Object", {}),
            "String": ClassDef("String", "Object", {}),
            "Block": ClassDef("Block", "Object", {}),
            "Nil": ClassDef("Nil", "Object", {}),
            "True": ClassDef("True", "Object", {}),
            "False": ClassDef("False", "Object", {}),
        }
        if not self.current_program:
            return

        for cls_model in self.current_program.classes:
            if cls_model.name in self.runtime_classes:
                raise InterpreterError(ErrorCode.SEM_ERROR, f"Class {cls_model.name} redefined")

            methods = {}
            for method_model in cls_model.methods:
                if method_model.selector in methods:
                    raise InterpreterError(ErrorCode.SEM_ERROR,
                                    f"{method_model.selector} is defined more than once")

                expected_arity = method_model.selector.count(":")
                if expected_arity != method_model.block.arity:
                     raise InterpreterError(ErrorCode.SEM_ARITY, "Selector arity mismatch")

                methods[method_model.selector] = BlockValue(method_model.block)

            self.runtime_classes[cls_model.name] = ClassDef(
                name=cls_model.name,
                parent=cls_model.parent,
                methods=methods
            )

    def dispatch_instance_message(self,receiver: Value, selector: str, arguments: list[Value],
                    start_class_name: str | None = None, is_super: bool = False) -> Value | None:
        """send message to instance of class"""
        name = start_class_name if start_class_name is not None else receiver.type_name
        method, found_in_class = find_method_in_ancestry_tree(self, name, selector)

        if method is None:
            if isinstance(receiver, InstanceValue):
                res = super(InstanceValue, receiver).send(selector, arguments, self)
            else:
                res = receiver.send(selector, arguments, self)

            if res is not None:
                return res

            if not is_super and selector.count(":") <= 1:

                if selector[-1] == ":" and len(arguments) == 1:
                   return process_setter(self, selector[:-1], arguments[0], receiver)

                if len(arguments) == 0 and selector in receiver.fields:
                    return receiver.fields[selector]

            raise InterpreterError(ErrorCode.INT_DNU,
                               "class or its ancestors dont understand the message")

        method_enviroment = Environment()
        method_enviroment.define_variable("self", receiver)
        method_enviroment.define_variable("__super_start_class", StringValue(found_in_class))

        return self.evaluate_block(method.block, method_enviroment, arguments)

    def dispatch_class_message(self, class_name: str, selector: str,
                               arguments: list[Value]) -> Value:
        """send message to class"""
        checked_class = self.runtime_classes.get(class_name)
        if checked_class is None:
            raise InterpreterError(ErrorCode.SEM_UNDEF, "called class is undefined")

        if selector == "new":
            if len(arguments) != 0:
                raise InterpreterError(ErrorCode.SEM_ARITY)
            return process_new(class_name, checked_class, self)

        if selector == "read" and class_name == "String":
            if len(arguments) != 0:
                raise InterpreterError(ErrorCode.SEM_ARITY)
            return read(self)


        if selector == "from:":
            if len(arguments) != 1:
                raise InterpreterError(ErrorCode.SEM_ARITY)

            source_obj = arguments[0]
            expected_type = get_builtin_ancestor(checked_class, self)
            new_instance: Value = InstanceValue(checked_class)

            if expected_type is not None:
                new_instance = proces_expected_type(expected_type, source_obj)

            new_instance.override_class_name = class_name
            new_instance.fields = source_obj.fields.copy()

            return new_instance

        raise InterpreterError(ErrorCode.SEM_UNDEF, "class obj only knows new and from: messages")




    def evaluate_block(self, xml_block: Block, env: Environment, args: list[Value]) -> Value:
        """process block and return its value"""
        if len(args) != xml_block.arity or len(xml_block.parameters) != xml_block.arity:
            raise InterpreterError(ErrorCode.INT_OTHER,
                                   "number of given parameters is not what it should be")

        local_enviroment = Environment(parent=env)

        for i in range(xml_block.arity):
            local_enviroment.define_parameter(xml_block.parameters[i].name, args[i])

        result: Value = NIL

        for assign in xml_block.assigns:
            result = assign_variable(assign, self, local_enviroment)

        return result


    def evaluate_expression(self, xml_expression: Expr, env: Environment) -> Value:
        """process expression and return its value"""
        if  xml_expression.var is not None:
            var_value = process_var(xml_expression.var.name, env)
            if var_value is None:
                if xml_expression.var.name in {"self", "super"}:
                    raise InterpreterError(ErrorCode.INT_OTHER, "we somehow dont have self?!")
                raise InterpreterError(ErrorCode.SEM_UNDEF, "variable with that name doesnt exist")
            return var_value
        if xml_expression.send is not None:
            receiver = self.evaluate_expression(xml_expression.send.receiver, env)

            arg_values: list[Value] = [self.evaluate_expression(i.expr, env)
                                            for i in xml_expression.send.args]

            super_receiver = False

            if xml_expression.send.receiver.var is not None and\
                xml_expression.send.receiver.var.name == "super":
                super_receiver = True

            if isinstance(receiver, ClassReferenceValue):
                return self.dispatch_class_message(receiver.class_name,
                                                   xml_expression.send.selector, arg_values)

            if super_receiver:
                return do_super_messsage(env, self, receiver, arg_values, xml_expression.send)

            return_value = self.dispatch_instance_message(receiver,
                                                  xml_expression.send.selector, arg_values)
            if return_value is not None:
                return return_value
            raise InterpreterError(ErrorCode.INT_OTHER, "it should be impossible to get here")

        if xml_expression.literal is not None:
            return literal_to_value(xml_expression.literal)

        if xml_expression.block is not None:
            return BlockValue(xml_expression.block, env)

        raise InterpreterError(ErrorCode.INT_OTHER, "given expression was empty")

def process_var(name: str, env: Environment) -> None | Value:
    if name == "self" or name == "super":
        return env.get("self")
    if name == "false":
        return FALSE
    if name == "true":
        return TRUE
    if name == "nil":
        return NIL

    return env.get(name)

def process_new(class_name: str, checked_class: ClassDef, interpreter: Interpreter) -> Value:
    ancestor = get_builtin_ancestor(checked_class, interpreter)

    if ancestor == IntegerValue:
        val: Value = IntegerValue(0)
        val.override_class_name = class_name
        return val
    if ancestor == StringValue:
        val = StringValue("")
        val.override_class_name = class_name
        return val
    if ancestor == BlockValue:
        val = BlockValue(Block(arity=0, parameters=[], assigns=[]), Environment())
        val.override_class_name = class_name
        return val
    if ancestor == NilValue:
        val = NilValue()
        val.override_class_name = class_name
        return val
    if ancestor == FalseValue:
        val = FalseValue()
        val.override_class_name = class_name
        return val
    if ancestor == TrueValue:
        val = TrueValue()
        val.override_class_name = class_name
        return val

    return InstanceValue(checked_class)

def get_builtin_ancestor(checked_class: ClassDef | None, self: Interpreter) -> None | type:
    while checked_class is not None:
        if checked_class.name == "Integer":
            return IntegerValue
        if checked_class.name == "String":
            return StringValue
        if checked_class.name == "Block":
            return BlockValue
        if checked_class.name == "Nil":
            return NilValue
        if checked_class.name == "False":
            return FalseValue
        if checked_class.name == "True":
            return TrueValue
        if checked_class.parent:
            checked_class = self.runtime_classes.get(checked_class.parent)
        else:
            break

    return None

def read(self: Interpreter) -> StringValue:
    if self.io_stream is None:
        raise InterpreterError(ErrorCode.INT_OTHER, "IO stream not available")

    try:
        line = self.io_stream.readline()
        if line.endswith("\n"):
            line = line[:-1]
        return StringValue(line)
    except EOFError:
        return StringValue("")

def proces_expected_type(expected_type: type, source_obj: Value) -> Value:
    if expected_type == IntegerValue:
        if not isinstance(source_obj, IntegerValue):
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Incompatible type")
        return IntegerValue(source_obj.value)
    if expected_type == StringValue:
        if not isinstance(source_obj, StringValue):
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Incompatible type")
        return StringValue(source_obj.value)
    if expected_type == BlockValue:
        if not isinstance(source_obj, BlockValue):
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Incompatible type")
        return BlockValue(source_obj.block, source_obj.env)
    if expected_type == TrueValue:
        if not isinstance(source_obj, BooleanValue) or not source_obj.value:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Incompatible type")
        return TrueValue()
    if expected_type == FalseValue:
        if not isinstance(source_obj, BooleanValue) or source_obj.value:
            raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Incompatible type")
        return FalseValue()

    if not isinstance(source_obj, NilValue):
        raise InterpreterError(ErrorCode.INT_INVALID_ARG, "Incompatible type")
    return NilValue()

def find_method_in_ancestry_tree(interpreter_instance: Interpreter, name: str, selector: str)\
                                                                -> tuple[BlockValue | None, str]:
    while True:
        processed_class = interpreter_instance.runtime_classes.get(name)
        if processed_class is None:
            return None, name
        method = processed_class.lookup_method(selector)
        if method is not None:
            return method, name
        name_check = processed_class.parent
        if name_check is None:
            return None, name
        name = name_check

def process_setter(interpreter: Interpreter, attr_name: str, argument: Value, receiver: Value)\
                                                                                     -> Value:

    if receiver.has_builtin_no_par_method(attr_name):
        raise InterpreterError(ErrorCode.INT_INST_ATTR,
            "atribute name is same as name of method with no parameters")

    class_name: str | None = receiver.type_name

    while class_name:
        class_check = interpreter.runtime_classes.get(class_name)
        if class_check is None:
            break
        if class_check.lookup_method(attr_name) is not None:
            raise InterpreterError(ErrorCode.INT_INST_ATTR,
                "atribute name is same as name of method with no parameters")
        class_name = class_check.parent

    receiver.fields[attr_name] = argument
    return receiver


def assign_variable(assign: Assign, interpreter: Interpreter, local_environment: Environment)\
                                                                                    -> Value:

    result = interpreter.evaluate_expression(assign.expr, local_environment)
    if assign.target.name == "_":
        return result
    assign_result = local_environment.assign(assign.target.name, result)
    if assign_result == FoundVariable.PARAMETER:
        raise InterpreterError(ErrorCode.SEM_COLLISION,
                               "cant assign value to parameter")
    if assign_result == FoundVariable.NONE:
        local_environment.define_variable(assign.target.name, result)
    return result

def do_super_messsage(env: Environment, interpreter: Interpreter, receiver: Value,
                                        arg_values:list[Value], send: Send) -> Value:
    start_class_val = env.get("__super_start_class")
    if not start_class_val or not isinstance(start_class_val, StringValue):
        raise InterpreterError(ErrorCode.INT_OTHER, "super outside of method context")

    owner_class = interpreter.runtime_classes.get(start_class_val.value)
    if owner_class is None or owner_class.parent is None:
        raise InterpreterError(ErrorCode.INT_DNU, "super has no parent class")

    return_value = interpreter.dispatch_instance_message(receiver, send.selector, arg_values,
                                                            owner_class.parent, True)
    if return_value is not None:
        return return_value

    raise InterpreterError(ErrorCode.INT_OTHER,  "it should be impossible to get here")
