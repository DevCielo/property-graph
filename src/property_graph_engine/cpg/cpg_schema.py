"""
Unified Code Property Graph (CPG) schema.

This module defines the unified node and edge types for the complete property graph
that combines AST, CFG, PDG, and Call Graph information.
"""

from enum import Enum


class CPGNodeType(str, Enum):
    """Unified node types for Code Property Graph."""

    # File/Module level
    MODULE = "module"
    FILE = "file"

    # Code structure
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    PARAMETER = "parameter"
    VARIABLE = "variable"

    # Statements
    STATEMENT = "statement"
    EXPRESSION = "expression"
    RETURN = "return"
    ASSIGNMENT = "assignment"

    # Control flow
    BRANCH = "branch"
    LOOP = "loop"
    BLOCK = "block"

    # Data flow
    DEFINITION = "definition"
    USE = "use"

    # Calls
    CALL_SITE = "call_site"

    # Imports/Exports
    IMPORT = "import"
    EXPORT = "export"

    # Literals and identifiers
    LITERAL = "literal"
    IDENTIFIER = "identifier"

    # Other
    COMMENT = "comment"
    ANNOTATION = "annotation"


class CPGEdgeType(str, Enum):
    """Unified edge types for Code Property Graph."""

    # Structural relationships
    CONTAINS = "contains"  # Module contains function, function contains statement
    DEFINES = "defines"  # Module defines class, function defines variable

    # Control flow
    CONTROL_FLOW = "control_flow"
    TRUE_BRANCH = "true_branch"
    FALSE_BRANCH = "false_branch"
    LOOP_BACK = "loop_back"

    # Data flow
    DATA_FLOW = "data_flow"
    DEF_USE = "def_use"  # Definition to use
    USE_DEF = "use_def"  # Use to definition

    # Call relationships
    CALLS = "calls"  # Function calls another function
    CALLED_BY = "called_by"  # Inverse of calls
    ARGUMENT = "argument"  # Call site argument

    # Import/Export relationships
    IMPORTS = "imports"  # Module imports another module
    IMPORTED_BY = "imported_by"  # Inverse of imports

    # Type relationships
    TYPE_OF = "type_of"  # Variable has type
    INHERITS = "inherits"  # Class inherits from another

    # Reference relationships
    REFERENCES = "references"  # General reference
    DEFINED_BY = "defined_by"  # Variable defined by assignment


# Node property keys
class NodeProperty:
    """Standard property keys for CPG nodes."""

    # Identity
    ID = "id"
    TYPE = "type"
    NAME = "name"

    # Source location
    FILE_PATH = "file_path"
    START_LINE = "start_line"
    END_LINE = "end_line"
    START_COLUMN = "start_column"
    END_COLUMN = "end_column"

    # Code content
    CODE = "code"
    TEXT = "text"

    # Metadata
    IS_ASYNC = "is_async"
    IS_STATIC = "is_static"
    IS_PRIVATE = "is_private"
    PARAMETERS = "parameters"
    RETURN_TYPE = "return_type"
    DOCSTRING = "docstring"

    # Module information
    MODULE_NAME = "module_name"
    PACKAGE_NAME = "package_name"

    # Variable information
    VARIABLE_NAME = "variable_name"
    SCOPE = "scope"


# Edge property keys
class EdgeProperty:
    """Standard property keys for CPG edges."""

    TYPE = "type"
    LABEL = "label"
    ORDER = "order"  # For ordering edges (e.g., call arguments)
    CONDITION = "condition"  # For conditional edges
