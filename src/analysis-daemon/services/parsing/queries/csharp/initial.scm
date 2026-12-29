; Entry points
[
  (method_declaration)
  (constructor_declaration)
  (destructor_declaration)
  (operator_declaration)
  (conversion_operator_declaration)
  (local_function_statement)
  (lambda_expression)
  (anonymous_method_expression)
] @func

; Decision points
[
  (if_statement)
  (for_statement)
  (foreach_statement)
  (while_statement)
  (do_statement)
  (catch_clause)
  (conditional_expression)
  (switch_expression_arm)
  (binary_expression operator: ["&&" "||" "??"])
] @branch

(switch_section "case" @branch)

; Comments
[
  (comment)
  (documentation_comment)
] @comment