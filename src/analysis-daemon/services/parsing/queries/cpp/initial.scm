; Entry points
[
  (function_definition)
  (lambda_expression)
] @func

; Decision points
[
  (if_statement)
  (for_statement)
  (for_range_loop)
  (while_statement)
  (do_statement)
  (case_statement "case")
  (catch_clause)
  (conditional_expression)
  (binary_expression operator: ["&&" "||"])
] @branch

; Comments
(comment) @comment