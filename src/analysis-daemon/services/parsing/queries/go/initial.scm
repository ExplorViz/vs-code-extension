; Entry points
[
  (function_declaration)
  (method_declaration)
  (func_literal)
] @func

; Decision points
[
  (if_statement)
  (for_statement)
  (expression_case)
  (type_case)
  (communication_case)
  (binary_expression operator: ["&&" "||"])
] @branch

; Comments
(comment) @comment