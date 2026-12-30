-- Haskell single-line comment

{- Outer Haskell comment
   {- Nested Haskell comment -}
   still outer comment
-}
module Edge where

greet :: Int -> String
greet n =
  let s = "-- not a comment {- neither is this -}"
      e = "escaped \" quote -- still string"
  in if n > 0
       then s
       else case n of
         0 -> e {- trailing block comment -}
         _ -> "neg"
