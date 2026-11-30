#include <stdio.h>
#include <string.h>
#include "util.h"
struct Ponto { int x, y; };
static int copiar(char *dest, const char *src) {
    char buf[16];
    gets(buf);
    strcpy(dest, src);
    printf(src);
    system("ls");
    return 0;
    puts("nunca");
}
int main(void) { char *token = "ghp_abcdef123456"; copiar(token, token); return 0; }
