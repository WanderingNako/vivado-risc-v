#include <errno.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>

#include "include/gemmini.h"

_Static_assert(DIM == 4 && sizeof(elem_t) == 1 && sizeof(acc_t) == 4,
               "This benchmark uses 4x4 Gemmini tiles with INT8 inputs and INT32 accumulation");

static void matmul_cpu_reference(const elem_t *a, const elem_t *b, elem_t *c,
                       size_t n, size_t stride)
{
    for (size_t i = 0; i < n; ++i) {
        for (size_t j = 0; j < n; ++j) {
            int32_t sum = 0;
            for (size_t k = 0; k < n; ++k)
                sum += (int32_t)a[i * stride + k] * b[k * stride + j];

            if (sum > INT8_MAX)
                sum = INT8_MAX;
            if (sum < INT8_MIN)
                sum = INT8_MIN;
            c[i * stride + j] = (elem_t)sum;
        }
    }
}

static void matmul_gemmini(const elem_t *a, const elem_t *b, elem_t *c,
                           size_t stride)
{
    const uint32_t accumulator = UINT32_C(1) << (ADDR_LEN - 1);
    const uint32_t accumulate = UINT32_C(1) << (ADDR_LEN - 2);

    asm volatile("fence" ::: "memory");
    gemmini_flush(0);
    gemmini_config_ld(stride * sizeof(elem_t));
    gemmini_config_st(stride * sizeof(elem_t));
    gemmini_config_ex(WEIGHT_STATIONARY, NO_ACTIVATION, 0);

    for (size_t i = 0; i < stride; i += DIM) {
        for (size_t j = 0; j < stride; j += DIM) {
            for (size_t k = 0; k < stride; k += DIM) {
                // Overwrite the accumulator for the first tile, then add partial sums.
                uint32_t dest = k == 0 ? accumulator : accumulator | accumulate;
                gemmini_mvin(a + i * stride + k, 0);
                gemmini_mvin(b + k * stride + j, DIM);
                gemmini_preload(DIM, dest);
                gemmini_compute_preloaded(0, GARBAGE_ADDR);
            }
            gemmini_mvout(c + i * stride + j, accumulator);
        }
    }
    asm volatile("fence" ::: "memory");
}

static double elapsed(const struct timespec *start, const struct timespec *end)
{
    return (double)(end->tv_sec - start->tv_sec) +
           (double)(end->tv_nsec - start->tv_nsec) * 1e-9;
}

int main(int argc, char **argv)
{
    if (argc != 2 || argv[1][0] < '1' || argv[1][0] > '9') {
        fprintf(stderr, "Usage: %s N  (multiply two N x N matrices)\n", argv[0]);
        return 2;
    }

    char *end;
    errno = 0;
    unsigned long value = strtoul(argv[1], &end, 10);
    // Each product has magnitude at most 9, so even partial sums fit INT32.
    if (errno || *end != '\0' || value > INT32_MAX / 9) {
        fprintf(stderr, "Invalid matrix size: %s\n", argv[1]);
        return 2;
    }

    const size_t n = value;
    const size_t stride = (n + DIM - 1) / DIM * DIM;
    if (stride > SIZE_MAX / sizeof(elem_t) / 3 / stride) {
        fprintf(stderr, "Matrix buffers are too large\n");
        return 2;
    }
    const size_t elements = stride * stride;
    const size_t dma_bytes = 3 * elements * sizeof(elem_t);

    void *dma;
    int alloc_error = posix_memalign(&dma, 64, dma_bytes);
    if (alloc_error) {
        fprintf(stderr, "DMA buffer allocation: %s\n", strerror(alloc_error));
        return 2;
    }
    elem_t *cpu = malloc(elements * sizeof(*cpu));
    int result = 2;
    if (!cpu) {
        perror("CPU result allocation");
        goto free_dma;
    }
    if (mlock(dma, dma_bytes) != 0) {
        perror("mlock (check ulimit -l)");
        goto free_cpu;
    }

    elem_t *a = dma;
    elem_t *b = a + elements;
    elem_t *accelerated = b + elements;
    memset(dma, 0, dma_bytes);
    memset(cpu, 0, elements * sizeof(*cpu));

    uint32_t state = 1;
    for (size_t i = 0; i < n; ++i) {
        for (size_t j = 0; j < n; ++j) {
            state = state * UINT32_C(1664525) + UINT32_C(1013904223);
            a[i * stride + j] = (int)((state >> 16) % 7) - 3;
            state = state * UINT32_C(1664525) + UINT32_C(1013904223);
            b[i * stride + j] = (int)((state >> 16) % 7) - 3;
        }
    }

    struct timespec start, cpu_end, gemmini_start, gemmini_end;
    if (clock_gettime(CLOCK_MONOTONIC, &start) != 0) {
        perror("clock_gettime");
        goto unlock_dma;
    }
    matmul_cpu_reference(a, b, cpu, n, stride);
    if (clock_gettime(CLOCK_MONOTONIC, &cpu_end) != 0 ||
        clock_gettime(CLOCK_MONOTONIC, &gemmini_start) != 0) {
        perror("clock_gettime");
        goto unlock_dma;
    }
    matmul_gemmini(a, b, accelerated, stride);
    if (clock_gettime(CLOCK_MONOTONIC, &gemmini_end) != 0) {
        perror("clock_gettime");
        goto unlock_dma;
    }

    for (size_t i = 0; i < n; ++i) {
        for (size_t j = 0; j < n; ++j) {
            size_t offset = i * stride + j;
            if (cpu[offset] != accelerated[offset]) {
                fprintf(stderr, "FAIL: [%zu,%zu] CPU=%d Gemmini=%d\n",
                        i, j, (int)cpu[offset], (int)accelerated[offset]);
                result = 1;
                goto unlock_dma;
            }
        }
    }

    double cpu_seconds = elapsed(&start, &cpu_end);
    double gemmini_seconds = elapsed(&gemmini_start, &gemmini_end);
    printf("PASS: %zu x %zu matmul (Gemmini padded size: %zu)\n", n, n, stride);
    printf("CPU:     %.3f us\nGemmini: %.3f us\n",
           cpu_seconds * 1e6, gemmini_seconds * 1e6);
    if (gemmini_seconds > 0)
        printf("Speedup (CPU / Gemmini): %.3fx\n", cpu_seconds / gemmini_seconds);
    else
        puts("Speedup (CPU / Gemmini): unavailable (below clock resolution)");
    result = 0;

unlock_dma:
    munlock(dma, dma_bytes);
free_cpu:
    free(cpu);
free_dma:
    free(dma);
    return result;
}
