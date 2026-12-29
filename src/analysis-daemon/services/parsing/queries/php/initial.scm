; Entry points
[
  (function_definition)
  (method_declaration)
  (anonymous_function)
  (arrow_function)
] @func

; Decision points
[
  (if_statement)
  (else_if_clause)
  (for_statement)
  (foreach_statement)
  (while_statement)
  (do_statement)
  (case_statement)
  (match_conditional_expression)
  (catch_clause)
  (conditional_expression)
  (binary_expression operator: ["&&" "||" "??"])
] @branch

; Comments
(comment) @comment