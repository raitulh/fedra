# X4 interfaces and arithmetic

The synthesis top for the accelerator alone is `raitul_x4`. The board top is `x4_uart`. The standalone floating-point experiment has its own top `x4_dot`. All three use one rising-edge clock. The accelerator and dot unit use synchronous active-low reset. The board includes an asynchronous-assert, synchronous-release reset synchronizer.

## Dual inference core

A single sequencer issues weights from synchronous on-chip RAM to two cores. Each core has a private feature store, hidden vector and class scores. Eight multipliers issue eight products per core on each active weight row. A registered product feeds a 32-bit accumulator. Each lane initializes its accumulator from the corresponding bias before the first product arrives. The sum wraps modulo 2³², so moving the bias preserves the original arithmetic. Only active rows do useful work. The last class tile may contain padding.

Pulse `start` for one clock while idle with `base`, `count`, `dual`, `format_in` and `reuse` set. A busy start is ignored. Holding start through completion can start another job. Count is 1 through 65,535 and base is a 22-bit **64-bit word index**. A job needs 512 + 32 × count consecutive words. The top accepts jobs that end exactly at word 2²² exclusive. Dual mode pairs adjacent samples and processes an odd tail on core 0. The cores run the same program and share the same weights.

A successful cold load reads 409 words, including the header. Reuse requires `resident` and the same base. The controller cannot notice external writes to cached model memory. Set reuse low after changing the model. Reset clears the resident flag. There is no coherency protocol.

The master holds valid, address, direction and write data until ready. A transaction completes on an edge with both valid and ready high. The target supplies read data and any error on that edge. The host must supply progress or enforce its own timeout. This interface has one outstanding operation. External AXI, DDR, PCIe and HBM controllers are outside this implementation.

`done` and `fault` stay until reset or the next accepted start. Check them even when busy never rose.

| Fault | Meaning |
|---|---|
| 0 | Successful completion when done is high |
| 1 | Count zero, unsupported format or address span overflow |
| 2 | Requested reuse with empty cache or changed base |
| 3 | Invalid header magic, dimensions or shift |
| 4 | Memory transaction failed. Cache invalidated and earlier output writes may remain |
| 5 | Unexpected controller state |

The 32-bit counters start at zero on job acceptance. Elapsed cycles equal accepted reads + accepted writes + wait cycles + compute cycles. Wait cycles count valid requests with ready low. Accepted errors count as transfers. Counters can wrap on extreme stalls. The terminal busy cycle is included. Time spent transferring host packets is outside the count.

### Input and compute pipeline

The external memory protocol and cycle counts are unchanged. The registered address is meaningful only while `mem_valid` is high. For a successful LOAD transfer on edge t, the loader records the core, offset and data together. A stall inserts an invalid slot and older entries keep moving. A reset or an accepted bus error suppresses the current write and discards all pending entries. The job format stays fixed through the drain.

| Edge | Action |
|---|---|
| t | Capture the 64-bit beat from staging RAM |
| t+1 | Write an INT8 word directly, or decode four floating-point lanes |
| t+2 | Align each significand and determine whether to round up |
| t+3 | Register the signed, rounded and saturated INT8 results |
| t+4 | Hold an even FP half or write an odd half with its matching low half |

The internal `x4_quant` port now includes `clk`. The result is visible after three rising edges including the sampling edge. Validity and pairing live in `x4_input`. After the final LOAD edge, PRIME and bias beats 0 through 2 cover the four cycles to the last FP write. Bias beat 3 fetches the first feature word. The first operand pair is registered at position 4.

DRAIN captures the final product and ACCUM adds it to the bias-seeded sum. STORE captures scores or starts hidden scaling. Appending a zero before the right shift yields the rounding bit at bit 0, even for shift zero. Coarse and fine shifts occupy separate stages. The hidden word is written at the first bias beat of the next tile. The score selector registers the candidate and its index together. Its final comparison overlaps the first SAVE word and finishes before the winner is used at word 8. The strict signed comparison preserves the earliest index in a tie. Both cores prefetch result word 0 during PICK. Result words advance only after successful stores and wrap to word 0 at the core boundary.

## Memory image

All bytes are little-endian. Let N be the number of examples, H the hidden width and C the class count. Byte offsets below are relative to 8 × base.

| Offset | Size in bytes | Content |
|---|---:|---|
| 0 | 8 | Header with bits 63…24 equal to 0x58344D4C01, then C, H and shift in descending 8-bit fields |
| 8 | 3,264 | Six tiles of 544 bytes. Four hidden tiles and two class tiles |
| 3,272 | 824 | Reserved up to byte 4096 |
| 4,096 + 128 × i | 128 | Feature slot i for 0 ≤ i < N |
| 4,096 + 128 × (N + i) | 128 | Result slot i |

Each tile contains eight signed 32-bit biases, followed by 64 rows of eight signed weight bytes. The compiler pads unused weights, rows, classes and tiles with zero. Stored weights are input-major, with each row advancing one input feature. Supported H is 8, 16, 24 or 32. C is 1 through 16. The unsigned right shift s is 0 through 31.

Input format 0 uses 64 signed INT8 bytes followed by 64 ignored bytes. Formats 1 and 2 use 64 binary16 and bfloat16 values respectively. Supply scaled feature values. The digit model uses 4 × pixel − 32 for pixels in [0,16]. Conversion rounds to nearest with ties to even and clamps to [−128,127]. NaN maps to zero, infinities saturate. The compiler stores BF16 by rounding a binary32 value to nearest with ties to even.

Both layers use signed INT8 products, INT32 sums and biases with two’s-complement wrap. The hidden layer clamps negative values to 0. For a nonnegative value v with s > 0, it computes min(127, floor((v + 2^(s−1)) / 2^s)). A zero shift omits the offset and division. The second layer returns signed scores. A tie goes to the lowest class index.

Result bytes 0–63 hold 16 signed INT32 scores, 64–71 hold the winning class as an unsigned 64-bit word, and 72–103 hold 32 unsigned hidden activations. Inactive positions are zero. The last 24 bytes are untouched. The simulation fills untouched space with 0xA5 and checks for accidental writes. The UART driver reads back the 104 active bytes.

## Independent mixed-format dot unit

On each `in_valid && in_ready` edge, present two 16-bit operands and one format bit for the pair. Choose 0 for binary16 or 1 for bfloat16. The format may change between pairs. Raise `last` with the last pair. The FP32 result and length error stay stable while out_valid is high until out_ready. Reset cancels a partial vector.

The smallest positive BF16 subnormal is 2^−133. Every input product is an integer multiple of 2^−266. The 544-bit signed accumulator uses this unit. A finite operand’s magnitude is below 2^128, so a sum of up to 65,535 products has magnitude below 2^272 and fits. A single multiplier feeds a rotating adder over seventeen 32-bit words. A normal finite pair takes one acceptance cycle and 17 add cycles. Finishing also requires sign handling, alignment and rounding. This area-oriented implementation does not accept a new finite pair every clock.

The final value rounds once to binary32 with ties to even, including gradual underflow and signed overflow to infinity. Exact zero produces +0. A NaN, an infinity times zero, or opposite infinities produce 0x7FC00000. The 65,535th pair without last terminates the job with that NaN and length_error. Acknowledge the error before starting a fresh vector. Exact accumulation can give a different result from rounding each partial sum to FP32.
