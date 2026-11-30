\ D: fannkuch-redux of test/benchmarks/bench-body.fs section 7 with fa/fpan/fcounts in ALLOCATE memory
\ (x64 under Rosetta 2 is ~13000x slower writing data on a page that holds its code; see sieve-placement).
\ Loaded alone into a fresh session; otherwise the text of bench-body.fs at fb637e3b12 (fannkuch-bench renamed).
10 CONSTANT FNUM
FNUM ALLOCATE THROW CONSTANT fa   fa FNUM + 1- CONSTANT fa-last
FNUM ALLOCATE THROW CONSTANT fpan
FNUM ALLOCATE THROW CONSTANT fcounts

: flip2 ( -- )  fpan C@  fpan 1+ C@  fpan C!  fpan 1+ C! ;
: flip ( n -- )
   DUP fpan +
   SWAP 2/ fpan +  fpan DO  1-  I C@ OVER C@  I C! OVER C!  LOOP
   DROP ;
: flips ( -- n )
   0
   BEGIN  fpan C@ 1 >
   WHILE  1+  fpan C@ 2 = IF flip2 ELSE fpan C@ flip THEN
   REPEAT ;
: 1roll ( -- ) fa C@   fa 1+ C@ fa C!  fa 1+ C! ;
: 2roll ( -- ) fa C@   fa 1+ C@ fa C!  fa 2 + C@ fa 1+ C!  fa 2 +  C! ;
: 3roll ( -- ) fa C@   fa 1+ C@ fa C!  fa 2 + C@ fa 1+ C!  fa 3 + C@  fa 2 + C!  fa 3 + C! ;
: fannkuch ( -- max-flips )
   FNUM 0 DO  I 1+  fa I + C!  LOOP
   0 FNUM
   BEGIN
      fa C@ 1 > IF  fa-last C@ FNUM
                    < IF  fa fpan FNUM CMOVE
                          SWAP  flips MAX  SWAP
                    THEN
               THEN
      BEGIN  DUP 1 >
      WHILE  DUP 1- TUCK fcounts + C!
      REPEAT
      BEGIN  CASE DUP
             1 OF 1roll ENDOF
             2 OF 2roll ENDOF
             3 OF 3roll ENDOF
                    DUP >R  fa C@
                      fa 1+ fa R@ CMOVE
                    fa R> + C!
             ENDCASE
             DUP fcounts +  DUP C@ 1-  DUP ROT C!  0=
      WHILE  1+ DUP FNUM = IF  DROP EXIT  THEN
      REPEAT
   AGAIN ;

: fannkuch-heap-bench ( -- )   fannkuch . ;    \ witness: 38
