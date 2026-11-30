\ ============================================================================
\ bench-body.fs -- portable ANS-Forth micro-benchmark body
\ ----------------------------------------------------------------------------
\ Shared, unmodified across iForth, gforth, and SP-Forth (spf4). The only
\ per-system code is the timing shim (shim-iforth.fs / shim-gforth.fs /
\ shim-spf.fs) prepended to this file, which must define:
\     TIME ( xt -- )   EXECUTE the xt and print elapsed MICROSECONDS.
\
\ Each benchmark also prints a correctness witness (prime count, fib value,
\ sorted endpoints, float sum, ...) so the systems can be cross-checked for
\ identical results, not just timed. Kept to the common ANS subset of all three
\ (THEN not ENDIF; explicit "2 +" not 2+; "1e0 FSWAP F/" not 1/F).
\ See docs/07-experiments/gforth-benchmark-comparison.md (EXP-PERF-001).
\ ============================================================================

\ ===== 1. Sieve of Eratosthenes (BYTE benchmark; integer + memory) =========
8190 CONSTANT sz
CREATE flags sz ALLOT

: do-sieve ( -- primes )
   flags sz 1 FILL
   0
   sz 0 DO
      flags I + C@ IF
         I DUP + 3 +               \ prime = 2i+3, first multiple index
         BEGIN DUP sz < WHILE
            0 OVER flags + C!
            I DUP + 3 + +
         REPEAT DROP
         1+
      THEN
   LOOP ;

: sieve-bench ( -- )   3000 0 DO do-sieve DROP LOOP  do-sieve . ;

\ ===== 2. Recursive Fibonacci (call / return overhead) =====================
: fib ( n -- f )
   DUP 2 < IF DROP 1
   ELSE DUP 1- RECURSE SWAP 2 - RECURSE + THEN ;

: fib-bench ( -- )   34 fib . ;

\ ===== 3. Bubble sort (array; branches + memory traffic) ===================
5000 CONSTANT nel
CREATE arr nel CELLS ALLOT

: fill-arr ( -- )                  \ descending fill = worst case
   nel 0 DO  nel I -  arr I CELLS + !  LOOP ;

: cswap ( a1 a2 -- )   2DUP @ SWAP @  ROT ! SWAP ! ;

: bubble ( -- )
   nel 1- 0 DO
      nel 1- I - 0 DO
         arr I CELLS +  DUP CELL+   ( a b )
         OVER @ OVER @ > IF cswap ELSE 2DROP THEN
      LOOP
   LOOP ;

: bubble-bench ( -- )   fill-arr bubble  arr @ .  arr nel 1- CELLS + @ . ;

\ ===== 4. Floating-point accumulation (FPU throughput) =====================
: fp-bench ( -- )
   0e
   20000000 0 DO  1e F+  LOOP
   F. ;

\ ---- shared float-array accessors (for matmul / n-body) -------------------
: p@ ( arr i -- ) ( F: -- x )   FLOATS + F@ ;
: p! ( arr i -- ) ( F: x -- )   FLOATS + F! ;

\ ===== 5. Matrix multiply, 200x200 float (FMA + memory, ~8M ops) ===========
200 CONSTANT MN
CREATE mA MN MN * FLOATS ALLOT
CREATE mB MN MN * FLOATS ALLOT
CREATE mC MN MN * FLOATS ALLOT
VARIABLE rv  VARIABLE cv

: m! ( base r c -- ) ( F: x -- )   SWAP MN * +  FLOATS +  F! ;
: m@ ( base r c -- ) ( F: -- x )   SWAP MN * +  FLOATS +  F@ ;

: init-mats ( -- )                  \ A[r,c]=r+c+1, B[r,c]=r-c  (r=J, c=I)
   MN 0 DO  MN 0 DO
      J I + 1+  S>F   mA J I m!
      J I -     S>F   mB J I m!
   LOOP  LOOP ;

: matmul ( -- )
   MN 0 DO  I rv !
      MN 0 DO  I cv !
         0e0
         MN 0 DO  mA rv @ I m@  mB I cv @ m@  F*  F+  LOOP
         mC rv @ cv @ m!
      LOOP
   LOOP ;

: matmul-bench ( -- )   init-mats matmul   \ witness: C[0,0] C[N-1,N-1]
   mC 0 0 m@ F.  mC MN 1- MN 1- m@ F. ;

\ ===== 6. N-body, 5 bodies x 200000 steps (float + FSQRT) ==================
\ Classic Computer-Language-Benchmarks-Game system; initial energy is the
\ well-known -0.169075164. (Body index i = outer loop J, j = inner loop I.)
5 CONSTANT NB
CREATE bx NB FLOATS ALLOT   CREATE by NB FLOATS ALLOT   CREATE bz NB FLOATS ALLOT
CREATE bvx NB FLOATS ALLOT  CREATE bvy NB FLOATS ALLOT  CREATE bvz NB FLOATS ALLOT
CREATE bm NB FLOATS ALLOT
FVARIABLE SOLAR   FVARIABLE DPY
FVARIABLE dx FVARIABLE dy FVARIABLE dz
FVARIABLE dsq FVARIABLE dist FVARIABLE mag FVARIABLE dtv
FVARIABLE px FVARIABLE py FVARIABLE pz

: init-consts ( -- )
   3.947841760435743e+01 SOLAR F!      \ 4*pi^2
   365.24e0 DPY F! ;

: offset-momentum ( -- )
   0e0 px F!  0e0 py F!  0e0 pz F!
   NB 0 DO
      px F@  bvx I p@ bm I p@ F* F+  px F!
      py F@  bvy I p@ bm I p@ F* F+  py F!
      pz F@  bvz I p@ bm I p@ F* F+  pz F!
   LOOP
   px F@ FNEGATE SOLAR F@ F/  bvx 0 p!
   py F@ FNEGATE SOLAR F@ F/  bvy 0 p!
   pz F@ FNEGATE SOLAR F@ F/  bvz 0 p! ;

: init-bodies ( -- )
   init-consts
   0e0 bx 0 p! 0e0 by 0 p! 0e0 bz 0 p!         \ Sun
   0e0 bvx 0 p! 0e0 bvy 0 p! 0e0 bvz 0 p!  SOLAR F@ bm 0 p!
    4.841431442464721e+00  bx 1 p!             \ Jupiter
   -1.1603200440274284e+00  by 1 p!
   -1.0362204447112311e-01 bz 1 p!
    1.660076642744037e-03 DPY F@ F* bvx 1 p!
    7.699011184197404e-03 DPY F@ F* bvy 1 p!
   -6.90460016972063e-05 DPY F@ F* bvz 1 p!
    9.547919384243266e-04 SOLAR F@ F* bm 1 p!
    8.34336671824458e0  bx 2 p!             \ Saturn
    4.124798564124305e+00  by 2 p!
   -4.035234171143214e-01 bz 2 p!
   -2.767425107268624e-03 DPY F@ F* bvx 2 p!
    4.998528012349172e-03 DPY F@ F* bvy 2 p!
    2.3041729757376393e-05 DPY F@ F* bvz 2 p!
    2.858859806661308e-04 SOLAR F@ F* bm 2 p!
    1.2894369562139131e+01  bx 3 p!             \ Uranus
   -1.5111151401698631e+01  by 3 p!
   -2.2330757889265573e-01 bz 3 p!
    2.964601375647616e-03 DPY F@ F* bvx 3 p!
    2.3784717395948095e-03 DPY F@ F* bvy 3 p!
   -2.9658956854023756e-05 DPY F@ F* bvz 3 p!
    4.366244043351563e-05 SOLAR F@ F* bm 3 p!
    1.5379697114850917e+01  bx 4 p!             \ Neptune
   -2.5919314609987964e+01  by 4 p!
    1.7925877295037118e-01 bz 4 p!
    2.6806777249038932e-03 DPY F@ F* bvx 4 p!
    1.628241700382423e-03 DPY F@ F* bvy 4 p!
   -9.515922545197159e-05 DPY F@ F* bvz 4 p!
    5.1513890204661145e-05 SOLAR F@ F* bm 4 p!
   offset-momentum ;

: advance ( F: dt -- )
   dtv F!
   NB 0 DO
      NB I 1+ ?DO                          \ pairs (i=J, j=I)
         bx J p@ bx I p@ F- dx F!
         by J p@ by I p@ F- dy F!
         bz J p@ bz I p@ F- dz F!
         dx F@ dx F@ F*  dy F@ dy F@ F* F+  dz F@ dz F@ F* F+  dsq F!
         dsq F@ FSQRT dist F!
         dtv F@  dsq F@ dist F@ F*  F/  mag F!
         bvx J p@  dx F@ bm I p@ F* mag F@ F* F-  bvx J p!
         bvy J p@  dy F@ bm I p@ F* mag F@ F* F-  bvy J p!
         bvz J p@  dz F@ bm I p@ F* mag F@ F* F-  bvz J p!
         bvx I p@  dx F@ bm J p@ F* mag F@ F* F+  bvx I p!
         bvy I p@  dy F@ bm J p@ F* mag F@ F* F+  bvy I p!
         bvz I p@  dz F@ bm J p@ F* mag F@ F* F+  bvz I p!
      LOOP
   LOOP
   NB 0 DO
      bx I p@  bvx I p@ dtv F@ F* F+  bx I p!
      by I p@  bvy I p@ dtv F@ F* F+  by I p!
      bz I p@  bvz I p@ dtv F@ F* F+  bz I p!
   LOOP ;

: energy ( F: -- e )
   0e0
   NB 0 DO
      bvx I p@ FDUP F*  bvy I p@ FDUP F* F+  bvz I p@ FDUP F* F+
      bm I p@ F*  0.5e0 F*  F+
      NB I 1+ ?DO
         bx J p@ bx I p@ F- FDUP F*
         by J p@ by I p@ F- FDUP F* F+
         bz J p@ bz I p@ F- FDUP F* F+
         FSQRT
         bm J p@ bm I p@ F* FSWAP F/
         F-
      LOOP
   LOOP ;

: nbody-bench ( -- )                 \ witness: energy before/after 200000 steps
   init-bodies
   energy F.
   200000 0 DO  0.01e0 advance  LOOP
   energy F. ;

\ ===== 7. fannkuch-redux (from examples/benchmar/fannkuch.frt, I/O stripped) =
\ Computer-Language-Benchmarks-Game shootout; Pfannkuchen(10) = 38.
\ Note: 2+ (Forth-83) is not ANS and absent in gforth, so we write "2 +".
10 CONSTANT FNUM
CREATE fa      FNUM ALLOT   fa FNUM + 1- CONSTANT fa-last
CREATE fpan    FNUM ALLOT
CREATE fcounts FNUM ALLOT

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

: fannkuch-bench ( -- )   fannkuch . ;    \ witness: 38

\ ===== 8. spectral-norm (from examples/benchmar/spectralnorm.frt) ===========
\ CLBG shootout; power method, N=500 -> ~1.2742241 (converges toward 1.274224153).
500 CONSTANT SNUM
CREATE su SNUM FLOATS ALLOT
CREATE sv SNUM FLOATS ALLOT
CREATE stmp SNUM FLOATS ALLOT

: A@ ( i j -- ) ( F: -- f )   OVER + DUP 1+ * 2/ + 1+  S>F  1e0 FSWAP F/ ;   \ 1/F (portable; SPF lacks 1/F)
: A* ( out in -- )
   SNUM 0 DO
      0e
      SNUM 0 DO  DUP I FLOATS + F@  J I A@ F* F+  LOOP
      OVER I FLOATS + F!
   LOOP  2DROP ;
: At* ( out in -- )
   SNUM 0 DO
      0e
      SNUM 0 DO  DUP I FLOATS + F@  I J A@ F* F+  LOOP
      OVER I FLOATS + F!
   LOOP  2DROP ;
: AtA* ( out in -- )   stmp DUP ROT A* At* ;
: init-u ( -- )   SNUM 0 DO  1e su I FLOATS + F!  LOOP ;
: approx ( F: -- f )
   10 0 DO  sv su AtA*  su sv AtA*  LOOP
   0e 0e
   SNUM 0 DO
      FSWAP su I FLOATS + F@ sv I FLOATS + F@ F* F+
      FSWAP sv I FLOATS + F@ FDUP F* F+
   LOOP
   F/ FSQRT ;

: spectral-bench ( -- )   init-u approx  9 set-precision F. ;   \ witness: ~1.2742241

\ ===== Runner =============================================================
: run-all ( -- )
   CR ." sieve    us: "  ['] sieve-bench    TIME
   CR ." fib      us: "  ['] fib-bench      TIME
   CR ." bubble   us: "  ['] bubble-bench   TIME
   CR ." fp       us: "  ['] fp-bench       TIME
   CR ." matmul   us: "  ['] matmul-bench   TIME
   CR ." nbody    us: "  ['] nbody-bench    TIME
   CR ." fannkuch us: "  ['] fannkuch-bench TIME
   CR ." spectral us: "  ['] spectral-bench TIME
   CR ;
