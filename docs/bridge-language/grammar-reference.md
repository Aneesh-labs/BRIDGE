# BLOL v0.1 Formal Grammar Reference (Lark / EBNF)

```ebnf
Program        := VersionDecl Statement*
VersionDecl    := "blol" STRING_LIT ";"?
Statement      := BindingStmt | OperationStmt
BindingStmt    := "let" LOWER_IDENT "=" OperationExpr ";"?
OperationStmt  := OperationExpr ";"?
OperationExpr  := UPPER_IDENT ArgList? Block?
ArgList        := PrimaryArg ("," PrimaryArg)*
PrimaryArg     := STRING_LIT | RefExpr | ListLit | LOWER_IDENT
Block          := "{" Property* "}"
Property       := LOWER_IDENT ":" Value ","?
Value          := RefExpr | RangeLit | FLOAT_LIT | INT_LIT | BoolLit | STRING_LIT | ListLit | Block | LOWER_IDENT
RefExpr        := LOWER_IDENT "(" RefTarget ("," Property)* ")"
RefTarget      := STRING_LIT | LOWER_IDENT
ListLit        := "[" (Value ("," Value)* ","?)? "]"
RangeLit       := INT_LIT ".." INT_LIT
BoolLit        := "true" | "false"
```

Input size is bounded (default max 64 KB source, max 50 statements, max nesting depth 16) to prevent resource-exhaustion attacks.
