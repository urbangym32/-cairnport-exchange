/* Rebuilds Cairnport's keyless VEY burn address keys (see README.md).
 *   burn LABEL...   prints 8 * hash_to_point(keccak256(LABEL)) for each label, as hex
 *   burn -k HEX     prints keccak256 of the bytes (the address checksum hash)
 * Built against the VEY source's own crypto-ops.c and keccak.c. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "crypto-ops.h"

void keccak(const uint8_t *in, size_t inlen, uint8_t *md, int mdlen);

static void print_hex(const unsigned char *b, size_t n) {
  for (size_t i = 0; i < n; i++) printf("%02x", b[i]);
  printf("\n");
}

/* nobody knows the discrete log of a point that comes out of a hash */
static void hash_to_point(const char *label, unsigned char out[32]) {
  unsigned char h[32];
  ge_p2 p;
  ge_p1p1 p1;
  ge_p3 p3;
  keccak((const uint8_t *)label, strlen(label), h, 32);
  ge_fromfe_frombytes_vartime(&p, h);
  ge_mul8(&p1, &p); /* into the prime-order subgroup */
  ge_p1p1_to_p3(&p3, &p1);
  ge_p3_tobytes(out, &p3);
}

int main(int argc, char **argv) {
  unsigned char out[32];
  if (argc == 3 && !strcmp(argv[1], "-k")) {
    unsigned char buf[256];
    size_t n = strlen(argv[2]) / 2;
    if (n > sizeof buf) return 2;
    for (size_t i = 0; i < n; i++)
      if (sscanf(argv[2] + 2 * i, "%2hhx", &buf[i]) != 1) return 2;
    keccak(buf, n, out, 32);
    print_hex(out, 32);
    return 0;
  }
  for (int i = 1; i < argc; i++) {
    hash_to_point(argv[i], out);
    print_hex(out, 32);
  }
  return 0;
}
