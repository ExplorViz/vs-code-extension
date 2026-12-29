; Entry points
(function_definition) @func

; Decision points
[
  (if_statement)
  (for_statement)
  (while_statement)
  (do_statement)
  (case_statement "case")
  (conditional_expression)
  (binary_expression operator: ["&&" "||"])
] @branch

; Comments
(comment) @comment