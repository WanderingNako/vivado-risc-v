#include <asm/unistd.h>
#include "include/gemmini.h"

_Static_assert(DIM == 4, "This smoke test uses 4x4 Gemmini tiles");
_Static_assert(sizeof(elem_t) == 1, "This smoke test uses int8 elements");

static struct {
    elem_t a[DIM][DIM] __attribute__((aligned(64)));
    elem_t b[DIM][DIM] __attribute__((aligned(64)));
    volatile elem_t c[DIM][DIM] __attribute__((aligned(64)));
} dma = {
    .a = {
        { 1,  2,  3,  4},
        {-1, -2, -3, -4},
        { 5,  6,  7,  8},
        {-5, -6, -7, -8},
    },
    .b = {
        {0, 2, 0, 0},
        {0, 0, 2, 0},
        {0, 0, 0, 2},
        {2, 0, 0, 0},
    },
};

static inline long linux_syscall(long number, long arg0, long arg1, long arg2)
{
    register long a0 asm("a0") = arg0;
    register long a1 asm("a1") = arg1;
    register long a2 asm("a2") = arg2;
    register long a7 asm("a7") = number;
    asm volatile("ecall" : "+r"(a0) : "r"(a1), "r"(a2), "r"(a7) : "memory");
    return a0;
}

static __attribute__((noreturn)) void finish(long status, const char *message, long length)
{
    linux_syscall(__NR_write, status == 0 ? 1 : 2, (long)message, length);
    linux_syscall(__NR_exit, status, 0, 0);
    __builtin_unreachable();
}

#define FINISH(status, message) finish((status), (message), sizeof(message) - 1)

void _start(void)
{
    const uint32_t accumulator = UINT32_C(1) << (ADDR_LEN - 1);
    const unsigned stride = DIM * sizeof(elem_t);

    if (linux_syscall(__NR_mlock, (long)&dma, sizeof(dma), 0) < 0)
        FINISH(2, "FAIL: mlock\n");

    gemmini_flush(0);
    gemmini_config_ld(stride);
    gemmini_config_st(stride);
    gemmini_config_ex(WEIGHT_STATIONARY, NO_ACTIVATION, 0);
    gemmini_mvin(dma.a, 0);
    gemmini_mvin(dma.b, DIM);
    gemmini_preload(DIM, accumulator);
    gemmini_compute_preloaded(0, GARBAGE_ADDR);
    gemmini_mvout(dma.c, accumulator);
    asm volatile("fence" ::: "memory");

    for (unsigned row = 0; row < DIM; ++row) {
        for (unsigned col = 0; col < DIM; ++col) {
            if (dma.c[row][col] != 2 * dma.a[row][(col + DIM - 1) % DIM])
                FINISH(1, "FAIL: Gemmini matmul\n");
        }
    }

    FINISH(0, "PASS: Gemmini 4x4 matmul\n");
}
