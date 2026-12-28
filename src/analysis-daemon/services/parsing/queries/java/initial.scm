; Entry points (methods, constructors, lambdas)
[
  (method_declaration)
  (constructor_declaration)
  (compact_constructor_declaration)
  (lambda_expression)
] @func

; Decision points
[
  (if_statement)
  (for_statement)
  (enhanced_for_statement)
  (while_statement)
  (do_statement)
  (catch_clause)
  (ternary_expression)
  (switch_label "case")
  (binary_expression operator: ["&&" "||"])
] @branch

; Comments (for cloc / sloc)
[
  (line_comment)
  (block_comment)
] @comment