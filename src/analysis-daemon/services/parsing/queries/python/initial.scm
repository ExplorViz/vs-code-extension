; Entry points (def / async def, lambda)
[
  (function_definition)
  (lambda)
] @func

; Decision points
[
  (if_statement)
  (elif_clause)
  (for_statement)
  (while_statement)
  (except_clause)
  (conditional_expression)
  (case_clause)
  (if_clause)
  (boolean_operator)
] @branch

; Line comments (# ...) and standalone docstrings / multiline comment strings
(comment) @comment
(expression_statement (string) @comment)