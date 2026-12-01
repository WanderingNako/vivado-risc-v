import java.nio.file.{Files, Paths}
import chisel3._
import circt.stage.ChiselStage
import hardfloat._

class FloatBits(e: Int, s: Int, inputWidth: Int, outputWidth: Int,
    convert: UInt => UInt) extends RawModule {
  val in = IO(Input(UInt(inputWidth.W)))
  val out = IO(Output(UInt(outputWidth.W)))
  out := convert(in)
}

// Rocket's divide/sqrt logic is inline in tile.FPU. Expose the S/D bank
// and its request/kill/result selection without the surrounding FPU.
class RocketDivSqrtBank extends Module {
  val io = IO(new Bundle {
    val request = Input(Bool())
    val kill = Input(Bool())
    val double = Input(Bool())
    val sqrt = Input(Bool())
    val a = Input(UInt(64.W))
    val b = Input(UInt(64.W))
    val roundingMode = Input(UInt(3.W))
    val busy = Output(Bool())
    val valid = Output(Bool())
    val resultDouble = Output(Bool())
    val data = Output(UInt(64.W))
    val flags = Output(UInt(5.W))
  })

  val inValid = io.request && !io.busy
  val killed = RegNext(inValid && io.kill, true.B)
  io.busy := false.B
  io.valid := false.B
  io.resultDouble := DontCare
  io.data := DontCare
  io.flags := DontCare
  for ((exp, sig, double) <- Seq((8, 24, false), (11, 53, true))) {
    val div = withReset(killed) { Module(new DivSqrtFN_small(exp, sig, 0)) }
    div.io.inValid := inValid && (io.double === double.B)
    div.io.sqrtOp := io.sqrt
    div.io.a := io.a(exp + sig - 1, 0)
    div.io.b := io.b(exp + sig - 1, 0)
    div.io.roundingMode := io.roundingMode
    div.io.detectTininess := consts.tininess_afterRounding
    when (!div.io.inReady) { io.busy := true.B }
    when (div.io.outValid_div || div.io.outValid_sqrt) {
      io.valid := !killed
      io.resultDouble := double.B
      io.data := div.io.out
      io.flags := div.io.exceptionFlags
    }
  }
  when (killed) { io.busy := false.B }
}

object EmitFP {
  def main(args: Array[String]): Unit = {
    val dir = Paths.get(args(0))
    Files.createDirectories(dir)
    val manifest = new StringBuilder

    def emit(group: String, id: String)(module: => RawModule): Unit = {
      val fir = ChiselStage.emitCHIRRTL(module)
      val top = "(?m)^circuit (\\S+) :".r.findFirstMatchIn(fir).get.group(1)
      Files.writeString(dir.resolve(s"$id.fir"), fir)
      manifest.append(s"$group\t$id\t$top\n")
    }

    emit("Rocket Chip", "rocket_divsqrt_bank")(new RocketDivSqrtBank)
    val formats = Seq(("f16", 5, 11), ("f32", 8, 24), ("f64", 11, 53))
    for ((f, e, s) <- formats) {
      val w = e + s
      def ieee(name: String)(module: => RawModule): Unit =
        emit("HardFloat IEEE", s"hf_${name}_$f")(module)
      def rec(name: String)(module: => RawModule): Unit =
        emit("HardFloat RecFN", s"hf_${name}_$f")(module)
      def raw(name: String)(module: => RawModule): Unit =
        emit("HardFloat raw", s"hf_${name}_$f")(module)

      ieee("add")(new AddFN(e, s))
      ieee("mul")(new MulFN(e, s))
      ieee("fma")(new MulAddFN(e, s))
      ieee("compare")(new CompareFN(e, s))
      ieee("classify")(new FloatBits(e, s, w, 10, classifyFN(e, s, _)))
      ieee("divsqrt_small")(new DivSqrtFN_small(e, s, 0))

      rec("add_rec")(new AddRecFN(e, s))
      rec("mul_rec")(new MulRecFN(e, s))
      rec("fma_rec")(new MulAddRecFN(e, s))
      rec("compare_rec")(new CompareRecFN(e, s))
      rec("classify_rec")(new FloatBits(e, s, w + 1, 10, classifyRecFN(e, s, _)))
      rec("divsqrt_small_rec")(new DivSqrtRecFN_small(e, s, 0))
      rec("recode")(new FloatBits(e, s, w, w + 1, recFNFromFN(e, s, _)))
      rec("decode")(new FloatBits(e, s, w + 1, w, fNFromRecFN(e, s, _)))

      raw("add_raw")(new AddRawFN(e, s))
      raw("mul_raw")(new MulRawFN(e, s))
      raw("mul_full_raw")(new MulFullRawFN(e, s))
      raw("fma_pre_mul")(new MulAddRecFNToRaw_preMul(e, s))
      raw("fma_post_mul")(new MulAddRecFNToRaw_postMul(e, s))
      raw("divsqrt_raw")(new DivSqrtRawFN_small(e, s, 0))
      raw("divsqrt_rec_to_raw")(new DivSqrtRecFNToRaw_small(e, s, 0))
      raw("round_raw")(new RoundRawFNToRecFN(e, s, 0))
      raw("round_any_raw")(new RoundAnyRawFNToRecFN(e, s + 2, e, s, 0))

      for (i <- Seq(32, 64)) {
        ieee(s"int${i}_to_fn")(new INToFN(i, e, s))
        ieee(s"fn_to_int$i")(new FNToIN(e, s, i))
        rec(s"int${i}_to_rec")(new INToRecFN(i, e, s))
        rec(s"rec_to_int$i")(new RecFNToIN(e, s, i))
      }
      for ((to, te, ts) <- formats if to != f) {
        ieee(s"fn_to_$to")(new FNToFN(e, s, te, ts))
        rec(s"rec_to_$to")(new RecFNToRecFN(e, s, te, ts))
      }
    }

    emit("HardFloat IEEE", "hf_divsqrt_fast_f64")(new DivSqrtF64)
    emit("HardFloat IEEE", "hf_divsqrt_fast_external_mul_f64")(new DivSqrtF64_mulAddZ31(0))
    emit("HardFloat RecFN", "hf_divsqrt_fast_rec_f64")(new DivSqrtRecF64)
    emit("HardFloat RecFN", "hf_divsqrt_fast_rec_external_mul_f64")(new DivSqrtRecF64_mulAddZ31(0))
    emit("HardFloat raw", "hf_divsqrt_fast_rec_to_raw_f64")(new DivSqrtRecF64ToRaw_mulAddZ31)
    emit("HardFloat raw", "hf_mul54")(new Mul54)
    Files.writeString(dir.resolve("manifest.tsv"), manifest.toString)
  }
}
