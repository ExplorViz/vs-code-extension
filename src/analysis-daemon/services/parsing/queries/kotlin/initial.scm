; Entry points
[
  (function_declaration)
  (secondary_constructor)
  (anonymous_function)
  (lambda_literal)
] @func

; Decision points
[
  (if_expression)
  (when_entry)
  (for_statement)
  (while_statement)
  (do_while_statement)
  (catch_block)
  (binary_expression ["&&" "||" "?:"])
] @branch

; Comments
[
  (line_comment)
  (block_comment)
] @comment