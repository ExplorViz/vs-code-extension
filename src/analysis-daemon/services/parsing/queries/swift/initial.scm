; Entry points
[
  (function_declaration)
  (init_declaration)
  (deinit_declaration)
  (lambda_literal)
] @func

; Decision points
[
  (if_statement)
  (guard_statement)
  (for_statement)
  (while_statement)
  (repeat_while_statement)
  (switch_entry "case")
  (catch_block)
  (ternary_expression)
  (conjunction_expression)
  (disjunction_expression)
  (nil_coalescing_expression)
] @branch

; Comments
[
  (comment)
  (multiline_comment)
] @comment