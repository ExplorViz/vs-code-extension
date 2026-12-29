; Entry points
[
  (function_item)
  (closure_expression)
] @func

; Decision points
[
  (if_expression)
  (for_expression)
  (while_expression)
  (loop_expression)
  (match_arm)
  (binary_expression operator: ["&&" "||"])
] @branch

; Comments 
[
  (line_comment)
  (block_comment)
] @comment