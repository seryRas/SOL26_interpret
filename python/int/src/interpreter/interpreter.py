"""
This module contains the main logic of the interpreter.

IPP: You must definitely modify this file. Bend it to your will.

Author: Ondřej Ondryáš <iondryas@fit.vut.cz>
Author:
"""

import logging
from pathlib import Path
from typing import TextIO

from lxml import etree
from lxml.etree import ParseError
from pydantic import ValidationError

from .error_codes import ErrorCode
from .exceptions import InterpreterError
from .input_model import Program
from .types import BlockValue, ClassDef, InstanceValue, Value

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

    def execute(self, input_io: TextIO) -> None:
        """Executes the currently loaded program, using the provided input stream as standard input."""
        logger.info("Executing program")
        self.io_stream = input_io

        if not self.current_program:
            return

        self._build_classes()

        main_class = self.runtime_classes.get("Main")
        if not main_class or not main_class.lookup_method("run"):
            raise InterpreterError(ErrorCode.SEM_MAIN, "Class Main or method run(...) missing")

        # Create instance of Main and send the run message
        main_inst = InstanceValue(main_class)
        self.dispatch_instance_message(main_inst, "run", [])

    def _build_classes(self) -> None:
        """Construct the runtime class definitions from the AST."""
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
                raise InterpreterError(ErrorCode.INT_OTHER, f"Class {cls_model.name} redefined")

            methods = {}
            for method_model in cls_model.methods:
                if method_model.selector in methods:
                    raise InterpreterError(ErrorCode.INT_OTHER,
                                    f"Method {method_model.selector} is defined more than once")

                expected_arity = method_model.selector.count(":")
                if method_model.selector != "run" and expected_arity != method_model.block.arity:
                     raise InterpreterError(ErrorCode.SEM_ARITY, "Selector arity mismatch")

                methods[method_model.selector] = BlockValue(method_model.block, {})

            self.runtime_classes[cls_model.name] = ClassDef(
                name=cls_model.name,
                parent=cls_model.parent,
                methods=methods
            )

    def dispatch_instance_message(self,receiver: Value, selector: str,
                                  arguments: list[Value]) -> Value:
        """find and call right method of class"""
        name = receiver.type_name
        method = None

        while True:
            processed_class = self.runtime_classes.get(name)
            if processed_class is None:
                break

            method = processed_class.lookup_method(selector)
            if method is not None:
                break

            name_check = processed_class.parent
            if name_check is None:
                break

            name = name_check


        if method is None:
            raise InterpreterError(ErrorCode.INT_OTHER,
                               "Class or its ancestors dont understand the message")
        method_enviroment = {"self": receiver}

        return self.evaluate_block(method.block, method_enviroment, arguments)

    def dispatch_class_message(self, class_name: str, selector: str, args: list[Value]) -> Value:
        # TODO: Implement `new` and `from:`
        raise NotImplementedError("Class message dispatch")

    def evaluate_block(self, xml_block, env: dict, args: list[Value]) -> Value:
        # TODO: Implement interpreting block commands
        raise NotImplementedError("Block evaluation")
