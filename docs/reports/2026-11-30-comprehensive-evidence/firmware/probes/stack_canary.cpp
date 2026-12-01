#include <cstdint>
#include <cstdio>
static volatile unsigned sink=0;
__attribute__((noinline)) void deliberately_large_stack(){
    volatile uint8_t frame[8192];
    for(unsigned i=0;i<sizeof(frame);++i)frame[i]=(uint8_t)i;
    for(unsigned i=0;i<sizeof(frame);++i)sink+=frame[i];
}
__attribute__((noinline)) size_t same_watermark_algorithm(){
    volatile uint8_t stack_canvas[4096];
    for(size_t i=0;i<sizeof(stack_canvas);++i)stack_canvas[i]=0xA5;
    deliberately_large_stack();
    for(size_t i=0;i<sizeof(stack_canvas);++i)if(stack_canvas[i]!=0xA5)return sizeof(stack_canvas)-i;
    return 0;
}
int main(){auto measured=same_watermark_algorithm();printf("CALLEE explicit volatile frame=8192 bytes; reported watermark=%zu; sink=%u\n",measured,sink);return measured==0?0:1;}
